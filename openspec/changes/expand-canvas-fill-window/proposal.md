# Proposal

## Why

主窗口左侧目前是“固定 400 px 画布 + 底部 `addStretch`”。窗口高于内容时，多出来的高度全部变成画布下方的空白：既不能书写，也没有承载任何信息。用户把窗口拉高，书写区域并不会变大；把窗口缩小，超出当前画布范围的笔迹还会从渲染图片中被裁掉。这不符合画布型应用的常见做法，也让“窗口更大 = 更好写字”的直觉失效。

## What Changes

- 手写画布从固定 400 px 改为**最小 400 px、随窗口增高填满左侧剩余空间**；删除画布下方的 stretch 空白。
- 候选面板展开时可以占用画布高度，但画布 MUST NOT 低于 400 px；主窗口最小高度保持约 760 px。
- `Canvas.render_png()` 改为按**笔迹包围盒 + 固定留白**渲染，不再按当前控件尺寸整幅渲染；窗口缩小后提交查询，PNG 仍包含全部笔迹，不会因显示裁剪而丢失内容。
- 改写 `handwriting-input` 的“稳定书写区域”要求及其场景：从“画布高度不变”改为“画布最小高度 + 窗口增高归画布 + 缩窗后查询仍使用完整笔迹”。
- 更新对应 UI/渲染测试与 README 中的布局说明。
- 不改变 Windows Ink 的识别输入：识别仍使用完整笔迹序列，本次改动只影响布局和 `render_png()`。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `handwriting-input`: “稳定书写区域”从固定 400 px、候选展开不改变高度，改为最小 400 px、窗口增高归画布、候选展开可压缩画布但不低于下限；新增缩窗后查询仍使用完整笔迹的要求。

## Impact

- `src/mobian/ui/main_window.py`：画布尺寸策略、移除底部 stretch。
- `src/mobian/ui/canvas.py`：`render_png()` 改为包围盒渲染。
- `src/mobian/infra/image_renderer.py`：支持包围盒/偏移渲染。
- `tests/ui/test_main_window.py`、`tests/ui/test_canvas.py`、`tests/infra/test_image_renderer.py`：布局与渲染断言更新。
- `README.md`：布局说明。
- 无新增依赖，无 API 变更，无数据格式变更。
