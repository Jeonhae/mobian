import io
from datetime import datetime, timezone

import pytest
from PIL import Image, ImageDraw

from mobian.core.errors import UnsupportedContentError, UserFacingError
from mobian.core.models import Candidate, RareCharEntry, Reading
from mobian.infra.image_renderer import SegmentationResult, render_strokes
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
    assert item.ok() and item.source == "model" and item.confirmed_char == "甲"


def test_lookup_confirmed_carries_warning_when_local_cache_unreadable():
    def broken(char):
        raise LocalCacheUnavailable("bad")

    service = LookupService(FakeClient(), local_lookup=broken)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.warning and item.source == "model"


def test_lookup_confirmed_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    client = TextUnsupported()
    service = LookupService(client, local_lookup=lambda char: None)
    item = service.lookup_confirmed("甲", source_png=b"img")
    assert item.ok() and item.source == "model"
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

