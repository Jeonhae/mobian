# Add Fixed Candidate Slots Design

**Date:** 2026-12-05

**Status:** Proposed

**OpenSpec change:** `openspec/changes/add-fixed-candidate-slots/`

## Context

当前候选面板在启动、清空、识别中和失败时只显示一个 `QLabel` 占位，不创建候选按钮，也不提供手动输入。只有识别返回候选进入 READY 后，`TextCandidateGroupWidget` 才创建 1–3 个候选按钮和手动输入行。

这带来三个问题：

1. 启动后不能直接手动输入，必须先手写一次；
2. 识别失败后没有手动输入入口；
3. 候选面板在空闲、识别中、就绪和失败之间高度变化，左侧布局会跳动。

本次改动让候选面板始终显示三个固定候选槽和一份整体手动输入，所有状态共用同一布局。

## Goals / Non-Goals

**Goals:**

- 启动、清空、识别中、有候选、无候选和失败都显示固定三槽。
- 空槽为禁用 `空槽` 按钮，不可点击。
- 手动输入在空闲、就绪、无候选、失败和缺组件时可用；识别中禁用。
- 状态提示统一由状态栏承载，空闲文案为 `请手写或输入一个字或词进行查询`。
- 失败和无候选时，状态栏追加手动输入提示。
- 面板高度在所有状态完全一致，760 px 窗口下画布仍不低于 400 px。

**Non-Goals:**

- 不改变候选数量上限（仍为 3）。
- 不改变手写识别、查询路由、字库、生词本或结果卡行为。
- 不新增设置项、网络请求或账号。
- 不改变候选按钮的文本选择逻辑。

## Decisions

### 1. 固定三槽属于 TextCandidateGroupWidget

`TextCandidateGroupWidget` 初始化时创建三个固定槽位：

```text
candidate_slots[0..2]
  空槽：text="空槽", disabled, tooltip="暂无候选"
  有候选：text=candidate.text, enabled, tooltip=candidate.text
```

- 新增 `candidate_slots` 保存全部三个槽位。
- `candidate_buttons` 只保存当前实际有文本的候选按钮，保持现有测试和点击语义。
- 空槽被禁用，不会发出 `candidateSelected`。
- 候选超过 3 个时仍只取前 3 个。
- 槽位按钮单行显示；长文本使用省略显示和 tooltip，不改变行高。

替代方案是每次状态变化重建按钮；会导致布局高度和生命周期不稳定，不采用。

### 2. CandidatePanel 持有唯一一个候选组

`CandidatePanel` 初始化时创建唯一的 `TextCandidateGroupWidget`，放入始终可见的滚动区：

```text
CandidatePanel
  header: 识别候选
  QScrollArea
    TextCandidateGroupWidget
      three slots
      manual input row
```

- 移除 `_placeholder_label` 及其布局项。
- `set_state()` 不再保存提示文字，只更新：
  - 当前状态；
  - 三个槽的启用/禁用和空槽文本；
  - 手动输入和查询按钮的启用状态。
- `set_text_candidates()` 进入 READY，填入 1–3 个候选。
- `clear()` 回到 IDLE，清空槽位和手动输入。
- `set_text_candidates([])` 进入 READY，三槽为空，手动输入可用。
- FAILED 状态保留三槽并启用手动输入，不再隐藏手动输入行。

替代方案是新增 `EMPTY` 状态；IDLE 和空 READY 的 UI 已相同，新增状态只会增加分支，不采用。

### 3. 状态栏集中管理文案

`MainWindow` 负责所有提示文字：

| 状态 | 候选面板 | 状态栏 |
|------|----------|--------|
| 启动/清空 | 三空槽，手动输入可用 | `请手写或输入一个字或词进行查询`；有缺组件/字库警告时警告优先 |
| 识别中 | 三空槽禁用，手动输入禁用 | `识别中…` |
| 有候选 | 填入 1–3 个，手动输入可用 | `查询中…` / `完成…` |
| 无候选 | 三空槽，手动输入可用 | `无本地候选，请手动输入` |
| 识别失败 | 三空槽，手动输入可用 | `<失败原因>；请手动输入一个字或词` |
| 缺中文手写组件 | 三空槽，手动输入可用 | `未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”` |
| Windows Ink 不可用 | 三空槽，手动输入可用 | `Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词` |

