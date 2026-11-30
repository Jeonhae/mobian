# Tasks

## 1. 整幅文本识别核心

- [x] 1.1 新增 `TextCandidate` 与整体文本规范化/去重辅助函数；用单元测试验证多字保留、空白/标点处理、重复去重和空文本。
- [x] 1.2 在 `WindowsInkRecognizer` 增加 `recognize_text`，一次提交全部 strokes 并保留多字候选；用单元测试或现有 fake 验证最多 3 个、顺序、去重、空候选和多 result 拼接。
- [x] 1.3 在 `LookupService` 增加多字整幅识别入口并保留单字路径；用服务测试验证返回 `TextCandidate`、单字模式行为不变。

## 2. 整体候选面板

- [x] 2.1 在 `CandidatePanel` 增加整体文本候选模式（纵向、最多 3 个、整体手动输入、空候选提示）；用 UI 测试验证布局、候选切换信号、手动提交和 260px 上限。
- [x] 2.2 在 `MainWindow` 接入多字整幅识别 worker，识别完成后显示整体候选并自动采用 top-1；用窗口/集成测试验证候选面板内容、模式切换清空、识别失败和空候选状态。

## 3. 多字结果与逐字回退

- [x] 3.1 多字文本 >=2 字时显示词语卡，1 字时直接显示单字结果；用窗口测试验证两条路径及切换候选/手动输入后的查询更新。
- [x] 3.2 在词语卡增加常驻“逐字查看”按钮，默认折叠；展开时按文本拆字、跳过空白/标点、按首次出现顺序去重并显示单字卡；用 UI 测试验证折叠/展开和结果。
- [x] 3.3 逐字回退卡复用收藏、TSV 保存和重试，source PNG 使用整幅画布；用窗口/集成测试验证收藏、保存和重试参数。
- [x] 3.4 词语未收录/查询失败时保留“逐字查看”，并验证词语命中时也能展开；用 UI/窗口测试覆盖三种状态。

## 4. 删除旧切分并更新文档

- [x] 4.1 删除 `segment_strokes`、切分阈值、`StrokeSegmentationResult`、`TooManySegmentsError`、`max_segments` 和多字切分分支；用 `rg` 确认无生产引用并让相关测试通过。
- [x] 4.2 删除/重写切分测试和 fixture，保留单字 group-of-one 测试；运行相关测试确认无旧切分依赖。
- [x] 4.3 更新 README 多字流程（整幅识别、整体候选、词语卡、逐字查看、删除切分说明）；按 README 步骤检查命令/描述一致。

## 5. 集成验证

- [x] 5.1 运行 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`、`git diff --check`，确认全部通过。
- [x] 5.2 构建 exe 并用临时 APPDATA + `MOBIAN_SMOKE_TEST=1` 启动，确认退出码 0、artifact 存在。
- [x] 5.3 手工验证多字流程（如写“四川”）：整体候选出现、词语卡或逐字回退可用、收藏/TSV 可用；记录实际结果和限制。

## Workflow follow-up

- 归档本 change 前完成 review 和 README/规格同步。
- 合并后重建 exe 并做启动 smoke。
