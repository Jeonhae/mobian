import io
import logging
from datetime import datetime, timezone

import pytest
from PIL import Image, ImageDraw

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import UnsupportedContentError, UserFacingError
from mobian.core.models import Candidate, RareCharEntry, Reading
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
)
from mobian.infra.image_renderer import (
    SegmentationResult,
    StrokeSegment,
    StrokeSegmentationError,
    StrokeSegmentationResult,
    prepare_for_model,
    render_strokes,
    segment_strokes,
)
from mobian.infra.unihan import UnihanDataError
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.services.lookup_service import LookupItem, LookupService, TooManySegmentsError
from mobian.services.notebook_service import LocalCacheUnavailable

JSON = (
    '{"char":"龘","readings":[{"pinyin":"dá","homophones":["达"],"meanings":["龙飞之貌"]}],'
    '"classical_examples":[],"variants":[],"proper_name_reading":""}'
)


class FakeClient:
    def __init__(self, replies=None):
        self.replies = list(replies or [JSON])
        self.seen = []
        self.hint_calls = []
        self.recognize_seen = []
        self.recognize_timeouts = []

    def lookup_image(self, png):
        self.seen.append(png)
        return self.replies.pop(0)

    def recognize_image(self, png, timeout=None):
        self.recognize_seen.append(png)
        self.recognize_timeouts.append(timeout)
        return '{"candidates":[{"char":"龘","confidence":0.9},{"char":"龖","confidence":0.1}]}'

    def lookup_text(self, char):
        return JSON

    def lookup_with_hint(self, png, char):
        self.seen.append(png)
        self.hint_calls.append((png, char))
        return JSON


JUE_JSON = (
    '{"char":"㺷","readings":[{"pinyin":"xù","homophones":[],'
    '"meanings":["同珬，玉名"]}],"classical_examples":[],'
    '"variants":[],"proper_name_reading":""}'
)
JUE_CONFLICT_JSON = (
    '{"char":"㺷","readings":[{"pinyin":"yù","homophones":[],'
    '"meanings":["犬名"]}],"classical_examples":[],'
    '"variants":[],"proper_name_reading":""}'
)


class FakeDictionary:
    def __init__(self, entry=None, error=None):
        self.entry = entry
        self.error = error
        self.calls = []

    def lookup(self, char):
        self.calls.append(char)
        if self.error:
            raise self.error
        return self.entry


def jue_entry():
    return DictionaryEntry(
        char="㺷",
        readings=("xù",),
        definitions=("jade",),
        total_strokes=9,
        radical_stroke="96.4-6",
        source_version="test",
    )


def fixed_now():
    return datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)


def test_recognize_single_prepares_and_parses_candidates():
    client = FakeClient()
    prepared = []

    def prepare(png):
        prepared.append(png)
        return b"prepared"

    service = LookupService(client, prepare=prepare)
    result = service.recognize_single(b"raw")
    assert prepared == [b"raw"]
    assert client.recognize_seen == [b"prepared"]
    assert [c.char for c in result.candidates] == ["龘", "龖"]


def test_lookup_single_parses_entry():
    service = LookupService(FakeClient(), now=fixed_now, prepare=lambda p: p)
    entry = service.lookup_single(b"png")
    assert entry.char == "龘"
    assert entry.updated_at == "2026-11-20T10:00:00+00:00"


def test_lookup_single_reports_validation_message_without_request_prefix():
    bad = (
        '{"char":"龘","readings":[{"pinyin":"dá","meanings":["龙飞之貌"]}],'
        '"classical_examples":123}'
    )
    service = LookupService(FakeClient([bad]), now=fixed_now, prepare=lambda p: p)
    with pytest.raises(UserFacingError) as exc:
        service.lookup_single(b"png")
    assert "classical_examples" in exc.value.message
    assert not exc.value.message.startswith("请求出错")


