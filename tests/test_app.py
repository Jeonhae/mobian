from mobian import app


def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app.config_dir() == tmp_path / "mobian"


def test_default_notebook_path_is_under_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_documents_dir", lambda: tmp_path)
    assert app.default_notebook_path() == tmp_path / "mobian" / "生词本.tsv"
