from dataclasses import FrozenInstanceError

import pytest

from mobian.core.models import Candidate
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
)


def test_candidate_defaults_to_local_source():
    assert Candidate("甲", 1.0).source == "local"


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
