# Unify Handwriting Modes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Remove the single/multi mode split, make whole-text recognition the only handwriting query flow, route by visible characters, and delete the single-only code path.

**Architecture:** `MainWindow` always creates `TextRecognitionWorker`; the candidate panel becomes text-only; `visible_chars(text)` decides 0/1/2+ visible characters; 1 character goes through `GroupLookupWorker`, 2+ through `WordLookupWorker`. `fallback_chars` remains only for the deduplicating “逐字查看” path. `RecognitionMode`, group recognition workers, single recognition service methods, and the single `recognize()` path are removed.

**Tech Stack:** Python 3.12, PySide6, winrt Windows Ink, pytest + pytest-qt, ruff, mypy.

**Design:** `docs/superpowers/specs/2026-11-30-unify-handwriting-modes-design.md`

**OpenSpec change:** `openspec/changes/unify-handwriting-modes/`

---

## File Structure

Modify:

- `src/mobian/ui/main_window.py` — single unified query flow, visible-char routing, warning/failure handling.
- `src/mobian/ui/candidate_panel.py` — text-only candidate panel and copy.
- `src/mobian/ui/result_panel.py` — remove mode/numbering from char cards.
- `src/mobian/ui/worker.py` — keep `TextRecognitionWorker`, `GroupLookupWorker`, `WordLookupWorker`; remove single-only workers.
- `src/mobian/services/lookup_service.py` — keep `recognize_text` and lookup methods; remove single plan/recognize methods.
- `src/mobian/infra/windows_ink.py` — keep `recognize_text`; remove `recognize()`.
- `src/mobian/core/models.py` — remove `Candidate`/`RecognitionResult` if unused.
- `src/mobian/core/recognition.py` — remove the module if unused.
- Tests listed per task.
- `README.md`.
- `openspec/specs/*` purposes at archive.

Delete after confirming no references:

- `src/mobian/core/recognition.py`
- `tests/core/test_recognition.py`
- single-mode/group tests

---

## Task 1: Visible-Character Routing and 1-Char Warning

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `src/mobian/core/text.py`
- Modify: `tests/ui/test_main_window.py`
- Modify: `tests/core/test_text.py`

- [x] **Step 1: Write failing routing tests**

Add to `tests/ui/test_main_window.py`:

```python
def test_multi_punctuated_single_char_routes_to_char(qtbot):
    service = FakeTextService(texts=["四，"])
    window = make_window(qtbot, service)
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert window.result_panel.item_at(0).confirmed_char == "四"
    assert window.result_panel.word_card.isHidden()
    assert service.lookup_chars[0][0] == "四"


def test_multi_punctuated_word_routes_to_word(qtbot):
    service = FakeTextService(texts=["四川，"])
    dictionary = FakeWordDictionary(
        {"四川，": make_word_entry("四川")}
    )
    window = make_window(qtbot, service, word_dictionary=dictionary)
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY,
        timeout=2000,
    )
    assert window.result_panel.word_card.word_label.text() == "四川"


def test_multi_zero_visible_chars_does_not_query(qtbot):
    service = FakeTextService(texts=["，，"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert service.lookup_chars == []
    assert window.result_panel.word_card.isHidden()
    assert "没有可查询的文字" in window.statusBar().currentMessage()
```

Add to `tests/core/test_text.py`:

```python
def test_visible_chars_keeps_repeated_characters():
    assert visible_chars("哈 哈，") == ["哈", "哈"]


def test_fallback_chars_still_dedupes():
    assert fallback_chars("哈哈") == ["哈"]
```

Update the import in `tests/core/test_text.py` to include `visible_chars`.

- [x] **Step 2: Write failing 1-char warning test**

```python
def test_one_char_multiple_candidates_warning_persists(qtbot):
    service = FakeTextService(texts=["四", "匹"])
    window = make_window(qtbot, service)
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: "本地识别有多个候选" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert "本地识别有多个候选" in window.statusBar().currentMessage()
    assert "本地识别有多个候选" not in (
        window.result_panel.item_at(0).warning or ""
    )

    window.candidate_panel.text_group.candidate_buttons[1].click()
    qtbot.waitUntil(
        lambda: "本地识别有多个候选" not in window.statusBar().currentMessage(),
        timeout=2000,
    )
```

