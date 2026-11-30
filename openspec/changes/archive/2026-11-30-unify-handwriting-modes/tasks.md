# Tasks

## 1. 统一查询与路由

- [x] 1.1 在 `MainWindow._apply_multi_text` 按 `visible_chars(text)` 的可见字符数路由：0 提示无文字、1 走单字查询、2+ 走词语查询；用 `四`、`四，`、`四川，`、`，，` 测试覆盖。
- [x] 1.2 `_on_query` 始终使用 `TextRecognitionWorker`，删除单字/多字单选和 `_on_mode_toggled`；用 UI 测试验证启动无模式选择、单字查询、多字查询和清空。

## 2. 统一候选面板

- [x] 2.1 将 `CandidatePanel` 改为整体文本候选专用，删除 `CandidateGroupWidget`、`set_groups`、`set_candidates` 和分组信号；用 UI 测试验证纵向候选、整体手动输入、空候选提示和 260px 上限。
- [x] 2.2 在 1 个可见字符且存在多个候选时，只在状态栏显示多候选提示，选择其他候选后清除；用窗口测试验证结果卡不带该提示。
- [x] 2.3 更新候选面板标题为“识别候选”、手动输入 placeholder 为“输入一个字或词”；用 UI 测试验证文案和手动提交。

## 3. 统一结果与失败处理

- [x] 3.1 删除 `ResultPanel` 的 `RecognitionMode`/`_numbered` 依赖，单字卡统一不显示“第 N 字”；用结果面板测试验证 1 字结果和逐字回退卡。
- [x] 3.2 识别失败统一为候选面板 FAILED + 状态栏提示、保留画布、不弹模态框；用 `LocalRecognitionError` 和 `LocalMultiRecognitionError` 测试验证。
- [x] 3.3 保留 1 字和逐字回退的收藏、TSV 保存、重试，使用整幅画布 source PNG；用窗口/集成测试验证收藏、保存和重试参数。
- [x] 3.4 保留 2+ 字词语卡和“逐字查看”，词语命中/未收录/失败均可展开；用 UI 测试验证折叠、展开和结果。

## 4. 删除单字专用路径

- [x] 4.1 删除 `RecognitionMode`、`RecognitionGroup`、`RecognitionPlan`、`GroupCandidates`、`GroupRecognitionWorker`、`RecognitionWorker`、`LookupWorker`、`LookupService.build_recognition_plan/recognize_plan/recognize_single/recognize_local` 和 `WindowsInkRecognizer.recognize()`；用 `rg` 确认无生产引用并让相关测试通过。
- [x] 4.2 删除/重写单字模式、分组候选、模式切换和旧 worker 测试，保留统一流程、收藏、TSV、重试、词语卡和逐字回退覆盖；运行相关测试确认无旧模式依赖。
- [x] 4.3 确认 `Candidate`/`RecognitionResult` 无生产/测试引用后删除；用 `rg` 和全量测试验证。

## 5. 文档与集成验证

- [x] 5.1 更新 README：删除单字/多字模式说明，记录统一流程、可见字符路由、候选面板、失败行为和逐字回退；按 README 步骤检查描述一致。
- [x] 5.2 更新主规格 purpose（`handwriting-input`、`local-handwriting-recognition`、`word-lookup`）并运行 `openspec validate --all --strict`，确认全部通过。
- [x] 5.3 运行 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`、`git diff --check`，确认全部通过。
- [x] 5.4 构建 exe 并用临时 APPDATA + `MOBIAN_SMOKE_TEST=1` 启动，确认退出码 0、artifact 存在。
- [x] 5.5 手工验证统一流程（单字、带标点单字、多字词、空候选、失败、逐字回退、收藏/TSV）；无法手写时明确记录仅完成 startup smoke。

## Workflow follow-up

- 归档本 change 前完成 review 和规格/README 同步。
- 合并后重建 exe 并做启动 smoke。
- 手工 GUI 手写验证在真实 Windows Ink 环境补做。
