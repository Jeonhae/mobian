from mobian.core.models import Candidate


def merge_candidates(
    local: list[Candidate],
    model: list[Candidate],
    limit: int = 3,
) -> list[Candidate]:
    if limit <= 0:
        return []

    merged: list[Candidate] = []
    seen: set[str] = set()
    local_limit = limit if not model else max(0, limit - 1)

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
