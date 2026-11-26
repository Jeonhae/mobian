import gzip
import json
import logging
from pathlib import Path

import pytest

from mobian.infra import unihan
from mobian.infra.unihan import UnihanDataError, UnihanDictionary


def write_data(path: Path, entries=None, meta=None):
    payload = {
        "meta": (
            {"source": "Unihan", "source_version": "test"} if meta is None else meta
        ),
        "entries": (
            {
                "㺷": {
                    "char": "㺷",
                    "readings": ["xù"],
                    "definitions": ["(same as 珬) a kind of jade"],
                    "total_strokes": 9,
                    "radical_stroke": "96.4-6",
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


def test_lookup_returns_entry(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.readings == ("xù",)
    assert entry.source_version == "test"


def test_lookup_unknown_char_returns_none(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    assert UnihanDictionary(data_path=path).lookup("甲") is None


def test_missing_data_raises_unihan_data_error(tmp_path):
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=tmp_path / "missing.json.gz").lookup("㺷")


def test_bad_entries_are_skipped_without_breaking_good_ones(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(
        path,
        entries={
            "㺷": {
                "char": "㺷",
                "readings": ["xù"],
                "definitions": ["(same as 珬) a kind of jade"],
                "total_strokes": 9,
                "radical_stroke": "96.4-6",
            },
            "甲乙": {
                "char": "甲乙",
                "readings": ["jiǎ"],
                "definitions": ["multi-character key"],
            },
            "坏": {"char": "坏", "readings": [], "definitions": ["empty readings"]},
            "型": {"char": "型", "readings": "xíng", "definitions": ["wrong type"]},
            "笔": {
                "char": "笔",
                "readings": ["bǐ"],
                "definitions": ["wrong stroke type"],
                "total_strokes": "9",
            },
            "负": {
                "char": "负",
                "readings": ["fù"],
                "definitions": ["non-positive strokes"],
                "total_strokes": 0,
            },
            "亏": {
                "char": "亏",
                "readings": ["kuī"],
                "definitions": ["negative strokes"],
                "total_strokes": -3,
            },
            "错": {
                "char": "误",
                "readings": ["cuò"],
                "definitions": ["mismatched char"],
            },
            "白": {
                "char": "白",
                "readings": ["", "bái"],
                "definitions": ["blank reading"],
            },
            "黑": {
                "char": "黑",
                "readings": ["hēi"],
                "definitions": ["", "black"],
            },
        },
    )

    dictionary = UnihanDictionary(data_path=path)

    assert dictionary.lookup("㺷") is not None
    for char in ("甲乙", "坏", "型", "笔", "负", "亏", "错", "误", "白", "黑"):
        assert dictionary.lookup(char) is None


def test_loader_accepts_empty_definitions(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(
        path,
        entries={
            "㐃": {
                "char": "㐃",
                "readings": ["qí"],
                "definitions": [],
            }
        },
    )
    entry = UnihanDictionary(data_path=path).lookup("㐃")
    assert entry is not None
    assert entry.readings == ("qí",)
    assert entry.definitions == ()
    assert entry.has_definitions is False


def test_corrupt_json_raises_unihan_data_error(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_raw_gzip(path, "not json")
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=path).lookup("㺷")


def test_corrupt_gzip_body_raises_unihan_data_error(tmp_path):
    path = tmp_path / "unihan.json.gz"
    path.write_bytes(b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff" + b"\xff" * 8)
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=path).lookup("㺷")


def test_default_data_path_missing_raises_unihan_data_error(monkeypatch):
    monkeypatch.setattr(
        unihan, "_DEFAULT_DATA_RESOURCE", "data/__missing_unihan_test__.json.gz"
    )
    with pytest.raises(UnihanDataError):
        UnihanDictionary().lookup("㺷")


def test_resource_lookup_failure_raises_unihan_data_error(monkeypatch):
    def fail(_package: str):
        raise OSError("package resources unavailable")

    monkeypatch.setattr(unihan.resources, "files", fail)
    with pytest.raises(UnihanDataError):
        UnihanDictionary().lookup("㺷")


def test_meta_source_override_propagates(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path, meta={"source": "Unihan-Test", "source_version": "v2"})
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.source == "Unihan-Test"
    assert entry.source_version == "v2"


def test_loader_sets_configured_definition_language(tmp_path):
    path = tmp_path / "chinese.json.gz"
    write_data(
        path,
        meta={
            "source": "汉语拼音辞典",
            "source_version": "2021",
            "license": "MIT",
        },
        entries={
            "字": {
                "char": "字",
                "readings": ["zì"],
                "definitions": ["zì：文字。"],
            }
        },
    )

    entry = UnihanDictionary(
        data_path=path, definition_language="zh"
    ).lookup("字")

    assert entry is not None
    assert entry.definition_language == "zh"
    assert entry.source == "汉语拼音辞典"


def test_unihan_loader_reads_source_license(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(
        path,
        meta={
            "source": "Unihan",
            "source_version": "18.0.0",
            "license": "Unicode License V3",
        },
    )
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.source_license == "Unicode License V3"


def test_unihan_loader_defaults_source_license_when_absent(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.source_license == ""


def test_chinese_dictionary_resource_loader_loads_generated_data():
    dictionary = UnihanDictionary(resource_name="data/chinese_dictionary.json.gz")
    entry = dictionary.lookup("字")
    assert entry is not None
    assert entry.source == "汉语拼音辞典"
    assert entry.source_version == "2021"
    assert entry.source_license == "MIT"
    assert entry.definitions
    assert entry.definitions[0].startswith("zì：")


def test_invalid_meta_shape_raises_unihan_data_error(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path, entries={"㺷": {"char": "㺷"}}, meta=[])
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=path).lookup("㺷")


def test_invalid_entries_shape_raises_unihan_data_error(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path, entries=[])
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=path).lookup("㺷")


def test_non_object_top_level_raises_unihan_data_error(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_raw_gzip(path, json.dumps(["not", "an", "object"]))
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=path).lookup("㺷")


def test_construction_is_lazy(tmp_path):
    dictionary = UnihanDictionary(data_path=tmp_path / "missing.json.gz")
    assert dictionary.lookup("") is None
    assert dictionary.lookup(" ") is None
    assert dictionary.lookup("甲乙") is None
    with pytest.raises(UnihanDataError):
        dictionary.lookup("㺷")


def test_ensure_loaded_loads_entries(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    dictionary = UnihanDictionary(data_path=path)
    dictionary.ensure_loaded()
    assert dictionary.lookup("㺷") is not None


def test_ensure_loaded_raises_for_missing_data(tmp_path):
    dictionary = UnihanDictionary(data_path=tmp_path / "missing.json.gz")
    with pytest.raises(UnihanDataError):
        dictionary.ensure_loaded()


def test_read_error_uses_configured_source_name(tmp_path):
    dictionary = UnihanDictionary(
        data_path=tmp_path / "missing.json.gz", source_name="汉语拼音辞典"
    )
    with pytest.raises(UnihanDataError, match="汉语拼音辞典"):
        dictionary.ensure_loaded()


def test_parse_warning_uses_configured_source_name(tmp_path, caplog):
    path = tmp_path / "chinese.json.gz"
    write_data(
        path,
        entries={"坏": {"char": "坏", "readings": [], "definitions": ["bad"]}},
    )
    dictionary = UnihanDictionary(data_path=path, source_name="汉语拼音辞典")

    with caplog.at_level(logging.WARNING, logger="mobian.unihan"):
        dictionary.ensure_loaded()

    assert "汉语拼音辞典" in caplog.text
    assert "Unihan" not in caplog.text
