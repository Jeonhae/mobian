# Unify Word Card Style Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让词语卡与单字/逐字结果卡使用同一套卡片布局、背景和“标签 + 值”结构。

**Architecture:** 在 `result_panel.py` 抽取共享卡片布局 helper；`WordResultCard` 改为“词语结果”标题和四个标签字段；`DefinitionView` 去除编辑器边框/背景并保留内部滚动。`ResultCard` 也使用共享布局。

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy

---

## File Structure

```text
Modify:
  src/mobian/ui/result_panel.py
  tests/ui/test_result_panel.py
  README.md (if needed)
```

## Task 1: Shared Card Layout and DefinitionView

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write failing layout/style tests**

Add:

```python
def test_word_and_result_cards_share_layout_margins(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT"))
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )
    word_layout = panel.word_card.layout()
    result_layout = panel._cards[0].layout()
    assert word_layout.contentsMargins() == result_layout.contentsMargins()
    assert word_layout.spacing() == result_layout.spacing()
    assert panel.word_card.palette() == panel._cards[0].palette()


def test_definition_view_has_no_editor_frame(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    view = panel.word_card.definition_label
    assert view.isReadOnly()
    assert view.frameShape() == QFrame.Shape.NoFrame
    assert "transparent" in view.styleSheet().lower()
```

- [ ] **Step 2: Run tests and confirm failure**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "share_layout or no_editor_frame"
```

Expected: FAIL because layout is not shared and DefinitionView still has a frame/style.

- [ ] **Step 3: Add shared helper and style DefinitionView**

Add `from PySide6.QtWidgets import QFrame` (if missing), then in `result_panel.py`:

```python
def _make_card_layout(card: QGroupBox) -> QVBoxLayout:
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 12, 12, 12)
    layout.setSpacing(8)
    return layout
```

Use it in `ResultCard.__init__` and `WordResultCard.__init__`:

```python
layout = _make_card_layout(self)
```

In `DefinitionView.__init__`:

```python
self.setFrameShape(QFrame.Shape.NoFrame)
self.setStyleSheet("background: transparent;")
self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
```

Keep `setReadOnly(True)`, max height, and internal scrolling.

- [ ] **Step 4: Run focused tests**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "share_layout or no_editor_frame"
```

Expected: PASS. If existing ResultCard tests depend on old margins/spacing, update only those assertions.

- [ ] **Step 5: Commit shared layout/style**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: share result card layout"
```

## Task 2: Word Card Labels and Title

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write failing label tests**

```python
def test_word_card_has_full_label_structure(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("士卒", "shì zú", ("士兵。", "与士卒同甘共苦。"), "汉语拼音辞典", "2021", "MIT")
    )
    assert panel.word_card.title() == "词语结果"
    assert list(panel.word_card.field_labels) == ["词语", "拼音", "释义", "来源"]
    assert panel.word_card.word_label.text() == "士卒"
    assert panel.word_card.pinyin_label.text() == "shì zú"
    assert "与士卒同甘共苦。" in panel.word_card.definition_label.text()
    assert panel.word_card.source_label.text() == "汉语拼音辞典 2021（MIT）"


def test_word_card_non_ready_hides_field_rows(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_status(WordStatus.PENDING)
    assert panel.word_card.text() == "更新中"
    for title in ("拼音", "释义", "来源"):
        assert panel.word_card.field_labels[title].isHidden()
```

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "full_label or hides_field_rows"
```

Expected: FAIL because title is "词语" and labels do not exist.

- [ ] **Step 3: Implement labeled fields**

In `WordResultCard`:

```python
super().__init__("词语结果", parent)
layout = _make_card_layout(self)
self.field_labels: dict[str, QLabel] = {}

def add_row(title: str, value: QWidget) -> None:
    label = QLabel(title)
    self.field_labels[title] = label
    layout.addWidget(label)
    layout.addWidget(value)

add_row("词语", self.word_label)
add_row("拼音", self.pinyin_label)
add_row("释义", self.definition_label)
add_row("来源", self.source_label)
```

`_refresh()`:

```python
for title, label in self.field_labels.items():
    label.setVisible(title == "词语" or self._status is WordStatus.READY)
```

For READY, set source value to:

```python
self.source_label.setText(
    f"{entry.source} {entry.source_version}（{entry.source_license}）"
)
```

For non-READY, show only word label/status and hide pinyin/definition/source labels and values.

- [ ] **Step 4: Run focused tests**

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: unify word and result card styles"
```

## Task 3: Regression, Docs, and Gates

**Files:**
- Modify: `README.md` (if needed)
- Verify: full project

- [ ] **Step 1: Update README if needed**

If README describes the word card visuals, state that it uses the same card layout as per-character result cards. Do not claim pixel-identical rendering.

- [ ] **Step 2: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all pass.

- [ ] **Step 3: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Launch with temp APPDATA and `MOBIAN_SMOKE_TEST=1`; expect exit 0. Record that this is startup smoke, not interactive GUI. Remove `mobian.spec`.

- [ ] **Step 4: Commit docs if changed**

```powershell
git add README.md
git commit -m "docs: document unified word card style"
```

## Workflow Follow-up

- Run `openspec validate unify-word-card-style --strict`.
- Archive the change and sync `word-lookup` after review.
