import json
import logging
from pathlib import Path

import pytest

from mobian.infra import legacy_cleanup
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    LegacyModelData,
    clean_legacy_config,
    clean_legacy_model_data,
    detect_legacy_model_data,
    legacy_config_has_model,
)


class FakeCredentialBackend:
    def __init__(self, credentials=None, *, fail_delete=(), fail_read=()):
        self.credentials = dict(credentials or {})
        self.deleted = []
        self.read = []
        self.fail_delete = set(fail_delete)
        self.fail_read = set(fail_read)

    def username(self, target):
        self.read.append(target)
        if target in self.fail_read:
            raise RuntimeError("credential read failed")
        return self.credentials.get(target)

    def delete(self, target):
        if target in self.fail_delete:
            raise RuntimeError("credential delete failed")
        self.deleted.append(target)
        self.credentials.pop(target, None)


def _write_config(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_legacy_config_has_model_detects_each_model_key(tmp_path):
    for key in ("base_url", "model", "api_key", "api-key"):
        path = tmp_path / f"{key}.json"
        _write_config(path, {key: "old", "notebook_path": "n"})
        assert legacy_config_has_model(path)


def test_legacy_config_has_model_false_without_model_keys(tmp_path):
    path = tmp_path / "config.json"
    _write_config(path, {"notebook_path": "n", "unknown": {"nested": True}})
    assert not legacy_config_has_model(path)


@pytest.mark.parametrize("content", [None, "", "{bad", "[]", '"text"'])
def test_legacy_config_detection_treats_invalid_as_absent(tmp_path, content):
    path = tmp_path / "config.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    assert not legacy_config_has_model(path)


def test_clean_legacy_config_removes_only_model_keys(tmp_path):
    path = tmp_path / "config.json"
    _write_config(
        path,
        {
            "base_url": "u",
            "model": "m",
            "api_key": "k",
            "api-key": "k2",
            "notebook_path": "n",
            "unknown": {"a": 1},
        },
    )

    assert clean_legacy_config(path) is True
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "notebook_path": "n",
        "unknown": {"a": 1},
    }
    assert list(tmp_path.glob("*.tmp")) == []


