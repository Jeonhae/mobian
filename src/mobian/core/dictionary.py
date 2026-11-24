from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DictionaryEntry:
    char: str
    readings: tuple[str, ...]
    definitions: tuple[str, ...]
    total_strokes: int | None = None
    radical_stroke: str | None = None
    source: str = "Unihan"
    source_version: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.char, str) or len(self.char) != 1 or not self.char.strip():
            raise ValueError("char 必须恰好是一个非空字符")
        if not _has_text(self.readings):
            raise ValueError("readings 不能为空且必须是字符串")
        if not _has_text(self.definitions):
            raise ValueError("definitions 不能为空且必须是字符串")
        if self.total_strokes is not None and (
            isinstance(self.total_strokes, bool)
            or not isinstance(self.total_strokes, int)
            or self.total_strokes <= 0
        ):
            raise ValueError("total_strokes 必须是正整数或 None")


def _has_text(values: object) -> bool:
    if not isinstance(values, tuple) or not values:
        return False
    return all(isinstance(value, str) and bool(value.strip()) for value in values)


class AuthoritativeDictionary(Protocol):
    def lookup(self, char: str) -> DictionaryEntry | None:
        ...
