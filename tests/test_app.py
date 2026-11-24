from pathlib import Path

from mobian import app
from mobian.infra.unihan import UnihanDataError, UnihanDictionary
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.services.settings_service import Settings


def _install_fakes(monkeypatch, captured):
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

        def is_configured(self):
            return True

        def load(self):
            return Settings("https://x/v1", "m", "sk", "C:/nb.tsv")

    class FakeNotebookService:
        def __init__(self, repo):
            captured["notebook"] = self

        def find_complete_row(self, char):
            return None

    class FakeRecognizer:
        pass

    class FakeDictionary:
        def __init__(self, *args, **kwargs):
            captured["dictionary"] = self

        def ensure_loaded(self):
            captured["dictionary_loaded"] = True

    class FakeLookupService:
        def __init__(
            self,
            client,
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
    monkeypatch.setattr(app, "SettingsService", FakeSettingsService)
    monkeypatch.setattr(app, "ConfigStore", lambda *a, **k: object())
    monkeypatch.setattr(app, "SecretStore", lambda *a, **k: object())
    monkeypatch.setattr(app, "LLMConfig", lambda *a, **k: object())
    monkeypatch.setattr(app, "LLMClient", lambda *a, **k: object())
    monkeypatch.setattr(app, "LookupService", FakeLookupService)
    monkeypatch.setattr(app, "UnihanDictionary", FakeDictionary)
    monkeypatch.setattr(app, "WindowsInkRecognizer", FakeRecognizer)
    monkeypatch.setattr(app, "NotebookService", FakeNotebookService)
    monkeypatch.setattr(app, "TSVRepository", lambda *a, **k: object())
    monkeypatch.setattr(app, "MainWindow", FakeWindow)
    monkeypatch.setattr(app, "default_notebook_path", lambda: Path("C:/nb.tsv"))
    monkeypatch.setattr(app, "configure_timing_log", lambda: "log")
    monkeypatch.setattr(app, "log_timing", lambda *a, **k: None)
    monkeypatch.setenv("MOBIAN_SMOKE_TEST", "1")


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
        is captured["dictionary"]
    )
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
            raise UnihanDataError("bad data")

    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    assert captured["lookup"].dictionary is None
    assert captured["window"].dictionary is None
    assert "权威字库不可用" in captured["message"]


def test_main_tolerates_missing_unihan_data(monkeypatch, tmp_path):
    captured = {}
    _install_fakes(monkeypatch, captured)
    missing = tmp_path / "missing.json.gz"
    monkeypatch.setattr(
        app, "UnihanDictionary", lambda: UnihanDictionary(data_path=missing)
    )

    assert app.main([]) == 0
    assert not missing.exists()
    assert captured["lookup"].dictionary is None
    assert captured["window"].dictionary is None
    assert "权威字库不可用" in captured["message"]


def test_main_combines_startup_warnings(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    class UnavailableRecognizer:
        def __init__(self):
            raise LocalRecognizerUnavailable("未安装中文手写语言包")

    class BrokenDictionary:
        def __init__(self, *args, **kwargs):
            raise UnihanDataError("bad data")

    monkeypatch.setattr(app, "WindowsInkRecognizer", UnavailableRecognizer)
    monkeypatch.setattr(app, "UnihanDictionary", BrokenDictionary)

    assert app.main([]) == 0
    message = captured["message"]
    assert "Windows 手写识别不可用" in message
    assert "权威字库不可用" in message


def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app.config_dir() == tmp_path / "mobian"


def test_default_notebook_path_is_under_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_documents_dir", lambda: tmp_path)
    assert app.default_notebook_path() == tmp_path / "mobian" / "生词本.tsv"
