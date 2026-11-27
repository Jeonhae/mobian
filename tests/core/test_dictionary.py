import dataclasses

import pytest

from mobian.core.dictionary import (
    AuthoritativeDictionary,
    DictionaryEntry,
    DictionaryRegistry,
    dictionary_entry_to_rare_char_entry,
)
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


def test_dictionary_entry_to_rare_char_entry_copies_readings_and_definitions():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",))

    result = dictionary_entry_to_rare_char_entry(entry, updated_at="t")

    assert result.char == "㺷"
    assert [(reading.pinyin, reading.meanings) for reading in result.readings] == [
        ("xù", ["jade"])
    ]
    assert result.readings[0].homophones == []
    assert result.examples == []
    assert result.variants == []
    assert result.proper_name_reading == ""
    assert result.updated_at == "t"


def test_dictionary_entry_to_rare_char_entry_reading_only_has_empty_meanings():
    entry = DictionaryEntry("㐃", ("qí",), ())

    result = dictionary_entry_to_rare_char_entry(entry, updated_at="t")

    assert result.readings[0].pinyin == "qí"
    assert result.readings[0].meanings == []


def test_dictionary_entry_to_rare_char_entry_normalizes_and_dedupes_readings():
    entry = DictionaryEntry("行", ("xíng", " xíng ", "háng"), ("to walk",))

    result = dictionary_entry_to_rare_char_entry(entry, updated_at="t")

    assert [reading.pinyin for reading in result.readings] == ["xíng", "háng"]
    assert all(reading.meanings == ["to walk"] for reading in result.readings)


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
