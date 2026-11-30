# Tasks

## 1. 真实手写采集工具

- [x] 1.1 创建临时采集脚本/窗口，复用 `Canvas` 的笔画模型，按预设样本逐条采集真实手写；用人工录入手写样本验证 JSON 含 intended_text、canvas_size、strokes。
- [x] 1.2 将样本只写入临时目录，不提交真实手写数据；用脚本检查输出路径和隐私字段。

## 2. 两条识别路径对比

- [x] 2.1 实现当前路径：`segment_strokes` 分组 + 每组 `WindowsInkRecognizer.recognize`；用真实样本验证 group/candidates/strokes 输出。
- [x] 2.2 实现整幅原生 Ink 路径：全部 strokes 一次 `InkRecognitionContainer.recognize_async(ALL)`，保留原始 result 的 text_candidates、get_strokes、bounding_rect；用真实样本验证不经过单字过滤。
- [x] 2.3 记录整幅 result 的 strokes 覆盖/重复情况，以及程序 group 数量；用脚本输出对比表。

## 3. 实验运行与结论

- [x] 3.1 采集并运行 10-20 个样本（含“四川、川菜、一心一意、八、川、小”等）；生成匿名汇总报告。
- [x] 3.2 判断整幅 Ink 是否按字返回、strokes 是否可映射、文本 top1/top3 是否优于程序切分；记录 Windows/语言包版本。
- [x] 3.3 根据结果给出后续选择：不改、作为校验、作为 fallback、或另建产品 change；不直接修改生产行为。

## 4. 清理与门禁

- [x] 4.1 删除临时样本数据，保留匿名报告/脚本与否需明确记录；运行 `rg` 确认正式 UI/服务未被修改。
- [x] 4.2 运行必要的脚本测试或静态检查，并记录实验限制（样本量、真实手写、语言包版本）。
- [x] 4.3 运行 `openspec validate spike-ink-whole-vs-segmentation --strict`。

## Workflow Follow-up

- 实验结束后归档 spike，或根据结论另建 product change。
- 不把真实手写 JSON 提交到仓库。
