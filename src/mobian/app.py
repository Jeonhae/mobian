import ctypes
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication

from mobian.core.dictionary import DictionaryRegistry
from mobian.infra.config_store import ConfigStore
from mobian.infra.timing import configure_timing_log, log_timing
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.unihan import UnihanDictionary
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
    WindowsInkRecognizer,
)
from mobian.infra.word_dictionary import WordDictionary
from mobian.services.lookup_service import DICTIONARY_UNAVAILABLE_WARNING, LookupService
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import SettingsService
from mobian.ui.icons import load_app_icon
from mobian.ui.main_window import (
    HANDWRITING_MISSING_WARNING,
    WINDOWS_INK_UNAVAILABLE_WARNING,
    MainWindow,
)

APP_USER_MODEL_ID = "mobian"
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


def _set_windows_app_user_model_id(app_id: str) -> int:
    setter = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes = [ctypes.c_wchar_p]
    setter.restype = ctypes.c_long
    return setter(app_id)


def set_app_user_model_id(app_id: str = APP_USER_MODEL_ID) -> None:
    if sys.platform != "win32":
        return
    try:
        result = _set_windows_app_user_model_id(app_id)
    except Exception:
        _LOGGER.debug("设置 AppUserModelID 失败", exc_info=True)
        return
    if result != 0:
        _LOGGER.debug("设置 AppUserModelID 返回 HRESULT %s", result)


def _documents_dir() -> Path:
    location = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation
    )
    return Path(location) if location else Path.home() / "Documents"


def default_notebook_path() -> Path:
    return _documents_dir() / "mobian" / "生词本.tsv"


def _load_dictionary(dictionary: UnihanDictionary) -> UnihanDictionary | None:
    try:
        dictionary.ensure_loaded()
    except Exception:
        _LOGGER.warning("本地字库加载失败，已跳过", exc_info=True)
        return None
    return dictionary


def main(argv: Sequence[str] | None = None) -> int:
    set_app_user_model_id()
    qt_app = QApplication(list(argv) if argv is not None else [])
    qt_app.setApplicationName(APP_USER_MODEL_ID)
    app_icon = load_app_icon()
    qt_app.setWindowIcon(app_icon)
    try:
        log_timing("app_start", 0, log=str(configure_timing_log()))
    except Exception:
        pass

    config_path = config_dir() / "config.json"

    settings_service = SettingsService(
        ConfigStore(config_path),
        default_notebook_path=str(default_notebook_path()),
    )
    settings = settings_service.load()
    notebook_service = NotebookService(TSVRepository(Path(settings.notebook_path)))
    handwriting_missing = False
    handwriting_unavailable = False
    # ChineseHandwritingUnavailable subclasses LocalRecognizerUnavailable;
    # catch the specific case first.
    try:
        local_recognizer = WindowsInkRecognizer()
    except ChineseHandwritingUnavailable:
        local_recognizer = None
        handwriting_missing = True
        handwriting_unavailable = True
    except LocalRecognizerUnavailable:
        local_recognizer = None
        handwriting_unavailable = True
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
    if dictionary is None:
        dictionary_warnings.append(DICTIONARY_UNAVAILABLE_WARNING)
    lookup_service = LookupService(
        local_lookup=notebook_service.find_complete_row,
        local_recognizer=local_recognizer,
        dictionary=dictionary,
    )
    word_dictionary = WordDictionary()
    window = MainWindow(
        settings_service,
        lookup_service,
        notebook_service,
        local_recognizer=local_recognizer,
        local_recognizer_factory=WindowsInkRecognizer,
        handwriting_missing=handwriting_missing,
        handwriting_unavailable=handwriting_unavailable,
        dictionary=dictionary,
        word_dictionary=word_dictionary,
        dictionary_warnings=dictionary_warnings,
    )
    window.setWindowIcon(app_icon)
    warnings: list[str] = []
    if handwriting_missing:
        warnings.append(HANDWRITING_MISSING_WARNING)
    elif handwriting_unavailable:
        warnings.append(WINDOWS_INK_UNAVAILABLE_WARNING)
    warnings.extend(dictionary_warnings)
    if warnings:
        window.statusBar().showMessage("；".join(warnings))
    window.show()

    if os.environ.get("MOBIAN_SMOKE_TEST") == "1":
        qt_app.processEvents()
        return 0
    if handwriting_missing:
        QTimer.singleShot(0, window.show_handwriting_setup)
    return qt_app.exec()
