# Design

## Context

`app.py` 在每次启动时调用 `_startup_legacy_warnings()`，检测旧 `config.json` 模型字段和 Windows Credential Manager 中的旧 API Key；检测到后弹出确认框并调用 `infra/legacy_cleanup.py`。程序已经完全本地化，`ConfigStore` 只读取 `notebook_path`，未知旧字段本来就会被忽略。

当前 durable specs 没有覆盖“启动时清理旧模型数据”这一迁移行为，因此这次是纯移除，不修改现有 capabilities。

## Goals / Non-Goals

**Goals:**

- 删除启动时的旧模型数据检测、确认对话框和清理调用。
- 删除 Windows Credential Manager 访问代码和专用测试。
- 保持应用正常启动；没有旧数据时行为不变。
- 保持 `ConfigStore` 对未知字段的现有忽略/保留行为。
- 同步移除 README 中的旧迁移说明。

**Non-Goals:**

- 不静默删除旧配置字段或旧凭据。
- 不改 `ConfigStore` 的 JSON 合并/保存策略。
- 不修改设置页、生词本、本地识别、字库查询或 UI 布局。
- 不新增迁移替代流程。

## Decisions

### 1. 完全删除清理能力，而不是静默清理

选择整块删除检测、对话框和清理模块。理由是用户明确不需要迁移，且保留任何启动期凭据访问都会继续增加启动路径的权限与失败面。

备选方案是保留静默配置清理、删除对话框；这会继续修改用户 `config.json`，并可能触碰凭据，超出“删除该功能”的范围。

代价是旧 `base_url`/`model`/`api_key` 和旧 Windows 凭据会留在系统中。程序已忽略这些字段，且不会读取旧凭据；这是已接受的行为。

### 2. 保持 `ConfigStore` 不变

不把未知字段自动剔除，也不改为固定 schema 重写。现有 `ConfigStore.save()` 会保留未知字段，这是既有行为；改动它会引入无关的数据删除风险。

旧模型字段继续留在 JSON 中，但 `ConfigStore.load()` 只读取 `notebook_path`，不参与任何模型路径。

### 3. 删除专用测试，保留配置忽略测试

删除 `tests/infra/test_legacy_cleanup.py`、应用启动清理测试、集成清理测试，以及依赖 `legacy_cleanup` 的 settings 用例。保留 `test_load_ignores_legacy_model_fields` 一类测试，确保旧字段仍不会影响设置加载。

`tests/test_app.py` 的 fake 安装辅助函数删除 `legacy_cleaner` 参数和 `FakeLegacyCleaner`，避免测试框架继续暗示存在启动清理能力。

### 4. 用 `skip_specs` 表达纯移除

现有 specs 没有该迁移要求；强行新增或修改 capability 会制造不存在的规格行为。因此变更设置 `skip_specs: true`，仅保留 proposal/design/tasks。

## Risks / Trade-offs

- **旧 API Key 永久留在 Windows Credential Manager** → 已明确接受；应用不再读取或删除它。README 不再承诺清理。
- **用户误以为应用仍会清理旧配置** → 删除 README 相关段落，避免错误承诺。
- **残留 import/测试引用导致构建失败** → 全量搜索 `legacy_cleanup`、`LegacyCredentialCleaner`、`_startup_legacy_warnings`，并跑完整测试与静态检查。
- **误删未知配置字段** → 不改 `ConfigStore`，只移除启动清理路径。

## Migration Plan

1. 删除启动调用与 warning 拼接。
2. 删除 `legacy_cleanup` 模块及其测试。
3. 更新测试 fake、集成测试和 README。
4. 跑全量测试、ruff、mypy。
5. 回滚策略：恢复 `legacy_cleanup.py` 和 `app.py` 启动调用即可；不涉及数据迁移或 schema 变更。

## Open Questions

无。
