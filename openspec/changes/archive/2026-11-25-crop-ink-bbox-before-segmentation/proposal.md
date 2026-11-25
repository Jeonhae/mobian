# Proposal

## Why

多字切分当前直接在完整画布渲染图上做列投影，`min_gap`/`min_width` 按整张图片宽度计算。画布较宽、左右空白较多或字写得较小时：

- 字间空隙可能被合并；
- 窄字块可能被过滤；
- 切分阈值会随画布尺寸变化，而不是随实际书写内容变化。

用户期望先定位整体墨迹范围，再在文字内容区域内切分，这样阈值和尺寸都相对实际内容，而不是大画布。

## What Changes

- 多字切分前先计算所有笔迹的整体墨迹 bounding box，并加固定 padding。
- 在该内容区域内渲染/裁剪后，再做横向列投影和字组切分。
- `min_gap`/`min_width` 改为相对内容裁剪后的宽度计算。
- 多字笔迹分组的 source PNG 从内容裁剪区域生成，保持每字边界和顺序。
- VLM 回退使用的图片分段也先做整体墨迹裁剪，再按内容宽度切分；每个字块后续仍走 `prepare_for_model`。
- 空画布/无墨迹时保持现有错误/空结果行为。
- 单字识别、Windows Ink 识别逻辑、候选、权威字库和 TSV 保存不变。

## Capabilities

### Modified Capabilities

- `handwriting-input`: 多字切分前增加整体墨迹 bounding box 裁剪；切分阈值和 source PNG 基于内容区域，而不是完整画布。

## Impact

- 影响 `image_renderer` 的 `segment_strokes`、`segment_png`、source PNG 裁剪和对应测试。
- 不改变 Ink 识别器、服务编排、候选确认、字库/模型来源或 TSV。
- 无新增运行时依赖；画布尺寸仍由调用方提供。
- 宽画布/小字场景的分割稳定性提高；边界 padding 和异常回退需要测试。
