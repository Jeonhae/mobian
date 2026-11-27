from collections.abc import Mapping, Sequence

from mobian.core.models import RareCharEntry
from mobian.infra.tsv_repository import NotebookFormatError, TSVRepository


class LocalCacheUnavailable(Exception):
    pass


class NotebookService:
    def __init__(self, repo: TSVRepository) -> None:
        self.repo = repo

    def save_entries(self, entries: Sequence[RareCharEntry]) -> None:
        self.repo.upsert_rows([entry.tsv_row() for entry in entries])

    def save_rows(self, rows: Sequence[Mapping[str, str]]) -> None:
        self.repo.upsert_rows(rows)

    def list_rows(self) -> list[dict[str, str]]:
        return self.repo.read_all()

    def remove_char(self, char: str) -> None:
        self.repo.delete_chars([char])

    def find_complete_row(self, char: str) -> dict[str, str] | None:
        try:
            rows = self.repo.read_all()
        except (NotebookFormatError, OSError, UnicodeDecodeError) as exc:
            raise LocalCacheUnavailable("本地生词本不可用") from exc
        for row in rows:
            if row.get("字") != char:
                continue
            if all(row.get(column, "").strip() for column in ("字", "拼音", "现代义项")):
                return row
        return None
