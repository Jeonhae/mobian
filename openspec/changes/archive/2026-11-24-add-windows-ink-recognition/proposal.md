# Proposal

## Why

当前识别只把笔迹渲染成 PNG 交给通用视觉模型，丢掉了笔顺和压感；本地输入法之所以更好，是因为它使用在线笔迹模型。Windows 自带 Windows Ink 手写识别，免费、本地、可直接吃笔迹序列；把 Windows Ink 作为本地首选候选源、现有 VLM 作为低置信/生僻字兜底，能明显改善识别效果且不引入付费 SDK。

## What Changes

- 单字查询先使用 Windows Ink 对笔迹序列做本地识别，返回按可能性排序的候选字与识别来源；Windows Ink 不提供数值置信度，系统以候选数量作为歧义信号。
- 本地只有唯一候选时视为明确，直接展示、不自动调用模型；本地无候选或返回多个候选时自动调用现有 VLM 补充，并与本地候选合并、去重、限制为 3 个。
- 候选区提供“模型再找找”操作，用户可随时强制请求 VLM 并合并候选。
- 候选标注识别来源：`本地识别` / `模型识别`；释义来源仍按现有规则标注 `本地生词本` / `模型`。
- Windows Ink 不可用（缺少中文手写语言包/系统识别器/API 失败）时提示原因，并回退到 VLM-only 流程；VLM 也失败时保留画布和候选。
- 多字模式保持不变（仍走现有 VLM 一次查询流程）。
- 不提取商业输入法词典、不训练模型、不引入 MyScript 等付费 SDK。

## Capabilities

### New Capabilities

- `local-handwriting-recognition`: 使用 Windows Ink 把笔迹序列转换为候选字，包括本地调用、置信度、来源、不可用/失败处理。

### Modified Capabilities

- `character-lookup`: 增加“本地识别优先、VLM 低置信兜底/合并、候选来源标注、手动模型补找”的要求。

## Impact

- 代码：新增 Windows Ink 适配器（WinRT/COM，Windows-only）；`LookupService` 识别编排与候选合并；`Canvas` 笔迹传给识别 worker；`CandidatePanel` 显示识别来源与“模型再找找”；测试。
- 依赖：可能需要 Windows-only 的 Python WinRT 包或 COM 封装；不新增付费服务。
- 数据：TSV、释义字段、多字流程不变。
- 平台：仅 Windows 10/11；需要中文手写识别语言包。
- 非目标：多字本地识别、商业 SDK、模型训练、输入法词典提取、上下文输入。
