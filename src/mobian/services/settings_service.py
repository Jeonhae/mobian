from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from keyring.errors import PasswordDeleteError

from mobian.core.errors import map_exception, redact_secret
from mobian.infra.config_store import AppConfig, ConfigStore, normalize_base_url
from mobian.infra.llm_client import LLMClient, LLMConfig


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    notebook_path: str


@dataclass
class SaveResult:
    persisted: bool
    warning: str = ""


class SettingsService:
    def __init__(
        self,
        config_store: ConfigStore,
        secret_store: Any,
        *,
        default_notebook_path: str,
        client_factory: Callable[[LLMConfig], LLMClient] = LLMClient,
    ) -> None:
        self.config_store = config_store
        self.secret_store = secret_store
        self.default_notebook_path = default_notebook_path
        self.client_factory = client_factory
        self._session_key = ""
        self._ignore_stored_key = False

    def load(self) -> Settings:
        config = self.config_store.load()
        try:
            stored = None if self._ignore_stored_key else self.secret_store.get()
            api_key = stored or self._session_key
        except Exception:
            api_key = self._session_key
        return Settings(
            base_url=normalize_base_url(config.base_url),
            model=config.model,
            api_key=api_key,
            notebook_path=config.notebook_path or self.default_notebook_path,
        )

    def save(self, settings: Settings) -> SaveResult:
        self.config_store.save(
            AppConfig(
                base_url=normalize_base_url(settings.base_url),
                model=settings.model.strip(),
                notebook_path=settings.notebook_path.strip(),
            )
        )
        key = settings.api_key.strip()
        if key:
            try:
                self.secret_store.set(key)
            except Exception as exc:
                self._session_key = key
                self._ignore_stored_key = True
                warning = redact_secret(
                    f"无法写入系统凭据管理器，API Key 仅保存在本次会话中；{exc}", key
                )
                return SaveResult(persisted=False, warning=warning)
            self._session_key = ""
            self._ignore_stored_key = False
            return SaveResult(persisted=True)

        try:
            self.secret_store.delete()
        except PasswordDeleteError:
            self._session_key = ""
            self._ignore_stored_key = True
            return SaveResult(persisted=True)
        except Exception as exc:
            self._session_key = ""
            self._ignore_stored_key = True
            return SaveResult(persisted=False, warning=f"无法清除已保存的 API Key：{exc}")
        self._session_key = ""
        self._ignore_stored_key = False
        return SaveResult(persisted=True)

    def is_configured(self) -> bool:
        settings = self.load()
        return bool(settings.base_url and settings.model and settings.api_key)

    def test_connection(self, settings: Settings) -> None:
        key = settings.api_key.strip()
        config = LLMConfig(
            base_url=normalize_base_url(settings.base_url),
            model=settings.model.strip(),
            api_key=key,
        )
        try:
            self.client_factory(config).test_connection()
        except Exception as exc:
            raise map_exception(exc, secret=key) from exc
