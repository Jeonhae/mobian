#!/usr/bin/env python
from __future__ import annotations

import argparse
import gzip
import json
import logging
import sys
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeGuard

LOGGER = logging.getLogger("mobian.build_chinese_dictionary")

SOURCE_NAME = "汉语拼音辞典"
LICENSE = "MIT"
LICENSE_URL = "https://github.com/mapull/chinese-dictionary/blob/master/LICENSE"
BASE_RELATIVE = Path("character") / "char_base.json"
DETAIL_RELATIVE = Path("character") / "char_detail.json"
DEFINITION_SEPARATOR = "："

EntryMap = dict[str, dict[str, object]]
DefinitionMap = dict[str, list[str]]


class ChineseDictionaryBuildError(RuntimeError):
    pass


def _iter_jsonl(path: Path) -> Iterator[tuple[int, object]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        for lineno, line in enumerate(stream, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.endswith(","):
                stripped = stripped[:-1]
            if not stripped:
                continue
            try:
                yield lineno, json.loads(stripped)
            except json.JSONDecodeError as exc:
                LOGGER.warning("%s:%d: skip malformed JSON line (%s)", path.name, lineno, exc)


def _valid_char(value: object) -> TypeGuard[str]:
    if not isinstance(value, str) or len(value) != 1:
        return False
    return not 0xD800 <= ord(value) <= 0xDFFF


def _clean_readings(value: object) -> list[str]:
    if isinstance(value, str):
        candidates: list[object] = [value]
    elif isinstance(value, list):
        candidates = value
    else:
        return []
    readings: list[str] = []
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            reading = candidate.strip()
            if reading not in readings:
                readings.append(reading)
    return readings


def _total_strokes(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if value <= 0:
        return None
    return value


def _collect_base(path: Path) -> EntryMap:
    entries: EntryMap = {}
    for lineno, record in _iter_jsonl(path):
        if not isinstance(record, dict):
            LOGGER.warning("%s:%d: skip non-object record", path.name, lineno)
            continue
        char = record.get("char")
        if not _valid_char(char):
            LOGGER.warning("%s:%d: skip invalid char %r", path.name, lineno, char)
            continue
        readings = _clean_readings(record.get("pinyin"))
        if not readings:
            LOGGER.warning("%s:%d: skip %s with empty readings", path.name, lineno, char)
            continue
        strokes = _total_strokes(record.get("strokes"))
        if strokes is None:
            LOGGER.warning(
                "%s:%d: skip %s with invalid strokes %r",
                path.name,
                lineno,
                char,
                record.get("strokes"),
            )
            continue
        entries[char] = {
            "char": char,
            "readings": readings,
            "total_strokes": strokes,
        }
    return entries


def _collect_definitions(path: Path) -> DefinitionMap:
    definitions_by_char: DefinitionMap = {}
    for lineno, record in _iter_jsonl(path):
        if not isinstance(record, dict):
            LOGGER.warning("%s:%d: skip non-object record", path.name, lineno)
            continue
        char = record.get("char")
        if not _valid_char(char):
            LOGGER.warning("%s:%d: skip invalid char %r", path.name, lineno, char)
            continue
        pronunciations = record.get("pronunciations")
        if not isinstance(pronunciations, list):
            continue
        definitions: list[str] = []
        for pronunciation in pronunciations:
            if not isinstance(pronunciation, dict):
                continue
            pinyin = pronunciation.get("pinyin")
            if not isinstance(pinyin, str) or not pinyin.strip():
                LOGGER.warning(
                    "%s:%d: skip explanation with empty pinyin for %s",
                    path.name,
                    lineno,
                    char,
                )
                continue
            prefix = pinyin.strip()
            explanations = pronunciation.get("explanations")
            if not isinstance(explanations, list):
                continue
            for explanation in explanations:
                if not isinstance(explanation, dict):
                    continue
                content = explanation.get("content")
                if not isinstance(content, str) or not content.strip():
                    continue
                definition = f"{prefix}{DEFINITION_SEPARATOR}{content.strip()}"
                if definition not in definitions:
                    definitions.append(definition)
        if definitions:
            existing = definitions_by_char.setdefault(char, [])
            for definition in definitions:
                if definition not in existing:
                    existing.append(definition)
    return definitions_by_char


def _build_payload(
    entries: EntryMap,
    source_version: str,
    source_url: str | None,
) -> dict[str, object]:
    meta: dict[str, object] = {
        "source": SOURCE_NAME,
        "source_version": source_version,
        "source_url": source_url or "",
        "license": LICENSE,
        "license_url": LICENSE_URL,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return {"meta": meta, "entries": entries}


def _write_gzip(output: Path, payload: dict[str, object]) -> None:
    data = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
            stream.write(data)


def build(
    input_dir: Path,
    output_path: Path,
    source_version: str,
    source_url: str | None = None,
) -> int:
    base_path = input_dir / BASE_RELATIVE
    detail_path = input_dir / DETAIL_RELATIVE
    for path in (base_path, detail_path):
        if not path.is_file():
            raise ChineseDictionaryBuildError(f"input file not found: {path}")
    base = _collect_base(base_path)
    definitions = _collect_definitions(detail_path)
    entries: EntryMap = {}
    for char in sorted(base):
        char_definitions = definitions.get(char)
        if not char_definitions:
            continue
        record = dict(base[char])
        record["definitions"] = char_definitions
        entries[char] = record
    _write_gzip(output_path, _build_payload(entries, source_version, source_url))
    print(f"wrote {len(entries)} entries to {output_path}")
    return len(entries)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build mobian's compressed 汉语拼音辞典 data from a local checkout."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="path to the chinese-dictionary repository root",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="path to write chinese_dictionary.json.gz",
    )
    parser.add_argument("--source-version", required=True, help="data version, e.g. 2021")
    parser.add_argument("--source-url", default=None, help="source repository URL")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        build(args.input_dir, args.output, args.source_version, args.source_url)
    except (OSError, ChineseDictionaryBuildError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
