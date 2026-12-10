# Proposal

## Why

手写画布目前只能整体清空。用户在整幅书写中写错一笔时，只能清空全部笔迹重写，或者带着错误笔画继续查询。增加“撤销最近一笔”可以让用户局部修正，减少重复书写。

## What Changes

- 在“查询”按钮左侧新增“撤销”按钮。
- 每次点击删除画布上最近完成的一笔；连续点击可逐笔撤销，直到画布为空。
- 撤销按钮仅在画布存在已完成笔画时启用；画布为空时禁用。
- 撤销会取消正在进行的识别/逐字查询/词语查询，并清空旧候选、旧结果和旧查询快照，避免画布与结果不一致。
- 撤销后状态栏回到空闲提示；缺组件/字库警告仍然优先显示。
- 不做重做，不新增 Ctrl+Z 快捷键，不改变候选上限、查询路由或识别逻辑。

## Capabilities

### New Capabilities

- 无。

### Modified Capabilities

- `handwriting-input`: 新增“撤销最近一笔”的行为契约，覆盖单次撤销、连续撤销、空画布、以及撤销后旧结果失效。

## Impact

- `src/mobian/ui/canvas.py`：新增删除最后一笔的能力，复用现有 `strokesChanged` 信号。
- `src/mobian/ui/main_window.py`：新增撤销按钮、按钮状态同步、撤销后的 worker 取消与结果重置。
- `tests/ui/test_canvas.py`、`tests/ui/test_main_window.py`、必要的集成测试：覆盖画笔、按钮启用状态、连续撤销、识别中撤销和结果失效。
- 不涉及候选上限、查询路由、Windows Ink、字库、生词本、设置或打包参数。