- [x] **Step 3: Run tests to verify they fail**

```powershell
uv run pytest tests/ui/test_main_window.py -q -k "punctuated or zero_visible or warning_persists"
```

Expected: routing tests fail because `_apply_multi_text` uses `len(text)`; warning test fails because the warning is not set.

- [x] **Step 4: Add visible-char helper and state**

In `src/mobian/core/text.py`, add:

```python
def visible_chars(text: str) -> list[str]:
    result: list[str] = []
    for char in text:
        if char.isspace() or unicodedata.category(char).startswith("P"):
            continue
        result.append(char)
    return result


def fallback_chars(text: str) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for char in visible_chars(text):
        if char in seen:
            continue
        seen.add(char)
        result.append(char)
    return result
```

In `MainWindow.__init__`, add:

```python
        self._visible_chars: list[str] = []
        self._single_candidate_warning: str | None = None
```

In `_reset_multi_result`, reset both:

```python
        self._visible_chars = []
        self._single_candidate_warning = None
```

Replace `_apply_multi_text` with:

```python
    def _apply_multi_text(
        self,
        text: str,
        candidate_warning: str | None = None,
    ) -> None:
        self._reset_multi_result()
        self._current_text = text
        visible = visible_chars(text)
        self._visible_chars = visible
        self._single_candidate_warning = candidate_warning

        if not visible:
            self.result_panel.set_group_states([], RecognitionMode.MULTI)
            self.result_panel.clear_word()
            self.statusBar().showMessage("没有可查询的文字")
            return
        if len(visible) == 1:
            self._start_char_lookups([visible[0]])
        else:
            self._start_word_lookup(text)
```

In `_on_text_candidates_ready`, compute the 1-char warning before applying top-1:

```python
        candidates: list[TextCandidate] = list(result.candidates)
        self.candidate_panel.set_text_candidates(candidates)
        if not candidates:
            self._reset_multi_result()
            self.statusBar().showMessage("无本地候选，请手动输入")
            return

        top = candidates[0].text
        visible = visible_chars(top)
        warning = (
            MULTI_CANDIDATE_WARNING
            if len(visible) == 1 and len(candidates) > 1
            else None
        )
        self._apply_multi_text(top, warning)
```

`_on_text_candidate_selected` and `_on_text_manual_submitted` call `_apply_multi_text(text)` without a warning.

In `_refresh_multi_status`, add warning priority before other status logic:

```python
        if self._single_candidate_warning:
            self.statusBar().showMessage(self._single_candidate_warning)
            return
        if not self._current_text:
            self.statusBar().showMessage("本地无候选，请重新书写")
            return
        if not self._visible_chars:
            self.statusBar().showMessage("没有可查询的文字")
            return
        if len(self._visible_chars) == 1:
            ...
```

For the 1-char completion branch, use the visible char:

```python
        if len(self._visible_chars) == 1:
            item = self.result_panel.item_at(0)
            if item is None:
                self.statusBar().showMessage("查询中…")
            elif item.ok():
                self.statusBar().showMessage(f"完成「{self._visible_chars[0]}」")
            else:
                message = getattr(item.error, "message", None) or "查询失败"
                self.statusBar().showMessage(message)
            return
```

- [x] **Step 5: Run tests to verify they pass**

```powershell
uv run pytest tests/ui/test_main_window.py -q -k "punctuated or zero_visible or warning_persists"
```

Expected: 4 passed.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: route unified text by visible characters"
```

---

## Task 2: Remove Mode UI and Always Use Text Recognition

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`

- [x] **Step 1: Write failing mode-removal tests**

Add to `tests/ui/test_main_window.py`:

```python
def test_no_mode_radios_and_text_worker_is_used(qtbot):
    service = FakeTextService()
    window = make_window(qtbot, service)
    assert not hasattr(window, "mode_single")
    assert not hasattr(window, "mode_multi")
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert service.text_calls == 1
```

- [x] **Step 2: Run test to verify it fails**

```powershell
uv run pytest tests/ui/test_main_window.py -q -k "no_mode_radios"
```

Expected: FAIL because mode radios still exist.

- [x] **Step 3: Remove mode UI and branch**

