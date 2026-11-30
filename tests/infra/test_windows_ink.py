import sys
import types

import pytest

from mobian.infra.windows_ink import (
    LocalRecognizerUnavailable,
    WindowsInkRecognizer,
    _candidates_from_texts,
)


def test_single_text_is_unambiguous_local_candidate():
    result = _candidates_from_texts(["龘"])
    assert [(c.char, c.source) for c in result] == [("龘", "local")]
    assert result[0].confidence == 1.0


def test_multiple_texts_are_ambiguous_local_candidates():
    result = _candidates_from_texts(["龘", "龖"])
    assert [c.char for c in result] == ["龘", "龖"]
    assert result[0].confidence == 0.6


def test_invalid_and_duplicate_texts_are_dropped():
    assert _candidates_from_texts(["甲乙", "龘", "龘"]) == [
        c for c in _candidates_from_texts(["龘"])
    ]



def test_max_candidates_does_not_hide_ambiguity():
    result = _candidates_from_texts(["龘", "龖"], max_candidates=1)
    assert [c.char for c in result] == ["龘"]
    assert result[0].confidence == 0.6


def test_missing_winrt_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "winrt.windows.ui.input.inking", None)
    with pytest.raises(LocalRecognizerUnavailable):
        WindowsInkRecognizer()


def test_no_chinese_recognizer_is_reported_as_unavailable(monkeypatch):
    class FakeContainer:
        def get_recognizers(self):
            return [types.SimpleNamespace(name="English")]

        def set_default_recognizer(self, recognizer):
            raise AssertionError("should not select an English recognizer")

    module = types.ModuleType("winrt.windows.ui.input.inking")
    module.InkRecognizerContainer = FakeContainer
    monkeypatch.setitem(sys.modules, "winrt.windows.ui.input.inking", module)
    with pytest.raises(LocalRecognizerUnavailable, match="中文"):
        WindowsInkRecognizer()


class FakeInkResult:
    def __init__(self, texts):
        self._texts = texts

    def get_text_candidates(self):
        return list(self._texts)


def make_text_recognizer(results):
    recognizer = object.__new__(WindowsInkRecognizer)
    recognizer._container = object()
    recognizer._fake_results = results
    recognizer._build_ink_container = lambda strokes: object()

    async def fake_recognize(container, target):
        return recognizer._fake_results

    recognizer._recognize_async = fake_recognize
    return recognizer


STROKES = [[(1.0, 1.0, 0.5), (2.0, 2.0, 0.5)]]


def test_recognize_text_preserves_whole_words():
    recognizer = make_text_recognizer([FakeInkResult(["四川", "罒川"])])
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川", "罒川"]
    assert result[0].source == "local"


def test_recognize_text_dedupes_and_caps():
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川", "四 川", "罒川", "回川"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川", "罒川", "回川"]


def test_recognize_text_combines_multiple_results_by_top_text():
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川", "罒川"]), FakeInkResult(["大学", "大宇"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川大学"]


def test_recognize_text_empty_strokes_returns_empty():
    assert make_text_recognizer([]).recognize_text([]) == []
