import dataclasses
import unicodedata

import pytest

from mobian.core.dictionary import (
    AuthoritativeDictionary,
    DictionaryEntry,
    DictionaryRegistry,
    merge_dictionary_explanation,
)
from mobian.core.models import RareCharEntry, Reading
from mobian.infra.unihan import UnihanDataError


def make_entry(**overrides):
    values = {
        "char": "㺷",
        "readings": ("xù",),
        "definitions": ("(same as 珬) a kind of jade",),
        "total_strokes": 9,
        "radical_stroke": "96.4-6",
        "source_version": "test",
    }
    values.update(overrides)
    return DictionaryEntry(**values)


def test_dictionary_entry_is_frozen_and_keeps_facts():
    entry = DictionaryEntry(
        char="㺷",
        readings=("xù",),
        definitions=("(same as 珬) a kind of jade",),
        total_strokes=9,
        radical_stroke="96.4-6",
        source_version="test",
    )
    assert entry.readings == ("xù",)
    assert entry.source == "Unihan"


def test_dictionary_entry_is_immutable():
    entry = make_entry()
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.char = "甲"


def test_dictionary_entry_tracks_definition_source():
    entry = DictionaryEntry(
        char="字",
        readings=("zì",),
        definitions=("zì：文字。",),
        definition_source="汉语拼音辞典",
        definition_source_version="2021",
        definition_source_license="MIT",
        definition_language="zh",
        source_license="MIT",
    )
    assert entry.definition_source == "汉语拼音辞典"
    assert entry.definition_source_version == "2021"
    assert entry.definition_source_license == "MIT"
    assert entry.definition_language == "zh"
    assert entry.source_license == "MIT"
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.definition_language = "en"


def test_dictionary_entry_defaults_definition_provenance():
    entry = make_entry()
    assert entry.definition_source is None
    assert entry.definition_source_version is None
    assert entry.definition_source_license is None
    assert entry.definition_language == "en"
    assert entry.source_license == ""


@pytest.mark.parametrize("language", ["", "fr", "ZH", "zh-CN"])
def test_dictionary_entry_rejects_unknown_definition_language(language):
    with pytest.raises(ValueError):
        make_entry(definition_language=language)


@pytest.mark.parametrize("language", ["zh", "en"])
def test_dictionary_entry_accepts_supported_definition_language(language):
    assert make_entry(definition_language=language).definition_language == language


def test_dictionary_entry_rejects_multichar_without_silent_fix():
    with pytest.raises(ValueError):
        DictionaryEntry(char="甲乙", readings=("jiǎ",), definitions=("x",))


@pytest.mark.parametrize("char", ["", "  "])
def test_dictionary_entry_rejects_empty_char(char):
    with pytest.raises(ValueError):
        make_entry(char=char)


def test_dictionary_entry_rejects_empty_readings():
    with pytest.raises(ValueError):
        make_entry(readings=())


def test_dictionary_entry_rejects_blank_reading():
    with pytest.raises(ValueError):
        make_entry(readings=("",))


def test_entry_allows_reading_only():
    entry = DictionaryEntry("㐃", ("qí",), ())
    assert entry.has_definitions is False
    assert entry.readings == ("qí",)


def test_entry_requires_readings():
    with pytest.raises(ValueError):
        DictionaryEntry("㐃", (), ("jade",))


def test_entry_has_definitions_true():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",))
    assert entry.has_definitions is True


@pytest.mark.parametrize("strokes", [0, -1])
def test_dictionary_entry_rejects_non_positive_strokes(strokes):
    with pytest.raises(ValueError):
        make_entry(total_strokes=strokes)


def test_dictionary_entry_allows_missing_optional_facts():
    entry = make_entry(total_strokes=None, radical_stroke=None, source_version="")
    assert entry.total_strokes is None
    assert entry.radical_stroke is None
    assert entry.source_version == ""


def test_authoritative_dictionary_protocol_covers_lookup():
    class FakeDictionary:
        def lookup(self, char: str) -> DictionaryEntry | None:
            return None

    dictionary: AuthoritativeDictionary = FakeDictionary()
    assert dictionary.lookup("甲") is None


