# Design

## Context

`CandidatePanel` 由 `MainWindow` 创建后立即 `setVisible(False)`；查询开始、清空和识别失败时也会隐藏。只有 `groupsReady` 后调用 `set_groups()` 并 `setVisible(True)`。面板内部是标题加一个 `QScrollArea`，没有按内容计算高度。

## Goals / Non-Goals

**Goals:**

- 候选面板从启动到失败始终可见。
- 用明确状态管理空闲、识别中、候选就绪和失败。
- 空闲/失败状态显示占位提示，不显示手动输入行。
- 候选组内容少时自适应高度，多时在约 300 px 上限内滚动。
- 模式切换清空旧候选并回到空闲。

**Non-Goals:**

- 不改变候选组内容、候选选择、手动输入查询或自动首查。
- 不改变结果区、词语卡、收藏、TSV 或识别逻辑。
- 不实现候选面板折叠/展开按钮。

## Decisions

### 1. CandidatePanel 使用显式状态

新增：

```text
CandidatePanelState
  IDLE
  RECOGNIZING
  READY
  FAILED
```

API：

```text
set_state(state, message=None)
set_groups(groups, mode) -> READY
clear() -> IDLE
```

- `IDLE`：清空组，显示“书写后显示本地候选”；无手动输入行。
- `RECOGNIZING`：清空组，显示“识别中…”；无手动输入行。
- `READY`：显示分组候选与每组手动输入。
- `FAILED`：清空组，显示失败提示；无手动输入行。

用状态而不是仅靠 `setVisible()` 表达 UI，避免“没有组”和“隐藏面板”混在一起。

### 2. MainWindow 不再隐藏面板

删除启动、查询、清空、识别失败时的 `setVisible(False)`。改为：

```text
初始化 -> IDLE
_on_query -> RECOGNIZING
groupsReady -> set_groups -> READY
recognition failed -> FAILED
_on_clear -> IDLE
mode toggled -> IDLE
```

候选面板始终在左侧布局中占位。

### 3. 内容高度与滚动上限

`CandidatePanel` 保留 `QScrollArea`，但让它按内容计算高度：

```text
header height
+ groups container sizeHint height
+ margins/frame
= natural height

natural height <= 300 -> 面板使用 natural height
natural height > 300  -> 面板使用 300，内部滚动
```

实现约束：

- `QScrollArea` 的垂直 size policy 使用 `Maximum`/`Preferred`，避免无限 Expanding。
- `CandidatePanel.sizeHint()` 返回内容驱动的高度。
- `set_groups()`、`clear()`、状态切换后调用 `updateGeometry()`。
- 最多 300 px；至少保留标题与一行提示的高度。
- 候选组内容很多时只滚动组内容，不挤压画布。

备选方案是固定 300 px 永远占位；会违背“内容少时变矮”。不采用。

### 4. 模式切换清空旧候选

`MainWindow._on_mode_toggled` 在单字/多字切换时：

```text
取消候选相关旧状态
candidate_panel.clear() -> IDLE
candidate_panel.set_busy(False)
```

不保留旧模式的分组，避免单字模式显示“第 N 字”的多字组。

### 5. 失败与识别中保留面板

- 查询开始：`RECOGNIZING`，面板可见。
- 失败：`FAILED`，面板可见；失败提示由 `MainWindow` 传入。
- 单个候选组为空但识别成功：`READY`，显示空组/手动输入，仍可见。
- 识别结果为零组（防御性分支，正常 LookupService 不产生）：`FAILED`，面板仍可见。

## Risks / Trade-offs

- **高度计算递归/布局抖动** → `sizeHint()` 只读取子控件 sizeHint，不在布局回调中修改布局；状态变化后单次 `updateGeometry()`。
- **长警告/错误文本撑高面板** → 占位文本自动换行，总高度受 300 px 上限约束。
- **面板常驻挤压画布** → 空闲高度保持小；300 px 上限只在候选多时达到。
- **模式切换丢失旧候选** → 已确认这是预期行为，避免模式与候选不一致。
- **UI 测试依赖 offscreen 几何** → 用 `isHidden()`、`sizeHint()` 和 scroll bar policy 断言，避免依赖窗口管理器。

## Migration Plan

1. CandidatePanel 增加状态和占位 UI。
2. 实现内容高度计算和 300 px 上限。
3. MainWindow 移除隐藏调用并接入状态。
4. 补 UI 回归测试和 README（如需要）。
5. 回滚：恢复 MainWindow 的 `setVisible` 调用和旧的“有组才显示”逻辑。

## Open Questions

无。300 px 上限为已确认的默认值。
