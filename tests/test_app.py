import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from mobian import app
from mobian.infra.unihan import UnihanDataError
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
)
from mobian.services.settings_service import Settings


def _install_fakes(
    monkeypatch,
    captured,
    *,
    config_path=None,
    smoke=True,
    use_real_settings=False,
):
    class FakeQApplication:
        def __init__(self, argv):
            captured.setdefault("events", []).append("app")

        def setApplicationName(self, name):
            pass

        def setWindowIcon(self, icon):
            captured["app_icon"] = icon

        def processEvents(self):
            pass

        def exec(self):
            return 0

    class FakeSettingsService:
        def __init__(self, *args, **kwargs):
            pass

        def load(self):
            return Settings("C:/nb.tsv")

    class FakeNotebookService:
        def __init__(self, repo):
            captured["notebook"] = self

        def find_complete_row(self, char):
            return None

    class FakeRecognizer:
        pass

    class FakeDictionary:
        def __init__(
            self, *args, resource_name=None, definition_language=None, **kwargs
        ):
            self.resource_name = resource_name
            self.definition_language = definition_language
            self.source_name = kwargs.get("source_name")
            captured.setdefault("dictionaries", []).append(self)

        def ensure_loaded(self):
            captured["dictionary_loaded"] = True

    class FakeRegistry:
        def __init__(self, primary, secondaries=()):
            self.primary = primary
            self.secondaries = tuple(secondaries)
            captured["registry"] = self

    class FakeLookupService:
        def __init__(
            self,
            *,
            local_lookup=None,
            local_recognizer=None,
            dictionary=None,
        ):
            self.local_lookup = local_lookup
            self.local_recognizer = local_recognizer
            self.dictionary = dictionary
            captured["lookup"] = self

    class FakeWordDictionary:
        def __init__(self):
            captured["word_dictionary"] = self

        def ensure_loaded(self):
            captured["word_dictionary_loaded"] = True

    class FakeWindow:
        def __init__(
            self,
            settings_service,
            lookup_service,
            notebook_service,
            *,
            local_recognizer=None,
            local_recognizer_factory=None,
            handwriting_missing=False,
            handwriting_unavailable=False,
            dictionary=None,
            word_dictionary=None,
            dictionary_warnings=None,
        ):
            self.local_recognizer = local_recognizer
            self.local_recognizer_factory = local_recognizer_factory
            self.handwriting_missing = handwriting_missing
            self.handwriting_unavailable = handwriting_unavailable
            self.dictionary = dictionary
            self.word_dictionary = word_dictionary
            self.dictionary_warnings = dictionary_warnings or []
            captured["window"] = self
            captured.setdefault("events", []).append("window")

        def show(self):
            pass

        def show_handwriting_setup(self):
            captured.setdefault("events", []).append("handwriting_setup")

        def setWindowIcon(self, icon):
            captured["window_icon"] = icon

        def statusBar(self):
            return self

        def showMessage(self, message):
            captured["message"] = message

    monkeypatch.setattr(app, "QApplication", FakeQApplication)
    if not use_real_settings:
        monkeypatch.setattr(app, "SettingsService", FakeSettingsService)
        monkeypatch.setattr(app, "ConfigStore", lambda *a, **k: object())
    monkeypatch.setattr(app, "LookupService", FakeLookupService)
    monkeypatch.setattr(app, "DictionaryRegistry", FakeRegistry)
    monkeypatch.setattr(app, "UnihanDictionary", FakeDictionary)
    monkeypatch.setattr(app, "WordDictionary", FakeWordDictionary)
    monkeypatch.setattr(app, "WindowsInkRecognizer", FakeRecognizer)
    monkeypatch.setattr(app, "NotebookService", FakeNotebookService)
    monkeypatch.setattr(app, "TSVRepository", lambda *a, **k: object())
    monkeypatch.setattr(app, "MainWindow", FakeWindow)
    monkeypatch.setattr(app, "default_notebook_path", lambda: Path("C:/nb.tsv"))
    monkeypatch.setattr(app, "configure_timing_log", lambda: "log")
    monkeypatch.setattr(app, "log_timing", lambda *a, **k: None)
    monkeypatch.setattr(app, "load_app_icon", lambda: object())
    monkeypatch.setattr(
        app,
        "set_app_user_model_id",
        lambda: captured.setdefault("events", []).append("aumid"),
    )
    if config_path is not None:
        monkeypatch.setattr(app, "config_dir", lambda: config_path.parent)
    if smoke:
        monkeypatch.setenv("MOBIAN_SMOKE_TEST", "1")
    else:
        monkeypatch.delenv("MOBIAN_SMOKE_TEST", raising=False)


