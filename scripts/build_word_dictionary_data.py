#!/usr/bin/env python
from __future__ import annotations

import argparse
import gzip
import json
import logging
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from mobian.core.word_keys import normalize_word_key

LOGGER = logging.getLogger("mobian.build_word_dictionary")

SOURCE_NAME = "汉语拼音辞典"
LICENSE = "MIT"
LICENSE_URL = "https://github.com/mapull/chinese-dictionary/blob/master/LICENSE"
ELLIPSIS = "\u2026"

EntryMap = dict[str, dict[str, object]]


class WordDictionaryBuildError(RuntimeError):
    pass


@dataclass(frozen=True)
class _Candidate:
    key: str
    word: str
    pinyin: str
    explanation: str
    order: int

    @property
    def rank(self) -> tuple[int, int, int]:
        # 优先无标点的原词，其次释义更长的记录，最后按源文件顺序。
        return (
            1 if self.word == self.key else 0,
            len(self.explanation),
            -self.order,
        )


def _collect_entries(records: list[object], path: Path) -> EntryMap:
    candidates: dict[str, _Candidate] = {}
    non_object = 0
    short_word = 0
    missing_pinyin = 0
    missing_explanation = 0
    short_key = 0
    ellipsis_pattern = 0
    collisions = 0
    for order, record in enumerate(records):
        if not isinstance(record, dict):
            non_object += 1
            continue
        raw_word = record.get("word")
        word = raw_word.strip() if isinstance(raw_word, str) else raw_word
        if not isinstance(word, str) or len(word) < 2:
            short_word += 1
            continue
        if ELLIPSIS in word:
            # “东…西…”这类重复格式无法由字组拼出，且规范化后会覆盖真实词。
            ellipsis_pattern += 1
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
        if len(key) < 2:
            short_key += 1
            continue
        candidate = _Candidate(
            key=key,
            word=word,
            pinyin=pinyin.strip(),
            explanation=explanation.strip(),
            order=order,
        )
        existing = candidates.get(key)
        if existing is None:
            candidates[key] = candidate
            continue
        collisions += 1
        if candidate.rank > existing.rank:
            candidates[key] = candidate
    skipped = (
        non_object
        + short_word
        + missing_pinyin
        + missing_explanation
        + short_key
        + ellipsis_pattern
    )
    if skipped or collisions:
        LOGGER.warning(
            "%s: kept %d entries, skipped %d records "
            "(non-object=%d, word-too-short=%d, missing-pinyin=%d, "
            "missing-explanation=%d, short-normalized-key=%d, "
            "ellipsis-pattern=%d), resolved %d collision(s)",
            path.name,
            len(candidates),
            skipped,
            non_object,
            short_word,
            missing_pinyin,
            missing_explanation,
            short_key,
            ellipsis_pattern,
            collisions,
        )
    return {
        key: {
            "word": candidate.word,
            "pinyin": candidate.pinyin,
            "definitions": [candidate.explanation],
        }
        for key, candidate in candidates.items()
    }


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
