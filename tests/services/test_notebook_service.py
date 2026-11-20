from mobian.services.notebook_service import NotebookService


class FakeRepo:
    def __init__(self):
        self.rows = []

    def upsert_rows(self, rows):
        self.rows.extend(rows)

    def read_all(self):
        return list(self.rows)


def test_save_entries_converts_to_rows():
    repo = FakeRepo()
    from mobian.core.models import RareCharEntry, Reading

    NotebookService(repo).save_entries([RareCharEntry("甲", [Reading("x", [], ["义"])])])
    assert repo.rows[0]["字"] == "甲"
