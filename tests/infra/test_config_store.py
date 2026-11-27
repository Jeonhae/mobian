from pathlib import Path

from mobian.infra.config_store import AppConfig, ConfigStore


def test_missing_file_returns_defaults(tmp_path: Path):
    assert ConfigStore(tmp_path / "config.json").load() == AppConfig()


def test_round_trip(tmp_path: Path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig("C:/nb.tsv"))
    assert store.load() == AppConfig("C:/nb.tsv")


def test_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("{bad", encoding="utf-8")
    assert ConfigStore(path).load() == AppConfig()


def test_non_utf8_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_bytes(b"\xff\xfe\x00{\x00}\x00")
    assert ConfigStore(path).load() == AppConfig()


def test_load_ignores_legacy_model_fields(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(
        '{"base_url":"https://x/v1","model":"m","api_key":"k","notebook_path":"C:/nb.tsv"}',
        encoding="utf-8",
    )
    assert ConfigStore(path).load() == AppConfig("C:/nb.tsv")


def test_save_writes_only_notebook_path(tmp_path: Path):
    path = tmp_path / "config.json"
    ConfigStore(path).save(AppConfig("C:/nb.tsv"))
    assert path.read_text(encoding="utf-8") == (
        '{\n  "notebook_path": "C:/nb.tsv"\n}'
    )
