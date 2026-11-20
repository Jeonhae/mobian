import csv
import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from mobian.core.models import TSV_HEADER


class NotebookFormatError(Exception):
    pass


class NotebookLockedError(Exception):
    pass


def _sanitize(value: str) -> str:
    return value.replace("\t", " ").replace("\r", " ").replace("\n", " ")


class TSVRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read_all(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t")
            rows = list(reader)
        if not rows:
            return []
        if tuple(rows[0]) != TSV_HEADER:
            raise NotebookFormatError("生词本表头与固定列不一致")
        normalized: list[dict[str, str]] = []
        for row in rows[1:]:
            parsed = self._normalize_row(row)
            if parsed is not None:
                normalized.append(parsed)
        return normalized

    @staticmethod
    def _normalize_row(row: list[str]) -> dict[str, str] | None:
        if not any(cell.strip() for cell in row):
            return None
        if len(row) > len(TSV_HEADER):
            raise NotebookFormatError("生词本存在多余的列，请检查文件后重试")
        padded = list(row) + [""] * (len(TSV_HEADER) - len(row))
        return dict(zip(TSV_HEADER, padded, strict=True))

    def upsert_rows(self, rows: Sequence[Mapping[str, str]]) -> None:
        existing = self.read_all()
        merged: dict[str, dict[str, str]] = {row["字"]: row for row in existing}
        for row in rows:
            merged[str(row["字"])] = {
                column: _sanitize(str(row.get(column, ""))) for column in TSV_HEADER
            }

        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tsv.tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
                writer.writerow(TSV_HEADER)
                for row in merged.values():
                    writer.writerow([row[column] for column in TSV_HEADER])
            os.replace(temp_name, self.path)
        except PermissionError as exc:
            raise NotebookLockedError("生词本被占用，请关闭 Excel 后重试") from exc
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
