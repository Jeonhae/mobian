from dataclasses import FrozenInstanceError

import pytest

from mobian.core.models import Candidate
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
    merge_candidates,
)


def c(char, source="model", confidence=0.5):
    return Candidate(char, confidence, "", source)


def test_merge_reserves_one_model_seat():
    local = [c("甲", "local"), c("乙", "local"), c("丙", "local")]
    model = [c("丁"), c("戊")]
    merged = merge_candidates(local, model)
    assert [x.char for x in merged] == ["甲", "乙", "丁"]
    assert [x.source for x in merged] == ["local", "local", "model"]


def test_merge_local_only_and_model_only():
    assert [x.char for x in merge_candidates([c("甲", "local")], [])] == ["甲"]
    assert [x.char for x in merge_candidates([], [c("甲"), c("乙")])] == ["甲", "乙"]


def test_merge_one_local_and_two_model():
    merged = merge_candidates([c("甲", "local")], [c("乙"), c("丙")])
    assert [x.char for x in merged] == ["甲", "乙", "丙"]


def test_merge_prefers_local_on_duplicate():
    merged = merge_candidates([c("甲", "local")], [c("甲"), c("乙")])
    assert merged[0].source == "local"
    assert [x.char for x in merged] == ["甲", "乙"]


def test_merge_keeps_all_local_when_model_only_duplicates():
    local = [c("甲", "local"), c("乙", "local"), c("丙", "local")]
    merged = merge_candidates(local, [c("甲"), c("乙")])
    assert [x.char for x in merged] == ["甲", "乙", "丙"]
    assert [x.source for x in merged] == ["local", "local", "local"]


def test_recognition_mode_values():
    assert RecognitionMode.SINGLE.value == "single"
    assert RecognitionMode.MULTI.value == "multi"
    assert RecognitionMode.SINGLE == "single"
    assert RecognitionMode.MULTI == "multi"


def test_recognition_plan_types_hold_groups_and_candidates():
    strokes = [(1.0, 2.0, 0.5)]
    group = RecognitionGroup((strokes,), b"png")
    candidate = Candidate("甲", 1.0, source="local")
    plan = RecognitionPlan(RecognitionMode.SINGLE, (group,), auto_select=False)
    result = GroupCandidates(group, (candidate,))
    assert plan.mode is RecognitionMode.SINGLE
    assert plan.groups == (group,)
    assert plan.auto_select is False
    assert result.group is group
    assert result.candidates == (candidate,)
    assert result.warning is None


def test_recognition_plan_types_are_frozen():
    group = RecognitionGroup((), b"")
    plan = RecognitionPlan(RecognitionMode.MULTI, (group,), auto_select=True)
    result = GroupCandidates(group, ())
    with pytest.raises(FrozenInstanceError):
        plan.auto_select = False  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        group.source_png = b"other"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.warning = "warn"  # type: ignore[misc]
