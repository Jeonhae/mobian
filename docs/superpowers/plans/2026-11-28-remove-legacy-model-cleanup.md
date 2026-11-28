# Remove Legacy Model Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the obsolete startup detection, prompt, and cleanup of legacy model configuration and Windows credentials.

**Architecture:** Delete the `legacy_cleanup` module and all startup wiring. Keep `ConfigStore` unchanged so legacy fields remain ignored on load and preserved on save. Update tests and README to reflect that the app no longer inspects or removes legacy data.

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy, PyInstaller

---

## File Structure

```text
Delete:
  src/mobian/infra/legacy_cleanup.py
  tests/infra/test_legacy_cleanup.py

Modify:
  src/mobian/app.py
  tests/test_app.py
  tests/integration/test_end_to_end.py
  tests/services/test_settings_service.py
  README.md

Unchanged:
  src/mobian/infra/config_store.py
  src/mobian/services/settings_service.py
```

## Task 1: Remove Startup Cleanup and Add Regression Test

**Files:**
- Modify: `src/mobian/app.py:7-16`, `:52-73`, `:94-98`, `:142`
- Test: `tests/test_app.py:11-41`, `:44-58`, `:136-157`, `:360-469`

- [ ] **Step 1: Write the failing startup regression test**

Add this test near the other `app.main` startup tests in `tests/test_app.py`:

```python
def test_app_with_legacy_config_does_not_prompt_or_clean(monkeypatch, tmp_path):
    captured = {}
    config_path = tmp_path / "config.json"
    config_path.write_text(
        '{"base_url":"u","model":"m","notebook_path":"n"}',
        encoding="utf-8",
    )
    _install_fakes(
        monkeypatch,
        captured,
        config_path=config_path,
        smoke=False,
    )

    assert app.main([]) == 0
    assert not hasattr(app, "_make_legacy_cleaner")
    assert not hasattr(app, "_startup_legacy_warnings")
    assert "prompts" not in captured
```

- [ ] **Step 2: Run the test and confirm it fails**

Run:

```powershell
uv run pytest tests/test_app.py::test_app_with_legacy_config_does_not_prompt_or_clean -q
```

Expected: FAIL because `_make_legacy_cleaner` and `_startup_legacy_warnings` still exist.

- [ ] **Step 3: Remove the startup cleanup from `app.py`**

Change the Qt import:

```python
from PySide6.QtWidgets import QApplication
```

Delete these imports:

```python
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    WindowsCredentialBackend,
    clean_legacy_model_data,
    detect_legacy_model_data,
)
```

Delete `_make_legacy_cleaner()` and `_startup_legacy_warnings()` entirely:

```python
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
```

Delete the startup call:

```python
    try:
        legacy_warnings = _startup_legacy_warnings(config_path)
    except Exception:
        _LOGGER.warning("旧模型数据清理检查失败，已跳过", exc_info=True)
        legacy_warnings = []
```

Replace the warning initialization:

```python
    warnings: list[str] = list(legacy_warnings)
```

with:

```python
    warnings: list[str] = []
```

- [ ] **Step 4: Remove obsolete test scaffolding and cleanup tests**

In `tests/test_app.py`:

- Delete `import json` and `from enum import IntFlag` if they become unused.
- Delete `FakeMessageBox` and `FakeLegacyCleaner`.
- Change the helper signature to:

```python
def _install_fakes(
    monkeypatch,
    captured,
    *,
    config_path=None,
    smoke=True,
):
```

- Delete the `QMessageBox` monkeypatch:

```python
    monkeypatch.setattr(app, "QMessageBox", FakeMessageBox(captured))
```

- Delete the legacy cleaner patch:

```python
    if legacy_cleaner is not None:
        monkeypatch.setattr(app, "_make_legacy_cleaner", lambda: legacy_cleaner)
```

- Delete these tests:
  - `test_app_does_not_prompt_without_legacy_data`
  - `test_app_prompts_and_cleans_legacy_data_on_yes`
  - `test_app_declines_legacy_cleanup_and_prompts_again`
  - `test_app_smoke_skips_legacy_prompt`
  - `test_app_legacy_cleanup_failure_warns_and_continues`

- [ ] **Step 5: Run the app tests**

Run:

```powershell
uv run pytest tests/test_app.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/app.py tests/test_app.py
git commit -m "refactor: remove legacy startup cleanup"
```

## Task 2: Delete the Cleanup Module and Dependent Tests

**Files:**
- Delete: `src/mobian/infra/legacy_cleanup.py`
- Delete: `tests/infra/test_legacy_cleanup.py`
- Modify: `tests/services/test_settings_service.py:1-18`, `:63-90`
- Modify: `tests/integration/test_end_to_end.py:14-18`, `:73-83`, `:468-511`

- [ ] **Step 1: Replace the cleanup-dependent settings test**

In `tests/services/test_settings_service.py`, remove the `legacy_cleanup` import and `NoCredentials` class:

```python
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    detect_legacy_model_data,
)
```

