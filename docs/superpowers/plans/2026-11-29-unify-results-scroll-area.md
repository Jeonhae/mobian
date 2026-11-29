# Unify Results Scroll Area Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把词语卡移入逐字结果卡所在的同一滚动区域，并移除词语释义的内部滚动条。

**Architecture:** `ResultPanel` 使用 `_scroll → _container → _content_layout`，词语卡位于 `_content_layout` 首位，逐字卡位于独立的 `_cards_layout`。词语释义改为只读可选择的 `QLabel`，高度随内容展开，由外层滚动承载。

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy

---

## File Structure

```text
Modify:
  src/mobian/ui/result_panel.py
  tests/ui/test_result_panel.py
  tests/integration/test_end_to_end.py (if affected)
  README.md (if visual behavior needs a sentence)
```

## Task 1: Move Word Card into Results Scroll

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write failing layout tests**

Add:

```python
def test_word_card_is_inside_results_scroll_container(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )
    assert panel.word_card.parent() is panel._container
    assert panel._content_layout.indexOf(panel.word_card) == 0
    assert panel._content_layout.indexOf(panel._cards_layout) > 0
    assert panel._container.findChildren(QScrollArea) == []


def test_hidden_word_card_does_not_leave_space(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.SINGLE,
    )
    assert panel.word_card.isHidden()
    assert panel._content_layout.indexOf(panel._cards_layout) == 1
```

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "inside_results_scroll or hidden_word"
```

Expected: FAIL because word card is in `_layout`, not `_container`.

- [ ] **Step 3: Refactor ResultPanel layout**

In `ResultPanel.__init__`:

```python
self._layout = QVBoxLayout(self)
self._scroll = QScrollArea()
self._scroll.setWidgetResizable(True)
self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
self._container = QWidget()
self._content_layout = QVBoxLayout(self._container)
self.word_card = WordResultCard(self)
self._content_layout.addWidget(self.word_card)
self.word_card.hide()
self._cards_layout = QVBoxLayout()
self._content_layout.addLayout(self._cards_layout)
self._content_layout.addStretch(1)
self._scroll.setWidget(self._container)
self._layout.addWidget(self._scroll)
```

Remove the old `_layout.addWidget(self.word_card)` and old `_cards_layout = QVBoxLayout(self._container)` initialization.

Keep `_cards_layout` containing only group/placeholder cards; do not add word card to `_cards`.

- [ ] **Step 4: Update old layout assertions**

Update tests that used:

```python
assert panel._layout.indexOf(panel.word_card) < panel._layout.indexOf(panel._scroll)
```

to assert:

```python
assert panel.word_card.parent() is panel._container
assert panel._content_layout.indexOf(panel.word_card) == 0
```

- [ ] **Step 5: Run focused tests**

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: PASS, with any remaining failures limited to tests that assert the old DefinitionView behavior (Task 2).

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: move word card into results scroll"
```

## Task 2: Replace DefinitionView with Auto-Height Read-Only Label

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write failing no-inner-scroll tests**

```python
def test_word_definition_has_no_internal_scrollbar(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    assert isinstance(panel.word_card.definition_label, QLabel)
    assert panel.word_card.definition_label.wordWrap()
    flags = panel.word_card.definition_label.textInteractionFlags()
    assert flags & Qt.TextSelectableByMouse
    assert not hasattr(panel.word_card.definition_label, "verticalScrollBar")


def test_long_word_definition_uses_outer_scroll(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    long_definition = "很长的词语释义；" * 400
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", (long_definition,), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )
    panel.resize(700, 500)
    panel.show()
    qtbot.wait(100)
    assert panel.word_card.definition_label.height() > 100
    assert panel._scroll.verticalScrollBar().maximum() > 0
```

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "no_internal_scrollbar or outer_scroll"
```

Expected: FAIL because `definition_label` is `DefinitionView` and has internal scrolling.

- [ ] **Step 3: Replace definition widget**

In `WordResultCard.__init__`:

```python
self.definition_label = QLabel()
self.definition_label.setWordWrap(True)
self.definition_label.setTextInteractionFlags(
    Qt.TextInteractionFlag.TextSelectableByMouse
    | Qt.TextInteractionFlag.TextSelectableByKeyboard
)
self.definition_label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
```

In `_refresh`, set:

```python
self.definition_label.setText("；".join(entry.definitions))
```

Remove the `DefinitionView` class and any imports only used by it (`QResizeEvent`, `QShowEvent`) if no other widget uses them. Keep `QPlainTextEdit` for `FieldEditor`.

- [ ] **Step 4: Update affected tests**

Remove/replace tests that assert `DefinitionView` frame, document margin, fixed max height, or internal scrollbar. Verify:

- word card definition is a `QLabel`
- long definition expands the card
- outer `_scroll` scrollbar handles overflow
- word card has no `QPlainTextEdit`/vertical scrollbar

- [ ] **Step 5: Run focused tests**

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: use outer scroll for word definitions"
```

## Task 3: Integration, Docs, and Gates

**Files:**
- Modify: `tests/integration/test_end_to_end.py` if affected
- Modify: `README.md` if needed

- [ ] **Step 1: Add/verify scroll-position test**

Using the ResultPanel:

```python
def test_word_card_update_preserves_scroll_position(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.resize(500, 300)
    panel.show()
    panel.set_group_states([...many...], RecognitionMode.MULTI)
    panel._scroll.verticalScrollBar().setValue(50)
    before = panel._scroll.verticalScrollBar().value()
    panel.set_word_result(WordEntry(...))
    assert panel._scroll.verticalScrollBar().value() == before
```

If the scrollbar range is not ready, call `qtbot.wait(0)`/`processEvents` before reading/writing.

- [ ] **Step 2: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all pass.

- [ ] **Step 3: Update README if needed**

State that word card and per-character results share one scroll area, word card scrolls with results, and word definitions do not have their own scrollbar. Do not claim sticky behavior.

- [ ] **Step 4: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Launch with temp APPDATA and `MOBIAN_SMOKE_TEST=1`; expect exit 0. Record that this is startup smoke, not interactive GUI. Remove `mobian.spec`.

- [ ] **Step 5: Commit docs if changed**

```powershell
git add README.md
git commit -m "docs: document unified results scroll"
```

## Workflow Follow-up

- Run `openspec validate unify-results-scroll-area --strict`.
- Archive the change and sync `word-lookup` after review.
