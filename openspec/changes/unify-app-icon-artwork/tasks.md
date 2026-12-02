# Tasks

## 1. 生成器与资产

- [ ] 1.1 改写 `scripts/build_app_icons.py`：所有尺寸统一使用 `simplified_icon()`，删除 `square_crop`、512 母版、`LARGE_SIZES` 和 `--input`；同步改写 `tests/scripts/test_build_app_icons.py`（删除 crop/master 测试，新增“每个尺寸都等于 simplified 缩放”），运行 `uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q` 通过
- [ ] 1.2 重新生成 `src/mobian/assets/` 和 `docs/assets/icon-preview.png`，删除 `icon-master.png`；验证 assets 为 10 个（9 PNG + ICO）、所有 PNG 为简化图、ICO 帧与 PNG 一致、预览只包含简化图

## 2. 构建与桌面验证

- [ ] 2.1 重建 exe，提取 exe 图标并确认是简化笔尖；启动程序，读取窗口小/大图标（或手动检查）确认标题栏与任务栏/Alt+Tab 均为同一简化图；检查 100%/150%/200% 缩放、Explorer 128/256 大图标、固定项
- [ ] 2.2 更新 README 中与图标相关的说明（如有）和 `docs/assets/icon-preview.png`，确认文档不再声称大尺寸使用原始徽章

## 3. 集成验证

- [ ] 3.1 运行 `uv run --no-sync pytest`、`uv run --no-sync ruff check .`、`uv run --no-sync mypy src`、`git diff --check`、`openspec validate --all --strict`；记录最终 exe 图标、窗口小/大图标和手动检查结果

## Workflow follow-up

- 归档 `unify-app-icon-artwork` 时，同步把主 `openspec/specs/app-icon/spec.md` 的 Purpose 改为“所有尺寸统一使用简化笔尖”，并确认 `openspec validate --all --strict`。
- 归档后清理/重建 exe，取消固定并重新固定，或重启 Explorer，避免 Windows 图标缓存残留。
- 原始徽章不再作为应用图标；如未来需要大尺寸细节，另开“统一扁平徽章”设计变更。
