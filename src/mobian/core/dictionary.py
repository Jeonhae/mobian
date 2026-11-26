import logging
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from mobian.core.models import RareCharEntry, Reading

_LOGGER = logging.getLogger("mobian.dictionary")


@dataclass(frozen=True)
class DictionaryEntry:
    char: str
    readings: tuple[str, ...]
    definitions: tuple[str, ...] = ()
    total_strokes: int | None = None
    radical_stroke: str | None = None
    source: str = "Unihan"
    source_version: str = ""
    definition_source: str | None = None
    definition_source_version: str | None = None
    definition_source_license: str | None = None
    definition_language: str = "en"
    source_license: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.char, str) or len(self.char) != 1 or not self.char.strip():
            raise ValueError("char 必须恰好是一个非空字符")
        if not _has_text(self.readings):
            raise ValueError("readings 不能为空且必须是字符串")
        if not _is_string_tuple(self.definitions):
            raise ValueError("definitions 必须是字符串元组且元素非空")
        if self.total_strokes is not None and (
            isinstance(self.total_strokes, bool)
            or not isinstance(self.total_strokes, int)
            or self.total_strokes <= 0
        ):
            raise ValueError("total_strokes 必须是正整数或 None")
        if self.definition_language not in ("zh", "en"):
            raise ValueError("definition_language 必须是 'zh' 或 'en'")

    @property
    def has_definitions(self) -> bool:
        return bool(self.definitions)


def _has_text(values: object) -> bool:
    if not isinstance(values, tuple) or not values:
        return False
    return all(isinstance(value, str) and bool(value.strip()) for value in values)


def _is_string_tuple(values: object) -> bool:
    if not isinstance(values, tuple):
        return False
    return all(isinstance(value, str) and bool(value.strip()) for value in values)


class AuthoritativeDictionary(Protocol):
    def lookup(self, char: str) -> DictionaryEntry | None:
        ...


class DictionaryRegistry:
    def __init__(
        self,
        primary: AuthoritativeDictionary,
        secondaries: Sequence[AuthoritativeDictionary] = (),
    ) -> None:
        self._primary = primary
        self._secondaries = tuple(secondaries)

    def lookup(self, char: str) -> DictionaryEntry | None:
        primary_entry = self._safe_lookup(self._primary, char)
        secondary_entries: list[DictionaryEntry] = []
        for secondary in self._secondaries:
            entry = self._safe_lookup(secondary, char)
            if entry is not None:
                secondary_entries.append(entry)
        definition_entry = next(
            (entry for entry in secondary_entries if entry.has_definitions), None
        )

        if primary_entry is not None:
            if definition_entry is not None:
                return replace(
                    primary_entry,
                    definitions=definition_entry.definitions,
                    definition_source=definition_entry.source,
                    definition_source_version=definition_entry.source_version,
                    definition_source_license=definition_entry.source_license,
                    definition_language="zh",
                )
            return replace(
                primary_entry,
                definition_source=primary_entry.source,
                definition_source_version=primary_entry.source_version,
                definition_source_license=primary_entry.source_license,
                definition_language=primary_entry.definition_language,
            )

        if definition_entry is not None:
            return _with_chinese_definition_provenance(definition_entry)
        if secondary_entries:
            return _with_chinese_definition_provenance(secondary_entries[0])
        return None

    @staticmethod
    def _safe_lookup(
        dictionary: AuthoritativeDictionary, char: str
    ) -> DictionaryEntry | None:
        try:
            return dictionary.lookup(char)
        except Exception:
            _LOGGER.warning(
                "字库源 %s 查询失败，已跳过", type(dictionary).__name__, exc_info=True
            )
            return None


def _with_chinese_definition_provenance(entry: DictionaryEntry) -> DictionaryEntry:
    language = entry.definition_language
    if language == "en":
        language = "zh"
    return replace(
        entry,
        definition_source=entry.source,
        definition_source_version=entry.source_version,
        definition_source_license=entry.source_license,
        definition_language=language,
    )


def _normalize_pinyin(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def _is_empty_reading(reading: Reading) -> bool:
    return not reading.meanings and not reading.homophones


def merge_dictionary_explanation(
    entry: DictionaryEntry,
    explanation: RareCharEntry,
) -> tuple[RareCharEntry, str | None, bool]:
    allowed_readings: list[str] = []
    for dictionary_reading in entry.readings:
        normalized = _normalize_pinyin(dictionary_reading)
        if normalized not in allowed_readings:
            allowed_readings.append(normalized)
    allowed = set(allowed_readings)

    model_readings: dict[str, Reading] = {}
    rejected: list[str] = []
    for model_reading in explanation.readings:
        normalized = _normalize_pinyin(model_reading.pinyin)
        if normalized in allowed:
            existing = model_readings.get(normalized)
            if existing is None or (
                _is_empty_reading(existing) and not _is_empty_reading(model_reading)
            ):
                model_readings[normalized] = model_reading
        elif normalized not in rejected:
            rejected.append(normalized)

    used_model = False
    merged_readings: list[Reading] = []
    for pinyin in allowed_readings:
        matched = model_readings.get(pinyin)
        homophones = list(matched.homophones) if matched else []
        model_meanings = list(matched.meanings) if matched else []
        if model_meanings:
            meanings = model_meanings
            used_model = True
        elif entry.has_definitions:
            meanings = list(entry.definitions)
        else:
            meanings = []
        if homophones:
            used_model = True
        merged_readings.append(
            Reading(pinyin=pinyin, homophones=homophones, meanings=meanings)
        )

    proper_name_reading = ""
    if explanation.proper_name_reading.strip():
        normalized_proper = _normalize_pinyin(explanation.proper_name_reading)
        if normalized_proper in allowed:
            proper_name_reading = normalized_proper
            used_model = True
        elif normalized_proper not in rejected:
            rejected.append(normalized_proper)

    examples = list(explanation.examples)
    variants = list(explanation.variants)
    if examples or variants:
        used_model = True

    warning = "模型读音与字库不一致，已采用字库" if rejected else None
    merged = RareCharEntry(
        char=entry.char,
        readings=merged_readings,
        examples=examples,
        variants=variants,
        proper_name_reading=proper_name_reading,
        updated_at=explanation.updated_at,
    )
    return merged, warning, used_model
