#!/usr/bin/env python
from __future__ import annotations

import argparse
import gzip
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from mobian.core.word_keys import normalize_word_key

LOGGER = logging.getLogger("mobian.build_word_dictionary")

SOURCE_NAME = "汉语拼音辞典"
LICENSE = "MIT"
LICENSE_URL = "https://github.com/mapull/chinese-dictionary/blob/master/LICENSE"

EntryMap = dict[str, dict[str, object]]


class WordDictionaryBuildError(RuntimeError):
    pass


def _collect_entries(records: list[object], path: Path) -> EntryMap:
    entries: EntryMap = {}
    non_object = 0
    short_word = 0
    missing_pinyin = 0
    missing_explanation = 0
    empty_key = 0
    collisions = 0
    for record in records:
        if not isinstance(record, dict):
            non_object += 1
            continue
        raw_word = record.get("word")
        word = raw_word.strip() if isinstance(raw_word, str) else raw_word
        if not isinstance(word, str) or len(word) < 2:
            short_word += 1
            continue
        pinyin = record.get("pinyin")
        if not isinstance(pinyin, str) or not pinyin.strip():
            missing_pinyin += 1
            continue
        explanation = record.get("explanation")
        if not isinstance(explanation, str) or not explanation.strip():
            missing_explanation += 1
            continue
        key = normalize_word_key(word)
        if not key:
            empty_key += 1
            continue
        if key in entries:
            # 规范化后同一个键可能对应多个源词（如全角标点差异）。保留源文件
            # 顺序中的第一条记录，保证冲突处理结果确定。
            collisions += 1
            continue
        entries[key] = {
            "word": word,
            "pinyin": pinyin.strip(),
            "definitions": [explanation.strip()],
        }
    skipped = non_object + short_word + missing_pinyin + missing_explanation + empty_key
    if skipped or collisions:
        LOGGER.warning(
            "%s: kept %d entries, skipped %d records "
            "(non-object=%d, word-too-short=%d, missing-pinyin=%d, "
            "missing-explanation=%d, empty-normalized-key=%d), "
            "ignored %d duplicate/normalized-collision words",
            path.name,
            len(entries),
            skipped,
            non_object,
            short_word,
            missing_pinyin,
            missing_explanation,
            empty_key,
            collisions,
        )
    return entries


def _build_payload(
    entries: EntryMap,
    source_version: str,
    source_url: str | None,
    generated_at: str | None = None,
) -> dict[str, object]:
    meta: dict[str, object] = {
        "source": SOURCE_NAME,
        "source_version": source_version,
        "source_url": source_url or "",
        "license": LICENSE,
        "license_url": LICENSE_URL,
        "generated_at": generated_at
        or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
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
    input_path: Path,
    output_path: Path,
    source_version: str,
    source_url: str | None = None,
    generated_at: str | None = None,
) -> int:
    if not input_path.is_file():
        raise WordDictionaryBuildError(f"input file not found: {input_path}")
    with input_path.open("r", encoding="utf-8-sig") as stream:
        records = json.load(stream)
    if not isinstance(records, list):
        raise WordDictionaryBuildError(
            f"expected a JSON array in {input_path}, got {type(records).__name__}"
        )
    entries = _collect_entries(records, input_path)
    _write_gzip(
        output_path,
        _build_payload(entries, source_version, source_url, generated_at),
    )
    print(f"wrote {len(entries)} entries to {output_path}")
    return len(entries)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build mobian's compressed 汉语拼音辞典 word data from word.json."
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="path to mapull/chinese-dictionary word/word.json",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="path to write word_dictionary.json.gz",
    )
    parser.add_argument("--source-version", required=True, help="data version, e.g. 2021")
    parser.add_argument("--source-url", default=None, help="source repository URL")
    parser.add_argument(
        "--generated-at",
        default=None,
        help=(
            "fixed RFC 3339 UTC timestamp for meta.generated_at; omit to use "
            "the current time"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        build(
            args.input,
            args.output,
            args.source_version,
            args.source_url,
            args.generated_at,
        )
    except (
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        WordDictionaryBuildError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(main())
