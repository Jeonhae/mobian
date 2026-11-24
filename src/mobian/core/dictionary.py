from dataclasses import dataclass
from typing import Protocol

from mobian.core.models import RareCharEntry, Reading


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


def merge_dictionary_explanation(
    entry: DictionaryEntry,
    explanation: RareCharEntry,
) -> tuple[RareCharEntry, str | None, bool]:
    allowed_readings: list[str] = []
    for dictionary_reading in entry.readings:
        normalized = dictionary_reading.strip()
        if normalized not in allowed_readings:
            allowed_readings.append(normalized)
    allowed = set(allowed_readings)

    model_readings: dict[str, Reading] = {}
    dropped: list[str] = []
    for model_reading in explanation.readings:
        normalized = model_reading.pinyin.strip()
        if normalized in allowed:
            model_readings.setdefault(normalized, model_reading)
        elif normalized not in dropped:
            dropped.append(normalized)

    used_model = False
    merged_readings: list[Reading] = []
    for pinyin in allowed_readings:
        matched = model_readings.get(pinyin)
        homophones = list(matched.homophones) if matched else []
        model_meanings = list(matched.meanings) if matched else []
        if model_meanings:
            meanings = model_meanings
            used_model = True
        else:
            meanings = list(entry.definitions)
        if homophones:
            used_model = True
        merged_readings.append(
            Reading(pinyin=pinyin, homophones=homophones, meanings=meanings)
        )

    warning = "模型读音与字库不一致，已采用字库" if dropped else None
    merged = RareCharEntry(
        char=entry.char,
        readings=merged_readings,
        examples=list(explanation.examples),
        variants=list(explanation.variants),
        proper_name_reading=explanation.proper_name_reading,
        updated_at=explanation.updated_at,
    )
    return merged, warning, used_model
