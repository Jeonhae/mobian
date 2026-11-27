import pytest

from mobian.core.validation import ModelOutputError, normalize_char


@pytest.mark.parametrize("bad_char", ["", "两个字", "  "])
def test_char_must_be_exactly_one_code_point(bad_char):
    with pytest.raises(ModelOutputError):
        normalize_char(bad_char)


def test_non_bmp_char_is_one_code_point():
    assert normalize_char("𠀀") == "𠀀"


def test_normalize_char_strips_surrounding_whitespace():
    assert normalize_char(" 甲 ") == "甲"
