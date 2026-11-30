import logging

import pytest

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import (
    LocalDictionaryMiss,
    LocalMultiRecognitionError,
)
from mobian.core.models import Candidate, RareCharEntry, Reading, TextCandidate
from mobian.core.recognition import (
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
)
from mobian.infra.unihan import UnihanDataError
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.services.lookup_service import LookupItem, LookupService
from mobian.services.notebook_service import LocalCacheUnavailable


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


def test_lookup_service_constructs_without_model_client():
    service = LookupService(local_recognizer=FakeLocal([local_candidate("甲")]))
    assert service is not None


def test_lookup_service_has_no_model_entry_points():
    service = LookupService()
    for name in (
        "client",
        "recognize_with_model",
        "_model_recognize",
        "lookup_segments",
        "prepare",
    ):
        assert not hasattr(service, name)


def test_recognize_single_stays_local_and_never_calls_model():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    service = LookupService(local_recognizer=local)
    result = service.recognize_single(b"raw", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]


def test_lookup_item_display_row_supports_entry_and_local_row():
    entry = RareCharEntry("龘", [Reading("dá", [], ["义"])], updated_at="t")
    assert LookupItem(entry=entry, error=None, source_png=None).display_row()["字"] == "龘"
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupItem(entry=None, error=None, source_png=None, source="local", row=local)
    assert item.display_row() == local
    assert item.ok() is True


def test_lookup_confirmed_uses_local_row_without_model():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    service = LookupService(local_lookup=lambda char: local)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.source == "local" and item.row == local


def test_lookup_confirmed_dictionary_hit_is_local():
    dictionary = FakeDictionary(jue_entry())
    item = LookupService(dictionary=dictionary).lookup_confirmed("㺷")
    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.authoritative is not None
    assert item.entry is not None
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["jade"]
    assert item.explanation is None
    assert dictionary.calls == ["㺷"]


def test_lookup_confirmed_dictionary_miss_is_local_miss():
    item = LookupService(dictionary=FakeDictionary(None)).lookup_confirmed("甲")
    assert not item.ok()
    assert item.entry is None
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.error.message == "本地字库未收录"
    assert item.confirmed_char == "甲"
    assert item.source is None


def test_lookup_confirmed_carries_warning_when_local_cache_unreadable():
    def broken(char):
        raise LocalCacheUnavailable("bad")

    item = LookupService(
        local_lookup=broken, dictionary=FakeDictionary(jue_entry())
    ).lookup_confirmed("㺷")
    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.warning and "bad" in item.warning


def test_lookup_confirmed_local_row_still_skips_dictionary():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    dictionary = FakeDictionary(jue_entry())
    service = LookupService(local_lookup=lambda char: local, dictionary=dictionary)
    item = service.lookup_confirmed("甲")
    assert item.source == "local" and item.row == local
    assert dictionary.calls == []


def test_lookup_confirmed_dictionary_error_is_local_miss_with_warning():
    dictionary = FakeDictionary(error=UnihanDataError("bad data"))
    item = LookupService(dictionary=dictionary).lookup_confirmed("甲")
    assert not item.ok()
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.warning
    assert dictionary.calls == ["甲"]


def test_relookup_dictionary_hit_returns_local_entry_and_keeps_user_char():
    entry = LookupService(dictionary=FakeDictionary(jue_entry())).relookup("㺷")
    assert entry.char == "㺷"
    assert entry.readings[0].pinyin == "xù"
    assert entry.readings[0].meanings == ["jade"]


def test_relookup_dictionary_miss_raises_local_miss():
    service = LookupService(dictionary=FakeDictionary(None))
    with pytest.raises(LocalDictionaryMiss) as exc:
        service.relookup("甲")
    assert exc.value.message == "本地字库未收录"


def test_relookup_keeps_user_char_when_dictionary_char_differs(caplog):
    service = LookupService(dictionary=FakeDictionary(jue_entry()))
    with caplog.at_level(logging.WARNING):
        entry = service.relookup("甲")
    assert entry.char == "甲"
    assert entry.readings[0].pinyin == "xù"
    assert "权威字库字符" in caplog.text


def test_relookup_item_dictionary_hit_is_local_without_model():
    item = LookupService(dictionary=FakeDictionary(jue_entry())).relookup_item(
        "㺷", b"png"
    )
    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.confirmed_char == "㺷"
    assert item.source_png == b"png"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["jade"]
    assert item.explanation is None


