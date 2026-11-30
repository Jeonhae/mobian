# Design

## Context

当前多字路径先调用 `segment_strokes`，再逐组调用 Windows Ink。Windows Ink 也能直接接收全部 strokes；它的内部 layout 可能比应用的横向列投影更可靠，但 API 返回的 result 粒度、strokes 映射和候选质量尚未验证。

## Goals / Non-Goals

**Goals:**

- 用真实手写样本比较“整幅 Ink”与“程序切分后逐组识别”。
- 记录整幅 Ink 的 result 数量、文本候选、bounding box、strokes。
- 记录程序切分的 group 数量、每组候选和 strokes。
- 判断整幅 Ink 是否能提供按字分组，或只能作为校验/fallback。

**Non-Goals:**

- 不修改正式 UI 或查询路径。
- 不提交真实个人手写样本。
- 不直接改切分算法或产品行为。
- 不以实验结果自动决定产品变更；需要另行评估。

## Experiment Architecture

```text
真实手写采集
  -> JSON sample: intended_text, canvas_size, strokes

compare script
  +-- current path:
  |     segment_strokes -> groups
  |     -> WindowsInkRecognizer.recognize(group.strokes)
  |
  +-- whole path:
        all strokes -> InkStrokeContainer
        -> InkRecognizerContainer.recognize_async(ALL)
        -> raw InkRecognitionResult[]
             get_text_candidates()
             get_strokes()
             bounding_rect

compare report
  -> per-sample table + aggregate metrics
```

## Decisions

### 1. 临时采集工具

增加一个不进入正式 UI 的采集窗口：

- 复用 `Canvas` 的笔画模型/绘制逻辑。
- 用户逐条书写预设样本，点击“保存并下一个”。
- 输出 JSON 到 `%TEMP%` 或用户指定目录：
  - `sample_id`
  - `intended_text`
  - `canvas_size`
  - `strokes`（点、顺序、压感）

不把真实手写 JSON 提交到仓库；只提交匿名汇总报告。

### 2. 独立 compare 脚本

`scripts/spike_ink_compare.py` 读取样本 JSON：

- 复现当前路径：`segment_strokes` + 每组 `WindowsInkRecognizer.recognize`。
- 直接调用原生 Windows Ink：
  - `InkStrokeContainer`
  - `InkStrokeBuilder.create_stroke_from_ink_points`
  - `recognize_async(ALL)`
  - 收集原始 result，不走 `_candidates_from_texts` 的单字过滤。

原生路径必须保留多字文本，否则无法判断 Windows Ink 的多字能力。

### 3. 记录字段

每个样本：

```text
sample_id
intended_text
stroke_count
canvas_size

current:
  group_count
  groups[]:
    stroke_count
    candidates[]
    source_png_size

whole_ink:
  result_count
  results[]:
    text_candidates[]
    stroke_count
    bounding_rect
  all_strokes_covered?
  duplicate_strokes?
```

### 4. 对比指标

```text
A. 分组数量
   程序 group_count vs 预期字数
   整幅 result_count vs 预期字数

B. strokes 映射
   整幅 results 的 strokes 是否覆盖全部输入
   是否有重复/遗漏

C. 文本质量
   整幅 top1/top3 是否包含 intended_text
   逐组 top1/top3 是否包含每个目标字

D. 多部件字
   “川”“八”“小”等是否被程序切碎
   整幅 Ink 是否保持为一个字/词
```

### 5. 安全与隐私

- 原始 strokes 只写临时目录。
- 报告只保留匿名样本、候选和统计。
- 不记录用户身份、文件路径或其他个人信息。

## Risks / Trade-offs

- **样本量小** → 先 10-20 个词，结果仅作方向性判断。
- **Windows Ink 返回粒度不固定** → 记录原始 result，不假设按字返回。
- **合成笔迹不代表真实书写** → 强制真实手写采集。
- **实验结果可能依赖语言包/系统版本** → 记录 Windows/语言包版本。
- **spike 代码误入生产** → 脚本独立，不接正式 UI/服务。

## Migration Plan

1. 采集临时样本。
2. 运行 compare 脚本。
3. 生成匿名对比报告。
4. 根据结果决定后续 product change 或停止。
5. 删除临时采集数据；保留实验脚本/报告仅在被明确接受时。

## Open Questions

无。实验输出会回答 result 粒度问题。
