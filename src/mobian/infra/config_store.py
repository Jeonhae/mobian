import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    notebook_path: str = ""


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppConfig:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return AppConfig()
        if not isinstance(data, dict):
            return AppConfig()
        return AppConfig(notebook_path=str(data.get("notebook_path", "")))

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(asdict(config), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