def test_main_injects_local_lookup(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert captured["lookup"].local_lookup == captured["notebook"].find_complete_row
    assert (
        captured["lookup"].local_recognizer
        is captured["window"].local_recognizer
        is not None
    )
    assert (
        captured["lookup"].dictionary
        is captured["window"].dictionary
        is captured["registry"]
    )
    unihan, chinese = captured["dictionaries"]
    assert unihan.resource_name is None
    assert unihan.definition_language is None
    assert unihan.source_name is None
    assert chinese.resource_name == app.CHINESE_DICTIONARY_RESOURCE
    assert chinese.definition_language == "zh"
    assert chinese.source_name == app.CHINESE_DICTIONARY_SOURCE
    assert captured["registry"].primary is unihan
    assert captured["registry"].secondaries == (chinese,)
    assert captured["dictionary_loaded"] is True
    assert "message" not in captured

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("Windows Ink 不可用")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    captured.clear()
    assert app.main([]) == 0
    assert captured["lookup"].local_recognizer is None
    assert captured["window"].local_recognizer is None
    assert "不可用" in captured["message"]
    assert captured["window"].handwriting_missing is False
    assert captured["window"].handwriting_unavailable is True


def test_main_injects_shared_word_dictionary(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert captured["window"].word_dictionary is captured["word_dictionary"]
    assert "word_dictionary_loaded" not in captured


def test_main_does_not_eager_load_word_dictionary(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class MissingWordDictionary:
        def __init__(self):
            captured["word_dictionary"] = self

        def ensure_loaded(self):
            raise AssertionError("词语数据必须在首次查询时才加载")

    monkeypatch.setattr(app, "WordDictionary", MissingWordDictionary)

    assert app.main([]) == 0
    assert captured["window"].word_dictionary is captured["word_dictionary"]
    assert "message" not in captured


def test_main_tolerates_unihan_data_error(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class BrokenDictionary:
        def __init__(self, *args, **kwargs):
            pass

        def ensure_loaded(self):
            raise UnihanDataError("bad data")

    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    assert captured["lookup"].dictionary is None
    assert captured["window"].dictionary is None
    assert captured["window"].dictionary_warnings == ["权威字库不可用"]
    assert "权威字库不可用" in captured["message"]


def test_main_tolerates_unexpected_dictionary_error(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class BrokenDictionary:
        def __init__(self, *args, **kwargs):
            pass

        def ensure_loaded(self):
            raise RuntimeError("unexpected loader failure")

    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    assert captured["lookup"].dictionary is None
    assert captured["window"].dictionary is None
    assert captured["window"].dictionary_warnings == ["权威字库不可用"]
    assert "权威字库不可用" in captured["message"]


def test_main_continues_with_chinese_dictionary_when_unihan_missing(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class MissingUnihan:
        def __init__(
            self, *args, resource_name=None, definition_language=None, **kwargs
        ):
            self.resource_name = resource_name
            self.definition_language = definition_language

        def ensure_loaded(self):
            if self.resource_name is None:
                raise UnihanDataError("missing unihan")

    monkeypatch.setattr(app, "UnihanDictionary", MissingUnihan)

    assert app.main([]) == 0
    registry = captured["registry"]
    assert registry.primary.resource_name == app.CHINESE_DICTIONARY_RESOURCE
    assert registry.primary.definition_language == "zh"
    assert registry.secondaries == ()
    assert captured["lookup"].dictionary is registry
    assert captured["window"].dictionary_warnings == ["Unihan 字库不可用"]
    assert "Unihan 字库不可用" in captured["message"]
    assert "权威字库不可用" not in captured["message"]


def test_main_warns_when_chinese_dictionary_missing(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class MissingChinese:
        def __init__(self, *args, resource_name=None, **kwargs):
            self.resource_name = resource_name

        def ensure_loaded(self):
            if self.resource_name is not None:
                raise UnihanDataError("missing chinese dictionary")

    monkeypatch.setattr(app, "UnihanDictionary", MissingChinese)

    assert app.main([]) == 0
    registry = captured["registry"]
    assert registry.primary.resource_name is None
    assert registry.secondaries == ()
    assert captured["window"].dictionary_warnings == ["汉语拼音辞典不可用"]
    assert "汉语拼音辞典不可用" in captured["message"]
    assert "权威字库不可用" not in captured["message"]


def test_main_combines_startup_warnings(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class UnavailableRecognizer:
        def __init__(self):
            raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    class BrokenDictionary:
        def __init__(self, *args, **kwargs):
            pass

        def ensure_loaded(self):
            raise UnihanDataError("bad data")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    message = captured["message"]
    assert "未安装中文手写组件" in message
    assert "Windows Ink 不可用" not in message
    assert "权威字库不可用" in message


def test_app_starts_without_model_configuration(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    message = captured.get("message", "")
    assert "请先在设置中配置模型端点" not in message
    assert "配置模型" not in message
    assert captured["window"].local_recognizer is not None


def test_app_does_not_build_model_infrastructure(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert not hasattr(app, "SecretStore")
    assert not hasattr(app, "LLMClient")


def test_app_with_legacy_config_does_not_prompt_or_clean(monkeypatch, tmp_path):
    captured = {}
    prompts = []
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","api_key":"secret",'
        '"api-key":"secret","notebook_path":"n"}',
        encoding="utf-8",
    )
    before = config_path.read_bytes()

    def record_question(*args, **kwargs):
        prompts.append((args, kwargs))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", record_question)
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        smoke=False,
        use_real_settings=True,
    )

    assert app.main([]) == 0
    assert not hasattr(app, "_make_legacy_cleaner")
    assert not hasattr(app, "_startup_legacy_warnings")
    assert not hasattr(app, "QMessageBox")
    assert prompts == []
    assert config_path.read_bytes() == before


def test_app_warns_when_windows_ink_unavailable_without_model(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("Windows Ink 不可用")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)

    assert app.main([]) == 0
    message = captured["message"]
    assert "Windows Ink 不可用" in message
    assert "请手动输入一个字或词" in message
    assert "未安装中文手写组件" not in message
    assert "配置模型" not in message


def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app.config_dir() == tmp_path / "mobian"


def test_default_notebook_path_is_under_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_documents_dir", lambda: tmp_path)
    assert app.default_notebook_path() == tmp_path / "mobian" / "生词本.tsv"


def test_main_sets_application_and_window_icon(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert captured["app_icon"] is not None
    assert captured["app_icon"] is captured["window_icon"]


def test_main_sets_aumid_before_qapplication_and_window(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert captured["events"] == ["aumid", "app", "window"]


def test_set_app_user_model_id_uses_windows_seam(monkeypatch):
    calls = []
    monkeypatch.setattr(app.sys, "platform", "win32")
    monkeypatch.setattr(
        app,
        "_set_windows_app_user_model_id",
        lambda app_id: calls.append(app_id) or 0,
    )

    app.set_app_user_model_id()

    assert calls == [app.APP_USER_MODEL_ID]


def test_set_app_user_model_id_skips_non_windows(monkeypatch):
    calls = []
    monkeypatch.setattr(app.sys, "platform", "linux")
    monkeypatch.setattr(
        app,
        "_set_windows_app_user_model_id",
        lambda app_id: calls.append(app_id),
    )

    app.set_app_user_model_id()

    assert calls == []


def test_set_app_user_model_id_ignores_failure(monkeypatch):
    monkeypatch.setattr(app.sys, "platform", "win32")

    def fail(_app_id):
        raise OSError("boom")

    monkeypatch.setattr(app, "_set_windows_app_user_model_id", fail)

    app.set_app_user_model_id()


def test_set_app_user_model_id_sets_windows_identity():
    if sys.platform != "win32":
        pytest.skip("Windows only")

    code = (
        "import ctypes\n"
        "from mobian.app import set_app_user_model_id\n"
        "set_app_user_model_id()\n"
        "value = ctypes.c_wchar_p()\n"
        "ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID("
        "ctypes.byref(value))\n"
        "print(value.value)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "mobian"


def test_main_marks_missing_chinese_handwriting(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=False)

    class MissingChineseRecognizer:
        def __init__(self):
            raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", MissingChineseRecognizer)
    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append(callback),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is True
    assert captured["window"].handwriting_unavailable is True
    assert captured["window"].local_recognizer_factory is MissingChineseRecognizer
    assert "中文手写组件" in captured["message"]
    assert "Windows Ink 不可用" not in captured["message"]
    assert len(scheduled) == 1
    assert scheduled[0].__self__ is captured["window"]
    assert scheduled[0].__name__ == "show_handwriting_setup"


def test_main_smoke_skips_handwriting_setup(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=True)

    class MissingChineseRecognizer:
        def __init__(self):
            raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", MissingChineseRecognizer)
    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append(callback),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is True
    assert scheduled == []
    assert "handwriting_setup" not in captured.get("events", [])


def test_main_generic_windows_ink_failure_does_not_schedule(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=False)

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("Windows Ink 不可用")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append((delay, callback)),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is False
    assert captured["window"].handwriting_unavailable is True
    assert scheduled == []


def test_main_available_recognizer_does_not_schedule(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=False)

    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append((delay, callback)),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is False
    assert captured["window"].handwriting_unavailable is False
    assert scheduled == []
