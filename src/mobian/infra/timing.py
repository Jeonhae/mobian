import logging
import os
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOGGER = logging.getLogger("mobian.timing")
_LOCK = threading.Lock()
_CONFIGURED = False


def timing_log_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".config"
    return base / "mobian" / "logs" / "timing.log"


def configure_timing_log(path: Path | None = None, *, force: bool = False) -> Path:
    global _CONFIGURED
    target = path or timing_log_path()
    with _LOCK:
        if _CONFIGURED and not force and path is None:
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            target, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(threadName)s] %(message)s"))
        _LOGGER.handlers.clear()
        _LOGGER.addHandler(handler)
        _LOGGER.setLevel(logging.INFO)
        _LOGGER.propagate = False
        _CONFIGURED = True
    return target


def disable_timing_log() -> None:
    global _CONFIGURED
    with _LOCK:
        for handler in list(_LOGGER.handlers):
            handler.close()
        _LOGGER.handlers.clear()
        _CONFIGURED = False


def log_timing(stage: str, elapsed_ms: float, **fields: object) -> None:
    if not _CONFIGURED:
        return
    details = " ".join(f"{key}={value}" for key, value in fields.items())
    suffix = f" {details}" if details else ""
    try:
        _LOGGER.info("stage=%s elapsed_ms=%.1f%s", stage, elapsed_ms, suffix)
    except Exception:
        pass
