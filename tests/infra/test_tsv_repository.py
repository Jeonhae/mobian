from pathlib import Path

import pytest

from mobian.core.models import TSV_HEADER, RareCharEntry, Reading
from mobian.infra.tsv_repository import (
    NotebookFormatError,
    NotebookLockedError,
    TSVRepository,
)

HEADER_LINE = "\t".join(TSV_HEADER)


def entry(char, meaning="义"):
    return RareCharEntry(char, [Reading("x", [], [meaning])], updated_at="t")


def test_creates_file_with_header(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲").tsv_row()])
    lines = (tmp_path / "nb.tsv").read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split("\t")[0] == "字"


def test_updates_existing_and_appends_new(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲", "旧").tsv_row(), entry("乙").tsv_row()])
    repo.upsert_rows([entry("甲", "新").tsv_row()])
    rows = repo.read_all()
    assert [row["字"] for row in rows] == ["甲", "乙"]
    assert rows[0]["现代义项"] == "x：新"


def test_last_duplicate_in_batch_wins(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲", "一").tsv_row(), entry("甲", "二").tsv_row()])
    assert repo.read_all()[0]["现代义项"] == "x：二"


def test_sanitizes_tabs_and_newlines(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    row = entry("甲", "第一行\n第二行\t尾").tsv_row()
    repo.upsert_rows([row])
    assert len(repo.read_all()) == 1


def test_header_mismatch_rejected(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    path.write_text("错误\t表头\n", encoding="utf-8-sig")
    with pytest.raises(NotebookFormatError):
        TSVRepository(path).read_all()


def test_non_bmp_char_round_trips(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("𠀀").tsv_row()])
    assert repo.read_all()[0]["字"] == "𠀀"


def test_permission_error_becomes_notebook_locked(tmp_path: Path, monkeypatch):
    path = tmp_path / "nb.tsv"
    repo = TSVRepository(path)
    repo.upsert_rows([entry("甲").tsv_row()])
    original = path.read_bytes()

    def fail_replace(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr("os.replace", fail_replace)
    with pytest.raises(NotebookLockedError):
        repo.upsert_rows([entry("乙").tsv_row()])
    assert path.read_bytes() == original


def test_blank_lines_are_skipped(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    valid = "\t".join(["甲", "x", "", "", "", "", "", "t"])
    path.write_text(HEADER_LINE + "\n\n" + valid + "\n\n", encoding="utf-8-sig")
    rows = TSVRepository(path).read_all()
    assert [row["字"] for row in rows] == ["甲"]


def test_trailing_blank_line_does_not_break_save(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    valid = "\t".join(["甲", "x", "", "", "", "", "", "t"])
    path.write_text(HEADER_LINE + "\n" + valid + "\n\n", encoding="utf-8-sig")
    repo = TSVRepository(path)
    repo.upsert_rows([entry("乙").tsv_row()])
    assert [row["字"] for row in repo.read_all()] == ["甲", "乙"]


def test_short_rows_are_padded(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    path.write_text(HEADER_LINE + "\n甲\tx\n", encoding="utf-8-sig")
    rows = TSVRepository(path).read_all()
    assert rows[0]["字"] == "甲"
    assert rows[0]["现代义项"] == ""
    assert set(rows[0]) == set(TSV_HEADER)


def test_extra_columns_rejected_and_file_unchanged(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    extra = "\t".join(["甲", "x", "", "", "", "", "", "t", "多出的列"])
    path.write_text(HEADER_LINE + "\n" + extra + "\n", encoding="utf-8-sig")
    original = path.read_bytes()
    repo = TSVRepository(path)

    with pytest.raises(NotebookFormatError):
        repo.read_all()
    with pytest.raises(NotebookFormatError):
        repo.upsert_rows([entry("乙").tsv_row()])
    assert path.read_bytes() == original


def test_delete_removes_matching_row_preserving_order(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows(
        [entry("甲").tsv_row(), entry("乙").tsv_row(), entry("丙").tsv_row()]
    )
    repo.delete_chars(["乙"])
    assert [row["字"] for row in repo.read_all()] == ["甲", "丙"]


def test_delete_multiple_chars(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows(
        [entry("甲").tsv_row(), entry("乙").tsv_row(), entry("丙").tsv_row()]
    )
    repo.delete_chars(["甲", "丙"])
    assert [row["字"] for row in repo.read_all()] == ["乙"]


def test_delete_missing_char_is_noop(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    repo = TSVRepository(path)
    repo.upsert_rows([entry("甲").tsv_row()])
    original = path.read_bytes()
    repo.delete_chars(["乙"])
    assert path.read_bytes() == original


def test_delete_missing_file_is_noop(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    TSVRepository(path).delete_chars(["甲"])
    assert not path.exists()


def test_delete_header_mismatch_propagates(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    path.write_text("错误\t表头\n", encoding="utf-8-sig")
    original = path.read_bytes()
    with pytest.raises(NotebookFormatError):
        TSVRepository(path).delete_chars(["甲"])
    assert path.read_bytes() == original


def test_delete_write_failure_preserves_original(tmp_path: Path, monkeypatch):
    path = tmp_path / "nb.tsv"
    repo = TSVRepository(path)
    repo.upsert_rows([entry("甲").tsv_row(), entry("乙").tsv_row()])
    original = path.read_bytes()

    def fail_replace(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr("os.replace", fail_replace)
    with pytest.raises(NotebookLockedError):
        repo.delete_chars(["甲"])
    assert path.read_bytes() == original
