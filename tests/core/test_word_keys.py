from mobian.core.word_keys import normalize_word_key


def test_normalize_word_key_removes_punctuation_and_whitespace():
    assert normalize_word_key("一不做，二不休") == "一不做二不休"
    assert normalize_word_key(" 一 帆 风 顺 ") == "一帆风顺"
    assert normalize_word_key("AB，CD") == "ABCD"


def test_normalize_word_key_preserves_latin_digits_and_symbols():
    assert normalize_word_key("PM2.5") == "PM25"
    assert normalize_word_key("动脉") == "动脉"
    assert normalize_word_key("A+B") == "A+B"


def test_normalize_word_key_returns_empty_for_punctuation_only_input():
    assert normalize_word_key("，。！") == ""
