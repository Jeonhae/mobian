import pytest

from mobian.core.models import TextCandidate
from mobian.core.text import fallback_chars, unique_text_candidates, visible_chars


def test_text_candidate_strips_text():
    assert TextCandidate("  四川  ").text == "四川"


def test_text_candidate_rejects_blank_text():
    with pytest.raises(ValueError, match="text candidate cannot be empty"):
        TextCandidate("   ")


def test_unique_text_candidates_keeps_order_and_multi_char():
    assert unique_text_candidates(["四川", "罒川", "四川", "  "]) == ["四川", "罒川"]


def test_unique_text_candidates_dedupes_normalized_forms():
    assert unique_text_candidates(["一不做，二不休", "一不做二不休"]) == [
        "一不做，二不休"
    ]


def test_unique_text_candidates_caps_results():
    assert unique_text_candidates(["甲", "乙", "丙", "丁"], max_candidates=2) == [
        "甲",
        "乙",
    ]


def test_fallback_chars_skips_space_and_punctuation_and_dedupes():
    assert fallback_chars("一 心，一意。") == ["一", "心", "意"]


def test_visible_chars_keeps_repeated_characters():
    assert visible_chars("哈 哈，") == ["哈", "哈"]


def test_fallback_chars_still_dedupes():
    assert fallback_chars("哈哈") == ["哈"]


def test_unique_text_candidates_zero_cap_returns_empty():
    assert unique_text_candidates(["甲", "乙"], max_candidates=0) == []


def test_unique_text_candidates_skips_non_strings():
    assert unique_text_candidates([None, 1, "四川"]) == ["四川"]


def test_unique_text_candidates_empty_input_returns_empty():
    assert unique_text_candidates([]) == []


def test_fallback_chars_empty_or_punctuation_returns_empty():
    assert fallback_chars("") == []
    assert fallback_chars(" ，。！") == []
