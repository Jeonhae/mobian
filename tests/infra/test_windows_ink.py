import logging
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
        [FakeInkResult(["四川", "四 川", "罒川", "回川", "囬川"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川", "罒川", "回川"]


def test_recognize_text_single_candidate_is_confident():
    recognizer = make_text_recognizer([FakeInkResult(["四川"])])
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川"]
    assert result[0].confidence == 1.0


def test_recognize_text_single_result_with_alternatives_is_ambiguous():
    recognizer = make_text_recognizer([FakeInkResult(["四川", "罒川"])])
    result = recognizer.recognize_text(STROKES)
    assert result[0].confidence == 0.6


def test_recognize_text_max_candidates_does_not_hide_ambiguity():
    recognizer = make_text_recognizer([FakeInkResult(["四川", "罒川"])])
    result = recognizer.recognize_text(STROKES, max_candidates=1)
    assert [candidate.text for candidate in result] == ["四川"]
    assert result[0].confidence == 0.6


def test_recognize_text_combines_multiple_results_by_top_text():
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川", "罒川"]), FakeInkResult(["大学", "大宇"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川大学"]
    assert result[0].confidence == 0.6


def test_recognize_text_warns_when_joining_multiple_results(caplog):
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川"]), FakeInkResult(["大学"])]
    )
    with caplog.at_level(logging.WARNING, logger="mobian.windows_ink"):
        recognizer.recognize_text(STROKES)
    warnings = [
        record
        for record in caplog.records
        if record.levelno == logging.WARNING
        and record.name == "mobian.windows_ink"
    ]
    assert warnings
    assert "joined" in warnings[0].getMessage().lower()


def test_recognize_text_empty_strokes_returns_empty():
    assert make_text_recognizer([]).recognize_text([]) == []


def test_recognize_missing_winrt_is_reported_as_unavailable(monkeypatch):
    recognizer = object.__new__(WindowsInkRecognizer)
    recognizer._container = object()
    monkeypatch.setitem(sys.modules, "winrt.windows.ui.input.inking", None)
    with pytest.raises(LocalRecognizerUnavailable):
        recognizer.recognize(STROKES)


class FakePoint:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class FakeInkPoint:
    def __init__(self, point, pressure):
        self.point = point
        self.pressure = pressure


class FakeMatrix3x2:
    def __init__(self, *values):
        self.values = values


class FakeInkStrokeBuilder:
    def create_stroke_from_ink_points(self, points, transform):
        return {"points": list(points), "transform": transform}


class FakeInkStrokeContainer:
    def __init__(self):
        self.strokes = []

    def add_stroke(self, stroke):
        self.strokes.append(stroke)


def install_fake_winrt(monkeypatch):
    foundation = types.ModuleType("winrt.windows.foundation")
    foundation.Point = FakePoint
    numerics = types.ModuleType("winrt.windows.foundation.numerics")
    numerics.Matrix3x2 = FakeMatrix3x2
    inking = types.ModuleType("winrt.windows.ui.input.inking")
    inking.InkPoint = FakeInkPoint
    inking.InkStrokeBuilder = FakeInkStrokeBuilder
    inking.InkStrokeContainer = FakeInkStrokeContainer
    inking.InkRecognitionTarget = types.SimpleNamespace(ALL="all")
    monkeypatch.setitem(sys.modules, "winrt.windows.foundation", foundation)
    monkeypatch.setitem(sys.modules, "winrt.windows.foundation.numerics", numerics)
    monkeypatch.setitem(sys.modules, "winrt.windows.ui.input.inking", inking)


def make_container_builder(monkeypatch):
    install_fake_winrt(monkeypatch)
    return object.__new__(WindowsInkRecognizer)


def test_build_ink_container_rejects_non_finite_points(monkeypatch):
    recognizer = make_container_builder(monkeypatch)
    strokes = [
        [(float("nan"), 1.0, 0.5), (2.0, float("inf"), 0.5)],
    ]
    assert recognizer._build_ink_container(strokes) is None


def test_build_ink_container_rejects_single_point_stroke(monkeypatch):
    recognizer = make_container_builder(monkeypatch)
    assert recognizer._build_ink_container([[(1.0, 1.0, 0.5)]]) is None


def test_build_ink_container_adds_valid_stroke(monkeypatch):
    recognizer = make_container_builder(monkeypatch)
    container = recognizer._build_ink_container(STROKES)
    assert container is not None
    assert len(container.strokes) == 1
    assert len(container.strokes[0]["points"]) == 2


def test_build_ink_container_skips_non_finite_points(monkeypatch):
    recognizer = make_container_builder(monkeypatch)
    strokes = [
        [
            (1.0, 1.0, 0.5),
            (float("nan"), 2.0, 0.5),
            (3.0, 3.0, 0.5),
            (4.0, float("nan"), 0.5),
        ]
    ]
    container = recognizer._build_ink_container(strokes)
    assert container is not None
    points = container.strokes[0]["points"]
    assert [point.point.x for point in points] == [1.0, 3.0]


def test_recognize_text_returns_empty_when_container_has_no_stroke(monkeypatch):
    install_fake_winrt(monkeypatch)
    recognizer = object.__new__(WindowsInkRecognizer)
    recognizer._container = object()
    recognizer._build_ink_container = lambda strokes: None
    assert recognizer.recognize_text(STROKES) == []
