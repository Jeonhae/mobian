# Slim PySide6 Bundle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduce the onedir bundle from about 742 MB to about 143 MB by removing `--collect-all PySide6`, excluding the unused numpy package, and keeping all application behavior and assets intact.

**Architecture:** The build switches from collecting the entire PySide6 package to PyInstaller's default PySide6 hooks, which collect only the imported Qt modules and their plugins. numpy is removed from project dependencies and explicitly excluded from the build. WinRT, dictionary data, icon assets, and existing build hardening remain unchanged.

**Tech Stack:** Python 3.12, PySide6, PyInstaller 6, uv, PowerShell, pytest.

**Design:** `docs/superpowers/specs/2026-12-01-slim-pyside6-bundle-design.md`

**OpenSpec change:** `openspec/changes/slim-pyside6-bundle/` (`skip_specs: true`; no spec delta)

**Spike evidence:** A temporary build without `--collect-all PySide6` and with `--exclude-module numpy` produced 143.4 MB, smoke exit 0, no numpy/WebEngine, 11 assets, 6 data files. This plan reproduces that result in the repository.

**Execution note:** Work in a feature worktree. After each task, tick the matching items in `openspec/changes/slim-pyside6-bundle/tasks.md` and include that file in the task commit.

---

## File Structure

Modify:

- `scripts/build.ps1` — default PySide6 hooks, exclude numpy, keep winrt/data/icon/hardening.
- `pyproject.toml` — remove the unused numpy dependency.
- `uv.lock` — regenerated without numpy.
- `README.md` — update the "构建独立 exe" paragraph.
- `openspec/changes/slim-pyside6-bundle/tasks.md` — tick progress.

No `src/mobian/**` or `tests/**` changes. No new dependencies.

---

## Task 1: Remove the Unused numpy Dependency

**Files:**
- Modify: `pyproject.toml`
- Modify: `uv.lock` (generated)
- Modify: `openspec/changes/slim-pyside6-bundle/tasks.md`

- [ ] **Step 1: Remove numpy from pyproject**

In `pyproject.toml`, delete this line from `[project].dependencies`:

```toml
  "numpy>=1.26,<2",
```

The dependency list should start:

```toml
dependencies = [
  "PySide6>=6.6,<7",
  "Pillow>=10,<12",
  "winrt-runtime>=3.2.1",
```

- [ ] **Step 2: Regenerate the lock and environment**

```powershell
uv lock --offline
uv sync --offline --extra dev
```

Expected: both exit 0; `uv.lock` no longer contains numpy. If `uv lock --offline` fails because the local cache lacks metadata, report BLOCKED instead of hand-editing `uv.lock`.

- [ ] **Step 3: Verify no business references remain**

```powershell
rg -n "numpy" pyproject.toml uv.lock src tests scripts
```

Expected: no matches in `pyproject.toml`, `uv.lock`, `src`, or `tests`; the only match in `scripts` is the intentional `--exclude-module numpy` in `build.ps1`.

- [ ] **Step 4: Run the full test suite without numpy**

```powershell
uv run --no-sync pytest
```

Expected: 502 passed.

- [ ] **Step 5: Commit**

Tick OpenSpec task `1.1` first, then:

```powershell
git add pyproject.toml uv.lock openspec/changes/slim-pyside6-bundle/tasks.md
git commit -m "build: drop unused numpy dependency"
```

---

## Task 2: Slim the PyInstaller Build and Verify the Bundle

**Files:**
- Modify: `scripts/build.ps1`
- Modify: `openspec/changes/slim-pyside6-bundle/tasks.md`

- [ ] **Step 1: Update the build script**

Replace `scripts/build.ps1` with:

```powershell
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    New-Item -ItemType Directory -Force -Path build | Out-Null

    uv sync --frozen --extra dev
    if ($LASTEXITCODE -ne 0) {
        throw "uv sync failed ($LASTEXITCODE)"
    }

    # --collect-data already includes the assets; keep --add-data as an explicit guarantee.
    # The icon and --add-data sources must be absolute: PyInstaller resolves
    # relative paths against --specpath (build/), not the working directory.
    $icon = (Resolve-Path "src/mobian/assets/mobian.ico").Path
    $assets = (Resolve-Path "src/mobian/assets").Path
    uv run pyinstaller --noconfirm --clean --onedir --windowed --name mobian `
        --icon "$icon" `
        --add-data "$assets;mobian/assets" `
        --specpath build `
        --paths src `
        --collect-data mobian `
        --exclude-module numpy `
        --collect-all winrt `
        src/mobian/__main__.py
    if ($LASTEXITCODE -ne 0) {
        throw "pyinstaller failed ($LASTEXITCODE)"
    }
} finally {
    Pop-Location
}
Write-Host "Built dist/mobian/mobian.exe"
```

The only changes from the current script are removing `--collect-all PySide6` and adding `--exclude-module numpy`.

- [ ] **Step 2: Ensure no running exe locks dist**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
```

- [ ] **Step 3: Build**

```powershell
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
```

Expected: `build_exit=0`; log says `Copying icon to EXE` and `Build complete!`.

- [ ] **Step 4: Verify size, content, and plugins**

```powershell
$root = "dist/mobian"
$files = Get-ChildItem $root -Recurse -File
"mb=" + [math]::Round((($files | Measure-Object Length -Sum).Sum) / 1MB, 1)
"numpy=" + (Test-Path "$root\_internal\numpy")
"webengine=" + (Test-Path "$root\_internal\PySide6\Qt6WebEngineCore.dll")
"assets=" + ((Get-ChildItem "$root\_internal\mobian\assets" | Measure-Object).Count)
"data=" + ((Get-ChildItem "$root\_internal\mobian\data" | Measure-Object).Count)
foreach ($p in @(
    "platforms\qwindows.dll",
    "styles\qmodernwindowsstyle.dll",
    "imageformats\qico.dll"
)) {
    "$p=" + (Test-Path "$root\_internal\PySide6\plugins\$p")
}
```

Expected: `mb` around 143 (accept roughly 130–160), `numpy=False`, `webengine=False`, `assets=11`, `data=6`, all three plugin checks `True`.

- [ ] **Step 5: Verify the exe icon**

```powershell
Add-Type -AssemblyName System.Drawing
$icon = [System.Drawing.Icon]::ExtractAssociatedIcon((Resolve-Path "dist\mobian\mobian.exe"))
$bmp = $icon.ToBitmap()
$out = Join-Path $env:TEMP "mobian-slim-icon.png"
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"icon=$out"
```

Open the saved PNG and confirm it is the navy disc + gold ring + gold nib, not the PyInstaller default.

- [ ] **Step 6: Run the packaged smoke**

```powershell
$smoke = Join-Path $env:TEMP ("mobian-slim-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldAppData = $env:APPDATA
$oldSmoke = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
$env:APPDATA = $oldAppData
$env:MOBIAN_SMOKE_TEST = $oldSmoke
"root_spec=" + (Test-Path mobian.spec)
"build_spec=" + (Test-Path build/mobian.spec)
```

Expected: `smoke_exit=0`, `root_spec=False`, `build_spec=True`.

- [ ] **Step 7: Commit**

Tick OpenSpec task `1.2` first, then:

```powershell
git add scripts/build.ps1 openspec/changes/slim-pyside6-bundle/tasks.md
git commit -m "build: slim PySide6 bundle"
```

---

## Review hardening (Task 2)

- QtNetwork/Quick/Qml/Pdf 来自默认 QtGui 插件收集，不是 PySide6 初始化导入；两款设计文档的归因已更正。
- smoke 只证明进程能启动；字库、WinRT、PNG 渲染/结果卡仍依赖 Task 3 的打包手动检查。
- 后续可另开工作：新增 `scripts/verify_build.ps1`（体积/插件/assets/图标）自动校验，并把仅构建期资源（`icon-master.png`、`mobian.ico`）与运行时 assets 分开。

---

## Task 3: Document the New Bundle and Hand Off Manual Verification

**Files:**
- Modify: `README.md`
- Modify: `openspec/changes/slim-pyside6-bundle/tasks.md`

- [ ] **Step 1: Update the README build paragraph**

Replace the paragraph under `## 构建独立 exe` with:

```markdown
输出位于 `dist/mobian/`，整个目录可分发，运行其中的 `mobian.exe`；目标机器不需要安装 Python。构建默认使用 PySide6 的 PyInstaller hooks，只收集实际使用的 QtCore/QtGui/QtWidgets 与必要插件，不再打包 WebEngine 和完整的 QML/3D/Designer/Multimedia/PDF 内容；仍可能保留被 Qt 插件间接依赖的少量模块。也不包含未使用的 numpy；onedir 产物约 143 MB（原约 742 MB）。构建脚本会收集 `src/mobian/data` 下的离线字库、许可证文件和 WinRT 投影模块。
```

- [ ] **Step 2: Verify the documented command and text**

```powershell
rg -n "构建独立 exe|143 MB|PySide6 hooks|numpy|WebEngine" README.md
```

Expected: the paragraph appears once and matches `scripts/build.ps1` (default hooks, no WebEngine, no numpy, onedir).

- [ ] **Step 3: Launch the slim exe for manual verification**

```powershell
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru
"pid=$($p.Id)"
```

Hand the user this checklist and do **not** tick OpenSpec `2.1` until they confirm:

1. 手写单字查询显示单字卡；
2. 手写词语（如“天空”）显示词语卡；
3. 候选面板可切换候选；
4. 词语卡“逐字查看”可用；
5. 收藏/取消收藏可写入/删除生词本；
6. PNG 渲染和结果卡显示正常；
7. 标题栏/任务栏图标正常；
8. 重启应用后收藏仍在（持久化）。

If any check fails, inspect missing Qt plugins with `QT_DEBUG_PLUGINS=1` and add targeted `--hidden-import`/`--collect` for that plugin instead of restoring `--collect-all PySide6`.

- [ ] **Step 4: Tick README task and commit**

Tick OpenSpec task `2.2` only; leave `2.1` unticked until the user confirms.

```powershell
git add README.md openspec/changes/slim-pyside6-bundle/tasks.md
git commit -m "docs: document slim bundle"
```

---

## Task 4: Final Verification

**Files:**
- Modify: `openspec/changes/slim-pyside6-bundle/tasks.md`

- [ ] **Step 1: Run the full quality gate**

```powershell
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
```

Expected: 502 passed; ruff/mypy clean; diff-check clean.

- [ ] **Step 2: Validate OpenSpec**

```powershell
openspec validate --all --strict
```

Expected: 7 specs plus `slim-pyside6-bundle` pass (the change has `skip_specs: true`).

- [ ] **Step 3: Record the final size and smoke result**

Re-run the size and smoke commands from Task 2 if the exe changed; record the exact MB and smoke exit code in the report.

- [ ] **Step 4: Tick `3.1` and commit**

```powershell
git add openspec/changes/slim-pyside6-bundle/tasks.md
git commit -m "docs: mark slim bundle verification"
```

After the user confirms the manual checklist, tick `2.1` in a follow-up commit.

## Workflow Follow-up

- After manual confirmation, tick `2.1`, commit, archive `slim-pyside6-bundle` (`skip_specs: true`; no main spec to sync), and push to GitHub `origin` and Gitee `gitee`.
- Second-layer trims (`opengl32sw`, virtual keyboard/QtQuick, QtPdf, translations, PIL AVIF, QtNetwork/OpenSSL) are a separate change requiring custom hooks or post-build cleanup.