```python
class NoCredentials:
    def username(self, target):
        return None

    def delete(self, target):
        raise AssertionError("should not delete")
```

Replace `test_save_preserves_legacy_fields_until_cleanup_confirmed` with:

```python
def test_save_preserves_legacy_and_unknown_fields(tmp_path: Path):
    path = tmp_path / "config.json"
    legacy = {
        "base_url": "https://x/v1",
        "model": "m",
        "api_key": "sk",
        "api-key": "sk2",
        "notebook_path": "C:/old.tsv",
        "unknown": {"keep": True},
    }
    path.write_text(json.dumps(legacy), encoding="utf-8")
    service, _ = make_service(tmp_path)

    service.save(Settings("C:/new.tsv"))

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {
        "base_url": "https://x/v1",
        "model": "m",
        "api_key": "sk",
        "api-key": "sk2",
        "notebook_path": "C:/new.tsv",
        "unknown": {"keep": True},
    }
```

- [ ] **Step 2: Remove cleanup integration coverage**

In `tests/integration/test_end_to_end.py`:

- Delete the legacy cleanup imports:

```python
from mobian.infra.legacy_cleanup import (
    LegacyCredentialCleaner,
    clean_legacy_model_data,
    detect_legacy_model_data,
)
```

- Delete `FakeCredentialBackend`.
- Delete `test_legacy_cleanup_removes_config_and_key` and `test_legacy_cleanup_is_noop_when_nothing_exists`.

- [ ] **Step 3: Delete the module and its unit test file**

Run:

```powershell
Remove-Item -LiteralPath "src/mobian/infra/legacy_cleanup.py"
Remove-Item -LiteralPath "tests/infra/test_legacy_cleanup.py"
```

- [ ] **Step 4: Verify no references remain**

Run:

```powershell
rg "legacy_cleanup|LegacyCredentialCleaner|_startup_legacy_warnings|FakeCredentialBackend|detect_legacy_model_data|clean_legacy_model_data" src tests
```

Expected: no output.

- [ ] **Step 5: Run focused tests**

Run:

```powershell
uv run pytest tests/services/test_settings_service.py tests/integration/test_end_to_end.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/infra/legacy_cleanup.py tests/infra/test_legacy_cleanup.py tests/services/test_settings_service.py tests/integration/test_end_to_end.py
git commit -m "refactor: delete legacy model cleanup module"
```

## Task 3: Update README and Run Full Gates

**Files:**
- Modify: `README.md:12-21`

- [ ] **Step 1: Replace the cleanup documentation**

Replace the configuration block:

```markdown
设置页只保留生词本路径（默认在系统“文档/mobian/生词本.tsv”），没有 Base URL、模型名、API Key 或连接测试。旧版本留下的模型配置不会影响启动。

首次启动时，如果检测到旧版 `config.json` 中的 `base_url`/`model` 字段，或 Windows 凭据管理器中的 `mobian`/`api-key@mobian` 旧凭据，程序会询问是否删除。确认后：

- 只从 `config.json` 删除 `base_url`/`model`，保留生词本路径和其他未知字段，并原子写回。
- 只删除用户名为 `api-key` 的旧凭据；不读取、不记录 Key 值，也不动其他应用或用户的凭据。
- 取消后保留旧数据并继续启动，下次启动会再次询问。
- 清理失败只显示 warning，不阻塞启动。
```

with:

```markdown
设置页只保留生词本路径（默认在系统“文档/mobian/生词本.tsv”），没有 Base URL、模型名、API Key 或连接测试。旧版本留下的模型字段会被忽略，不会影响启动；程序不会在启动时检测、读取或清理旧模型配置和旧 API Key。
```

- [ ] **Step 2: Run all quality gates**

Run:

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all tests pass; ruff and mypy report no issues.

- [ ] **Step 3: Build and smoke the exe**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Then create a temporary config with legacy fields and run the packaged app in smoke mode:

```powershell
$smoke = Join-Path $env:TEMP ("mobian-legacy-smoke-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path (Join-Path $smoke "mobian") | Out-Null
$json = '{"base_url":"https://old.example/v1","model":"old-model","notebook_path":"nb.tsv"}'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText(
    (Join-Path $smoke "mobian/config.json"), $json, $utf8NoBom
)
$oldAppData = $env:APPDATA
$oldSmoke = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
$env:APPDATA = $oldAppData
$env:MOBIAN_SMOKE_TEST = $oldSmoke
```

Expected: `smoke_exit=0`, `dist/mobian/mobian.exe` exists. The smoke proves the app starts with legacy config; dialog absence is proven by the regression test, not by headless smoke.

Remove generated spec file if present:

```powershell
Remove-Item -LiteralPath "mobian.spec" -ErrorAction SilentlyContinue
```

- [ ] **Step 4: Commit README**

```powershell
git add README.md
git commit -m "docs: remove legacy model cleanup instructions"
```

## Workflow Follow-up

- Archive `remove-legacy-model-cleanup` after review.
- Confirm `openspec validate --strict` passes before archive.