def test_dictionary_only_has_facts_and_no_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")
    item = LookupService(dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.authoritative is entry
    assert item.explanation is None
    assert item.source == "local-dictionary"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["jade"]


def test_local_row_has_no_facts_or_explanation():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupService(local_lookup=lambda char: local).lookup_confirmed("甲")
    assert item.authoritative is None
    assert item.explanation is None


def test_lookup_confirmed_dictionary_miss_returns_local_miss():
    item = LookupService(dictionary=FakeDictionary(None)).lookup_confirmed("甲")
    assert item.authoritative is None
    assert item.explanation is None
    assert isinstance(item.error, LocalDictionaryMiss)


def test_relookup_item_dictionary_miss_is_local_miss():
    item = LookupService(dictionary=FakeDictionary(None)).relookup_item("甲")
    assert not item.ok()
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.error.message == "本地字库未收录"
    assert item.confirmed_char == "甲"
    assert item.source is None


def test_lookup_confirmed_reading_only_dictionary_warns_missing_definition():
    entry = DictionaryEntry("㐃", ("qí",), ())
    item = LookupService(dictionary=FakeDictionary(entry)).lookup_confirmed("㐃")
    assert item.authoritative is entry
    assert item.authoritative.definitions == ()
    assert item.explanation is None
    assert item.warning and "字库未提供释义" in item.warning


def test_relookup_item_reading_only_dictionary_warns_missing_definition():
    entry = DictionaryEntry("㐃", ("qí",), ())
    item = LookupService(dictionary=FakeDictionary(entry)).relookup_item("㐃")
    assert item.authoritative is entry
    assert item.authoritative.definitions == ()
    assert item.explanation is None
    assert item.warning and "字库未提供释义" in item.warning


def test_dictionary_usage_logs_source_and_version(monkeypatch):
    calls = []

    def fake_log_timing(stage, elapsed_ms, **fields):
        calls.append((stage, fields))

    monkeypatch.setattr(
        "mobian.services.lookup_service.log_timing", fake_log_timing
    )
    LookupService(dictionary=FakeDictionary(jue_entry())).lookup_confirmed("㺷")
    assert ("dictionary_lookup", {"source": "Unihan", "source_version": "test"}) in calls


def test_relookup_item_skips_local_notebook():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupService(
        local_lookup=lambda char: local,
        dictionary=FakeDictionary(None),
    ).relookup_item("甲")
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.row is None


def test_relookup_item_dictionary_error_is_local_miss_with_warning():
    dictionary = FakeDictionary(error=UnihanDataError("bad data"))
    item = LookupService(dictionary=dictionary).relookup_item("甲")
    assert not item.ok()
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.warning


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


def test_unique_local_candidate_stays_local():
    local = FakeLocal([local_candidate("龘")])
    service = LookupService(local_recognizer=local)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["龘"]
    assert result.candidates[0].source == "local"


def test_multiple_local_candidates_stay_local():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    service = LookupService(local_recognizer=local)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]


def test_no_local_candidates_return_empty():
    local = FakeLocal([])
    service = LookupService(local_recognizer=local)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert result.candidates == []


def test_local_unavailable_returns_warning():
    local = FakeLocal(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    service = LookupService(local_recognizer=local)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert result.warning == "未安装中文手写语言包"
    assert result.candidates == []


def test_recognize_local_returns_candidates():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    service = LookupService(local_recognizer=local)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]


