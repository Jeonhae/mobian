# Proposal

## Why

多字模式现在把整幅笔迹一次交给 Windows Ink 识别，并且已经包含 1 个字的分支，因此单字模式在识别、查询、收藏和 TSV 上与多字模式重复。保留两套模式只会增加 UI 分支、识别入口和测试重复，统一后用户也不必先判断该选哪个模式。

## What Changes

- **BREAKING** 删除“单字 / 多字”模式选择，所有手写查询统一走整幅文本识别。
- 候选面板统一为纵向整体文本候选，最多 3 个；1 个字时不再切回横向单字候选。
- 按可见字符数决定结果：0 个提示没有可查询文字，1 个显示单字结果，2 个及以上显示词语卡。
- 1 个字有多个候选时只在状态栏提示，选择其他候选后清除；结果卡不显示该警告。
- 2 个及以上字保留词语卡和“逐字查看”回退；1 个字直接显示单字结果。
- 识别失败统一为候选面板 FAILED + 状态栏提示，不弹模态框。
- 删除单字模式专用的模式切换、分组候选、单字识别入口、worker、模型、测试和规格分支。
- 单字结果卡、收藏、TSV 保存和重试继续复用现有路径。
- README 和主规格移除单字/多字模式描述。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `handwriting-input`: 删除单字/多字模式，改为统一的手写查询输入。
- `local-handwriting-recognition`: 统一使用整幅文本候选，不再区分单字和多字候选入口。
- `character-lookup`: 候选面板、结果路由和失败行为统一；删除分组候选与模式切换要求。
- `word-lookup`: 词语卡改为基于统一文本中 2 个及以上可见字符出现，不再以“多字模式”为前提。

## Impact

- 界面：`MainWindow`、`CandidatePanel`、`ResultPanel`。
- 识别与查询：`WindowsInkRecognizer`、`LookupService`、`TextRecognitionWorker`、`GroupLookupWorker`、`WordLookupWorker`。
- 删除：`RecognitionMode`、`GroupRecognitionWorker`、`RecognitionWorker`、`LookupWorker`、`CandidateGroupWidget`、`RecognitionGroup`、`RecognitionPlan`、`GroupCandidates`、单字 `recognize()` 路径及相关测试/规格。
- 保留：整体文本候选、1 字结果、词语卡、逐字查看、收藏、TSV、重试。
- 不改变本地字库、词语库、网络/模型策略或 TSV 格式。
