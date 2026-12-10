# Add Canvas Undo Design

**Date:** 2026-12-10

**Status:** Proposed

**OpenSpec change:** `openspec/changes/add-canvas-undo/`

## Context

`Canvas` 已经把完成的笔画保存在 `_strokes` 中，绘制时遍历该列表，并在 `end_stroke()` 和 `clear()` 时发出 `strokesChanged` 信号。`MainWindow` 当前按钮行为 `查询 / 清空 / 设置`，而 `_on_clear()` 已经包含取消识别/逐字/词语 worker、重置候选和结果、清空查询快照和恢复状态栏的完整逻辑。

当前没有撤销能力：写错一笔只能整体清空，或者带着错误笔画继续查询。本文档描述如何在这个现有结构上增加“撤销最近一笔”。行为契约见 `openspec/changes/add-canvas-undo/specs/handwriting-input/spec.md`。

## Goals / Non-Goals

**Goals:**

- 每次撤销删除最近完成的一笔，保留更早的笔画。
- 连续撤销直到画布为空；空画布时按钮禁用。
- 撤销按钮放在查询按钮左侧，状态与画布内容同步。
- 撤销时取消进行中的识别/查询，并让旧候选和旧结果失效。
- 复用现有 `strokesChanged` 信号和 `_on_clear` 的取消/重置路径。

**Non-Goals:**

- 不做重做。
- 不增加 Ctrl+Z 快捷键。
- 不改变笔迹捕获、压感、渲染、查询路由、识别算法、候选上限或结果卡行为。
- 不引入独立撤销栈；现有 `_strokes` 列表就是唯一历史。

## Decisions

### 1. Canvas 负责删除最后一笔

在 `Canvas` 增加：

```text
undo_last_stroke() -> bool
  if _strokes 为空: return False
  pop 最后一笔已完成笔画
  update()
  strokesChanged.emit()
  return True
```

撤销只操作已完成的 `_strokes`，不触碰正在进行的 `_current`。按钮点击通常发生在鼠标/数位笔抬起之后，因此这符合实际操作。画布为空时返回 `False`，不发出信号。

选择 Canvas 方法而不是让 MainWindow 直接 `canvas.strokes.pop()`：笔画存储和重绘属于 Canvas 的职责，方法可以保持不变量并让单元测试直接覆盖。命令模式/完整撤销栈对“只撤销、不重做”的场景属于过度设计。

### 2. MainWindow 负责按钮位置和状态同步

按钮行顺序为：

```text
[撤销] [查询] [清空] [设置]
```

新增 `self.undo_button = QPushButton("撤销")`，连接 `canvas.strokesChanged` 到一个轻量同步函数：

```text
_sync_undo_button()
  undo_button.setEnabled(not canvas.is_empty())
```

撤销按钮只依赖画布是否有已完成笔画，不依赖识别状态。识别中或已有结果时仍然可用。

### 3. 撤销总是取消进行中的工作并让旧结果失效

`_on_undo()` 复用 `_on_clear()` 的取消和重置路径：

```text
_on_undo()
  if canvas.is_empty(): return
  _cancel_workers()
  _reset_multi_result()
  _favorite_warning = None
  candidate_panel.clear()
  result_panel.set_group_states([])
  result_panel.clear_word()
  _query_png = None
  _query_strokes = None
  canvas.undo_last_stroke()
  query_button.setEnabled(True)
  statusBar().showMessage(_undo_status_message())
```

先取消 worker 再删除笔画，避免迟到的 worker 信号把旧结果重新填回已经变化的画布。现有的 query token 和取消逻辑继续负责拦截迟到信号。

### 4. 撤销后状态栏显示“已撤销上一笔”，警告优先

撤销成功后：

- 没有缺组件/字库警告时：状态栏显示 `已撤销上一笔`。
- 存在缺组件/字库警告时：继续显示警告，保持与启动/清空一致的警告优先级。

建议增加一个 `_undo_status_message()` 辅助函数：先取得警告感知的 `_idle_status_message()`；如果它等于 `IDLE_STATUS_TEXT`，返回 `已撤销上一笔`，否则返回警告文案。这样不会覆盖缺组件/字库提示。

撤销后的“已撤销上一笔”会保留到下一次用户动作；不额外加定时器。

### 5. 只撤销已完成笔画

`_current` 表示尚未抬笔的当前笔画，不进入 `_strokes`，也不参与撤销。这样不会在用户书写过程中静默丢弃正在画的一笔。

### 6. 不做键盘快捷键

只做按钮。手动输入框 `QLineEdit` 保留自己的 Ctrl+Z 文本撤销行为，避免“焦点在输入框时到底撤销文字还是撤销画布笔画”的歧义。

## State Flow

```text
画布空
  undo disabled

完成一笔
  strokesChanged -> undo enabled

点击撤销
  cancel workers
  reset candidates/results/snapshots
  pop last stroke
  +-- 还有笔画 -> undo enabled，状态栏“已撤销上一笔”/警告
  +-- 画布空   -> undo disabled，状态栏“已撤销上一笔”/警告

清空
  strokesChanged -> undo disabled
```

## Testing

### Canvas tests

- 多笔时撤销只删除最后一笔，前面笔画保持不变。
- 连续撤销逐笔删除，直到为空。
- 空画布撤销返回 `False`，不发 `strokesChanged`。
- 成功撤销发一次 `strokesChanged`。

### MainWindow tests

- 按钮顺序为 `撤销 / 查询 / 清空 / 设置`。
- 启动时撤销禁用；完成一笔后启用；撤销到空后禁用。
- 连续点击按从新到旧删除。
- 识别中撤销会取消 worker，不产生旧结果。
- 已有候选/结果时撤销会清空候选、结果和查询快照。
- 无警告时状态栏显示 `已撤销上一笔`。
- 有缺组件/字库警告时状态栏保留警告。

### Integration

- 书写两笔 → 查询 → 撤销 → 候选/结果清空 → 用剩余一笔重新查询，识别只收到剩余笔画。

### Gate

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

## Risks / Trade-offs

- **[撤销后旧结果短暂残留]** → 在删除笔画前取消 worker 并重置候选/结果；集成测试覆盖“查询后撤销”。
- **[迟到信号重新填充结果]** → 复用 `_cancel_workers` 和 query token；撤销路径与清空路径保持一致。
- **[按钮状态与画布不同步]** → 只用 `strokesChanged` 驱动，初始化时显式禁用。
- **[用户期待重做或 Ctrl+Z]** → 明确列为非目标；后续如需再做独立设计。
- **[撤销时正在书写一笔]** → 只操作已完成笔画，不丢弃 `_current`。

## Migration Plan

无数据或配置迁移。回滚方式是移除撤销按钮、`undo_last_stroke()` 和 `_on_undo()`；清空、查询和识别行为不受影响。

## Open Questions

无。按钮位置、撤销与结果的关系、状态文案、警告优先级和键盘范围均已确认。