def test_merge_keeps_dictionary_reading_on_conflict():
    entry = DictionaryEntry(
        char="㺷",
        readings=("xù",),
        definitions=("(same as 珬) a kind of jade",),
        source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[Reading("yù", meanings=["犬名"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert [r.pinyin for r in merged.readings] == ["xù"]
    assert warning
    assert "模型读音与字库不一致" in warning
    assert used_model is False
    assert "jade" in merged.readings[0].meanings[0]


def test_merge_keeps_model_meanings_when_reading_matches():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",),
        definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[Reading("xù", meanings=["同珬，玉名"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == ["同珬，玉名"]
    assert warning is None
    assert used_model is True


def test_merge_keeps_every_dictionary_reading_and_fills_missing_with_definitions():
    entry = DictionaryEntry(
        char="行",
        readings=("xíng", "háng"),
        definitions=("to walk", "row"),
        source_version="test",
    )
    explanation = RareCharEntry(
        char="行",
        readings=[Reading("háng", meanings=["行列"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert [r.pinyin for r in merged.readings] == ["xíng", "háng"]
    assert merged.readings[0].meanings == ["to walk", "row"]
    assert merged.readings[1].meanings == ["行列"]
    assert warning is None
    assert used_model is True


def test_merge_uses_exact_stripped_reading_match_only():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[
            Reading("xù ", meanings=["匹配"]),
            Reading("xū", meanings=["混淆"]),
        ],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert [r.pinyin for r in merged.readings] == ["xù"]
    assert merged.readings[0].meanings == ["匹配"]
    assert warning
    assert used_model is True


def test_merge_fixes_char_to_dictionary_char_and_keeps_model_extras():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="犬",
        readings=[Reading("xù", meanings=["同珬，玉名"])],
        examples=["《說文》从玉。"],
        variants=["珬"],
        proper_name_reading="xù",
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.char == "㺷"
    assert merged.examples == ["《說文》从玉。"]
    assert merged.variants == ["珬"]
    assert merged.proper_name_reading == "xù"
    assert warning is None
    assert used_model is True


def test_merge_falls_back_to_dictionary_definitions_when_model_meanings_empty():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[Reading("xù", homophones=["珬"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == ["jade"]
    assert merged.readings[0].homophones == ["珬"]
    assert warning is None
    assert used_model is True


def test_merge_blanks_conflicting_proper_name_reading_and_warns():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[Reading("yù", meanings=["犬名"])],
        proper_name_reading="yù",
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.proper_name_reading == ""
    assert warning
    assert "yù" not in merged.tsv_row()["专名读音"]
    assert used_model is False


def test_merge_keeps_allowed_proper_name_reading():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[], proper_name_reading=" xù ", updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.proper_name_reading == "xù"
    assert warning is None
    assert used_model is True


def test_merge_counts_model_examples_and_variants_as_model_content():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[],
        examples=["《說文》从玉。"],
        variants=["珬"],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.examples == ["《說文》从玉。"]
    assert merged.variants == ["珬"]
    assert merged.readings[0].meanings == ["jade"]
    assert warning is None
    assert used_model is True


def test_merge_conflict_only_without_extras_is_not_used_model():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[Reading("yù", meanings=["犬名"])], updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.examples == []
    assert merged.variants == []
    assert merged.proper_name_reading == ""
    assert warning
    assert used_model is False


def test_merge_prefers_non_empty_duplicate_model_reading():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[
            Reading("xù", homophones=[], meanings=[]),
            Reading("xù", homophones=["珬"], meanings=["同珬，玉名"]),
        ],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].homophones == ["珬"]
    assert merged.readings[0].meanings == ["同珬，玉名"]
    assert warning is None
    assert used_model is True


def test_merge_reading_only_uses_model_meanings():
    entry = DictionaryEntry("㐃", ("qí",), ())
    explanation = RareCharEntry(
        "㐃", [Reading("qí", meanings=["模型释义"])], updated_at="t"
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == ["模型释义"]
    assert merged.readings[0].pinyin == "qí"
    assert warning is None
    assert used_model is True


def test_merge_reading_only_without_model_keeps_meanings_empty():
    entry = DictionaryEntry("㐃", ("qí",), ())
    explanation = RareCharEntry("㐃", [Reading("qí")], updated_at="t")
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == []
    assert merged.readings[0].pinyin == "qí"
    assert used_model is False


def test_merge_normalizes_unicode_before_matching_readings():
    decomposed = unicodedata.normalize("NFD", "xù")
    entry = DictionaryEntry(
        char="㺷", readings=(decomposed,), definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[Reading("xù", meanings=["同珬，玉名"])], updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert [r.pinyin for r in merged.readings] == ["xù"]
    assert merged.readings[0].meanings == ["同珬，玉名"]
    assert warning is None
    assert used_model is True


class FakeDictionary:
    def __init__(self, entry=None, error=None):
        self.entry = entry
        self.error = error
        self.calls: list[str] = []

    def lookup(self, char: str) -> DictionaryEntry | None:
        self.calls.append(char)
        if self.error is not None:
            raise self.error
        return self.entry


def make_chinese_entry(**overrides):
    values = {
        "char": "字",
        "readings": ("zì",),
        "definitions": ("zì：文字。",),
        "total_strokes": 6,
        "source": "汉语拼音辞典",
        "source_version": "2021",
        "source_license": "MIT",
    }
    values.update(overrides)
    return DictionaryEntry(**values)


def test_registry_combines_primary_facts_with_chinese_definitions():
    primary = FakeDictionary(
        make_entry(
            char="字",
            readings=("zì",),
            definitions=("letter; character",),
            source="Unihan",
            source_version="uv",
            source_license="Unicode",
        )
    )
    secondary = FakeDictionary(make_chinese_entry())
    registry = DictionaryRegistry(primary, [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.readings == ("zì",)
    assert result.total_strokes == 9
    assert result.radical_stroke == "96.4-6"
    assert result.source == "Unihan"
    assert result.source_version == "uv"
    assert result.source_license == "Unicode"
    assert result.definitions == ("zì：文字。",)
    assert result.definition_source == "汉语拼音辞典"
    assert result.definition_source_version == "2021"
    assert result.definition_source_license == "MIT"
    assert result.definition_language == "zh"
    assert primary.entry is not None and primary.entry.definitions == (
        "letter; character",
    )


def test_registry_falls_back_to_primary_english_definitions():
    primary = FakeDictionary(
        make_entry(
            char="字",
            readings=("zì",),
            definitions=("letter; character",),
            source="Unihan",
            source_version="uv",
            source_license="Unicode",
        )
    )
    secondary = FakeDictionary(make_chinese_entry(definitions=()))
    registry = DictionaryRegistry(primary, [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.definitions == ("letter; character",)
    assert result.definition_source == "Unihan"
    assert result.definition_source_version == "uv"
    assert result.definition_source_license == "Unicode"
    assert result.definition_language == "en"


def test_registry_keeps_primary_chinese_definition_language():
    registry = DictionaryRegistry(
        FakeDictionary(make_chinese_entry(definition_language="zh"))
    )

    result = registry.lookup("字")

    assert result is not None
    assert result.definitions == ("zì：文字。",)
    assert result.source == "汉语拼音辞典"
    assert result.source_version == "2021"
    assert result.source_license == "MIT"
    assert result.definition_source == "汉语拼音辞典"
    assert result.definition_source_version == "2021"
    assert result.definition_source_license == "MIT"
    assert result.definition_language == "zh"


def test_registry_uses_secondary_when_primary_has_no_entry():
    primary = FakeDictionary(None)
    secondary = FakeDictionary(make_chinese_entry())
    registry = DictionaryRegistry(primary, [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.readings == ("zì",)
    assert result.total_strokes == 6
    assert result.definitions == ("zì：文字。",)
    assert result.source == "汉语拼音辞典"
    assert result.definition_source == "汉语拼音辞典"
    assert result.definition_source_version == "2021"
    assert result.definition_source_license == "MIT"
    assert result.definition_language == "zh"


def test_registry_returns_none_when_no_source_has_record():
    registry = DictionaryRegistry(FakeDictionary(None), [FakeDictionary(None)])

    assert registry.lookup("字") is None


def test_registry_secondary_preserves_explicit_definition_language():
    secondary = FakeDictionary(
        make_chinese_entry(definition_language="zh", source="其他中文字典")
    )
    registry = DictionaryRegistry(FakeDictionary(None), [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.definition_source == "其他中文字典"
    assert result.definition_language == "zh"


def test_registry_isolates_primary_failure():
    primary = FakeDictionary(error=UnihanDataError("boom"))
    secondary = FakeDictionary(make_chinese_entry())
    registry = DictionaryRegistry(primary, [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.definitions == ("zì：文字。",)
    assert result.definition_source == "汉语拼音辞典"
    assert result.definition_language == "zh"


def test_registry_isolates_secondary_failure():
    primary = FakeDictionary(
        make_entry(
            char="字",
            readings=("zì",),
            definitions=("letter; character",),
            source="Unihan",
            source_version="uv",
            source_license="Unicode",
        )
    )
    secondary = FakeDictionary(error=RuntimeError("boom"))
    registry = DictionaryRegistry(primary, [secondary])

    result = registry.lookup("字")

    assert result is not None
    assert result.definitions == ("letter; character",)
    assert result.definition_source == "Unihan"
    assert result.definition_language == "en"


def test_registry_uses_first_secondary_with_definitions():
    no_definitions = FakeDictionary(make_chinese_entry(definitions=()))
    with_definitions = FakeDictionary(
        make_chinese_entry(definitions=("first",), source_version="v2")
    )
    later = FakeDictionary(make_chinese_entry(definitions=("later",)))
    registry = DictionaryRegistry(
        FakeDictionary(None), [no_definitions, with_definitions, later]
    )

    result = registry.lookup("字")

    assert result is not None
    assert result.definitions == ("first",)
    assert result.definition_source_version == "v2"
