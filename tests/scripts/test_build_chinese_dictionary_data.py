import gzip
import json
import logging
from pathlib import Path

from scripts.build_chinese_dictionary_data import build

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REAL_DATA = PROJECT_ROOT / "src" / "mobian" / "data" / "chinese_dictionary.json.gz"
LOGGER_NAME = "mobian.build_chinese_dictionary"


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) + "," for record in records) + "\n",
        encoding="utf-8",
    )


def make_source(tmp_path: Path, base: list[dict], detail: list[dict]) -> Path:
    source = tmp_path / "source"
    (source / "character").mkdir(parents=True)
    write_jsonl(source / "character" / "char_base.json", base)
    write_jsonl(source / "character" / "char_detail.json", detail)
    return source


def read_payload(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def test_build_parses_trailing_comma_jsonl_and_writes_meta(tmp_path):
    source = make_source(
        tmp_path,
        base=[
            {"char": "车", "strokes": 4, "pinyin": ["chē", "jū"]},
            {"char": "\u3400", "strokes": 5, "pinyin": ["qiū"]},
        ],
        detail=[
            {
                "char": "车",
                "pronunciations": [
                    {"pinyin": "chē", "explanations": [{"content": "车子。"}]},
                    {"pinyin": "jū", "explanations": [{"content": "棋子。"}]},
                ],
            },
            {
                "char": "\u3400",
                "pronunciations": [
                    {"pinyin": "qiū", "explanations": [{"simplified": "丘"}]}
                ],
            },
        ],
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    count = build(
        source, output, "2021", "https://github.com/mapull/chinese-dictionary"
    )
    payload = read_payload(output)
    assert count == 1
    assert len(payload["entries"]) == count
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["source_url"] == "https://github.com/mapull/chinese-dictionary"
    assert payload["meta"]["license"] == "MIT"
    assert "LICENSE" in payload["meta"]["license_url"]
    assert payload["meta"]["generated_at"]
    assert payload["entries"]["车"] == {
        "char": "车",
        "readings": ["chē", "jū"],
        "definitions": ["chē：车子。", "jū：棋子。"],
        "total_strokes": 4,
    }
    assert "\u3400" not in payload["entries"]


def test_build_prefixes_definitions_with_pinyin_and_dedupes(tmp_path):
    source = make_source(
        tmp_path,
        base=[{"char": "车", "strokes": 4, "pinyin": ["chē", "jū"]}],
        detail=[
            {
                "char": "车",
                "pronunciations": [
                    {
                        "pinyin": "chē",
                        "explanations": [
                            {"content": "车子。"},
                            {"content": " 车子。 "},
                            {"content": "车辆。"},
                        ],
                    },
                    {
                        "pinyin": "jū",
                        "explanations": [{"content": "棋子。"}],
                    },
                ],
            }
        ],
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    build(source, output, "2021")
    definitions = read_payload(output)["entries"]["车"]["definitions"]
    assert definitions == ["chē：车子。", "chē：车辆。", "jū：棋子。"]


def test_build_skips_simplified_and_modern_only_entries(tmp_path):
    source = make_source(
        tmp_path,
        base=[
            {"char": "㐀", "strokes": 5, "pinyin": ["qiū"]},
            {"char": "户", "strokes": 4, "pinyin": ["hù"]},
            {"char": "一", "strokes": 1, "pinyin": ["yī"]},
        ],
        detail=[
            {
                "char": "㐀",
                "pronunciations": [
                    {"pinyin": "qiū", "explanations": [{"simplified": "丘"}]}
                ],
            },
            {
                "char": "户",
                "pronunciations": [
                    {"pinyin": "hù", "explanations": [{"modern": "戶"}]}
                ],
            },
            {
                "char": "一",
                "pronunciations": [
                    {
                        "pinyin": "yī",
                        "explanations": [{"content": "数词。"}, {"content": ""}],
                    }
                ],
            },
        ],
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    count = build(source, output, "2021")
    entries = read_payload(output)["entries"]
    assert count == 1
    assert set(entries) == {"一"}
    assert entries["一"]["definitions"] == ["yī：数词。"]


def test_build_skips_invalid_records_and_malformed_lines(tmp_path, caplog):
    source = tmp_path / "source"
    (source / "character").mkdir(parents=True)
    (source / "character" / "char_base.json").write_text(
        "\n".join(
            [
                json.dumps({"char": "ab", "strokes": 1, "pinyin": ["a"]}) + ",",
                json.dumps({"char": "丁", "strokes": 2, "pinyin": []}) + ",",
                json.dumps({"char": "八", "strokes": 0, "pinyin": ["bā"]}) + ",",
                "not-json,",
                json.dumps({"char": "七", "strokes": 2, "pinyin": ["qī"]}) + ",",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (source / "character" / "char_detail.json").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "char": "七",
                        "pronunciations": [
                            {"pinyin": "qī", "explanations": [{"content": "七。"}]}
                        ],
                    },
                    ensure_ascii=False,
                )
                + ",",
                json.dumps(
                    {
                        "char": "丁",
                        "pronunciations": [
                            {"pinyin": "dīng", "explanations": [{"content": "丁。"}]}
                        ],
                    },
                    ensure_ascii=False,
                )
                + ",",
                json.dumps(
                    {
                        "char": "ab",
                        "pronunciations": [
                            {"pinyin": "a", "explanations": [{"content": "ab。"}]}
                        ],
                    },
                    ensure_ascii=False,
                )
                + ",",
                "{bad json,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        count = build(source, output, "2021")
    entries = read_payload(output)["entries"]
    assert count == 1
    assert set(entries) == {"七"}
    assert "invalid char" in caplog.text
    assert "empty readings" in caplog.text
    assert "malformed JSON" in caplog.text
    assert "invalid strokes" in caplog.text


def test_build_skips_detail_without_content_and_unknown_chars(tmp_path):
    source = make_source(
        tmp_path,
        base=[{"char": "一", "strokes": 1, "pinyin": ["yī"]}],
        detail=[
            {
                "char": "一",
                "pronunciations": [
                    {"pinyin": "yī", "explanations": [{"words": []}]},
                ],
            },
            {
                "char": "二",
                "pronunciations": [
                    {"pinyin": "èr", "explanations": [{"content": "二。"}]}
                ],
            },
        ],
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    count = build(source, output, "2021")
    assert count == 0
    assert read_payload(output)["entries"] == {}


def test_real_data_matches_documented_coverage():
    payload = read_payload(REAL_DATA)
    entries = payload["entries"]
    assert len(entries) == 16221
    assert all(len(char) == 1 for char in entries)
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["source_url"] == "https://github.com/mapull/chinese-dictionary"
    assert payload["meta"]["license"] == "MIT"
    assert entries["车"]["readings"] == ["chē", "jū"]
    assert entries["车"]["definitions"]
    assert entries["一"]["total_strokes"] == 1