追加手动输入提示时使用 helper：如果原始原因已包含“手动输入”，不重复追加。

启动/清空时，已有缺组件或字库警告优先于空闲提示；没有警告才显示空闲文案。

### 4. 固定高度

- `CandidatePanel` 的高度按固定三槽 + 手动输入行计算，所有状态完全一致。
- 高度仍在 `MIN_HEIGHT=80`、`MAX_HEIGHT=260` 内。
- 候选内容不超过上限时不滚动；超过上限时在面板内部滚动，不改变画布高度。
- 槽位文本过长不改变行高，使用省略和 tooltip。

### 5. 失败与缺组件手动输入

- FAILED 状态把 `_text_group` 的三个槽清空，手动输入和查询按钮启用。
- 识别失败时状态栏显示失败原因 + `；请手动输入一个字或词`。
- 缺组件/Windows Ink 不可用时沿用现有 fallback，但状态栏追加手动输入提示。
- 这些状态不启动新的识别 worker。

## Data Flow

```text
启动/清空
  -> CandidatePanel.set_state(IDLE)
  -> 三个空槽 + 手动输入可用
  -> 状态栏空闲提示（警告优先）

点击查询
  -> set_state(RECOGNIZING)
  -> 三槽/手动输入禁用
  -> 状态栏“识别中…”

识别成功
  -> set_text_candidates(1..3)
  -> 填入固定槽，剩余空槽
  -> 手动输入可用

识别失败
  -> set_state(FAILED)
  -> 三空槽 + 手动输入可用
  -> 状态栏“原因；请手动输入一个字或词”

手动输入
  -> 现有 manualSubmitted 信号
  -> 现有查询路由
```

## Error Handling

| 情况 | 行为 |
|------|------|
| 识别失败 | 三槽为空，手动输入可用，状态栏追加手动提示 |
| 无候选 | 三槽为空，手动输入可用，状态栏“无本地候选，请手动输入” |
| 缺中文手写组件 | 三槽为空，手动输入可用，保留安装入口 |
| Windows Ink 不可用 | 三槽为空，手动输入可用，状态栏说明原因 |
| 手动输入为空 | 不提交，不发起查询 |
| 识别中重复提交 | 手动输入禁用，查询按钮禁用 |

## Testing

- `tests/ui/test_candidate_panel.py`: 三槽、空槽样式、禁用、tooltip、手动输入可用性、候选填充、固定高度。
- `tests/ui/test_main_window.py`: 状态栏文案、警告优先级、失败追加提示、缺组件提示、手动输入提交。
- `tests/integration/test_candidate_panel_lifecycle.py`: 760 px 下画布 >= 400 px，面板 <= 260 px。
- 全量 pytest/ruff/mypy/diff-check/OpenSpec strict。
- 构建 exe 后手动检查启动、清空、识别、失败。

## Risks / Trade-offs

- **三槽增加固定高度** → 通过紧凑行高和内部滚动控制，回归 760 px 布局。
- **空槽看起来像禁用控件** → 使用 `空槽` 和 tooltip 明确占位语义。
- **失败状态新增手动输入** → 规格和测试同步，不改变识别算法。
- **状态栏消息集中** → 启动/清空时警告优先，避免覆盖缺组件/字库提示。
- **`candidate_buttons` 与槽位语义不同** → 文档和测试区分实际候选与空槽。
- **长候选文本** → 省略显示 + tooltip，不改变面板高度。

## Migration Plan

无数据或配置迁移。发布后启动/清空即显示三槽和手动输入；失败状态可直接手动输入。回滚恢复占位标签和按需候选布局即可。

## Open Questions

无。三槽样式、固定高度、状态栏文案、失败/缺组件手动输入和测试范围均已确认。
