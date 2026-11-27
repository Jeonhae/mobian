import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    notebook_path: str = ""


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _read_raw(self) -> dict[str, object] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def load(self) -> AppConfig:
        data = self._read_raw()
        if data is None:
            return AppConfig()
        return AppConfig(notebook_path=str(data.get("notebook_path", "")))

    def save(self, config: AppConfig) -> None:
        data = self._read_raw() or {}
        data.update(asdict(config))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
