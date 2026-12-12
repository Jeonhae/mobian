# Proposal

## Why

画布是应用的主要绘制区域，但当前鼠标进入画布时仍显示默认箭头，没有“这里可以书写”的视觉提示。类似标注、白板、截图和绘图软件通常使用十字准星，让用户能看清精确落笔点。

## What Changes

- 画布上显示系统 `CrossCursor` 十字准星光标。
- 鼠标离开画布时自动恢复其他控件的光标；不新增全局光标状态。
- 按住绘制、识别进行中仍保持十字准星，不切换忙碌光标。
- 不使用自定义钢笔/笔尖光标，不增加图片资源、热点或 DPI 适配。
- 不改变绘制、撤销、查询、识别或候选行为。

## Capabilities

### New Capabilities

- 无。

### Modified Capabilities

- 无。该改动只是画布光标的视觉可用性调整，没有 spec-level 行为变化；change 将设置 `skip_specs: true`。

## Impact

- `src/mobian/ui/canvas.py`：设置画布 cursor。
- `tests/ui/test_canvas.py`：断言画布使用 `CrossCursor`。
- 不涉及输入事件、笔迹数据、撤销、查询路由、Windows Ink、字库、生词本、设置或打包参数。
