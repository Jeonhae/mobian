# Always-Visible Candidate Panel Design

**Date:** 2026-11-29

**Status:** Approved for planning

## Context

`CandidatePanel` 目前由 `MainWindow` 创建后隐藏；查询开始、清空、识别失败时也会隐藏，只有候选返回后显示。面板内部是标题加 `QScrollArea`，没有按内容计算高度。

OpenSpec change: `openspec/changes/always-visible-candidate-panel/`.

## Goals

- 候选面板从启动到失败始终可见。
- 空闲、识别中、候选就绪、失败有明确状态和文案。
- 空闲/失败不显示手动输入；就绪才显示候选组。
- 面板高度随内容增长，最高约 300 px，超出后内部滚动。
- 单字/多字切换取消进行中的识别，清空旧候选并回到空闲。

## Non-Goals

- 不改变候选内容、自动首查、候选选择或手动输入查询。
- 不改变结果区、词语卡、收藏、TSV 或识别算法。
- 不增加折叠/展开按钮。

## Architecture

```text
MainWindow
  -> CandidatePanel.set_state(...)
  -> CandidatePanel.set_groups(...)
  -> CandidatePanel.clear()

CandidatePanel
  header
  placeholder/status label
  QScrollArea
    groups container
    CandidateGroupWidget...
```

状态：

```text
IDLE
  placeholder "书写后显示本地候选"

RECOGNIZING
  placeholder "识别中…"

READY
  group widgets + per-group manual input

FAILED
  placeholder "识别失败，请重写或改用其他模式"
```

## Decisions

### 1. 用显式状态代替 setVisible

`CandidatePanel` 新增 `CandidatePanelState` 和 `set_state()`：

```text
set_state(IDLE)
set_state(RECOGNIZING)
set_state(READY)
set_state(FAILED, message=...)
```

`READY` 由 `set_groups()` 触达；`clear()` 回到 `IDLE`。

这样“面板可见但没有组”和“面板被隐藏”不再混用。`MainWindow` 删除启动、查询、清空、失败时的 `setVisible(False)`。

### 2. 空闲和失败不创建候选组

`IDLE` / `RECOGNIZING` / `FAILED`：

- 清空所有 `CandidateGroupWidget`。
- 不显示手动输入行。
- 只显示标题和状态占位。
- 状态文本可换行，但受高度上限约束。

`READY`：

- 显示组候选。
- 每组最多 3 个候选和唯一手动输入。
- 空组仍显示“无本地候选”和手动输入。

### 3. 内容自适应高度，最高约 300 px

```text
natural = header + content + margins
height = min(natural, 300)
```

- 1 组候选时面板较矮。
- 多组时按内容增长。
- 超过 300 px 时保持上限，`QScrollArea` 内部滚动。
- `CandidatePanel.sizeHint()` 根据当前状态和组内容计算。
- `set_groups()`、`clear()`、`set_state()` 后调用 `updateGeometry()`。
- `QScrollArea` 使用 Maximum/Preferred 垂直 size policy，避免无限 Expanding。
- 不固定面板高度；只在内容超限时使用最大高度。

### 4. MainWindow 生命周期

```text
__init__
  -> CandidatePanel 可见
  -> IDLE

_on_query
  -> cancel 旧 workers/generations
  -> CandidatePanel RECOGNIZING
  -> panel 可见

groupsReady
  -> CandidatePanel.set_groups -> READY

recognition failed
  -> CandidatePanel FAILED + readable message
  -> panel 可见

_on_clear
  -> CandidatePanel.clear -> IDLE
  -> panel 可见

mode toggled
  -> cancel in-flight recognition/queries, invalidate token
  -> CandidatePanel.clear -> IDLE
  -> panel 可见
```

模式切换走与清空相同的取消路径，旧 `groupsReady` 必须因 token 失效被忽略。

### 5. 失败提示

`MainWindow` 传入可读消息，例如：

```text
识别失败：多字本地识别失败
识别失败：Windows Ink 不可用
```

`FAILED` 不显示手动输入行；用户需要重新书写或切换模式。单个候选组没有本地候选但识别成功属于 `READY`，显示该空组和手动输入；识别结果为零组属于防御性 `FAILED`（正常 LookupService 不会返回零组）。

## Risks / Trade-offs

- **高度递归/布局抖动** → `sizeHint()` 只读取子控件 size hint，不在布局回调中修改布局；状态变化后单次 `updateGeometry()`。
- **面板常驻挤压画布** → 空闲高度小；300 px 上限只在候选多时达到。
- **模式切换丢结果** → 已确认预期；通过取消 worker + query token 防止旧结果回来。
- **失败文本过长** → 自动换行；总高度受 300 px 上限。
- **offscreen 几何测试不稳定** → 优先断言 `isHidden()`、`sizeHint()`、scroll bar policy，不只依赖窗口管理器几何。

## Testing

```text
CandidatePanel:
  IDLE/RECOGNIZING/FAILED 无组、无手动输入
  READY 显示组和手动输入
  1 组高度 < 多组高度
  多组超 300 px 时内部滚动

MainWindow:
  启动面板可见且 IDLE
  查询中 RECOGNIZING，面板可见
  groupsReady READY
  识别失败 FAILED，面板可见
  清空回 IDLE
  模式切换取消进行中识别，旧 groups 不显示
  模式切换清空旧单字/多字候选
```

## Migration Plan

1. CandidatePanel 增加状态/占位 API。
2. 实现内容高度和 300 px 上限。
3. MainWindow 移除隐藏调用，接入状态和模式切换取消。
4. 补 UI 测试和 README（如需要）。
5. 回滚：恢复 MainWindow 的 `setVisible` 逻辑和旧的“有组才显示”行为。

## Open Questions

无。
