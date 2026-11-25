# Proposal

## Why

当前单字模式使用 Windows Ink 本地笔迹识别，但多字模式完全绕过 Ink：画布渲染成 PNG、按列切图后逐块交给视觉模型。两套流程导致：

- 同一支笔的识别引擎不统一，多字依赖模型和网络；
- 多字每字的识别速度受 VLM 影响；
- 多字结果没有沿用单字的本地候选、字库事实/解释分离和来源标注；
- Windows Ink 已经能识别笔迹，却没有用于多字。

本次变更让单字和多字统一使用 Windows Ink：多字按笔迹分组，每组复用单字识别器，自动采用首个候选；多候选时给 warning，并允许按字重查。

## What Changes

- 单字候选确认流程保持不变。
- 多字查询携带 `Canvas.strokes` 和画布尺寸，不再只传 PNG。
- 多字按横向墨迹空隙把 strokes 分组；每组保留原始笔迹和裁剪后的 source PNG。
- 每个字组调用同一个 `WindowsInkRecognizer.recognize()`，自动采用首个候选。
- 每个识别字走现有 `lookup_confirmed`：本地生词本 → 权威字库 → 模型解释；结果带事实/解释来源。
- 多候选时状态提示“已采用首个候选，可按字重查”；不新增候选确认面板。
- Windows Ink 不可用、切分失败、字组为空或本地无候选时，回退当前 VLM 多字路径。
- 多字结果保持按横向位置从左到右；每字保留 `source_png` 和 `confirmed_char`，支持重查/修正。
- 单字候选、合并、超时、字库和 TSV 保存不变。

## Capabilities

### Modified Capabilities

- `handwriting-input`: 多字提交从纯图片切图改为携带笔迹并按横向空隙分组；保留逐字 source PNG。
- `local-handwriting-recognition`: Windows Ink 识别扩展到多字笔迹组，复用单字识别器。
- `character-lookup`: 多字识别结果统一走本地生词本/权威字库/模型解释，并定义自动首候选、warning、回退和来源行为。

## Impact

- 影响 `image_renderer`（笔画分段/范围）、`LookupService.lookup_multi`、`LookupWorker`、`MainWindow`、结果卡片和多字测试。
- 不新增运行时依赖；Windows Ink 仍是系统本地能力。
- VLM 从多字主识别降级为回退路径。
- 单字、权威字库、事实/解释分离、TSV 保存和模型连接保持不变。
- 多字仍可能在字库未命中时调用模型解释；本地生词本/字库命中时无需模型识别。
