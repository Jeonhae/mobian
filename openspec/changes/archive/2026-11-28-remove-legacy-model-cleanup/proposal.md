# Proposal

## Why

当前程序已经完全本地化，不再使用大模型，但启动时仍会检测旧模型配置和 Windows 凭据管理器中的旧 API Key，并弹出“清理旧模型数据”对话框。对没有旧数据的用户没有影响；对仍有残留数据的用户，点“否”后每次启动都会再次被询问，而这段迁移逻辑已经不再提供功能价值。

## What Changes

- 删除启动时的旧模型数据检测、确认对话框、清理调用和清理失败 warning。
- 删除 Windows Credential Manager 旧 API Key 检测与删除能力。
- 保留 `config.json` 中未知旧字段的原样行为：程序继续忽略 `base_url`/`model`/`api_key`，但不再主动删除。
- 删除 `legacy_cleanup` 模块及其测试。
- 更新 README，移除“首次启动清理旧模型配置/API Key”的说明。
- **BREAKING**：不再提供旧模型配置/API Key 的启动迁移；旧数据会留在用户系统中。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

无。该变更只删除未被当前 durable specs 覆盖的启动迁移行为，不改变单字/多字识别、字库查询、生词本或设置行为。

> 这是一个无 spec delta 的纯移除变更，需要将 `.openspec.yaml` 标记为 `skip_specs: true`。

## Impact

- `src/mobian/app.py`：移除 legacy cleanup imports、构造、启动检测和 warning 拼接。
- `src/mobian/infra/legacy_cleanup.py`：删除整个模块。
- `tests/infra/test_legacy_cleanup.py`：删除。
- `tests/test_app.py`：移除 `FakeLegacyCleaner`、启动清理测试及相关 fake 参数。
- `tests/integration/test_end_to_end.py`：移除旧数据清理集成测试。
- `tests/services/test_settings_service.py`：移除依赖 `legacy_cleanup` 的用例，保留“配置加载忽略旧模型字段”的覆盖。
- `README.md`：删除旧模型数据清理说明。
- 不修改 `ConfigStore` 的未知字段保留行为，不读取或删除 Windows 凭据。
