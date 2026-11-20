from collections.abc import Mapping, Sequence

from mobian.core.models import RareCharEntry
from mobian.infra.tsv_repository import TSVRepository


class NotebookService:
    def __init__(self, repo: TSVRepository) -> None:
        self.repo = repo

    def save_entries(self, entries: Sequence[RareCharEntry]) -> None:
        self.repo.upsert_rows([entry.tsv_row() for entry in entries])

    def save_rows(self, rows: Sequence[Mapping[str, str]]) -> None:
        self.repo.upsert_rows(rows)

    def list_rows(self) -> list[dict[str, str]]:
        return self.repo.read_all()
