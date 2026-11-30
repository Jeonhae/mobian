# Proposal

## Why

多字模式当前的准确率主要受应用层横向切分影响；Windows Ink 可能在使用整幅笔迹时做得更好，但它的 result/strokes 粒度尚不清楚。需要先用真实手写样本比较“整幅 Ink 识别”和“程序切分后逐组识别”，再决定是否改产品。

## What Changes

- 增加一个临时实验工具，采集真实手写 strokes 和 canvas size。
- 对同一份 strokes 跑两条路径：
  1. 当前程序：`segment_strokes` 分组后逐组识别。
  2. Windows Ink：全部 strokes 一次 `RecognizeAsync(ALL)`。
- 记录每次实验的 groups、候选、Ink result 数量、文本候选、bounding box 和 strokes。
- 输出对比报告，回答 result 是否按字/词返回、strokes 是否完整映射、整幅文本是否更准确。
- 不修改正式 UI、查询、收藏、TSV 或生产行为。

## Capabilities

### New Capabilities

无。该 change 是实验/工具，不改变产品规格。

### Modified Capabilities

无。

> 这是一个无 spec delta 的 spike，已在 `.openspec.yaml` 设置 `skip_specs: true`。

## Impact

- 临时实验脚本/采集工具。
- 实验记录（不建议提交真实个人手写数据；可提交匿名汇总）。
- 不涉及生产代码路径。
- 根据实验结果决定是否另建 product change。
