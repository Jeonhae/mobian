# Proposal

## Why

单字和多字现在都使用 Windows Ink 与 `lookup_confirmed`，但执行路径仍然分裂：

- 单字：`RecognitionWorker`、本地候选、模型补充、用户确认，再查释义；
- 多字：`LookupWorker` → `lookup_multi` → 分组、首候选、批量查释义。

两边共享了识别器和释义服务，却各自维护不同的 worker、分支和结果组装；后续修改候选超时、来源、分组或错误处理时容易只改一边。需要统一“识别执行模型”，同时保留单字/多字不同的交互策略。

## What Changes

- 引入明确的 `RecognitionMode` / 执行计划概念：
  - `single`：全部笔迹作为 1 组，候选需用户确认，允许模型补充/取消；
  - `multi`：按内容区域切分为多组，自动采用每组首候选，整批结果。
- 抽取共享的识别执行层：分组、本地 Ink、候选结果、释义调用、错误/warning 组装由同一套流程驱动。
- 各 worker/UI 只负责模式策略和事件呈现，不再各自复制识别编排。
- 保持所有用户可见行为不变：
  - 单字候选确认、15 秒补充、取消/重选；
  - 多字自动首候选、warning、整批 VLM 回退；
  - 事实/解释分离、来源标注、按字重查和 TSV 保存。
- 这是纯重构：不新增/修改能力要求，`.openspec.yaml` 标记 `skip_specs: true`。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

无。行为要求不变，仅统一内部执行模型。

## Impact

- 影响 `LookupService`、`RecognitionWorker`、`LookupWorker`、`MainWindow` 和相关测试。
- 不新增运行时依赖，不改变 UI 文案、候选策略、字库、模型或 TSV。
- 现有单字/多字测试作为回归基线；新增测试只验证统一执行层和模式策略映射。