def test_recognize_local_warns_when_unavailable():
    local = FakeLocal(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    service = LookupService(local_recognizer=local)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert result.candidates == []
    assert result.warning == "未安装中文手写语言包"


class SequenceLocal:
    def __init__(self, results):
        self.results = iter(results)

    def recognize(self, strokes, *, max_candidates=3):
        result = next(self.results)
        if isinstance(result, Exception):
            raise result
        return result


def test_single_plan_has_one_group_and_source_png():
    service = LookupService(local_recognizer=FakeLocal([]))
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
    no_local = LookupService()
    assert (
        no_local.build_recognition_plan(
            RecognitionMode.SINGLE, b"png", [[(1.0, 1.0, 0.5)]], (100, 100)
        )
        is None
    )
    service = LookupService(local_recognizer=FakeLocal([]))
    assert (
        service.build_recognition_plan(RecognitionMode.SINGLE, b"png", None, (100, 100))
        is None
    )
    assert (
        service.build_recognition_plan(RecognitionMode.SINGLE, b"png", [], (100, 100))
        is None
    )


def test_build_recognition_plan_rejects_unknown_mode():
    service = LookupService(local_recognizer=FakeLocal([]))
    with pytest.raises(ValueError):
        service.build_recognition_plan(
            "stamp",  # type: ignore[arg-type]
            b"png",
            [[(1.0, 1.0, 0.5)]],
            (100, 100),
        )


def test_recognize_plan_preserves_candidate_and_group_order():
    groups = (
        RecognitionGroup(([(10, 10, 0.5)],), b"seg-1"),
        RecognitionGroup(([(100, 10, 0.5)],), b"seg-2"),
    )
    plan = RecognitionPlan(RecognitionMode.MULTI, groups, auto_select=True)
    local = SequenceLocal(
        [
            [Candidate("甲", 1.0, source="local"), Candidate("由", 0.6, source="local")],
            [Candidate("乙", 1.0, source="local")],
        ]
    )
    service = LookupService(local_recognizer=local)
    results = service.recognize_plan(plan)
    assert [candidate.char for candidate in results[0].candidates] == ["甲", "由"]
    assert [candidate.char for candidate in results[1].candidates] == ["乙"]
    assert [result.group.source_png for result in results] == [b"seg-1", b"seg-2"]
    assert results[0].group is plan.groups[0]
    assert results[1].group is plan.groups[1]
    assert [result.warning for result in results] == [None, None]


def test_recognize_plan_preserves_empty_candidates_and_local_warning():
    groups = (
        RecognitionGroup(([(10, 10, 0.5)],), b"seg-1"),
        RecognitionGroup(([(100, 10, 0.5)],), b"seg-2"),
    )
    plan = RecognitionPlan(RecognitionMode.MULTI, groups, auto_select=True)
    local = SequenceLocal([[], LocalRecognizerUnavailable("未安装中文手写语言包")])
    service = LookupService(local_recognizer=local)
    results = service.recognize_plan(plan)
    assert results[0].candidates == ()
    assert results[0].warning is None
    assert results[1].candidates == ()
    assert results[1].warning == "未安装中文手写语言包"


class FakeTextInk:
    def __init__(self, candidates=None, error=None):
        self.candidates = list(candidates or [])
        self.error = error
        self.calls = []

    def recognize_text(self, strokes, *, max_candidates=3):
        self.calls.append(list(strokes))
        if self.error is not None:
            raise self.error
        return list(self.candidates)


def test_recognize_text_returns_whole_candidates():
    ink = FakeTextInk(
        [TextCandidate("四川", 1.0), TextCandidate("罒川", 0.6)]
    )
    service = LookupService(local_recognizer=ink)
    result = service.recognize_text([[(1.0, 1.0, 0.5)]])
    assert [candidate.text for candidate in result.candidates] == ["四川", "罒川"]
    assert result.warning is None
    assert ink.calls[0] == [[(1.0, 1.0, 0.5)]]


def test_recognize_text_without_recognizer_raises_multi_error():
    with pytest.raises(LocalMultiRecognitionError):
        LookupService().recognize_text([[(1.0, 1.0, 0.5)]])


@pytest.mark.parametrize("strokes", [None, []])
def test_recognize_text_empty_strokes_raise_without_recognizer_call(strokes):
    ink = FakeTextInk([TextCandidate("四川", 1.0)])
    with pytest.raises(LocalMultiRecognitionError):
        LookupService(local_recognizer=ink).recognize_text(strokes)
    assert ink.calls == []


def test_recognize_text_user_facing_error_propagates():
    ink = FakeTextInk(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    with pytest.raises(LocalRecognizerUnavailable, match="中文"):
        LookupService(local_recognizer=ink).recognize_text([[(1.0, 1.0, 0.5)]])


def test_recognize_text_unexpected_error_becomes_multi_error():
    ink = FakeTextInk(error=RuntimeError("ink broke"))
    with pytest.raises(LocalMultiRecognitionError):
        LookupService(local_recognizer=ink).recognize_text([[(1.0, 1.0, 0.5)]])
