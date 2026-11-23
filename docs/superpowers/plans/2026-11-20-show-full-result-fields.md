# 结果面板完整显示长字段 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 结果卡片的长字段改为可换行、可编辑、可滚动查看的多行控件，短字段保持单行。

**Architecture:** 在结果面板内新增 `FieldEditor`（`QPlainTextEdit` 子类）；按字段名分类使用；`edited_rows()` 统一读取完整文本；结果区关闭水平滚动。

**Tech Stack:** Python 3.10、PySide6、pytest、pytest-qt。

**Spec:** `docs/superpowers/specs/2026-11-20-show-full-result-fields-design.md` 与 `openspec/changes/show-full-result-fields/`

## Global Constraints

- Python 3.10/PySide6；无新依赖；Qt 测试 headless。
- 长字段：同音字、现代义项、文言语境例句、异体通假。
- 短字段：字、拼音、专名读音、更新时间，保持单行 `QLineEdit`。
- 长字段按宽度换行；水平滚动关闭；高度约 1–8 行，超出后字段内部垂直滚动。
- 保存仍用完整文本；TSV 换行/制表符转空格规则不变。
- 本地行、模型结果、多字结果使用同一套显示/编辑规则。

## Review Focus

1. 长字段完整换行、无水平截断 — Task 1。
2. 短字段仍是单行控件 — Task 1。
3. 编辑后的完整文本（含换行）进入保存行 — Task 2。
4. 结果区无水平滚动；多字卡片各自完整 — Task 2/3。
5. 本地行与模型结果行为一致 — Task 3。

---

### Task 1: FieldEditor 与字段分类

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- Produces: `FieldEditor(QPlainTextEdit)`：`text() -> str`、`setText(text: str) -> None`；宽度换行；关闭水平滚动；最小/最大高度夹紧。
- Produces: `LONG_FIELDS: set[str]`（同音字、现代义项、文言语境例句、异体通假）。
- `ResultCard.fields: dict[str, QLineEdit | QPlainTextEdit]`。

- [ ] **Step 1: 写失败测试**

在 `tests/ui/test_result_panel.py` 追加：

```python
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QScrollArea

from mobian.core.models import TSV_HEADER, RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem
from mobian.ui.result_panel import FieldEditor, ResultCard, ResultPanel

LONG = "第一段很长的义项；" * 20


def test_long_fields_use_wrapped_multiline_editor(qtbot):
    entry = RareCharEntry("龘", [Reading("dá", [], [LONG])], updated_at="t")
    item = LookupItem(entry=entry, error=None, source_png=b"img")
    card = ResultCard(item, 0, None)
    qtbot.addWidget(card)
    editor = card.fields["现代义项"]
    assert isinstance(editor, FieldEditor)
    assert editor.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth
    assert editor.toPlainText() == LONG


def test_short_fields_remain_line_edits(qtbot):
    card = ResultCard(make_item(), 0, None)
    qtbot.addWidget(card)
    for column in ("字", "拼音", "专名读音", "更新时间"):
        assert isinstance(card.fields[column], QLineEdit)
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL（`FieldEditor` 不存在；长字段仍是 `QLineEdit`）

- [ ] **Step 3: 实现**

在 `result_panel.py`：

- `LONG_FIELDS = {"同音字", "现代义项", "文言语境例句", "异体通假"}`。
- `FieldEditor`：`QPlainTextEdit`；`setLineWrapMode(WidgetWidth)`；`setHorizontalScrollBarPolicy(AlwaysOff)`；`setVerticalScrollBarPolicy(AsNeeded)`；按字体行高计算 `min_height`/`max_height`（约 1 行 / 8 行）；内容变化时 `setFixedHeight` 夹紧。
- `text()` 返回 `toPlainText()`；`setText()` 调用 `setPlainText()`。
- `ResultCard` 对 `column in LONG_FIELDS` 用 `FieldEditor`，其余用 `QLineEdit`；`fields` 类型改为并集。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: add multiline result field editor"
```

---

### Task 2: 完整取值与结果区滚动

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- Produces: `ResultPanel.edited_rows()` 对多行控件取 `toPlainText()`，单行取 `text()`。
- 结果区 `horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff`。

- [ ] **Step 1: 写失败测试**

追加：

```python
def test_edited_rows_keeps_full_multiline_text(qtbot):
    long_text = "第一行\n第二行\t尾"
    entry = RareCharEntry("龘", [Reading("dá", [], [long_text])], updated_at="t")
    item = LookupItem(entry=entry, error=None, source_png=b"img")
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    panel._cards[0].fields["现代义项"].setText("改后\n完整")
    assert panel.edited_rows()[0]["现代义项"] == "改后\n完整"


def test_result_scroll_area_has_no_horizontal_scroll(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    scroll = panel.findChild(QScrollArea)
    assert scroll is not None
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL（`edited_rows` 仍用 `.text()`；水平滚动未关闭）

- [ ] **Step 3: 实现**

- 增加 `_field_text(widget: QLineEdit | QPlainTextEdit) -> str`：`QLineEdit` 用 `.text()`，`QPlainTextEdit` 用 `.toPlainText()`。
- `edited_rows()` 使用 `_field_text`。
- `ResultPanel.__init__` 对 `_scroll` 设置 `setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)`；保留 `widgetResizable=True`。
- 确保 `set_edited_char`/`request_relookup` 仍只操作 `字` 的 `QLineEdit`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: read full result field text"
```

---

### Task 3: 多字与本地结果回归

**Files:**
- Test: `tests/ui/test_result_panel.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- Consumes: `FieldEditor`、`edited_rows()`、本地/模型 `LookupItem`。

- [ ] **Step 1: 写失败测试**

追加：

```python
def test_multiple_cards_each_keep_long_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item("甲"), make_item("乙")])
    for card in panel._cards:
        assert isinstance(card.fields["现代义项"], FieldEditor)
        assert card.fields["现代义项"].toPlainText() == "龙飞之貌"


def test_local_row_uses_same_multiline_fields(qtbot):
    row = {column: "" for column in TSV_HEADER}
    row.update({"字": "甲", "拼音": "jiǎ", "现代义项": LONG})
    item = LookupItem(entry=None, error=None, source_png=b"", source="local", row=row)
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    assert isinstance(panel._cards[0].fields["现代义项"], FieldEditor)
    assert panel._cards[0].fields["现代义项"].toPlainText() == LONG
```

- [ ] **Step 2: 运行确认失败/回归**

Run: `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q`
Expected: 新增测试先失败；修正后全部 passed

- [ ] **Step 3: 调整**

- 若测试 helper 仍对长字段调用 `.text()`，改为 `.toPlainText()`。
- 确认 `MainWindow` 保存、重查、来源标签路径不依赖长字段单行控件。

- [ ] **Step 4: 提交**

```powershell
git add tests/ui/test_result_panel.py tests/ui/test_main_window.py
git commit -m "test: cover multiline result fields"
```

---

### Task 4: 质量门禁

- [ ] **Step 1: 完整门禁**

Run: `uv run pytest`
Expected: 全部 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 2: 提交**

若门禁产生格式化/类型修正：

```powershell
git add src/mobian/ui/result_panel.py tests/ui
git commit -m "chore: satisfy result panel gates"
```
