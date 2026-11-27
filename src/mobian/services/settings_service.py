from dataclasses import dataclass

from mobian.infra.config_store import AppConfig, ConfigStore


@dataclass
class Settings:
    notebook_path: str


class SettingsService:
    def __init__(self, config_store: ConfigStore, *, default_notebook_path: str) -> None:
        self.config_store = config_store
        self.default_notebook_path = default_notebook_path

    def load(self) -> Settings:
        config = self.config_store.load()
        return Settings(
            notebook_path=config.notebook_path or self.default_notebook_path
        )

    def save(self, settings: Settings) -> None:
        self.config_store.save(
            AppConfig(notebook_path=settings.notebook_path.strip())
        )
