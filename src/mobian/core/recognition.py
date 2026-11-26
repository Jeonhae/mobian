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


def merge_candidates(
    local: list[Candidate],
    model: list[Candidate],
    limit: int = 3,
) -> list[Candidate]:
    if limit <= 0:
        return []

    merged: list[Candidate] = []
    seen: set[str] = set()
    local_chars = {candidate.char for candidate in local}
    has_new_model = any(candidate.char not in local_chars for candidate in model)
    local_limit = max(0, limit - 1) if has_new_model else limit

    for candidate in local:
        if candidate.char in seen:
            continue
        merged.append(candidate)
        seen.add(candidate.char)
        if len(merged) >= local_limit:
            break

    for candidate in model:
        if candidate.char in seen:
            continue
        merged.append(candidate)
        seen.add(candidate.char)
        if len(merged) >= limit:
            break

    return merged
