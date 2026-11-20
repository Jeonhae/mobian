from datetime import datetime, timezone

import pytest

from mobian.core.validation import (
    ModelOutputError,
    extract_json_object,
    normalize_char,
    parse_entry,
)

VALID = {
    "char": "龘",
    "readings": [{"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}],
    "classical_examples": ["龘龘，龙行貌。"],
    "variants": ["同“龖”"],
    "proper_name_reading": "",
}


def test_extracts_fenced_json_with_surrounding_text():
    text = '说明如下：\n```json\n{"char": "龘"}\n```\n以上。'
    assert extract_json_object(text) == {"char": "龘"}


def test_extracts_json_without_fence():
    assert extract_json_object('前缀 {"char": "龘"} 后缀') == {"char": "龘"}


def test_invalid_json_raises_model_output_error():
    with pytest.raises(ModelOutputError):
        extract_json_object("not json")


def test_parse_entry_returns_structured_entry():
    now = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    import json

    entry = parse_entry(json.dumps(VALID, ensure_ascii=False), now=now)
    assert entry.char == "龘"
    assert entry.readings[0].pinyin == "dá"
    assert entry.updated_at == "2026-11-20T10:00:00+00:00"


@pytest.mark.parametrize("bad_char", ["", "两个字", "  "])
def test_char_must_be_exactly_one_code_point(bad_char):
    with pytest.raises(ModelOutputError):
        normalize_char(bad_char)


def test_non_bmp_char_is_one_code_point():
    assert normalize_char("𠀀") == "𠀀"


def test_missing_readings_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test({"char": "龘", "readings": []})


def test_reading_without_pinyin_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test({"char": "龘", "readings": [{"pinyin": ""}]})


def test_no_meanings_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test(
            {"char": "龘", "readings": [{"pinyin": "dá", "meanings": []}]}
        )


def test_missing_optional_fields_default_to_empty():
    entry = parse_entry_dict_for_test({"char": "龘", "readings": [{"pinyin": "dá", "meanings": ["x"]}]})
    assert entry.examples == []
    assert entry.variants == []
    assert entry.proper_name_reading == ""


def test_single_string_fields_are_wrapped_in_lists():
    entry = parse_entry_dict_for_test(
        {
            "char": "龘",
            "readings": [{"pinyin": "dá", "homophones": "达", "meanings": "龙飞之貌"}],
            "classical_examples": "龘龘，龙行貌。",
            "variants": "同“龖”",
        }
    )
    assert entry.readings[0].homophones == ["达"]
    assert entry.readings[0].meanings == ["龙飞之貌"]
    assert entry.examples == ["龘龘，龙行貌。"]
    assert entry.variants == ["同“龖”"]


def test_non_string_list_field_still_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test(
            {
                "char": "龘",
                "readings": [{"pinyin": "dá", "meanings": ["x"]}],
                "classical_examples": 123,
            }
        )


def parse_entry_dict_for_test(data):
    from mobian.core.validation import parse_entry_dict

    return parse_entry_dict(data)
