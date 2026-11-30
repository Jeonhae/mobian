import unicodedata
from collections.abc import Sequence

from mobian.core.word_keys import normalize_word_key


def unique_text_candidates(
    texts: Sequence[object], max_candidates: int = 3
) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    if max_candidates <= 0:
        return result
    for text in texts:
        if not isinstance(text, str):
            continue
        stripped = text.strip()
        key = normalize_word_key(stripped)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(stripped)
        if len(result) >= max_candidates:
            break
    return result


def visible_chars(text: str) -> list[str]:
    result: list[str] = []
    for char in text:
        if char.isspace() or unicodedata.category(char).startswith("P"):
            continue
        result.append(char)
    return result


def fallback_chars(text: str) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for char in visible_chars(text):
        if char in seen:
            continue
        seen.add(char)
        result.append(char)
    return result
