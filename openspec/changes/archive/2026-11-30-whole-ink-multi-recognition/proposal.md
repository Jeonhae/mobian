# Proposal

## Why

多字模式当前的准确率受应用层横向切分限制。实验对比 12 个真实手写样本时，程序切分只有 2/12 得到预期字组数，而整幅 Windows Ink 识别把 12/12 的目标文本排在第 1 位。继续维护切分路径既复杂又容易把多部件字拆碎，因此多字模式应改为整幅识别。

## What Changes

- **BREAKING** 多字识别改为把整幅画布笔迹一次交给 Windows Ink，不再先做横向切分。
- 多字候选面板只显示整体文本候选，最多 3 个，纵向排列，并保留一份整体手动输入。
- 自动采用第 1 个整体候选；整幅文本只有 1 个字时直接显示单字结果，2 个字及以上时查询词语。
- 多字结果以词语卡为主；词语卡始终提供“逐字查看”入口，默认折叠。
- “逐字查看”按整体识别文本拆字查询，保留单字结果卡、收藏、TSV 保存和重试；source PNG 使用整幅画布。
- 删除仅服务于旧多字切分的代码和测试，包括 `segment_strokes`、切分阈值、`TooManySegmentsError` 和 `max_segments` 的多字分支。
- 单字模式保持现有识别、候选、结果和收藏行为不变。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `handwriting-input`: 多字提交不再按字切分，改为整幅识别；多字结果以词语为主。
- `local-handwriting-recognition`: 多字识别返回整体文本候选，而不是逐字组候选。
- `character-lookup`: 多字候选与结果改为整体文本候选、词语卡和可选逐字回退。
- `word-lookup`: 词语来源改为整体识别文本，并支持词语未收录时的逐字查看回退。

## Impact

- 识别与查询：`WindowsInkRecognizer`、`LookupService`、多字 worker。
- 界面：`CandidatePanel`、`MainWindow`、`ResultPanel`。
- 删除：`image_renderer` 的多字切分函数、`TooManySegmentsError`、相关测试。
- 文档：README 的多字流程说明。
- 不改变本地字库、词语库、收藏 TSV 格式或单字模式行为；不增加网络或模型调用。
