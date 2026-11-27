import json
from pathlib import Path

from mobian.infra.config_store import ConfigStore
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    detect_legacy_model_data,
)
from mobian.services.settings_service import Settings, SettingsService


class NoCredentials:
    def username(self, target):
        return None

    def delete(self, target):
        raise AssertionError("should not delete")


def make_service(tmp_path: Path):
    config = ConfigStore(tmp_path / "config.json")
    service = SettingsService(
        config, default_notebook_path="C:/Documents/mobian/生词本.tsv"
    )
    return service, config


def test_load_defaults_notebook_path(tmp_path: Path):
    service, _ = make_service(tmp_path)
    assert service.load().notebook_path == "C:/Documents/mobian/生词本.tsv"


def test_save_persists_notebook_path(tmp_path: Path):
    service, config = make_service(tmp_path)
    service.save(Settings("C:/nb.tsv"))
    assert config.load().notebook_path == "C:/nb.tsv"
    assert service.load().notebook_path == "C:/nb.tsv"


def test_save_strips_notebook_path(tmp_path: Path):
    service, config = make_service(tmp_path)
    service.save(Settings("  C:/nb.tsv  "))
    assert config.load().notebook_path == "C:/nb.tsv"


def test_load_ignores_legacy_model_fields(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "base_url": "https://x/v1",
                "model": "m",
                "api_key": "sk",
                "notebook_path": "C:/nb.tsv",
            }
        ),
        encoding="utf-8",
    )
    service, _ = make_service(tmp_path)
    assert service.load() == Settings("C:/nb.tsv")


def test_save_preserves_legacy_fields_until_cleanup_confirmed(tmp_path: Path):
    path = tmp_path / "config.json"
    legacy = {
        "base_url": "https://x/v1",
        "model": "m",
        "api_key": "sk",
        "api-key": "sk2",
        "notebook_path": "C:/old.tsv",
        "unknown": {"keep": True},
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")
    service, _ = make_service(tmp_path)
    cleaner = LegacyCredentialCleaner(NoCredentials())

    assert detect_legacy_model_data(path, cleaner).found is True

    service.save(Settings("C:/new.tsv"))

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {
        "base_url": "https://x/v1",
        "model": "m",
        "api_key": "sk",
        "api-key": "sk2",
        "notebook_path": "C:/new.tsv",
        "unknown": {"keep": True},
    }
    assert detect_legacy_model_data(path, cleaner).found is True


def test_service_has_no_model_connection_api(tmp_path: Path):
    service, _ = make_service(tmp_path)
    assert not hasattr(service, "is_configured")
    assert not hasattr(service, "test_connection")
