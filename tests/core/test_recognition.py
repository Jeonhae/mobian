from mobian.core.models import Candidate
from mobian.core.recognition import merge_candidates


def c(char, source="model", confidence=0.5):
    return Candidate(char, confidence, "", source)


def test_merge_reserves_one_model_seat():
    local = [c("甲", "local"), c("乙", "local"), c("丙", "local")]
    model = [c("丁"), c("戊")]
    merged = merge_candidates(local, model)
    assert [x.char for x in merged] == ["甲", "乙", "丁"]
    assert [x.source for x in merged] == ["local", "local", "model"]


def test_merge_local_only_and_model_only():
    assert [x.char for x in merge_candidates([c("甲", "local")], [])] == ["甲"]
    assert [x.char for x in merge_candidates([], [c("甲"), c("乙")])] == ["甲", "乙"]


def test_merge_one_local_and_two_model():
    merged = merge_candidates([c("甲", "local")], [c("乙"), c("丙")])
    assert [x.char for x in merged] == ["甲", "乙", "丙"]


def test_merge_prefers_local_on_duplicate():
    merged = merge_candidates([c("甲", "local")], [c("甲"), c("乙")])
    assert merged[0].source == "local"
    assert [x.char for x in merged] == ["甲", "乙"]


def test_merge_keeps_all_local_when_model_only_duplicates():
    local = [c("甲", "local"), c("乙", "local"), c("丙", "local")]
    merged = merge_candidates(local, [c("甲"), c("乙")])
    assert [x.char for x in merged] == ["甲", "乙", "丙"]
    assert [x.source for x in merged] == ["local", "local", "local"]
