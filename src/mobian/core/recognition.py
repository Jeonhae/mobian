from dataclasses import dataclass
from enum import Enum

from mobian.core.models import Candidate, Stroke


class RecognitionMode(str, Enum):
    SINGLE = "single"
    MULTI = "multi"


@dataclass(frozen=True)
class RecognitionGroup:
    strokes: tuple[Stroke, ...]
    source_png: bytes


@dataclass(frozen=True)
class RecognitionPlan:
    mode: RecognitionMode
    groups: tuple[RecognitionGroup, ...]
    auto_select: bool


@dataclass(frozen=True)
class GroupCandidates:
    group: RecognitionGroup
    candidates: tuple[Candidate, ...]
    warning: str | None = None
