from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mobian.core.errors import map_exception
from mobian.infra.config_store import AppConfig, ConfigStore, normalize_base_url
from mobian.infra.llm_client import LLMClient, LLMConfig


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str
    notebook_path: str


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

    def load(self) -> Settings:
        config = self.config_store.load()
        try:
            api_key = self.secret_store.get() or self._session_key
        except Exception:
            api_key = self._session_key
        return Settings(
            base_url=normalize_base_url(config.base_url),
            model=config.model,
            api_key=api_key,
            notebook_path=config.notebook_path or self.default_notebook_path,
        )

    def save(self, settings: Settings) -> None:
        self.config_store.save(
            AppConfig(
                base_url=normalize_base_url(settings.base_url),
                model=settings.model.strip(),
                notebook_path=settings.notebook_path.strip(),
            )
        )
        key = settings.api_key.strip()
        try:
            if key:
                self.secret_store.set(key)
            else:
                self.secret_store.delete()
            self._session_key = ""
        except Exception:
            self._session_key = key

    def is_configured(self) -> bool:
        settings = self.load()
        return bool(settings.base_url and settings.model and settings.api_key)

    def test_connection(self, settings: Settings) -> None:
        config = LLMConfig(
            base_url=normalize_base_url(settings.base_url),
            model=settings.model.strip(),
            api_key=settings.api_key.strip(),
        )
        try:
            self.client_factory(config).test_connection()
        except Exception as exc:
            raise map_exception(exc, secret=settings.api_key) from exc
