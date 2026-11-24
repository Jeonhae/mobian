import dataclasses

import pytest

from mobian.core.dictionary import AuthoritativeDictionary, DictionaryEntry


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


def test_dictionary_entry_rejects_empty_definitions():
    with pytest.raises(ValueError):
        make_entry(definitions=())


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