In `src/mobian/ui/main_window.py`:

- Remove `QRadioButton` from imports.
- Remove `mode_single`/`mode_multi` construction, signal connections, and mode row widgets.
- Remove `_on_mode_toggled`.
- Keep `_query_mode = RecognitionMode.MULTI` temporarily; remove the radio-driven assignments. Task 6 will remove `_query_mode` after failure/status handling is unified.
- In `_on_query`, remove the mode computation and always use `TextRecognitionWorker`:

```python
    def _on_query(self) -> None:
        started = time.perf_counter()
        png = self.canvas.render_png()
        log_timing(
            "render",
            (time.perf_counter() - started) * 1000,
            mode="text",
            bytes=len(png),
        )
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        self._cancel_workers()
        token = self._query_token
        self._query_png = png
        self._query_strokes = list(self.canvas.strokes)
        self.candidate_panel.set_state(CandidatePanelState.RECOGNIZING)
        self.result_panel.set_group_states([], RecognitionMode.MULTI)
        self.result_panel.clear_word()
        self.statusBar().showMessage("识别中…")

        worker = TextRecognitionWorker(
            self.lookup_service,
            self._query_strokes,
        )
        worker.textCandidatesReady.connect(
            lambda result, w=worker, t=token: self._on_text_candidates_ready(
                w, t, result
            )
        )
        worker.failed.connect(
            lambda error, w=worker, t=token: self._on_recognition_failed(
                w, t, error
            )
        )
        worker.finished.connect(lambda w=worker: self._on_recognition_finished(w))
        self._recognition_worker = worker
        self.query_button.setEnabled(False)
        worker.start()
```

- Remove the mode guard from `_on_text_candidate_selected`, `_on_text_manual_submitted`, and `_on_char_view_requested`.
- Remove `_on_groups_ready`, `_on_group_selected`, and `_refresh_word` (they only serve the removed single/group flow).
- Remove their connections in `__init__`:
  ```python
  self.candidate_panel.groupSelected.connect(...)
  self.candidate_panel.manualSubmitted.connect(...)
  ```
- In `_on_clear`, remove the mode-driven `_query_mode` assignment but keep the temporary `RecognitionMode.MULTI` argument on `set_group_states` until Task 4 removes the mode parameter.
- Keep the `RecognitionMode` import for now; Task 4 will remove the parameter and Task 6 will remove the enum.
- Update `_recognition_worker` annotation to `TextRecognitionWorker | None`.
- In `_on_recognition_finished` and `_on_recognition_failed`, change the worker type to `TextRecognitionWorker`.
- In `closeEvent`, remove `GroupRecognitionWorker` from the worker union.
- Remove the now-unused `GroupRecognitionWorker` import.

- [x] **Step 4: Rewrite/delete tests that reference removed modes**

Use:

```powershell
rg -n "mode_single|mode_multi|_on_mode_toggled|GroupCandidates|GroupRecognitionWorker|RecognitionMode.SINGLE|RecognitionMode.MULTI" tests/ui/test_main_window.py
```

- Delete tests that exist only for the old single/group mode.
- Rewrite tests for favorites, TSV, retry, and 1-char results to use `FakeTextService(texts=["甲"])` and the unified flow.
- Keep the new unified tests from Task 1.
- Add a 1-char favorite regression:

```python
def test_unified_one_char_favorite_saves(qtbot):
    service = FakeTextService(texts=["甲"])
    notebook = FakeNotebook()
    window = make_window(qtbot, service, notebook)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    window.result_panel._cards[0].favorite_button.click()
    assert notebook.saved is not None
    assert notebook.saved[0]["字"] == "甲"
```

- [x] **Step 5: Run the focused tests**

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: all remaining tests pass. The old single-mode tests are deleted or rewritten.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "refactor: remove handwriting mode selection"
```

---

## Task 3: Make the Candidate Panel Text-Only

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Modify: `tests/ui/test_candidate_panel.py`

- [x] **Step 1: Write failing panel tests**

Add to `tests/ui/test_candidate_panel.py`:

```python
def test_idle_placeholder_mentions_word_or_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert panel.placeholder_text == "写一个字或词，显示本地候选"


