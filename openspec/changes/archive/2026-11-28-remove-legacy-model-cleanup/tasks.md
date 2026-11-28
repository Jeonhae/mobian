# Tasks

## 1. 删除启动清理路径

- [x] 1.1 从 `src/mobian/app.py` 删除 `legacy_cleanup` imports、`_make_legacy_cleaner()`、`_startup_legacy_warnings()`、启动调用和 `legacy_warnings` 拼接；用 `tests/test_app.py` 验证带旧 `base_url`/`model` 配置启动时不弹窗、不读取凭据。
- [x] 1.2 更新 `tests/test_app.py`：删除 `FakeLegacyCleaner`、`legacy_cleaner` fake 参数和启动清理用例；验证剩余 app 启动测试通过。

## 2. 删除清理模块与关联测试

- [x] 2.1 删除 `src/mobian/infra/legacy_cleanup.py` 和 `tests/infra/test_legacy_cleanup.py`；用 `rg "legacy_cleanup|LegacyCredentialCleaner|_startup_legacy_warnings" src tests` 验证无残留引用。
- [x] 2.2 移除 `tests/integration/test_end_to_end.py` 与 `tests/services/test_settings_service.py` 中依赖 `legacy_cleanup` 的用例，保留 `ConfigStore` 忽略旧模型字段的覆盖；验证对应测试文件通过。
- [x] 2.3 更新 `README.md`，删除“首次启动清理旧模型配置/API Key”段落，保留“旧字段被忽略”的准确说明；验证 README 不再承诺启动清理。

## 3. 集成验证

- [x] 3.1 运行全量 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`；确认无失败、无 `legacy_cleanup` 残留引用。
- [x] 3.2 构建 exe 并做启动 smoke（带旧模型字段的临时 config，确认无清理对话框且退出码正常）；记录真实执行的 smoke 范围。

## Workflow follow-up

- 评审通过后归档 `remove-legacy-model-cleanup`。
- 本变更不修改 `ConfigStore`、TSV、本地识别或字库行为。
