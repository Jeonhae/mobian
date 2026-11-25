#!/usr/bin/env python
from __future__ import annotations

import argparse
import gzip
import io
import json
import logging
import re
import sys
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

LOGGER = logging.getLogger("mobian.build_unihan")

READINGS_MEMBER = "Unihan_Readings.txt"
IRG_MEMBER = "Unihan_IRGSources.txt"
REQUIRED_MEMBERS = (READINGS_MEMBER, IRG_MEMBER)
TARGET_FIELDS = {"kMandarin", "kDefinition", "kTotalStrokes", "kRSUnicode"}
LICENSE = "Unicode License V3"
UNICODE_LICENSE_URL = "https://www.unicode.org/license.txt"

_CODEPOINT_RE = re.compile(r"^U\+([0-9A-Fa-f]{4,6})$")
EntryMap = dict[str, dict[str, object]]


class UnihanBuildError(RuntimeError):
    pass


def _decode_codepoint(codepoint: str) -> str:
    match = _CODEPOINT_RE.match(codepoint)
    if match is None:
        raise ValueError(f"invalid code point {codepoint!r}")
    value = int(match.group(1), 16)
    if value > 0x10FFFF or 0xD800 <= value <= 0xDFFF:
        raise ValueError(f"invalid code point {codepoint!r}")
    return chr(value)


def _parse_line(line: str) -> tuple[str, str, str] | None:
    stripped = line.rstrip("\r\n")
    if not stripped or stripped.startswith("#"):
        return None
    parts = stripped.split("\t")
    if len(parts) != 3:
        raise ValueError("expected 3 tab-separated fields")
    codepoint, field, value = parts
    field = field.strip()
    value = value.strip()
    if not field or not value:
        raise ValueError("empty field or value")
    return _decode_codepoint(codepoint), field, value


def _append_unique(record: dict[str, object], key: str, value: str) -> None:
    existing = record.get(key)
    if existing is None:
        record[key] = [value]
        return
    if not isinstance(existing, list):
        raise UnihanBuildError(f"field {key} is not a list")
    if value not in existing:
        existing.append(value)


def _apply_field(
    entries: EntryMap,
    char: str,
    field: str,
    value: str,
    *,
    member: str,
    lineno: int,
) -> None:
    record = entries.setdefault(char, {"char": char})
    if field == "kMandarin":
        for reading in value.split():
            _append_unique(record, "readings", reading)
    elif field == "kDefinition":
        _append_unique(record, "definitions", value)
    elif field == "kTotalStrokes":
        try:
            strokes = int(value.split()[0])
        except (IndexError, ValueError):
            LOGGER.warning("%s:%d: skip invalid kTotalStrokes %r", member, lineno, value)
            return
        if strokes <= 0:
            LOGGER.warning("%s:%d: skip non-positive kTotalStrokes %r", member, lineno, value)
            return
        record["total_strokes"] = strokes
    elif field == "kRSUnicode":
        record.setdefault("radical_stroke", value)


def _collect_member(archive: zipfile.ZipFile, member: str, entries: EntryMap) -> None:
    with archive.open(member) as raw:
        with io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
            for lineno, line in enumerate(stream, start=1):
                try:
                    parsed = _parse_line(line)
                except ValueError as exc:
                    LOGGER.warning("%s:%d: skip malformed line (%s)", member, lineno, exc)
                    continue
                if parsed is None:
                    continue
                char, field, value = parsed
                if field not in TARGET_FIELDS:
                    continue
                _apply_field(entries, char, field, value, member=member, lineno=lineno)


def _finalize(entries: EntryMap) -> EntryMap:
    result: EntryMap = {}
    missing_readings = 0
    definition_only = 0
    for char in sorted(entries):
        record = entries[char]
        readings = record.get("readings")
        if not isinstance(readings, list) or not readings:
            missing_readings += 1
            definitions = record.get("definitions")
            if isinstance(definitions, list) and definitions:
                definition_only += 1
            continue
        if not isinstance(record.get("definitions"), list):
            record["definitions"] = []
        result[char] = record
    if missing_readings:
        LOGGER.info(
            "skipped %d records missing kMandarin readings (%d definition-only)",
            missing_readings,
            definition_only,
        )
    return result


def _build_payload(entries: EntryMap, source_version: str, source_url: str | None) -> dict:
    return {
        "meta": {
            "source": "Unihan",
            "source_version": source_version,
            "source_url": source_url or "",
            "license": LICENSE,
            "license_url": UNICODE_LICENSE_URL,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "entries": entries,
    }


def _write_gzip(output: Path, payload: dict) -> None:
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
    input_path: Path,
    output_path: Path,
    source_version: str,
    source_url: str | None = None,
) -> int:
    if not input_path.is_file():
        raise UnihanBuildError(f"input archive not found: {input_path}")
    entries: EntryMap = {}
    try:
        with zipfile.ZipFile(input_path) as archive:
            names = set(archive.namelist())
            missing = [member for member in REQUIRED_MEMBERS if member not in names]
            if missing:
                raise UnihanBuildError(
                    f"missing required archive members: {', '.join(missing)}"
                )
            for member in REQUIRED_MEMBERS:
                _collect_member(archive, member, entries)
    except zipfile.BadZipFile as exc:
        raise UnihanBuildError(f"invalid zip archive: {input_path}") from exc
    except zlib.error as exc:
        raise UnihanBuildError(f"corrupt zip archive: {input_path}") from exc
    except UnicodeDecodeError as exc:
        raise UnihanBuildError(f"archive contains invalid UTF-8: {input_path}") from exc
    finalized = _finalize(entries)
    _write_gzip(output_path, _build_payload(finalized, source_version, source_url))
    print(f"wrote {len(finalized)} entries to {output_path}")
    return len(finalized)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build mobian's compressed Unihan dictionary from an official Unihan.zip."
    )
    parser.add_argument("--input", required=True, type=Path, help="path to Unihan.zip")
    parser.add_argument("--output", required=True, type=Path, help="path to write unihan.json.gz")
    parser.add_argument("--source-version", required=True, help="Unicode version, e.g. 18.0.0")
    parser.add_argument("--source-url", default=None, help="download URL for the archive")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        build(args.input, args.output, args.source_version, args.source_url)
    except (OSError, UnihanBuildError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
