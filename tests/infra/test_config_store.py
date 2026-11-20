import json
from pathlib import Path

from mobian.infra.config_store import AppConfig, ConfigStore, normalize_base_url


def test_normalize_adds_chat_completions():
    assert normalize_base_url("https://api.example.com/v1") == (
        "https://api.example.com/v1/chat/completions"
    )


def test_normalize_strips_trailing_slash():
    assert normalize_base_url("https://api.example.com/v1/") == (
        "https://api.example.com/v1/chat/completions"
    )


def test_normalize_keeps_full_url():
    full = "https://api.example.com/v1/chat/completions"
    assert normalize_base_url(full) == full


def test_normalize_empty_stays_empty():
    assert normalize_base_url("  ") == ""


def test_missing_file_returns_defaults(tmp_path: Path):
    assert ConfigStore(tmp_path / "config.json").load() == AppConfig()


def test_round_trip(tmp_path: Path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig("https://x/v1", "model-a", "C:/nb.tsv"))
    assert store.load() == AppConfig("https://x/v1", "model-a", "C:/nb.tsv")


def test_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("{bad", encoding="utf-8")
    assert ConfigStore(path).load() == AppConfig()


def test_non_utf8_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_bytes(b"\xff\xfe\x00{\x00}\x00")
    assert ConfigStore(path).load() == AppConfig()


def test_saved_config_contains_no_api_key(tmp_path: Path):
    path = tmp_path / "config.json"
    ConfigStore(path).save(AppConfig("https://x/v1", "model-a", ""))
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
