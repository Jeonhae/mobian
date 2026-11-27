import logging
import os
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication, QMessageBox

from mobian.core.dictionary import DictionaryRegistry
from mobian.infra.config_store import ConfigStore
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    WindowsCredentialBackend,
    clean_legacy_model_data,
    detect_legacy_model_data,
)
from mobian.infra.timing import configure_timing_log, log_timing
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.unihan import UnihanDictionary
from mobian.infra.windows_ink import LocalRecognizerUnavailable, WindowsInkRecognizer
from mobian.services.lookup_service import DICTIONARY_UNAVAILABLE_WARNING, LookupService
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import SettingsService
from mobian.ui.main_window import MainWindow

CHINESE_DICTIONARY_RESOURCE = "data/chinese_dictionary.json.gz"
CHINESE_DICTIONARY_SOURCE = "汉语拼音辞典"
UNIHAN_UNAVAILABLE_WARNING = "Unihan 字库不可用"
CHINESE_DICTIONARY_UNAVAILABLE_WARNING = "汉语拼音辞典不可用"

_LOGGER = logging.getLogger("mobian.app")


def config_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "mobian"
    return Path.home() / ".config" / "mobian"


def _documents_dir() -> Path:
    location = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation
    )
    return Path(location) if location else Path.home() / "Documents"


def default_notebook_path() -> Path:
    return _documents_dir() / "mobian" / "生词本.tsv"


def _make_legacy_cleaner() -> LegacyCredentialCleaner:
    return LegacyCredentialCleaner(WindowsCredentialBackend())


def _startup_legacy_warnings(config_path: Path) -> list[str]:
    if os.environ.get("MOBIAN_SMOKE_TEST") == "1":
        return []
    cleaner = _make_legacy_cleaner()
    data = detect_legacy_model_data(config_path, cleaner)
    if not data.found:
        return []
    answer = QMessageBox.question(
        None,
        "清理旧模型数据",
        "检测到旧的大模型配置或 API Key，是否立即删除？删除后不可恢复。",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return []
    result = clean_legacy_model_data(config_path, cleaner, data)
    return list(result.warnings)


def _load_dictionary(dictionary: UnihanDictionary) -> UnihanDictionary | None:
    try:
        dictionary.ensure_loaded()
    except Exception:
        _LOGGER.warning("本地字库加载失败，已跳过", exc_info=True)
        return None
    return dictionary


def main(argv: Sequence[str] | None = None) -> int:
    qt_app = QApplication(list(argv) if argv is not None else [])
    qt_app.setApplicationName("mobian")
    try:
        log_timing("app_start", 0, log=str(configure_timing_log()))
    except Exception:
        pass

    config_path = config_dir() / "config.json"
    try:
        legacy_warnings = _startup_legacy_warnings(config_path)
    except Exception:
        _LOGGER.warning("旧模型数据清理检查失败，已跳过", exc_info=True)
        legacy_warnings = []

    settings_service = SettingsService(
        ConfigStore(config_path),
        default_notebook_path=str(default_notebook_path()),
    )
    settings = settings_service.load()
    notebook_service = NotebookService(TSVRepository(Path(settings.notebook_path)))
    try:
        local_recognizer = WindowsInkRecognizer()
    except LocalRecognizerUnavailable:
        local_recognizer = None
    unihan = _load_dictionary(UnihanDictionary())
    chinese = _load_dictionary(
        UnihanDictionary(
            resource_name=CHINESE_DICTIONARY_RESOURCE,
            definition_language="zh",
            source_name=CHINESE_DICTIONARY_SOURCE,
        )
    )
    dictionary_warnings: list[str] = []
    dictionary: DictionaryRegistry | None
    if unihan is not None and chinese is not None:
        dictionary = DictionaryRegistry(unihan, [chinese])
    elif unihan is not None:
        dictionary = DictionaryRegistry(unihan)
        dictionary_warnings.append(CHINESE_DICTIONARY_UNAVAILABLE_WARNING)
    elif chinese is not None:
        dictionary = DictionaryRegistry(chinese)
        dictionary_warnings.append(UNIHAN_UNAVAILABLE_WARNING)
    else:
        dictionary = None
    lookup_service = LookupService(
        local_lookup=notebook_service.find_complete_row,
        local_recognizer=local_recognizer,
        dictionary=dictionary,
    )
    window = MainWindow(
        settings_service,
        lookup_service,
        notebook_service,
        local_recognizer=local_recognizer,
        dictionary=dictionary,
    )
    warnings: list[str] = list(legacy_warnings)
    if local_recognizer is None:
        warnings.append(
            "Windows 手写识别不可用，单字和多字本地识别均不可用；可手动输入"
        )
    warnings.extend(dictionary_warnings)
    if dictionary is None:
        warnings.append(DICTIONARY_UNAVAILABLE_WARNING)
    if warnings:
        window.statusBar().showMessage("；".join(warnings))
    window.show()

    if os.environ.get("MOBIAN_SMOKE_TEST") == "1":
        qt_app.processEvents()
        return 0
    return qt_app.exec()
