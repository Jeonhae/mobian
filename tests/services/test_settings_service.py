from pathlib import Path

import pytest
from keyring.errors import PasswordDeleteError

from mobian.core.errors import UserFacingError
from mobian.infra.config_store import AppConfig, ConfigStore
from mobian.services.settings_service import Settings, SettingsService


class FakeSecretStore:
    def __init__(self, value=None):
        self.value = value
        self.deleted = False

    def get(self):
        return self.value

    def set(self, secret):
        self.value = secret

    def delete(self):
        self.value = None
        self.deleted = True


class FakeClient:
    def __init__(self, config):
        self.config = config
        self.tested = False

    def test_connection(self):
        self.tested = True


def make_service(tmp_path: Path, secret=None):
    config = ConfigStore(tmp_path / "config.json")
    secrets = FakeSecretStore(secret)
    clients = []

    def factory(llm_config):
        client = FakeClient(llm_config)
        clients.append(client)
        return client

    service = SettingsService(
        config, secrets, default_notebook_path="C:/Documents/mobian/生词本.tsv", client_factory=factory
    )
    return service, config, secrets, clients


def test_load_defaults_notebook_path(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="sk")
    assert service.load().notebook_path == "C:/Documents/mobian/生词本.tsv"


def test_save_normalizes_url_and_stores_secret_separately(tmp_path: Path):
    service, config, secrets, _ = make_service(tmp_path)
    service.save(Settings("https://x/v1/", "m", "sk-test", "C:/nb.tsv"))
    assert config.load().base_url == "https://x/v1/chat/completions"
    assert secrets.value == "sk-test"
    assert "sk-test" not in (tmp_path / "config.json").read_text(encoding="utf-8")


def test_load_normalizes_unnormalized_stored_url(tmp_path: Path):
    service, config, _, _ = make_service(tmp_path, secret="sk")
    config.save(AppConfig(base_url="https://x/v1/", model="m", notebook_path="C:/nb.tsv"))
    assert service.load().base_url == "https://x/v1/chat/completions"


def test_load_keeps_full_url_unchanged(tmp_path: Path):
    service, config, _, _ = make_service(tmp_path, secret="sk")
    config.save(
        AppConfig(
            base_url="https://x/v1/chat/completions",
            model="m",
            notebook_path="C:/nb.tsv",
        )
    )
    assert service.load().base_url == "https://x/v1/chat/completions"


def test_empty_key_deletes_secret(tmp_path: Path):
    service, _, secrets, _ = make_service(tmp_path, secret="old")
    service.save(Settings("https://x/v1", "m", "", ""))
    assert secrets.deleted is True


class RaisingSecretStore(FakeSecretStore):
    def get(self):
        raise RuntimeError("keyring down")

    def set(self, secret):
        raise RuntimeError("keyring down")

    def delete(self):
        raise RuntimeError("keyring down")


def test_keyring_failure_falls_back_to_session_key(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path)
    service.secret_store = RaisingSecretStore()
    service.save(Settings("https://x/v1", "m", "sk-session", ""))
    assert service.load().api_key == "sk-session"


def test_is_configured_requires_all_three(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="sk")
    assert service.is_configured() is False
    service.save(Settings("https://x/v1", "m", "sk", ""))
    assert service.is_configured() is True


def test_test_connection_uses_client(tmp_path: Path):
    service, _, _, clients = make_service(tmp_path)
    service.test_connection(Settings("https://x/v1", "m", "sk", ""))
    assert clients[0].tested is True


def test_test_connection_maps_user_facing_error(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path)

    def factory(config):
        class Failing:
            def test_connection(self):
                raise UserFacingError("失败")

        return Failing()

    service.client_factory = factory
    with pytest.raises(UserFacingError):
        service.test_connection(Settings("https://x/v1", "m", "sk", ""))


def test_save_reports_persisted_when_key_stored(tmp_path: Path):
    service, _, secrets, _ = make_service(tmp_path)
    result = service.save(Settings("https://x/v1", "m", "sk", ""))
    assert result.persisted is True
    assert result.warning == ""
    assert secrets.value == "sk"


def test_save_reports_session_only_when_set_fails(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path)

    class SetFailing(FakeSecretStore):
        def set(self, secret):
            raise RuntimeError("no backend")

    service.secret_store = SetFailing()
    result = service.save(Settings("https://x/v1", "m", "sk-session", ""))
    assert result.persisted is False
    assert "本次会话" in result.warning
    assert service.load().api_key == "sk-session"


def test_save_reports_delete_failure_and_does_not_keep_old_key(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="old")

    class DeleteFailing(FakeSecretStore):
        def delete(self):
            raise RuntimeError("locked")

    service.secret_store = DeleteFailing()
    result = service.save(Settings("https://x/v1", "m", "", ""))
    assert result.persisted is False
    assert "清除" in result.warning
    assert service.load().api_key == ""


def test_save_clears_key_when_delete_reports_not_found(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="old")

    class MissingDelete(FakeSecretStore):
        def delete(self):
            raise PasswordDeleteError("not found")

    service.secret_store = MissingDelete()
    result = service.save(Settings("https://x/v1", "m", "", ""))

    assert result.persisted is True
    assert service.load().api_key == ""


def test_settings_repr_hides_api_key():
    settings = Settings("https://x/v1", "m", "sk-secret", "C:/nb.tsv")
    assert "sk-secret" not in repr(settings)
