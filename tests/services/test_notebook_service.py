import pytest

from mobian.infra.tsv_repository import NotebookFormatError
from mobian.services.notebook_service import LocalCacheUnavailable, NotebookService


class FakeRepo:
    def __init__(self):
        self.rows = []

    def upsert_rows(self, rows):
        self.rows.extend(rows)

    def read_all(self):
        return list(self.rows)

    def delete_chars(self, chars):
        targets = set(chars)
        self.rows = [row for row in self.rows if row["字"] not in targets]


def test_save_entries_converts_to_rows():
    repo = FakeRepo()
    from mobian.core.models import RareCharEntry, Reading

    NotebookService(repo).save_entries([RareCharEntry("甲", [Reading("x", [], ["义"])])])
    assert repo.rows[0]["字"] == "甲"


def row(char, pinyin="dá", meaning="义"):
    return {"字": char, "拼音": pinyin, "现代义项": meaning}


def test_find_complete_row_requires_pinyin_and_meaning():
    repo = FakeRepo()
    repo.rows = [row("甲"), row("乙", pinyin=""), row("丙", meaning="")]
    service = NotebookService(repo)
    assert service.find_complete_row("甲")["字"] == "甲"
    assert service.find_complete_row("乙") is None
    assert service.find_complete_row("丙") is None
    assert service.find_complete_row("丁") is None


def test_find_complete_row_raises_when_cache_unreadable():
    class BrokenRepo(FakeRepo):
        def read_all(self):
            raise NotebookFormatError("bad header")

    with pytest.raises(LocalCacheUnavailable):
        NotebookService(BrokenRepo()).find_complete_row("甲")


def test_remove_char_deletes_matching_row():
    repo = FakeRepo()
    repo.rows = [row("甲"), row("乙")]
    NotebookService(repo).remove_char("甲")
    assert [r["字"] for r in repo.rows] == ["乙"]
