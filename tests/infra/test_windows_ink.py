from mobian.infra.windows_ink import _candidates_from_texts


def test_single_text_is_unambiguous_local_candidate():
    result = _candidates_from_texts(["龘"])
    assert [(c.char, c.source) for c in result] == [("龘", "local")]
    assert result[0].confidence == 1.0


def test_multiple_texts_are_ambiguous_local_candidates():
    result = _candidates_from_texts(["龘", "龖"])
    assert [c.char for c in result] == ["龘", "龖"]
    assert result[0].confidence == 0.6


def test_invalid_and_duplicate_texts_are_dropped():
    assert _candidates_from_texts(["甲乙", "龘", "龘"]) == [
        c for c in _candidates_from_texts(["龘"])
    ]
