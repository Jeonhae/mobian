import gzip
import json
import logging
import threading
import time
from pathlib import Path

import pytest

from mobian.infra import word_dictionary
from mobian.infra.word_dictionary import WordDataError, WordDictionary, WordEntry


def write_data(path: Path, entries=None, meta=None):
    payload = {
        "meta": (
            {
                "source": "汉语拼音辞典",
                "source_version": "2021",
                "license": "MIT",
            }
            if meta is None
            else meta
        ),
        "entries": (
            {
                "动脉": {
                    "word": "动脉",
                    "pinyin": "dòng mài",
                    "definitions": ["血管。"],
                }
            }
            if entries is None
            else entries
        ),
    }
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def write_raw_gzip(path: Path, text: str) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as f:
        f.write(text)


def test_lookup_exact_word(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {"动脉": {"word": "动脉", "pinyin": "dòng mài", "definitions": ["血管。"]}},
    )
    assert WordDictionary(data_path=path).lookup("动脉") == WordEntry(
        word="动脉",
        pinyin="dòng mài",
        definitions=("血管。",),
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def test_lookup_normalizes_punctuation_and_whitespace(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {
            "一不做二不休": {
                "word": "一不做，二不休",
                "pinyin": "yī bù zuò èr bù xiū",
                "definitions": ["..."],
            }
        },
    )
    dictionary = WordDictionary(data_path=path)
    assert dictionary.lookup("一不做，二不休").word == "一不做，二不休"
    assert dictionary.lookup(" 一不做二不休 ").word == "一不做，二不休"


def test_lookup_missing_word_returns_none(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(path, {})
    assert WordDictionary(data_path=path).lookup("不存在") is None


def test_missing_data_raises_word_data_error(tmp_path):
    with pytest.raises(WordDataError):
        WordDictionary(data_path=tmp_path / "missing.json.gz").lookup("动脉")


def test_corrupt_data_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    path.write_bytes(b"not gzip")
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_corrupt_gzip_body_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    path.write_bytes(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff" + b"\xff" * 8)
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_cache_loads_once(tmp_path, monkeypatch):
    path = tmp_path / "word.json.gz"
    write_data(path)
    dictionary = WordDictionary(data_path=path)
    calls = 0
    original_load = dictionary._load

    def counting_load() -> dict[str, WordEntry]:
        nonlocal calls
        calls += 1
        return original_load()

    monkeypatch.setattr(dictionary, "_load", counting_load)

    assert dictionary.lookup("动脉") is not None
    assert dictionary.lookup("动脉") is not None
    assert calls == 1


def test_concurrent_first_lookup_loads_once(tmp_path, monkeypatch):
    path = tmp_path / "word.json.gz"
    write_data(path)
    dictionary = WordDictionary(data_path=path)
    calls = 0
    load_started = threading.Event()
    release_load = threading.Event()
    start = threading.Barrier(2)
    original_load = dictionary._load

    def gated_load() -> dict[str, WordEntry]:
        nonlocal calls
        calls += 1
        load_started.set()
        assert release_load.wait(timeout=5)
        return original_load()

    monkeypatch.setattr(dictionary, "_load", gated_load)
    results: list[WordEntry | None] = []
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            start.wait(timeout=5)
            results.append(dictionary.lookup("动脉"))
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    assert load_started.wait(timeout=5)
    # 第二个线程已通过 barrier，给它在锁上等待的时间后再放行加载。
    time.sleep(0.1)
    release_load.set()
    for thread in threads:
        thread.join(timeout=5)

    assert errors == []
    assert all(not thread.is_alive() for thread in threads)
    assert calls == 1
    assert len(results) == 2
    assert all(entry is not None for entry in results)


def test_ensure_loaded_loads_entries(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(path)
    dictionary = WordDictionary(data_path=path)

    dictionary.ensure_loaded()

    assert dictionary._entries is not None
    assert dictionary.lookup("动脉") is not None


def test_ensure_loaded_raises_for_missing_data(tmp_path):
    dictionary = WordDictionary(data_path=tmp_path / "missing.json.gz")

    with pytest.raises(WordDataError):
        dictionary.ensure_loaded()


def test_non_string_lookup_returns_none_without_loading(tmp_path):
    dictionary = WordDictionary(data_path=tmp_path / "missing.json.gz")

    assert dictionary.lookup(None) is None
    assert dictionary.lookup(123) is None


def test_custom_resource_name_is_used(monkeypatch, tmp_path):
    path = tmp_path / "custom.json.gz"
    write_data(path)
    requested: list[str] = []

    class FakeResource:
        def open(self, mode: str, encoding: str | None = None) -> object:
            assert mode == "rb"
            assert encoding is None
            return path.open(mode)

    class FakePackage:
        def joinpath(self, name: str) -> FakeResource:
            requested.append(name)
            return FakeResource()

    monkeypatch.setattr(word_dictionary.resources, "files", lambda _package: FakePackage())

    entry = WordDictionary(resource_name="data/custom.json.gz").lookup("动脉")

    assert entry is not None
    assert entry.word == "动脉"
    assert requested == ["data/custom.json.gz"]


def test_single_character_record_is_skipped_from_entries(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {
            "动脉": {
                "word": "动脉",
                "pinyin": "dòng mài",
                "definitions": ["血管。"],
            },
            "甲": {
                "word": "甲",
                "pinyin": "jiǎ",
                "definitions": ["single-character record"],
            },
        },
    )
    dictionary = WordDictionary(data_path=path)

    dictionary.ensure_loaded()

    assert dictionary._entries is not None
    assert "甲" not in dictionary._entries
    assert "动脉" in dictionary._entries


def test_word_equal_to_key_reuses_key_string(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(path)
    dictionary = WordDictionary(data_path=path)

    dictionary.ensure_loaded()

    assert dictionary._entries is not None
    key = next(iter(dictionary._entries))
    assert dictionary._entries[key].word is key


def test_single_character_lookup_does_not_load_data(tmp_path):
    dictionary = WordDictionary(data_path=tmp_path / "missing.json.gz")

    assert dictionary.lookup("动") is None
    assert dictionary.lookup("") is None
    assert dictionary.lookup("，。") is None

    with pytest.raises(WordDataError):
        dictionary.lookup("动脉")


def test_bad_entries_are_skipped_without_breaking_good_ones(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {
            "动脉": {
                "word": "动脉",
                "pinyin": "dòng mài",
                "definitions": ["血管。"],
            },
            "一不做二不休": {
                "word": "一不做，二不休",
                "pinyin": "yī bù zuò èr bù xiū",
                "definitions": ["..."],
            },
            "甲": {
                "word": "甲",
                "pinyin": "jiǎ",
                "definitions": ["single-character key"],
            },
            "错键": {
                "word": "别的",
                "pinyin": "bié de",
                "definitions": ["key does not match word"],
            },
            "空词": {
                "word": " ",
                "pinyin": "kōng cí",
                "definitions": ["blank word"],
            },
            "无拼音": {
                "word": "无拼音",
                "pinyin": "",
                "definitions": ["blank pinyin"],
            },
            "无释义": {
                "word": "无释义",
                "pinyin": "wú shì yì",
                "definitions": [],
            },
            "错释义": {
                "word": "错释义",
                "pinyin": "cuò shì yì",
                "definitions": "not a list",
            },
            "空白释义": {
                "word": "空白释义",
                "pinyin": "kōng bái shì yì",
                "definitions": ["", "blank definition"],
            },
            "坏记录": "not an object",
        },
    )

    dictionary = WordDictionary(data_path=path)

    assert dictionary.lookup("动脉") is not None
    assert dictionary.lookup("一不做二不休") is not None
    for word in (
        "甲",
        "错键",
        "别的",
        "空词",
        "无拼音",
        "无释义",
        "错释义",
        "空白释义",
        "坏记录",
    ):
        assert dictionary.lookup(word) is None


def test_meta_source_override_propagates(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        meta={
            "source": "词语测试来源",
            "source_version": "v2",
            "license": "CC0",
        },
    )
    entry = WordDictionary(data_path=path).lookup("动脉")
    assert entry is not None
    assert entry.source == "词语测试来源"
    assert entry.source_version == "v2"
    assert entry.source_license == "CC0"


def test_invalid_meta_shape_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(path, meta=[])
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_invalid_meta_field_types_raise_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        meta={"source": "汉语拼音辞典", "source_version": 2021, "license": "MIT"},
    )
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_invalid_entries_shape_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    write_data(path, entries=[])
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_non_object_top_level_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    write_raw_gzip(path, json.dumps(["not", "an", "object"]))
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_corrupt_json_raises_word_data_error(tmp_path):
    path = tmp_path / "word.json.gz"
    write_raw_gzip(path, "not json")
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")


def test_default_data_resource_missing_raises_word_data_error(monkeypatch):
    monkeypatch.setattr(
        word_dictionary,
        "_DEFAULT_DATA_RESOURCE",
        "data/__missing_word_test__.json.gz",
    )
    with pytest.raises(WordDataError):
        WordDictionary().lookup("动脉")


def test_resource_lookup_failure_raises_word_data_error(monkeypatch):
    def fail(_package: str):
        raise OSError("package resources unavailable")

    monkeypatch.setattr(word_dictionary.resources, "files", fail)
    with pytest.raises(WordDataError):
        WordDictionary().lookup("动脉")


def test_parse_warning_is_logged_for_malformed_entry(tmp_path, caplog):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {
            "错键": {
                "word": "别的",
                "pinyin": "bié de",
                "definitions": ["key does not match word"],
            }
        },
    )

    with caplog.at_level(logging.WARNING, logger="mobian.word_dictionary"):
        assert WordDictionary(data_path=path).lookup("错键") is None

    assert "词语记录" in caplog.text


def test_default_resource_loads_generated_word_data():
    entry = WordDictionary().lookup("动脉")
    assert entry is not None
    assert entry.word == "动脉"
    assert entry.pinyin == "dòng mài"
    assert entry.definitions
    assert entry.source == "汉语拼音辞典"
    assert entry.source_version == "2021"
    assert entry.source_license == "MIT"


def test_default_resource_normalizes_punctuation_idiom():
    entry = WordDictionary().lookup("一不做二不休")
    assert entry is not None
    assert entry.word == "一不做，二不休"
