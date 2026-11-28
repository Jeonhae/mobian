import gzip
import json
from pathlib import Path

from scripts.build_word_dictionary_data import build

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REAL_DATA = PROJECT_ROOT / "src" / "mobian" / "data" / "word_dictionary.json.gz"
ENTRY_COUNT = 304226


def make_source(path: Path, records: list[object]) -> Path:
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_payload(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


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


def test_build_is_deterministic_for_duplicates(tmp_path):
    records = [
        {"word": "动脉", "pinyin": "dòng mài", "explanation": "第一次出现。"},
        {"word": "动脉", "pinyin": "dòng mài", "explanation": "第二次出现。"},
    ]
    source = make_source(tmp_path / "word.json", records)
    first = tmp_path / "first.json.gz"
    second = tmp_path / "second.json.gz"
    generated_at = "2026-01-01T00:00:00Z"

    build(source, first, "2021", generated_at=generated_at)
    build(source, second, "2021", generated_at=generated_at)

    first_payload = read_payload(first)
    second_payload = read_payload(second)
    assert first_payload["entries"] == second_payload["entries"]
    assert first_payload["meta"]["generated_at"] == generated_at
    assert first_payload["entries"]["动脉"]["definitions"] == ["第一次出现。"]
    assert first.read_bytes() == second.read_bytes()


def test_real_data_matches_documented_coverage():
    payload = read_payload(REAL_DATA)
    entries = payload["entries"]
    assert len(entries) == ENTRY_COUNT
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["source_url"] == "https://github.com/mapull/chinese-dictionary"
    assert payload["meta"]["license"] == "MIT"
    assert entries["动脉"]["pinyin"] == "dòng mài"
    assert entries["动脉"]["definitions"]
    assert entries["一帆风顺"]["definitions"]
    assert all(len(word) >= 2 for word in entries)