def test_lookup_multi_preserves_order_and_partial_failure():
    client = FakeClient([JSON, "bad json"])
    service = LookupService(
        client,
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a", b"b"], excessive=False),
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png")
    assert items[0].ok() and items[0].entry.char == "龘"
    assert not items[1].ok() and items[1].error is not None
    assert items[1].source_png == b"b"


def test_lookup_multi_raises_when_too_many_segments():
    service = LookupService(
        FakeClient(),
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a"] * 13, excessive=True),
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.lookup_multi(b"png")
    assert exc.value.count == 13
    assert len(exc.value.segments) == 13


def test_relookup_uses_text_and_overrides_char():
    service = LookupService(FakeClient(), now=fixed_now)
    entry = service.relookup("甲")
    assert entry.char == "甲"


def test_relookup_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    client = TextUnsupported()
    service = LookupService(client, now=fixed_now, prepare=lambda p: p)
    entry = service.relookup("乙", source_png=b"img")
    assert entry.char == "乙"
    assert client.hint_calls == [(b"img", "乙")]


def test_relookup_without_image_reraises_unsupported():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    service = LookupService(TextUnsupported(), now=fixed_now)
    with pytest.raises(UnsupportedContentError):
        service.relookup("乙")



def _ink_png(width, height, box):
    image = Image.new("RGB", (width, height), "white")
    ImageDraw.Draw(image).rectangle(box, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _size(png):
    return Image.open(io.BytesIO(png)).size


def test_lookup_single_prepares_image_before_sending():
    full = _ink_png(400, 300, [100, 100, 129, 129])
    client = FakeClient()
    LookupService(client, now=fixed_now).lookup_single(full)
    assert _size(client.seen[0]) == (256, 256)


def test_lookup_multi_prepares_each_segment_in_order():
    square = _ink_png(200, 100, [50, 40, 69, 59])
    wide = _ink_png(200, 100, [40, 40, 79, 49])
    client = FakeClient([JSON, JSON])
    service = LookupService(
        client,
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([square, wide], excessive=False),
    )
    items = service.lookup_multi(b"full")
    assert [_size(p) for p in client.seen] == [(256, 256), (360, 256)]
    assert items[0].source_png == square
    assert items[1].source_png == wide


def test_relookup_image_hint_uses_prepared_source():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    full = _ink_png(400, 300, [100, 100, 129, 129])
    client = TextUnsupported()
    LookupService(client, now=fixed_now).relookup("甲", source_png=full)
    assert _size(client.seen[0]) == (256, 256)


def test_full_canvas_submission_sends_smaller_tight_image():
    full = render_strokes([[(100.0, 100.0, 1.0), (160.0, 160.0, 1.0)]], (900, 700))
    client = FakeClient()
    LookupService(client, now=fixed_now).lookup_single(full)
    sent = _size(client.seen[0])
    assert max(sent) <= 1024
    assert min(sent) >= 256
    assert sent != _size(full)


def test_lookup_item_display_row_supports_entry_and_local_row():
    entry = RareCharEntry("龘", [Reading("dá", [], ["义"])], updated_at="t")
    assert LookupItem(entry=entry, error=None, source_png=None).display_row()["字"] == "龘"
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupItem(entry=None, error=None, source_png=None, source="local", row=local)
    assert item.display_row() == local
    assert item.ok() is True


def test_lookup_confirmed_uses_local_row_without_model():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    client = FakeClient()
    client.lookup_text = lambda char: (_ for _ in ()).throw(AssertionError("model called"))
    service = LookupService(client, local_lookup=lambda char: local)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.source == "local" and item.row == local


def test_lookup_confirmed_falls_back_to_text_model():
    service = LookupService(FakeClient(), local_lookup=lambda char: None)
    item = service.lookup_confirmed("甲")
    assert (
        item.ok()
        and item.source == "model-unverified"
        and item.confirmed_char == "甲"
    )


def test_lookup_confirmed_carries_warning_when_local_cache_unreadable():
    def broken(char):
        raise LocalCacheUnavailable("bad")

    service = LookupService(FakeClient(), local_lookup=broken)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.warning and item.source == "model-unverified"


def test_lookup_confirmed_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    client = TextUnsupported()
    service = LookupService(client, local_lookup=lambda char: None)
    item = service.lookup_confirmed("甲", source_png=b"img")
    assert item.ok() and item.source == "model-unverified"
    assert client.hint_calls and client.hint_calls[0][1] == "甲"


def test_lookup_confirmed_returns_error_item_with_confirmed_char():
    class Broken(FakeClient):
        def lookup_text(self, char):
            raise UserFacingError("释义失败")

    service = LookupService(Broken(), local_lookup=lambda char: None)
    item = service.lookup_confirmed("乙")
    assert not item.ok()
    assert item.error is not None
    assert item.confirmed_char == "乙"


def test_lookup_confirmed_uses_authoritative_facts_and_explanation():
    dictionary = FakeDictionary(jue_entry())
    seen = {}

    def explain(char, facts):
        seen["char"] = char
        seen["facts"] = facts
        return JUE_JSON

    client = FakeClient()
    client.explain_text = explain
    item = LookupService(client, dictionary=dictionary).lookup_confirmed("㺷")
    assert item.source == "authoritative+model"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["同珬，玉名"]
    assert seen["char"] == "㺷"
    assert "xù" in seen["facts"]
    assert "jade" in seen["facts"]
    assert "9" in seen["facts"]
    assert dictionary.calls == ["㺷"]


def test_lookup_confirmed_drops_model_reading_conflict():
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_CONFLICT_JSON
    item = LookupService(
        client, dictionary=FakeDictionary(jue_entry())
    ).lookup_confirmed("㺷")
    assert item.source == "authoritative"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.warning
    assert "模型读音与字库不一致" in item.warning


def test_lookup_confirmed_dictionary_hit_falls_back_to_explain_with_hint():
    class TextUnsupported(FakeClient):
        def explain_text(self, char, facts):
            raise UnsupportedContentError("no text")

        def explain_with_hint(self, png, char, facts):
            self.hint_calls.append((png, char, facts))
            return JUE_JSON

    client = TextUnsupported()
    item = LookupService(
        client, dictionary=FakeDictionary(jue_entry()), prepare=lambda p: p
    ).lookup_confirmed("㺷", b"img")
    assert item.source == "authoritative+model"
    assert item.entry.readings[0].meanings == ["同珬，玉名"]
    assert len(client.hint_calls) == 1
    png, char, facts = client.hint_calls[0]
    assert png == b"img"
    assert char == "㺷"
    assert "xù" in facts and "jade" in facts


def test_lookup_confirmed_dictionary_hit_without_image_keeps_dictionary():
    class TextUnsupported(FakeClient):
        def explain_text(self, char, facts):
            raise UnsupportedContentError("no text")

    item = LookupService(
        TextUnsupported(), dictionary=FakeDictionary(jue_entry())
    ).lookup_confirmed("㺷")
    assert item.source == "authoritative"
    assert item.entry.readings[0].meanings == ["jade"]
    assert item.warning and "no text" in item.warning


def test_lookup_confirmed_local_row_skips_dictionary_and_model():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    dictionary = FakeDictionary(jue_entry())
    client = FakeClient()

    def unexpected(*args):
        raise AssertionError("model called")

    client.lookup_text = unexpected
    client.explain_text = unexpected
    service = LookupService(
        client, local_lookup=lambda char: local, dictionary=dictionary
    )
    item = service.lookup_confirmed("甲")
    assert item.source == "local" and item.row == local
    assert dictionary.calls == []


def test_lookup_confirmed_unknown_char_marks_model_unverified():
    dictionary = FakeDictionary(None)
    item = LookupService(
        FakeClient(), dictionary=dictionary
    ).lookup_confirmed("甲")
    assert item.ok() and item.source == "model-unverified"
    assert dictionary.calls == ["甲"]


def test_lookup_confirmed_keeps_dictionary_facts_when_model_fails():
    class BrokenExplain(FakeClient):
        def explain_text(self, char, facts):
            raise UserFacingError("模型解释失败")

    item = LookupService(
        BrokenExplain(), dictionary=FakeDictionary(jue_entry())
    ).lookup_confirmed("㺷")
    assert item.ok()
    assert item.source == "authoritative"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["jade"]
    assert item.warning and "模型解释失败" in item.warning


def test_lookup_confirmed_dictionary_error_falls_back_unverified():
    dictionary = FakeDictionary(error=UnihanDataError("bad data"))
    item = LookupService(
        FakeClient(), dictionary=dictionary
    ).lookup_confirmed("甲")
    assert item.ok()
    assert item.source == "model-unverified"
    assert item.warning


def test_relookup_uses_authoritative_dictionary_and_keeps_user_char():
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    entry = LookupService(
        client, dictionary=FakeDictionary(jue_entry())
    ).relookup("㺷")
    assert entry.char == "㺷"
    assert entry.readings[0].pinyin == "xù"
    assert entry.readings[0].meanings == ["同珬，玉名"]


def test_relookup_keeps_dictionary_when_model_fails():
    class BrokenExplain(FakeClient):
        def explain_text(self, char, facts):
            raise UserFacingError("模型解释失败")

    entry = LookupService(
        BrokenExplain(), dictionary=FakeDictionary(jue_entry())
    ).relookup("㺷")
    assert entry.char == "㺷"
    assert entry.readings[0].pinyin == "xù"
    assert entry.readings[0].meanings == ["jade"]


def test_relookup_keeps_user_char_when_dictionary_char_differs(caplog):
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    service = LookupService(client, dictionary=FakeDictionary(jue_entry()))
    with caplog.at_level(logging.WARNING):
        entry = service.relookup("甲")
    assert entry.char == "甲"
    assert entry.readings[0].pinyin == "xù"
    assert "权威字库字符" in caplog.text


def test_relookup_item_uses_authoritative_source():
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    item = LookupService(
        client, dictionary=FakeDictionary(jue_entry())
    ).relookup_item("㺷", b"png")
    assert item.ok()
    assert item.source == "authoritative+model"
    assert item.confirmed_char == "㺷"
    assert item.source_png == b"png"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["同珬，玉名"]


def test_relookup_item_dictionary_hit_falls_back_to_explain_with_hint():
    class TextUnsupported(FakeClient):
        def explain_text(self, char, facts):
            raise UnsupportedContentError("no text")

        def explain_with_hint(self, png, char, facts):
            self.hint_calls.append((png, char, facts))
            return JUE_JSON

    client = TextUnsupported()
    item = LookupService(
        client, dictionary=FakeDictionary(jue_entry()), prepare=lambda p: p
    ).relookup_item("㺷", b"png")
    assert item.source == "authoritative+model"
    assert item.entry.readings[0].meanings == ["同珬，玉名"]
    assert len(client.hint_calls) == 1
    png, char, facts = client.hint_calls[0]
    assert (png, char) == (b"png", "㺷")
    assert "xù" in facts


def test_lookup_item_separates_facts_and_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    item = LookupService(client, dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.authoritative is entry
    assert item.explanation is not None
    assert item.explanation.readings[0].meanings == ["同珬，玉名"]
    assert item.entry.readings[0].pinyin == "xù"


def test_dictionary_only_has_facts_and_no_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")

    class Broken(FakeClient):
        def explain_text(self, char, facts):
            raise UserFacingError("模型失败")

    item = LookupService(Broken(), dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.authoritative is entry
    assert item.explanation is None
    assert item.source == "authoritative"
    assert item.entry.readings[0].pinyin == "xù"


def test_local_row_has_no_facts_or_explanation():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupService(
        FakeClient(), local_lookup=lambda char: local
    ).lookup_confirmed("甲")
    assert item.authoritative is None
    assert item.explanation is None


def test_lookup_confirmed_dictionary_miss_carries_model_explanation():
    item = LookupService(
        FakeClient(), dictionary=FakeDictionary(None)
    ).lookup_confirmed("甲")
    assert item.authoritative is None
    assert item.explanation is not None
    assert item.explanation.char == "甲"
    assert item.explanation.readings[0].pinyin == "dá"
    assert item.source == "model-unverified"


def test_relookup_item_separates_facts_and_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    item = LookupService(client, dictionary=FakeDictionary(entry)).relookup_item("㺷")
    assert item.authoritative is entry
    assert item.explanation is not None
    assert item.explanation.readings[0].meanings == ["同珬，玉名"]
    assert item.entry.readings[0].pinyin == "xù"


def test_relookup_item_dictionary_miss_carries_model_explanation():
    item = LookupService(
        FakeClient(), dictionary=FakeDictionary(None)
    ).relookup_item("甲")
    assert item.authoritative is None
    assert item.explanation is not None
    assert item.explanation.char == "甲"
    assert item.explanation.readings[0].pinyin == "dá"
    assert item.source == "model-unverified"


def test_lookup_confirmed_reading_only_dictionary_warns_missing_definition():
    entry = DictionaryEntry("㐃", ("qí",), ())
    client = FakeClient()
    client.explain_text = lambda char, facts: (
        '{"char":"㐃","readings":[{"pinyin":"qí","homophones":[],'
        '"meanings":["模型释义"]}],"classical_examples":[],'
        '"variants":[],"proper_name_reading":""}'
    )
    item = LookupService(client, dictionary=FakeDictionary(entry)).lookup_confirmed("㐃")
    assert item.authoritative is entry
    assert item.authoritative.definitions == ()
    assert item.explanation is not None
    assert item.warning and "字库未提供释义；模型解释未校验" in item.warning


def test_relookup_item_reading_only_dictionary_warns_missing_definition():
    entry = DictionaryEntry("㐃", ("qí",), ())
    client = FakeClient()
    client.explain_text = lambda char, facts: (
        '{"char":"㐃","readings":[{"pinyin":"qí","homophones":[],'
        '"meanings":["模型释义"]}],"classical_examples":[],'
        '"variants":[],"proper_name_reading":""}'
    )
    item = LookupService(client, dictionary=FakeDictionary(entry)).relookup_item("㐃")
    assert item.authoritative is entry
    assert item.authoritative.definitions == ()
    assert item.explanation is not None
    assert item.warning and "字库未提供释义；模型解释未校验" in item.warning


def test_reading_only_facts_mark_missing_definition():
    entry = DictionaryEntry("㐃", ("qí",), ())
    seen = {}
    client = FakeClient()

    def explain(char, facts):
        seen["facts"] = facts
        return (
            '{"char":"㐃","readings":[{"pinyin":"qí","homophones":[],'
            '"meanings":["模型释义"]}],"classical_examples":[],'
            '"variants":[],"proper_name_reading":""}'
        )

    client.explain_text = explain
    item = LookupService(client, dictionary=FakeDictionary(entry)).lookup_confirmed("㐃")
    assert item.authoritative is entry
    assert item.authoritative.definitions == ()
    assert "未提供" in seen["facts"]
    assert item.explanation is not None
    assert item.entry.readings[0].pinyin == "qí"


def test_dictionary_usage_logs_source_and_version(monkeypatch):
    calls = []

    def fake_log_timing(stage, elapsed_ms, **fields):
        calls.append((stage, fields))

    monkeypatch.setattr(
        "mobian.services.lookup_service.log_timing", fake_log_timing
    )
    client = FakeClient()
    client.explain_text = lambda char, facts: JUE_JSON
    LookupService(client, dictionary=FakeDictionary(jue_entry())).lookup_confirmed("㺷")
    assert ("dictionary_lookup", {"source": "Unihan", "source_version": "test"}) in calls


def test_relookup_item_keeps_dictionary_when_model_fails():
    class BrokenExplain(FakeClient):
        def explain_text(self, char, facts):
            raise UserFacingError("模型解释失败")

    item = LookupService(
        BrokenExplain(), dictionary=FakeDictionary(jue_entry())
    ).relookup_item("㺷")
    assert item.ok()
    assert item.source == "authoritative"
    assert item.entry.readings[0].meanings == ["jade"]
    assert item.warning and "模型解释失败" in item.warning


def test_relookup_item_unknown_char_marks_model_unverified():
    dictionary = FakeDictionary(None)
    item = LookupService(FakeClient(), dictionary=dictionary).relookup_item("甲")
    assert item.ok()
    assert item.source == "model-unverified"
    assert item.confirmed_char == "甲"
    assert dictionary.calls == ["甲"]


def test_relookup_item_skips_local_notebook():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupService(
        FakeClient(),
        local_lookup=lambda char: local,
        dictionary=FakeDictionary(None),
    ).relookup_item("甲")
    assert item.source == "model-unverified"
    assert item.row is None


def test_relookup_item_dictionary_error_falls_back_unverified():
    dictionary = FakeDictionary(error=UnihanDataError("bad data"))
    item = LookupService(FakeClient(), dictionary=dictionary).relookup_item("甲")
    assert item.ok()
    assert item.source == "model-unverified"
    assert item.warning


def test_relookup_item_returns_error_item_with_confirmed_char():
    class Broken(FakeClient):
        def lookup_text(self, char):
            raise UserFacingError("释义失败")

    item = LookupService(Broken(), dictionary=FakeDictionary(None)).relookup_item("乙")
    assert not item.ok()
    assert item.error is not None
    assert item.confirmed_char == "乙"
    assert item.source == "model-unverified"


class FakeLocal:
    def __init__(self, candidates=None, error=None):
        self.candidates = list(candidates or [])
        self.error = error
        self.calls = 0

    def recognize(self, strokes, *, max_candidates=3):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return list(self.candidates)


def local_candidate(char):
    return Candidate(char, 1.0, source="local")


def test_unique_local_candidate_skips_model():
    local = FakeLocal([local_candidate("龘")])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["龘"]
    assert result.candidates[0].source == "local"
    assert client.recognize_seen == []


def test_multiple_local_candidates_merge_with_model():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙", "龘"]
    assert client.recognize_seen


def test_no_local_candidates_fall_back_to_model():
    local = FakeLocal([])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["龘", "龖"]


def test_local_unavailable_falls_back_with_warning():
    local = FakeLocal(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert result.warning
    assert [c.char for c in result.candidates] == ["龘", "龖"]


def test_vlm_failure_keeps_local_candidates():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])

    class Broken(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("模型失败")

    service = LookupService(Broken(), local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert result.warning


def test_vlm_failure_without_local_raises():
    local = FakeLocal([])

    class Broken(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("模型失败")

    service = LookupService(Broken(), local_recognizer=local, prepare=lambda p: p)
    with pytest.raises(UserFacingError):
        service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])


def test_recognize_with_model_merges_existing():
    existing = [local_candidate("甲")]
    service = LookupService(FakeClient(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", existing)
    assert [c.char for c in result.candidates] == ["甲", "龘", "龖"]


def test_recognize_with_model_failure_keeps_existing():
    existing = [local_candidate("甲")]

    class Broken(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("模型失败")

    service = LookupService(Broken(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", existing)
    assert [c.char for c in result.candidates] == ["甲"]
    assert result.warning


def test_recognize_local_returns_candidates_without_model():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert client.recognize_seen == []


def test_recognize_local_warns_without_model_when_unavailable():
    local = FakeLocal(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert result.candidates == []
    assert result.warning == "未安装中文手写语言包"
    assert client.recognize_seen == []


def test_recognize_with_model_forwards_timeout():
    service = LookupService(
        FakeClient(), auto_model_timeout=15.0, prepare=lambda p: p
    )
    service.recognize_with_model(
        b"png", [local_candidate("甲")], timeout=15.0
    )
    assert service.client.recognize_timeouts == [15.0]


def test_recognize_with_model_timeout_keeps_existing_and_warning():
    existing = [local_candidate("甲")]

    class TimeoutClient(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("请求超时")

    service = LookupService(TimeoutClient(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", existing, timeout=15.0)
    assert [c.char for c in result.candidates] == ["甲"]
    assert result.warning


def test_recognize_with_model_failure_without_existing_returns_warning():
    class TimeoutClient(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("请求超时")

    service = LookupService(TimeoutClient(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", [], timeout=15.0)
    assert result.candidates == []
    assert result.warning


def test_recognize_with_model_preserves_local_warning():
    service = LookupService(FakeClient(), prepare=lambda p: p)
    result = service.recognize_with_model(
        b"png", [local_candidate("甲")], warning="本地识别不可用"
    )
    assert "本地识别不可用" in result.warning


class FakeSegmenter:
    def __init__(self, segments, excessive=False):
        self.result = StrokeSegmentationResult(segments, excessive)
        self.max_segments = None

    def __call__(self, strokes, size, *, max_segments=12):
        self.max_segments = max_segments
        return self.result


class FakeInk:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []

    def recognize(self, strokes, *, max_candidates=3):
        self.calls.append(list(strokes))
        return next(self.results)


def test_multi_prefers_local_top_candidate_without_vlm():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"png-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"png-2"),
    ]
    ink = FakeInk(
        [
            [Candidate("甲", 1.0, source="local"), Candidate("由", 0.6, source="local")],
            [Candidate("乙", 1.0, source="local")],
        ]
    )
    client = FakeClient()
    service = LookupService(
        client,
        local_recognizer=ink,
        stroke_segmenter=FakeSegmenter(segments),
        local_lookup=lambda char: {"字": char, "拼音": "x", "现代义项": "义"},
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert items[0].warning
    assert "本地识别有多个候选" in items[0].warning
    assert not items[1].warning
    assert items[0].source_png == b"png-1"
    assert items[1].source_png == b"png-2"
    assert len(ink.calls) == 2
    assert ink.calls[0] == [[(10, 10, 0.5)]]
    assert ink.calls[1] == [[(100, 10, 0.5)]]
    assert client.seen == []


def test_multi_passes_segment_png_to_lookup_confirmed(monkeypatch):
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"png-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"png-2"),
    ]
    ink = FakeInk([[Candidate("甲", 1.0)], [Candidate("乙", 1.0)]])
    calls = []

    def fake_lookup(char, source_png=None):
        calls.append((char, source_png))
        return LookupItem(
            entry=None,
            error=None,
            source_png=source_png,
            source="local",
            row={"字": char},
            confirmed_char=char,
        )

    service = LookupService(
        FakeClient(),
        local_recognizer=ink,
        stroke_segmenter=FakeSegmenter(segments),
        prepare=lambda p: p,
    )
    monkeypatch.setattr(service, "lookup_confirmed", fake_lookup)
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert calls == [("甲", b"png-1"), ("乙", b"png-2")]
    assert [item.confirmed_char for item in items] == ["甲", "乙"]


def test_multi_empty_local_candidates_fall_back_entire_batch():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"png-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"png-2"),
    ]
    ink = FakeInk([[Candidate("甲", 1.0)], []])
    client = FakeClient([JSON])
    confirmed = []

    def local_lookup(char):
        confirmed.append(char)
        return {"字": char, "拼音": "x", "现代义项": "义"}

    service = LookupService(
        client,
        local_recognizer=ink,
        stroke_segmenter=FakeSegmenter(segments),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        local_lookup=local_lookup,
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert confirmed == []
    assert len(items) == 1
    assert items[0].source_png == b"vlm"
    assert items[0].source == "model-unverified"
    assert items[0].warning
    assert "多字本地识别不可用或失败，已改用模型识别" in items[0].warning
    assert client.seen


def test_multi_local_exception_falls_back_to_vlm():
    segments = [StrokeSegment(([(10, 10, 0.5)],), b"png-1")]

    class BrokenInk:
        def recognize(self, strokes, *, max_candidates=3):
            raise UserFacingError("ink broke")

    client = FakeClient([JSON])
    service = LookupService(
        client,
        local_recognizer=BrokenInk(),
        stroke_segmenter=FakeSegmenter(segments),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        local_lookup=lambda char: (_ for _ in ()).throw(AssertionError("local called")),
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert len(items) == 1
    assert items[0].source == "model-unverified"
    assert items[0].warning and "多字本地识别不可用或失败" in items[0].warning


def test_multi_stroke_segmentation_error_falls_back_to_vlm():
    class BrokenSegmenter:
        def __call__(self, strokes, size):
            raise StrokeSegmentationError("bad grouping")

    client = FakeClient([JSON])
    service = LookupService(
        client,
        local_recognizer=FakeInk([]),
        stroke_segmenter=BrokenSegmenter(),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert len(items) == 1
    assert items[0].source_png == b"vlm"
    assert items[0].source == "model-unverified"
    assert items[0].warning


def test_multi_without_local_recognizer_falls_back_to_vlm():
    client = FakeClient([JSON])
    service = LookupService(
        client,
        stroke_segmenter=FakeSegmenter([]),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert items[0].source == "model-unverified"
    assert items[0].warning and "多字本地识别不可用或失败" in items[0].warning


def test_multi_without_strokes_or_size_falls_back_to_vlm():
    client = FakeClient([JSON, JSON])
    service = LookupService(
        client,
        local_recognizer=FakeInk([[Candidate("甲", 1.0)]]),
        stroke_segmenter=FakeSegmenter([]),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        local_lookup=lambda char: (_ for _ in ()).throw(AssertionError("local called")),
        prepare=lambda p: p,
    )
    no_strokes = service.lookup_multi(b"png", None, (200, 100))
    no_size = service.lookup_multi(b"png", [[(1, 1, 0.5)]], None)
    for items in (no_strokes, no_size):
        assert len(items) == 1
        assert items[0].source == "model-unverified"
        assert items[0].warning and "多字本地识别不可用或失败" in items[0].warning


def test_multi_excessive_stroke_segments_raise():
    segments = [StrokeSegment(([(10, 10, 0.5)],), b"a"), StrokeSegment(([(100, 10, 0.5)],), b"b")]
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=FakeSegmenter(segments, excessive=True),
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert exc.value.count == len(segments)
    assert exc.value.segments == [b"a", b"b"]


def test_multi_passes_max_segments_to_stroke_segmenter():
    segmenter = FakeSegmenter(
        [StrokeSegment(([(10, 10, 0.5)],), b"png-1")],
    )
    ink = FakeInk([[Candidate("甲", 1.0)]])
    service = LookupService(
        FakeClient(),
        local_recognizer=ink,
        stroke_segmenter=segmenter,
        local_lookup=lambda char: {"字": char, "拼音": "x", "现代义项": "义"},
        max_segments=7,
    )
    service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert segmenter.max_segments == 7


def test_multi_stroke_segmentation_error_logs_fallback_reason(caplog):
    class BrokenSegmenter:
        def __call__(self, strokes, size, *, max_segments):
            raise StrokeSegmentationError("bad grouping")

    service = LookupService(
        FakeClient([JSON]),
        local_recognizer=FakeInk([]),
        stroke_segmenter=BrokenSegmenter(),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        prepare=lambda p: p,
    )
    with caplog.at_level(logging.WARNING, logger="mobian.lookup"):
        service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert "多字本地切分失败" in caplog.text
    assert "bad grouping" in caplog.text


def test_multi_local_recognition_error_logs_fallback_reason(caplog):
    segments = [StrokeSegment(([(10, 10, 0.5)],), b"png-1")]

    class BrokenInk:
        def recognize(self, strokes, *, max_candidates=3):
            raise UserFacingError("ink broke")

    service = LookupService(
        FakeClient([JSON]),
        local_recognizer=BrokenInk(),
        stroke_segmenter=FakeSegmenter(segments),
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
        prepare=lambda p: p,
    )
    with caplog.at_level(logging.WARNING, logger="mobian.lookup"):
        service.lookup_multi(b"png", [[(1, 1, 0.5)]], (200, 100))
    assert "多字本地识别失败" in caplog.text
    assert "ink broke" in caplog.text


def test_lookup_segments_marks_model_results_unverified():
    client = FakeClient([JSON, "bad json"])
    service = LookupService(client, now=fixed_now, prepare=lambda p: p)
    items = service.lookup_segments([b"a", b"b"])
    assert items[0].ok() and items[0].source == "model-unverified"
    assert items[1].error is not None and items[1].source == "model-unverified"
    assert [item.source_png for item in items] == [b"a", b"b"]


def test_multi_wide_canvas_centered_local_uses_content_cropped_segments():
    strokes = [
        [(800, 100, 0.5), (840, 100, 0.5)],
        [(860, 100, 0.5), (900, 100, 0.5)],
    ]
    ink = FakeInk(
        [
            [Candidate("甲", 1.0, source="local")],
            [Candidate("乙", 1.0, source="local")],
        ]
    )
    rows = {char: {"字": char, "拼音": "x", "现代义项": "义"} for char in ("甲", "乙")}
    client = FakeClient()
    service = LookupService(
        client,
        local_recognizer=ink,
        local_lookup=rows.get,
        stroke_segmenter=segment_strokes,
    )

    items = service.lookup_multi(b"full", strokes, (2000, 300))

    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert [item.source for item in items] == ["local", "local"]
    assert len(items) == 2
    for item in items:
        assert item.source_png is not None
        assert _size(item.source_png)[0] < 300
    assert ink.calls == [
        [[(800, 100, 0.5), (840, 100, 0.5)]],
        [[(860, 100, 0.5), (900, 100, 0.5)]],
    ]
    assert client.seen == []


def test_multi_vlm_fallback_uses_content_cropped_segments_in_order():
    image = Image.new("RGB", (2000, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([800, 100, 829, 199], fill="black")
    draw.rectangle([870, 100, 949, 199], fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    full = buffer.getvalue()

    prepared_inputs = []

    def prepare(png):
        prepared_inputs.append(png)
        return prepare_for_model(png)

    client = FakeClient([JSON, JSON])
    service = LookupService(client, now=fixed_now, prepare=prepare)

    items = service.lookup_multi(full)

    assert len(items) == 2
    assert [item.source for item in items] == ["model-unverified"] * 2
    source_widths = [_size(item.source_png)[0] for item in items]
    assert all(width < 300 for width in source_widths)
    assert source_widths[0] < source_widths[1]
    assert prepared_inputs == [item.source_png for item in items]
    assert client.seen == [prepare_for_model(png) for png in prepared_inputs]
    for item in items:
        assert _size(item.source_png) != _size(full)


def test_multi_no_ink_returns_empty_without_calling_model():
    blank = Image.new("RGB", (2000, 300), "white")
    buffer = io.BytesIO()
    blank.save(buffer, format="PNG")
    client = FakeClient()
    service = LookupService(
        client,
        local_recognizer=FakeInk([]),
        local_lookup=lambda char: {"字": char, "拼音": "x", "现代义项": "义"},
        prepare=lambda p: p,
    )

    items = service.lookup_multi(buffer.getvalue(), [], (2000, 300))

    assert items == []
    assert client.seen == []


class SequenceLocal:
    def __init__(self, results):
        self.results = iter(results)

    def recognize(self, strokes, *, max_candidates=3):
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return result


def test_single_plan_has_one_group_and_source_png():
    service = LookupService(
        FakeClient(), local_recognizer=FakeLocal([]), prepare=lambda p: p
    )
    strokes = [[(1.0, 1.0, 0.5)]]
    plan = service.build_recognition_plan(
        RecognitionMode.SINGLE, b"png", strokes, (100, 100)
    )
    assert plan is not None
    assert plan.mode is RecognitionMode.SINGLE
    assert len(plan.groups) == 1
    assert plan.groups[0].source_png == b"png"
    assert plan.groups[0].strokes == tuple(strokes)
    assert plan.auto_select is False


def test_single_plan_returns_none_without_local_or_strokes():
    no_local = LookupService(FakeClient(), prepare=lambda p: p)
    assert (
        no_local.build_recognition_plan(
            RecognitionMode.SINGLE, b"png", [[(1.0, 1.0, 0.5)]], (100, 100)
        )
        is None
    )
    service = LookupService(
        FakeClient(), local_recognizer=FakeLocal([]), prepare=lambda p: p
    )
    assert (
        service.build_recognition_plan(RecognitionMode.SINGLE, b"png", None, (100, 100))
        is None
    )
    assert (
        service.build_recognition_plan(RecognitionMode.SINGLE, b"png", [], (100, 100))
        is None
    )


def test_build_recognition_plan_rejects_unknown_mode():
    service = LookupService(
        FakeClient(), local_recognizer=FakeLocal([]), prepare=lambda p: p
    )
    with pytest.raises(ValueError):
        service.build_recognition_plan(
            "stamp",  # type: ignore[arg-type]
            b"png",
            [[(1.0, 1.0, 0.5)]],
            (100, 100),
        )


def test_multi_plan_uses_segmenter_groups_and_auto_select():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"seg-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"seg-2"),
    ]
    segmenter = FakeSegmenter(segments)
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=segmenter,
        max_segments=9,
        prepare=lambda p: p,
    )
    plan = service.build_recognition_plan(
        RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
    )
    assert plan is not None
    assert plan.mode is RecognitionMode.MULTI
    assert [group.source_png for group in plan.groups] == [b"seg-1", b"seg-2"]
    assert [group.strokes for group in plan.groups] == [
        ([(10, 10, 0.5)],),
        ([(100, 10, 0.5)],),
    ]
    assert plan.auto_select is True
    assert segmenter.max_segments == 9


def test_multi_plan_returns_none_without_local_strokes_or_size():
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=FakeSegmenter([]),
        prepare=lambda p: p,
    )
    assert (
        service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
        is None
    )
    assert (
        service.build_recognition_plan(RecognitionMode.MULTI, b"png", None, (200, 100))
        is None
    )
    assert (
        service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], None
        )
        is None
    )
    no_local = LookupService(
        FakeClient(), stroke_segmenter=FakeSegmenter([]), prepare=lambda p: p
    )
    assert (
        no_local.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
        is None
    )


def test_multi_plan_returns_none_when_segmenter_has_no_groups():
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=FakeSegmenter([]),
        prepare=lambda p: p,
    )
    assert (
        service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
        is None
    )


def test_multi_plan_returns_none_when_segmenter_raises(caplog):
    class BrokenSegmenter:
        def __call__(self, strokes, size, *, max_segments):
            raise StrokeSegmentationError("bad grouping")

    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=BrokenSegmenter(),
        prepare=lambda p: p,
    )
    with caplog.at_level(logging.WARNING, logger="mobian.lookup"):
        plan = service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
    assert plan is None
    assert "多字本地切分失败" in caplog.text
    assert "bad grouping" in caplog.text


def test_multi_plan_excessive_segments_raise():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"a"),
        StrokeSegment(([(100, 10, 0.5)],), b"b"),
    ]
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=FakeSegmenter(segments, excessive=True),
        prepare=lambda p: p,
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
    assert exc.value.count == len(segments)
    assert exc.value.segments == [b"a", b"b"]


def test_multi_plan_too_many_segments_raise():
    segments = [
        StrokeSegment(([(index, 10, 0.5)],), bytes([index])) for index in range(3)
    ]
    service = LookupService(
        FakeClient(),
        local_recognizer=FakeInk([]),
        stroke_segmenter=FakeSegmenter(segments),
        max_segments=2,
        prepare=lambda p: p,
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.build_recognition_plan(
            RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
        )
    assert exc.value.count == 3


def test_recognize_plan_preserves_candidate_and_group_order():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"seg-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"seg-2"),
    ]
    local = SequenceLocal(
        [
            [Candidate("甲", 1.0, source="local"), Candidate("由", 0.6, source="local")],
            [Candidate("乙", 1.0, source="local")],
        ]
    )
    service = LookupService(
        FakeClient(),
        local_recognizer=local,
        stroke_segmenter=FakeSegmenter(segments),
        prepare=lambda p: p,
    )
    plan = service.build_recognition_plan(
        RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
    )
    assert plan is not None
    results = service.recognize_plan(plan)
    assert [candidate.char for candidate in results[0].candidates] == ["甲", "由"]
    assert [candidate.char for candidate in results[1].candidates] == ["乙"]
    assert [result.group.source_png for result in results] == [b"seg-1", b"seg-2"]
    assert results[0].group is plan.groups[0]
    assert results[1].group is plan.groups[1]
    assert [result.warning for result in results] == [None, None]


def test_recognize_plan_preserves_empty_candidates_and_local_warning():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"seg-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"seg-2"),
    ]
    local = SequenceLocal([[], LocalRecognizerUnavailable("未安装中文手写语言包")])
    service = LookupService(
        FakeClient(),
        local_recognizer=local,
        stroke_segmenter=FakeSegmenter(segments),
        prepare=lambda p: p,
    )
    plan = service.build_recognition_plan(
        RecognitionMode.MULTI, b"png", [[(1, 1, 0.5)]], (200, 100)
    )
    assert plan is not None
    results = service.recognize_plan(plan)
    assert results[0].candidates == ()
    assert results[0].warning is None
    assert results[1].candidates == ()
    assert results[1].warning == "未安装中文手写语言包"


def test_multi_adapter_uses_recognition_plan_groups_in_order(monkeypatch):
    service = LookupService(FakeClient(), prepare=lambda p: p)
    groups = (
        RecognitionGroup(([(10, 10, 0.5)],), b"png-1"),
        RecognitionGroup(([(100, 10, 0.5)],), b"png-2"),
    )
    plan = RecognitionPlan(RecognitionMode.MULTI, groups, auto_select=True)
    build_calls = []

    def fake_build(mode, png, strokes, canvas_size):
        build_calls.append((mode, png, strokes, canvas_size))
        return plan

    results = [
        GroupCandidates(
            groups[0],
            (
                Candidate("甲", 1.0, source="local"),
                Candidate("由", 0.6, source="local"),
            ),
        ),
        GroupCandidates(groups[1], (Candidate("乙", 1.0, source="local"),)),
    ]

    def fake_recognize(recognition_plan):
        assert recognition_plan is plan
        return results

    lookups = []

    def fake_lookup(char, source_png=None):
        lookups.append((char, source_png))
        return LookupItem(
            entry=None,
            error=None,
            source_png=source_png,
            source="local",
            row={"字": char},
            confirmed_char=char,
        )

    monkeypatch.setattr(service, "build_recognition_plan", fake_build)
    monkeypatch.setattr(service, "recognize_plan", fake_recognize)
    monkeypatch.setattr(service, "lookup_confirmed", fake_lookup)
    strokes = [[(1, 1, 0.5)]]

    items = service.lookup_multi(b"full", strokes, (200, 100))

    assert build_calls == [(RecognitionMode.MULTI, b"full", strokes, (200, 100))]
    assert lookups == [("甲", b"png-1"), ("乙", b"png-2")]
    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert items[0].source_png == b"png-1"
    assert items[1].source_png == b"png-2"
    assert items[0].warning and "本地识别有多个候选" in items[0].warning
    assert items[1].warning is None


def test_multi_adapter_empty_group_falls_back_without_partial_lookups(monkeypatch):
    service = LookupService(
        FakeClient([JSON]),
        prepare=lambda p: p,
        segmenter=lambda png: SegmentationResult([b"vlm"], excessive=False),
    )
    groups = (
        RecognitionGroup(([(10, 10, 0.5)],), b"png-1"),
        RecognitionGroup(([(100, 10, 0.5)],), b"png-2"),
    )
    plan = RecognitionPlan(RecognitionMode.MULTI, groups, auto_select=True)
    results = [
        GroupCandidates(groups[0], (Candidate("甲", 1.0, source="local"),)),
        GroupCandidates(groups[1], (), warning="本地手写识别失败"),
    ]
    monkeypatch.setattr(service, "build_recognition_plan", lambda *args: plan)
    monkeypatch.setattr(service, "recognize_plan", lambda recognition_plan: results)
    monkeypatch.setattr(
        service,
        "lookup_confirmed",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("lookup_confirmed must not run on partial results")
        ),
    )

    items = service.lookup_multi(b"full", [[(1, 1, 0.5)]], (200, 100))

    assert len(items) == 1
    assert items[0].source == "model-unverified"
    assert items[0].source_png == b"vlm"
    assert items[0].warning and "多字本地识别不可用或失败" in items[0].warning

