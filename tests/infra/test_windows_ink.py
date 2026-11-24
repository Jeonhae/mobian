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