def test_text_manual_row_uses_neutral_copy(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    assert panel.manual_input.placeholderText() == "输入一个字或词"
    assert panel.manual_button.text() == "查询"


def test_panel_has_no_group_mode_api(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert not hasattr(panel, "set_groups")
    assert not hasattr(panel, "group_widgets")
    assert not hasattr(panel, "groupSelected")
```

- [x] **Step 2: Run tests to verify they fail**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q -k "placeholder_mentions or neutral_copy or no_group_mode"
```

Expected: FAIL with old placeholder/copy and group APIs.

- [x] **Step 3: Remove the group widget and mode API**

In `src/mobian/ui/candidate_panel.py`:

- Remove imports `Candidate`, `GroupCandidates`, `RecognitionGroup`, `RecognitionMode`, `ModelOutputError`, `normalize_char`.
- Delete the entire `CandidateGroupWidget`.
- Change:
  ```python
  IDLE_PLACEHOLDER = "写一个字或词，显示本地候选"
  FAILED_PLACEHOLDER = "识别失败，请重写"
  ```
- In `TextCandidateGroupWidget`, remove the `"整体候选"` label; change the manual row:
  ```python
  manual_row.addWidget(QLabel("都不是，手动输入一个字或词："))
  self.manual_input.setPlaceholderText("输入一个字或词")
  self.manual_button = QPushButton("查询")
  ```
- In `CandidatePanel`, keep only:
  ```python
  textCandidateSelected = Signal(str)
  textManualSubmitted = Signal(str)
  ```
  Remove `groupSelected`, `candidateSelected`, `manualSubmitted`, `group_widgets`, `group_count`, `set_groups`, `set_candidates`, `_append_group`, `_on_group_candidate`, `_on_group_manual`.
- Keep `_text_group`, `set_text_candidates`, `text_group`, `candidate_buttons`, `manual_inputs`, `manual_input`, `manual_button`, `set_busy`, `clear`, state/geometry logic.
- Replace `_clear_groups`/`_clear_text_group` with one content clear that also removes the trailing stretch:
  ```python
  def _clear_content(self) -> None:
      # The text group lives in the same layout as the stretch; drain both.
      self._text_group = None
      while self._groups_layout.count():
          item = self._groups_layout.takeAt(0)
          widget = item.widget() if item is not None else None
          if widget is not None:
              widget.deleteLater()
  ```
  Use `_clear_content()` in `set_text_candidates` and `set_state`.
- `_content_height` only counts `self._text_group`.

- [x] **Step 4: Update/delete group tests**

Use:

```powershell
rg -n "CandidateGroupWidget|set_groups|group_widgets|groupSelected|candidateSelected|manualSubmitted|group_count" tests/ui/test_candidate_panel.py
```

- Delete tests that only cover the group widget/API.
- Keep and update text candidate tests, empty-state, height, lifecycle, and busy tests.
- Replace `set_groups(...)` calls in remaining tests with `set_text_candidates([TextCandidate(...)])`.

- [x] **Step 5: Run panel tests**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: all remaining tests pass.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "refactor: make candidate panel text-only"
```

---

## Task 4: Remove Mode and Numbering from ResultPanel

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_result_panel.py`

- [x] **Step 1: Write failing result-panel tests**

Add to `tests/ui/test_result_panel.py`:

```python
def test_char_states_are_unnumbered(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.PENDING)]
    )
    assert not hasattr(panel, "_numbered")
    assert "第 1 字" not in panel._cards[0]._text
```

- [x] **Step 2: Run test to verify it fails**

```powershell
uv run pytest tests/ui/test_result_panel.py -q -k "char_states_are_unnumbered"
```

Expected: FAIL if mode/`_numbered` still exists.

- [x] **Step 3: Remove mode parameter and numbering**

In `src/mobian/ui/result_panel.py`:

- Remove `RecognitionMode` import.
- Remove `self._numbered` from `ResultPanel.__init__`.
- Change:
  ```python
  def set_group_states(self, states: list[GroupResultView]) -> None:
      self._validate_states(states)
      self._states = list(states)
      self._sync_items()
      self._rebuild_cards()
  ```
- Change `_make_card`:
  ```python
  def _make_card(self, view: GroupResultView) -> ResultCard | PlaceholderCard:
      ...
      return PlaceholderCard(view, self)
  ```
- `PlaceholderCard` no longer takes `numbered`; `_placeholder_text` never adds “第 N 字”.
- `_rebuild_cards`/`_replace_card` call `_make_card(view)`.
- Update `MainWindow` calls:
  - `result_panel.set_group_states([], RecognitionMode.MULTI)` -> `set_group_states([])`.
  - `set_group_states([...], RecognitionMode.SINGLE)` -> `set_group_states([...])`.
  - Remove `RecognitionMode` import where no longer used.

- [x] **Step 4: Update result-panel tests**

Use:

```powershell
rg -n "set_group_states|RecognitionMode|numbered|第 1 字" tests/ui/test_result_panel.py tests/ui/test_main_window.py
```

Remove mode arguments and numbered expectations. Delete tests that only assert “第 N 字” numbering.

- [x] **Step 5: Run focused tests**

```powershell
uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q
```

Expected: all remaining tests pass.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/result_panel.py src/mobian/ui/main_window.py tests/ui/test_result_panel.py tests/ui/test_main_window.py
git commit -m "refactor: remove mode and numbering from result cards"
```

---

## Task 5: Unify Recognition Failure Behavior

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`

- [x] **Step 1: Write unified failure test**

Add to `tests/ui/test_main_window.py`:

Add `from mobian.infra.windows_ink import LocalRecognitionError` if it is not already imported, then:

```python
class InkFailingTextService(FakeTextService):
    def recognize_text(self, strokes):
        raise LocalRecognitionError("Windows Ink 识别失败")


def test_unified_ink_failure_has_no_modal(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    window = make_window(qtbot, InkFailingTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.FAILED,
        timeout=2000,
    )
    assert calls == []
    assert "Windows Ink 识别失败" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()
    assert window.candidate_panel.manual_inputs == []
```

- [x] **Step 2: Run test to confirm the unified contract**

```powershell
uv run pytest tests/ui/test_main_window.py -q -k "unified_ink_failure"
```

Expected: PASS. The `SINGLE` modal branch is already unreachable because `_query_mode` is fixed to `MULTI`; this test documents the unified failure contract rather than reproducing a live modal.

- [x] **Step 3: Simplify `_on_recognition_failed`**

Replace the mode branches with:

```python
    def _on_recognition_failed(
        self,
        worker: TextRecognitionWorker,
        token: int,
        error: Any,
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        message = getattr(error, "message", str(error))
        display_message = message or FAILED_PLACEHOLDER
        self.candidate_panel.set_state(
            CandidatePanelState.FAILED, message or None
        )
        self._reset_multi_result()
        self.statusBar().showMessage(display_message)
```

Remove `_show_failure` if no longer used. `QMessageBox` remains for favorite/unfavorite errors.

- [x] **Step 4: Run focused tests**

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: all remaining tests pass.

- [x] **Step 5: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "refactor: unify recognition failure handling"
```

---

## Task 6: Delete Single-Only Code and Tests

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Modify: `src/mobian/services/lookup_service.py`
- Modify: `src/mobian/infra/windows_ink.py`
- Modify: `src/mobian/core/models.py`
- Delete: `src/mobian/core/recognition.py`
- Modify/delete: tests listed below

- [x] **Step 1: Find every remaining reference**

```powershell
rg -n "RecognitionMode|GroupCandidates|RecognitionGroup|RecognitionPlan|GroupRecognitionWorker|RecognitionWorker|LookupWorker|recognize_single|recognize_local|build_recognition_plan|recognize_plan|_candidates_from_texts|\brecognize\(" src tests --glob "!**/__pycache__/**"
```

Use the output to drive the deletions below.

- [x] **Step 2: Remove single-only workers**

In `src/mobian/ui/worker.py`:

- Delete `LookupWorker`, `GroupRecognitionWorker`, `RecognitionWorker`.
- Remove imports `Callable`, `RecognitionResult`, `GroupCandidates`, `RecognitionGroup`, `RecognitionMode`.
- Keep `TextRecognitionWorker`, `GroupLookupWorker`, `WordLookupWorker`.
- Keep `map_exception`, `LookupService`, `LookupItem`, `WordDictionary`, `Stroke`.

- [x] **Step 3: Remove now-unused single/group state from MainWindow**

After the single/group flow is gone, simplify `MainWindow`:

- Remove `_query_mode` and `RecognitionMode`; make `_refresh_status` call `_refresh_multi_status` directly; remove mode checks from `_on_clear` and the result-panel calls.
- Keep `_group_generations` and `_group_workers` for `GroupLookupWorker` indexing/retry.
- Remove `_group_candidate_warnings`, `_group_recognition_warnings`, `_group_empty`, `_current_chars`, and `_group_label` if `rg` shows no remaining reads.
- Simplify `_on_group_result` to set the item directly without combining `_group_candidate_warnings`.
- Simplify `_ensure_group_slot` to append only `_group_generations` if the other arrays are removed.
- Remove the `_refresh_word` path and its `WordStatus.WAITING` branch; the unified word lookup only uses `_start_word_lookup`.

- [x] **Step 4: Remove single-only service methods**

In `src/mobian/services/lookup_service.py`:

- Delete `_local_recognize`, `recognize_local`, `recognize_single`, `build_recognition_plan`, `recognize_plan`.
- Remove imports `time`, `Candidate`, `RecognitionResult`, `GroupCandidates`, `RecognitionGroup`, `RecognitionMode`, `RecognitionPlan`.
- Keep `recognize_text`, `TextRecognitionResult`, `lookup_confirmed`, `relookup_item`, `relookup`, and dictionary helpers.
- Rename `MULTI_CANDIDATE_WARNING` to `MULTIPLE_CANDIDATES_WARNING` and update `MainWindow` imports.

- [x] **Step 5: Remove single recognizer method**

In `src/mobian/infra/windows_ink.py`:

- Delete `_candidates_from_texts` and `recognize()`.
- Remove `Candidate` import.
- Keep `_build_ink_container`, `recognize_text`, `_recognize_async`.
- `LocalHandwritingRecognizer` keeps only `recognize_text` (rename to `LocalTextRecognizer` only if all references are updated; otherwise keep the name).

- [x] **Step 6: Remove unused core models**

Check references:

```powershell
rg -n "\bCandidate\b|\bRecognitionResult\b" src tests --glob "!**/__pycache__/**"
```

If no production/test references remain, remove `Candidate` and `RecognitionResult` from `src/mobian/core/models.py`. Delete `src/mobian/core/recognition.py` and `tests/core/test_recognition.py`.

- [x] **Step 7: Delete/rewrite tests**

Use the scan from Step 1. Delete tests that import or use removed symbols:

- `tests/ui/test_main_window.py`: old single/group worker tests, `GroupCandidates` helpers, `LookupWorker` tests.
- `tests/ui/test_candidate_panel.py`: already text-only from Task 3.
- `tests/services/test_lookup_service.py`: `recognize_single`, `recognize_local`, `build_recognition_plan`, `recognize_plan` tests.
- `tests/infra/test_windows_ink.py`: `recognize`/`_candidates_from_texts` tests; keep `recognize_text` tests.
- `tests/core/test_models.py`: `Candidate`/`RecognitionResult` tests if models are deleted.
- `tests/core/test_recognition.py`: delete.
- `tests/integration/test_end_to_end.py`: remove single/group path tests; keep unified text/word/char/favorite tests.
- `tests/integration/test_candidate_panel_lifecycle.py`: remove `mode_multi`/`_on_groups_ready`/group-mode assumptions; rewrite lifecycle coverage against the text-only panel and unified flow.

Do not add skips; delete obsolete tests or rewrite them against the unified flow.

- [x] **Step 8: Verify no dead references**

```powershell
rg -n "RecognitionMode|GroupCandidates|RecognitionGroup|RecognitionPlan|GroupRecognitionWorker|RecognitionWorker|LookupWorker|recognize_single|recognize_local|build_recognition_plan|recognize_plan|_candidates_from_texts" src tests --glob "!**/__pycache__/**"
```

Expected: no output.

- [x] **Step 9: Run affected and full tests**

```powershell
uv run pytest tests/ui tests/services tests/infra tests/integration -q
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all pass.

- [x] **Step 10: Commit**

```powershell
git add src/mobian/ui/worker.py src/mobian/services/lookup_service.py src/mobian/infra/windows_ink.py src/mobian/core/models.py tests
git add -u src/mobian/core/recognition.py tests/core/test_recognition.py
git commit -m "refactor: remove single-mode handwriting path"
```

---

## Task 7: README, Spec Purposes, Gates, and Exe

**Files:**
- Modify: `README.md`
- Modify: `openspec/specs/handwriting-input/spec.md` purpose
- Modify: `openspec/specs/local-handwriting-recognition/spec.md` purpose
- Modify: `openspec/specs/word-lookup/spec.md` purpose

- [x] **Step 1: Update README**

Replace the mode-based description with:

```markdown
多字和单字不再分模式：把整幅笔迹交给 Windows Ink，候选面板显示最多 3 个整体文本候选，自动查询第 1 个。按可见字符数（跳过空白和标点）路由：0 个提示没有可查询文字，1 个显示单字结果，2 个及以上显示词语卡。1 个字有多个候选时只在状态栏提示；2 个及以上可展开“逐字查看”，逐字卡跳过标点、去重，并保留收藏、TSV 和重试。识别失败显示候选面板失败占位和状态栏提示，不弹模态框。
```

Remove all text that says the user must choose 单字/多字 mode. Update the “手写识别” bullets to the unified flow.

- [x] **Step 2: Update main spec purposes**

Edit the three main spec files directly:

- `handwriting-input`: purpose describes a single handwriting query flow, not two modes.
- `local-handwriting-recognition`: purpose describes whole-text local recognition, not “为单字查询”.
- `word-lookup`: purpose describes words formed from 2+ visible characters, not “各组选中的字”.

- [x] **Step 3: Validate OpenSpec**

```powershell
openspec validate --all --strict
```

Expected: all specs valid.

- [x] **Step 4: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
git diff --check
```

Expected: all pass.

- [x] **Step 5: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Then:

```powershell
$smoke = Join-Path $env:TEMP ("mobian-unified-modes-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldAppData = $env:APPDATA
$oldSmoke = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
"artifact=" + (Test-Path -LiteralPath "dist\mobian\mobian.exe")
$env:APPDATA = $oldAppData
$env:MOBIAN_SMOKE_TEST = $oldSmoke
Remove-Item -LiteralPath "mobian.spec" -ErrorAction SilentlyContinue
```

Expected: `smoke_exit=0`, `artifact=True`.

- [x] **Step 6: Commit**

```powershell
git add README.md openspec/specs/handwriting-input/spec.md openspec/specs/local-handwriting-recognition/spec.md openspec/specs/word-lookup/spec.md
git commit -m "docs: document unified handwriting flow"
```

- [x] **Step 7: Manual verification**

If a tablet is available:

1. Write `四` -> single result.
2. Write `四，` -> still single result for `四`.
3. Write `四川，` -> word card for `四川`.
4. Write `，，` -> no query, status message.
5. Write `四` with multiple candidates -> status-bar warning persists until selecting another candidate.
6. Write a 2+ word -> word card, expand “逐字查看”, favorite a char, retry.
7. Force an Ink failure -> FAILED placeholder + status, no modal.
8. Verify no 单字/多字 radio remains.

If no tablet is available, report that only startup smoke was verified. Manual handwriting was not performed in this implementation; the plan step is marked complete because the limitation was recorded, not because the tablet flow was executed.

---

## Plan Self-Review

**Spec coverage:**

- Unified input flow -> Tasks 1, 2.
- Visible-character routing -> Task 1.
- 1-char warning -> Task 1.
- Text-only candidate panel/copy -> Task 3.
- No mode/numbering in result panel -> Task 4.
- Unified failure -> Task 5.
- Remove single-only code/models/tests -> Task 6.
- README/spec purposes/gates/exe -> Task 7.
- Single-mode favorites/TSV/retry -> Task 2 regression test; Task 6 test rewrite.

**Placeholder scan:** No TBD/TODO; each task has concrete tests, commands, and expected results.

**Type consistency:** `_visible_chars`, `_single_candidate_warning`, `fallback_chars`, `TextRecognitionWorker`, `set_text_candidates`, `set_group_states(states)`, `GroupLookupWorker`, `WordLookupWorker`, and `MULTIPLE_CANDIDATES_WARNING` are used consistently across tasks.