def test_clean_legacy_config_missing_or_invalid_is_noop(tmp_path):
    missing = tmp_path / "missing.json"
    assert clean_legacy_config(missing) is False
    assert not missing.exists()

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{bad", encoding="utf-8")
    assert clean_legacy_config(invalid) is False
    assert invalid.read_text(encoding="utf-8") == "{bad"


def test_clean_legacy_config_without_model_keys_is_noop(tmp_path):
    path = tmp_path / "config.json"
    _write_config(path, {"notebook_path": "n"})
    before = path.read_text(encoding="utf-8")

    assert clean_legacy_config(path) is False
    assert path.read_text(encoding="utf-8") == before


def test_has_legacy_api_key_checks_both_targets():
    backend = FakeCredentialBackend(
        {"mobian": "api-key", "api-key@mobian": "api-key"}
    )
    cleaner = LegacyCredentialCleaner(backend)

    assert cleaner.has_legacy_api_key() is True
    assert backend.read == ["mobian", "api-key@mobian"]


def test_has_legacy_api_key_requires_matching_username():
    backend = FakeCredentialBackend({"mobian": "other-user"})
    assert LegacyCredentialCleaner(backend).has_legacy_api_key() is False


def test_delete_only_matching_api_key_targets():
    backend = FakeCredentialBackend(
        {
            "mobian": "api-key",
            "api-key@mobian": "api-key",
            "other": "api-key",
        }
    )

    removed = LegacyCredentialCleaner(backend).delete_legacy_api_key()

    assert removed == ("mobian", "api-key@mobian")
    assert backend.deleted == ["mobian", "api-key@mobian"]
    assert backend.credentials == {"other": "api-key"}


def test_delete_leaves_other_usernames_untouched():
    backend = FakeCredentialBackend(
        {"mobian": "another-user", "api-key@mobian": "another-user"}
    )

    assert LegacyCredentialCleaner(backend).delete_legacy_api_key() == ()
    assert backend.deleted == []


def test_delete_absent_is_noop():
    backend = FakeCredentialBackend()
    assert LegacyCredentialCleaner(backend).delete_legacy_api_key() == ()
    assert backend.deleted == []


def test_cleanup_does_not_expose_secret_values(tmp_path, caplog):
    secret = "super-secret-value"
    backend = FakeCredentialBackend({"mobian": "api-key"})
    backend.passwords = {"mobian": secret}
    path = tmp_path / "config.json"
    _write_config(path, {"base_url": "u", "model": "m", "notebook_path": "n"})
    cleaner = LegacyCredentialCleaner(backend)

    with caplog.at_level(logging.DEBUG):
        data = detect_legacy_model_data(path, cleaner)
        result = clean_legacy_model_data(path, cleaner, data)

    assert secret not in caplog.text
    assert secret not in repr(data)
    assert secret not in repr(result)


def test_detect_reports_config_only(tmp_path):
    path = tmp_path / "config.json"
    _write_config(path, {"base_url": "u"})

    data = detect_legacy_model_data(
        path, LegacyCredentialCleaner(FakeCredentialBackend())
    )

    assert data == LegacyModelData(config=True, credential=False)
    assert data.found is True


def test_detect_reports_key_only(tmp_path):
    backend = FakeCredentialBackend({"mobian": "api-key"})

    data = detect_legacy_model_data(
        tmp_path / "missing.json", LegacyCredentialCleaner(backend)
    )

    assert data == LegacyModelData(config=False, credential=True)
    assert data.found is True


def test_detect_reports_none(tmp_path):
    data = detect_legacy_model_data(
        tmp_path / "missing.json",
        LegacyCredentialCleaner(FakeCredentialBackend()),
    )
    assert data == LegacyModelData(config=False, credential=False)
    assert data.found is False


def test_detect_tolerates_credential_read_failure(tmp_path):
    backend = FakeCredentialBackend(
        {"mobian": "api-key"}, fail_read={"mobian", "api-key@mobian"}
    )

    data = detect_legacy_model_data(
        tmp_path / "missing.json", LegacyCredentialCleaner(backend)
    )

    assert data == LegacyModelData(config=False, credential=False)


def test_detect_reports_both_and_clean_removes_all(tmp_path):
    path = tmp_path / "config.json"
    _write_config(path, {"base_url": "u", "model": "m", "notebook_path": "n"})
    backend = FakeCredentialBackend(
        {"mobian": "api-key", "api-key@mobian": "api-key"}
    )
    cleaner = LegacyCredentialCleaner(backend)

    data = detect_legacy_model_data(path, cleaner)
    assert data == LegacyModelData(config=True, credential=True)

    result = clean_legacy_model_data(path, cleaner, data)

    assert result.config_removed is True
    assert result.credentials_removed == ("mobian", "api-key@mobian")
    assert result.warnings == ()
    assert json.loads(path.read_text(encoding="utf-8")) == {"notebook_path": "n"}
    assert detect_legacy_model_data(path, cleaner) == LegacyModelData(
        config=False, credential=False
    )


def test_not_cleaning_leaves_data_for_next_detection(tmp_path):
    path = tmp_path / "config.json"
    _write_config(path, {"base_url": "u", "model": "m", "notebook_path": "n"})
    backend = FakeCredentialBackend({"mobian": "api-key"})
    cleaner = LegacyCredentialCleaner(backend)

    assert detect_legacy_model_data(path, cleaner).found is True

    assert detect_legacy_model_data(path, cleaner).found is True
    assert backend.deleted == []
    assert json.loads(path.read_text(encoding="utf-8"))["base_url"] == "u"


def test_cleanup_failure_returns_warning_without_raising(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    _write_config(path, {"base_url": "u", "model": "m", "notebook_path": "n"})
    backend = FakeCredentialBackend({"mobian": "api-key"}, fail_delete={"mobian"})
    cleaner = LegacyCredentialCleaner(backend)
    data = detect_legacy_model_data(path, cleaner)

    def failing_clean(path):
        raise OSError("disk full")

    monkeypatch.setattr(legacy_cleanup, "clean_legacy_config", failing_clean)

    result = clean_legacy_model_data(path, cleaner, data)

    assert result.config_removed is False
    assert result.credentials_removed == ()
    assert len(result.warnings) == 2
