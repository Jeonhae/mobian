import gzip
import json
import logging
from pathlib import Path

from mobian.core.word_keys import normalize_word_key
from scripts.build_word_dictionary_data import LOGGER, build, main

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REAL_DATA = PROJECT_ROOT / "src" / "mobian" / "data" / "word_dictionary.json.gz"
ENTRY_COUNT = 304142
FIXED_GENERATED_AT = "2021-01-01T00:00:00Z"


def make_source(path: Path, records: list[object]) -> Path:
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_payload(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def gzip_mtime(path: Path) -> int:
    return int.from_bytes(path.read_bytes()[4:8], "little")


def test_build_writes_valid_words_with_meta(tmp_path):
    source = make_source(
        tmp_path / "word.json",
        [
            {"word": "动脉", "pinyin": "dòng mài", "explanation": "血液流通的血管。"},
            {
                "word": "一帆风顺",
                "pinyin": "yī fān fēng shùn",
                "explanation": "比喻非常顺利，没有阻碍。",
            },
            {"word": "动脉", "pinyin": "dòng mài", "explanation": "重复词条应被忽略。"},
            {"word": "一", "pinyin": "yī", "explanation": "数字。"},
            {"word": "空释义", "pinyin": "kōng shì yì", "explanation": "   "},
            {"word": "空拼音", "pinyin": "  ", "explanation": "没有拼音。"},
            "not-a-record",
        ],
    )
    output = tmp_path / "word_dictionary.json.gz"

    count = build(
        source,
        output,
        source_version="2021",
        source_url="https://github.com/mapull/chinese-dictionary",
    )

    payload = read_payload(output)
    entries = payload["entries"]
    assert count == 2
    assert len(entries) == count
    assert set(entries) == {"动脉", "一帆风顺"}
    # 重复词条保留第一次出现的记录，保证构建结果确定。
    assert entries["动脉"] == {
        "word": "动脉",
        "pinyin": "dòng mài",
        "definitions": ["血液流通的血管。"],
    }
    assert entries["一帆风顺"] == {
        "word": "一帆风顺",
        "pinyin": "yī fān fēng shùn",
        "definitions": ["比喻非常顺利，没有阻碍。"],
    }
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["source_url"] == "https://github.com/mapull/chinese-dictionary"
    assert payload["meta"]["license"] == "MIT"
    assert "LICENSE" in payload["meta"]["license_url"]
    assert payload["meta"]["generated_at"]


def test_build_normalizes_punctuation_keys_and_keeps_display_word(tmp_path, caplog):
    source = make_source(
        tmp_path / "word.json",
        [
            {
                "word": "一不做，二不休",
                "pinyin": "yī bù zuò，èr bù xiū",
                "explanation": "要么不做，要么做到底。",
            },
            {
                "word": "一不做二不休",
                "pinyin": "yī bù zuò èr bù xiū",
                "explanation": "规范化后与上一条冲突，应保留第一条。",
            },
            {"word": " 空格词 ", "pinyin": "kōng gé cí", "explanation": "去首尾空白。"},
        ],
    )
    output = tmp_path / "word_dictionary.json.gz"

    with caplog.at_level(logging.WARNING, logger=LOGGER.name):
        count = build(source, output, "2021")

    entries = read_payload(output)["entries"]
    assert count == 2
    assert set(entries) == {"一不做二不休", "空格词"}
    assert entries["一不做二不休"] == {
        "word": "一不做，二不休",
        "pinyin": "yī bù zuò，èr bù xiū",
        "definitions": ["要么不做，要么做到底。"],
    }
    assert entries["空格词"]["word"] == "空格词"
    assert "ignored 1 duplicate/normalized-collision words" in caplog.text


def test_build_is_deterministic_for_duplicates(tmp_path):
    records = [
        {"word": "动脉", "pinyin": "dòng mài", "explanation": "第一次出现。"},
        {"word": "动脉", "pinyin": "dòng mài", "explanation": "第二次出现。"},
    ]
    source = make_source(tmp_path / "word.json", records)
    first = tmp_path / "first.json.gz"
    second = tmp_path / "second.json.gz"

    build(source, first, "2021", generated_at=FIXED_GENERATED_AT)
    build(source, second, "2021", generated_at=FIXED_GENERATED_AT)

    first_payload = read_payload(first)
    second_payload = read_payload(second)
    assert first_payload["entries"] == second_payload["entries"]
    assert first_payload["meta"]["generated_at"] == FIXED_GENERATED_AT
    assert first_payload["entries"]["动脉"]["definitions"] == ["第一次出现。"]
    assert gzip_mtime(first) == 0
    assert first.read_bytes() == second.read_bytes()


def test_build_output_is_independent_of_record_order(tmp_path):
    records = [
        {"word": "动脉", "pinyin": "dòng mài", "explanation": "血液流通的血管。"},
        {
            "word": "一帆风顺",
            "pinyin": "yī fān fēng shùn",
            "explanation": "比喻非常顺利，没有阻碍。",
        },
    ]
    forward = make_source(tmp_path / "forward.json", records)
    reverse = make_source(tmp_path / "reverse.json", list(reversed(records)))
    first = tmp_path / "first.json.gz"
    second = tmp_path / "second.json.gz"

    build(forward, first, "2021", generated_at=FIXED_GENERATED_AT)
    build(reverse, second, "2021", generated_at=FIXED_GENERATED_AT)

    assert read_payload(first)["entries"] == read_payload(second)["entries"]
    assert first.read_bytes() == second.read_bytes()


def test_cli_accepts_fixed_generated_at_for_reproducible_bytes(tmp_path):
    source = make_source(
        tmp_path / "word.json",
        [{"word": "动脉", "pinyin": "dòng mài", "explanation": "血液流通的血管。"}],
    )
    first = tmp_path / "first.json.gz"
    second = tmp_path / "second.json.gz"

    def run(output: Path) -> int:
        return main(
            [
                "--input",
                str(source),
                "--output",
                str(output),
                "--source-version",
                "2021",
                "--source-url",
                "https://github.com/mapull/chinese-dictionary",
                "--generated-at",
                FIXED_GENERATED_AT,
            ]
        )

    assert run(first) == 0
    assert run(second) == 0
    assert read_payload(first)["meta"]["generated_at"] == FIXED_GENERATED_AT
    assert first.read_bytes() == second.read_bytes()


def test_cli_reports_invalid_input(tmp_path, capsys):
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not-json", encoding="utf-8")
    non_array = tmp_path / "non-array.json"
    non_array.write_text('{"word": "动脉"}', encoding="utf-8")
    invalid_utf8 = tmp_path / "invalid-utf8.json"
    invalid_utf8.write_bytes(b"\xff\xfe[]")
    output = tmp_path / "word_dictionary.json.gz"

    for source in (malformed, non_array, invalid_utf8):
        assert (
            main(
                [
                    "--input",
                    str(source),
                    "--output",
                    str(output),
                    "--source-version",
                    "2021",
                ]
            )
            == 1
        )

    error_output = capsys.readouterr().err
    assert error_output.count("error:") == 3
    assert "expected a JSON array" in error_output


def test_real_data_matches_documented_coverage():
    payload = read_payload(REAL_DATA)
    entries = payload["entries"]
    assert len(entries) == ENTRY_COUNT
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["source_url"] == "https://github.com/mapull/chinese-dictionary"
    assert payload["meta"]["license"] == "MIT"
    assert payload["meta"]["generated_at"] == FIXED_GENERATED_AT
    assert entries["动脉"]["pinyin"] == "dòng mài"
    assert entries["动脉"]["definitions"]
    assert entries["一帆风顺"]["definitions"]
    assert entries["一不做二不休"]["word"] == "一不做，二不休"
    assert entries["一不做二不休"]["definitions"]
    assert all(key for key in entries)
    assert all(normalize_word_key(key) == key for key in entries)
    assert all(len(entry["word"]) >= 2 for entry in entries.values())
