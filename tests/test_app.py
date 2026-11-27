import json
from enum import IntFlag
from pathlib import Path

from mobian import app
from mobian.infra.unihan import UnihanDataError
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.services.settings_service import Settings


class FakeMessageBox:
    class StandardButton(IntFlag):
        Yes = 1
        No = 2

    def __init__(self, captured):
        self.captured = captured

    def question(self, parent, title, text, buttons, default):
        self.captured.setdefault("prompts", []).append((title, text))
        return self.captured.get("answer", self.StandardButton.No)


class FakeLegacyCleaner:
    def __init__(self, *, has_key=False, fail_delete=False, fail_read=False):
        self.has_key = has_key
        self.fail_delete = fail_delete
        self.fail_read = fail_read
        self.deleted = []

    def has_legacy_api_key(self):
        if self.fail_read:
            raise RuntimeError("credential read failed")
        return self.has_key

    def delete_legacy_api_key(self):
        if self.fail_delete:
            raise RuntimeError("credential delete failed")
        self.deleted.append("mobian")
        self.has_key = False
        return ("mobian",)


def _install_fakes(
    monkeypatch,
    captured,
    *,
    config_path=None,
    legacy_cleaner=None,
    smoke=True,
):
    class FakeQApplication:
        def __init__(self, argv):
            pass

        def setApplicationName(self, name):
            pass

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

    class FakeWindow:
        def __init__(
            self,
            settings_service,
            lookup_service,
            notebook_service,
            *,
            local_recognizer=None,
            dictionary=None,
        ):
            self.local_recognizer = local_recognizer
            self.dictionary = dictionary
            captured["window"] = self

        def show(self):
            pass

        def statusBar(self):
            return self

        def showMessage(self, message):
            captured["message"] = message

    monkeypatch.setattr(app, "QApplication", FakeQApplication)
    monkeypatch.setattr(app, "QMessageBox", FakeMessageBox(captured))
    monkeypatch.setattr(app, "SettingsService", FakeSettingsService)
    monkeypatch.setattr(app, "ConfigStore", lambda *a, **k: object())
    monkeypatch.setattr(app, "LookupService", FakeLookupService)
    monkeypatch.setattr(app, "DictionaryRegistry", FakeRegistry)
    monkeypatch.setattr(app, "UnihanDictionary", FakeDictionary)
    monkeypatch.setattr(app, "WindowsInkRecognizer", FakeRecognizer)
    monkeypatch.setattr(app, "NotebookService", FakeNotebookService)
    monkeypatch.setattr(app, "TSVRepository", lambda *a, **k: object())
    monkeypatch.setattr(app, "MainWindow", FakeWindow)
    monkeypatch.setattr(app, "default_notebook_path", lambda: Path("C:/nb.tsv"))
    monkeypatch.setattr(app, "configure_timing_log", lambda: "log")
    monkeypatch.setattr(app, "log_timing", lambda *a, **k: None)
    if config_path is not None:
        monkeypatch.setattr(app, "config_dir", lambda: config_path.parent)
    if legacy_cleaner is not None:
        monkeypatch.setattr(app, "_make_legacy_cleaner", lambda: legacy_cleaner)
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
            raise LocalRecognizerUnavailable("未安装中文手写语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    captured.clear()
    assert app.main([]) == 0
    assert captured["lookup"].local_recognizer is None
    assert captured["window"].local_recognizer is None
    assert "不可用" in captured["message"]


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
    assert "汉语拼音辞典不可用" in captured["message"]
    assert "权威字库不可用" not in captured["message"]


def test_main_combines_startup_warnings(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("未安装中文手写语言包")

    class BrokenDictionary:
        def __init__(self, *args, **kwargs):
            pass

        def ensure_loaded(self):
            raise UnihanDataError("bad data")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    message = captured["message"]
    assert "Windows 手写识别不可用" in message
    assert "单字和多字本地识别均不可用" in message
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


def test_app_warns_when_windows_ink_unavailable_without_model(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("未安装中文手写语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)

    assert app.main([]) == 0
    message = captured["message"]
    assert "Windows 手写识别不可用" in message
    assert "单字和多字本地识别均不可用" in message
    assert "手动输入" in message
    assert "配置模型" not in message


def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app.config_dir() == tmp_path / "mobian"


def test_default_notebook_path_is_under_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_documents_dir", lambda: tmp_path)
    assert app.default_notebook_path() == tmp_path / "mobian" / "生词本.tsv"


def test_app_does_not_prompt_without_legacy_data(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text('{"notebook_path":"n"}', encoding="utf-8")
    cleaner = FakeLegacyCleaner()
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        legacy_cleaner=cleaner,
        smoke=False,
    )

    assert app.main([]) == 0
    assert "prompts" not in captured
    assert cleaner.deleted == []


def test_app_prompts_and_cleans_legacy_data_on_yes(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","notebook_path":"n"}', encoding="utf-8"
    )
    cleaner = FakeLegacyCleaner(has_key=True)
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        legacy_cleaner=cleaner,
        smoke=False,
    )
    captured["answer"] = FakeMessageBox.StandardButton.Yes

    assert app.main([]) == 0
    assert len(captured["prompts"]) == 1
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "notebook_path": "n"
    }
    assert cleaner.deleted == ["mobian"]
    assert cleaner.has_key is False


def test_app_declines_legacy_cleanup_and_prompts_again(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","notebook_path":"n"}', encoding="utf-8"
    )
    cleaner = FakeLegacyCleaner(has_key=True)
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        legacy_cleaner=cleaner,
        smoke=False,
    )
    captured["answer"] = FakeMessageBox.StandardButton.No

    assert app.main([]) == 0
    assert app.main([]) == 0

    assert len(captured["prompts"]) == 2
    assert json.loads(config_path.read_text(encoding="utf-8"))["base_url"] == "u"
    assert cleaner.deleted == []
    assert cleaner.has_key is True


def test_app_smoke_skips_legacy_prompt(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","notebook_path":"n"}', encoding="utf-8"
    )
    cleaner = FakeLegacyCleaner(has_key=True, fail_read=True)
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        legacy_cleaner=cleaner,
        smoke=True,
    )

    assert app.main([]) == 0
    assert "prompts" not in captured
    assert json.loads(config_path.read_text(encoding="utf-8"))["base_url"] == "u"
    assert cleaner.deleted == []


def test_app_legacy_cleanup_failure_warns_and_continues(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","notebook_path":"n"}', encoding="utf-8"
    )
    cleaner = FakeLegacyCleaner(has_key=True, fail_delete=True)
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        legacy_cleaner=cleaner,
        smoke=False,
    )
    captured["answer"] = FakeMessageBox.StandardButton.Yes

    assert app.main([]) == 0
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "notebook_path": "n"
    }
    assert "密钥清理失败" in captured["message"]
