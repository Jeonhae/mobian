# Whole-Ink Multi Recognition Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace multi-character segmentation with one whole-canvas Windows Ink call, word-first results, and a read-only per-character fallback.

**Architecture:** Multi mode sends all strokes to one `InkStrokeContainer`, extracts up to three whole-text candidates, auto-selects the first, and routes to a word lookup or a single-character lookup. The result panel shows a word card with a collapsed “逐字查看” fallback; the fallback splits the recognized text into unique characters and reuses existing character result cards. Single-character mode keeps the existing group-of-one path.

**Tech Stack:** Python 3.12, PySide6, winrt Windows Ink, pytest + pytest-qt, ruff, mypy.

**Design:** `docs/superpowers/specs/2026-11-30-whole-ink-multi-recognition-design.md`

**OpenSpec change:** `openspec/changes/whole-ink-multi-recognition/`

---

## File Structure

Create:

- `src/mobian/core/text.py` — whole-text candidate normalization, dedupe, and fallback character splitting.
- `tests/core/test_text.py` — unit tests for the new core helpers.
- `tests/ui/test_text_recognition_worker.py` — worker test for whole-text recognition.

Modify:

- `src/mobian/core/models.py` — add `TextCandidate`.
- `src/mobian/infra/windows_ink.py` — add `recognize_text`, extract shared Ink container construction.
- `src/mobian/services/lookup_service.py` — add `TextRecognitionResult` and `recognize_text`; remove segmentation later.
- `src/mobian/ui/worker.py` — add `TextRecognitionWorker`.
- `src/mobian/ui/candidate_panel.py` — add `TextCandidateGroupWidget` and `set_text_candidates`.
- `src/mobian/ui/main_window.py` — route multi mode through whole-text recognition, word lookup, and fallback.
- `src/mobian/ui/result_panel.py` — show recognized text in word-card states, add “逐字查看”, hide/show result cards.
- `src/mobian/infra/image_renderer.py` — remove segmentation functions, keep `render_strokes`.
- `README.md` — document the new multi flow.
- Existing tests listed per task.

---

## Task 1: Core Text Candidate and Helpers

**Files:**
- Modify: `src/mobian/core/models.py`
- Create: `src/mobian/core/text.py`
- Create: `tests/core/test_text.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/core/test_text.py`:

```python
import pytest

from mobian.core.models import TextCandidate
from mobian.core.text import fallback_chars, unique_text_candidates


def test_text_candidate_strips_text():
    assert TextCandidate("  四川  ").text == "四川"


def test_text_candidate_rejects_blank_text():
    with pytest.raises(ValueError):
        TextCandidate("   ")


def test_unique_text_candidates_keeps_order_and_multi_char():
    assert unique_text_candidates(["四川", "罒川", "四川", "  "]) == ["四川", "罒川"]


def test_unique_text_candidates_dedupes_normalized_forms():
    assert unique_text_candidates(["一不做，二不休", "一不做二不休"]) == [
        "一不做，二不休"
    ]


def test_unique_text_candidates_caps_results():
    assert unique_text_candidates(["甲", "乙", "丙", "丁"], max_candidates=2) == [
        "甲",
        "乙",
    ]


def test_fallback_chars_skips_space_and_punctuation_and_dedupes():
    assert fallback_chars("一 心，一意。") == ["一", "心", "意"]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/core/test_text.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'mobian.core.text'` or `ImportError: cannot import name 'TextCandidate'`.

- [ ] **Step 3: Add `TextCandidate` to models**

In `src/mobian/core/models.py`, after the existing `Candidate` class:

```python
@dataclass
class TextCandidate:
    text: str
    confidence: float = 1.0
    evidence: str = ""
    source: str = "local"

    def __post_init__(self) -> None:
        normalized = self.text.strip()
        if not normalized:
            raise ValueError("text candidate cannot be empty")
        self.text = normalized
```

- [ ] **Step 4: Create the core text helpers**

Create `src/mobian/core/text.py`:

```python
import unicodedata
from collections.abc import Sequence

from mobian.core.word_keys import normalize_word_key


def unique_text_candidates(
    texts: Sequence[str], max_candidates: int = 3
) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for text in texts:
        if not isinstance(text, str):
            continue
        stripped = text.strip()
        key = normalize_word_key(stripped)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(stripped)
        if len(result) >= max_candidates:
            break
    return result


def fallback_chars(text: str) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for char in text:
        if char.isspace() or unicodedata.category(char).startswith("P"):
            continue
        if char in seen:
            continue
        seen.add(char)
        result.append(char)
    return result
```

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/core/test_text.py tests/core/test_models.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/core/models.py src/mobian/core/text.py tests/core/test_text.py
git commit -m "feat: add whole-text candidate helpers"
```

---

## Task 2: Whole-Ink `recognize_text`

**Files:**
- Modify: `src/mobian/infra/windows_ink.py`
- Modify: `tests/infra/test_windows_ink.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/infra/test_windows_ink.py`:

```python
class FakeInkResult:
    def __init__(self, texts):
        self._texts = texts

    def get_text_candidates(self):
        return list(self._texts)


def make_text_recognizer(results):
    recognizer = object.__new__(WindowsInkRecognizer)
    recognizer._container = object()
    recognizer._fake_results = results
    recognizer._build_ink_container = lambda strokes: object()

    async def fake_recognize(container, target):
        return recognizer._fake_results

    recognizer._recognize_async = fake_recognize
    return recognizer


STROKES = [[(1.0, 1.0, 0.5), (2.0, 2.0, 0.5)]]


def test_recognize_text_preserves_whole_words():
    recognizer = make_text_recognizer([FakeInkResult(["四川", "罒川"])])
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川", "罒川"]
    assert result[0].source == "local"


def test_recognize_text_dedupes_and_caps():
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川", "四 川", "罒川", "回川"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川", "罒川", "回川"]


def test_recognize_text_combines_multiple_results_by_top_text():
    recognizer = make_text_recognizer(
        [FakeInkResult(["四川", "罒川"]), FakeInkResult(["大学", "大宇"])]
    )
    result = recognizer.recognize_text(STROKES)
    assert [candidate.text for candidate in result] == ["四川大学"]


def test_recognize_text_empty_strokes_returns_empty():
    assert make_text_recognizer([]).recognize_text([]) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/infra/test_windows_ink.py -q
```

Expected: FAIL with `AttributeError: 'WindowsInkRecognizer' object has no attribute 'recognize_text'`.

- [ ] **Step 3: Refactor the Ink container construction**

In `src/mobian/infra/windows_ink.py`, add:

```python
    def _build_ink_container(self, strokes: Sequence[Stroke]) -> Any | None:
        from winrt.windows.foundation import Point
        from winrt.windows.foundation.numerics import Matrix3x2
        from winrt.windows.ui.input.inking import (
            InkPoint,
            InkStrokeBuilder,
            InkStrokeContainer,
        )

        container = InkStrokeContainer()
        builder = InkStrokeBuilder()
        transform = Matrix3x2(1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        added = False
        for stroke in strokes:
            points = []
            for x, y, pressure in stroke:
                if not (math.isfinite(x) and math.isfinite(y)):
                    continue
                points.append(
                    InkPoint(
                        Point(float(x), float(y)),
                        min(1.0, max(0.0, float(pressure))),
                    )
                )
            if len(points) < 2:
                continue
            container.add_stroke(
                builder.create_stroke_from_ink_points(points, transform)
            )
            added = True
        return container if added else None
```

Replace the container-building body in `recognize()` with:

```python
        try:
            from winrt.windows.ui.input.inking import InkRecognitionTarget

            ink_container = self._build_ink_container(strokes)
            if ink_container is None:
                return []
            results = asyncio.run(
                self._recognize_async(ink_container, InkRecognitionTarget.ALL)
            )
            texts: list[str] = []
            for result in results:
                texts.extend(str(text) for text in result.get_text_candidates())
            return _candidates_from_texts(texts, max_candidates)
        except UserFacingError:
            raise
        except Exception as exc:
            raise LocalRecognitionError("Windows Ink 识别失败") from exc
```

- [ ] **Step 4: Add `recognize_text`**

Import `TextCandidate` and `unique_text_candidates`:

```python
from mobian.core.models import Candidate, Stroke, TextCandidate
from mobian.core.text import unique_text_candidates
```

Add to `LocalHandwritingRecognizer`:

```python
    def recognize_text(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[TextCandidate]: ...
```

Add the method to `WindowsInkRecognizer`:

```python
    def recognize_text(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[TextCandidate]:
        if not strokes:
            return []
        try:
            from winrt.windows.ui.input.inking import InkRecognitionTarget

            ink_container = self._build_ink_container(strokes)
            if ink_container is None:
                return []
            results = asyncio.run(
                self._recognize_async(ink_container, InkRecognitionTarget.ALL)
            )

            texts: list[str] = []
            if len(results) > 1:
                top_texts: list[str] = []
                for result in results:
                    candidates = [
                        str(text).strip()
                        for text in result.get_text_candidates()
                    ]
                    if candidates:
                        top_texts.append(candidates[0])
                if top_texts:
                    if len(top_texts) != len(results):
                        _LOGGER.debug(
                            "Skipped %d Ink result(s) with no text candidates",
                            len(results) - len(top_texts),
                        )
                    texts = ["".join(top_texts)]
                    _LOGGER.warning(
                        "Joined %d Ink results into one text", len(top_texts)
                    )
            else:
                for result in results:
                    texts.extend(str(text) for text in result.get_text_candidates())

            all_unique = unique_text_candidates(texts, max(len(texts), 1))
            ambiguous = len(results) > 1 or len(all_unique) > 1
            unique = all_unique[:max_candidates] if max_candidates > 0 else []
            confidence = 0.6 if ambiguous else 1.0
            return [
                TextCandidate(text, confidence, source="local")
                for text in unique
            ]
        except UserFacingError:
            raise
        except Exception as exc:
            raise LocalRecognitionError("Windows Ink 识别失败") from exc
```

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/infra/test_windows_ink.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/infra/windows_ink.py tests/infra/test_windows_ink.py
git commit -m "feat: add whole-canvas Windows Ink recognition"
```

---

## Task 3: Service Text Recognition and Worker

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Modify: `src/mobian/ui/worker.py`
- Modify: `tests/services/test_lookup_service.py`
- Create: `tests/ui/test_text_recognition_worker.py`

- [ ] **Step 1: Write the failing service tests**

Add to `tests/services/test_lookup_service.py`:

```python
class FakeTextInk:
    def __init__(self, candidates=None, error=None):
        self.candidates = list(candidates or [])
        self.error = error
        self.calls = []

    def recognize_text(self, strokes, *, max_candidates=3):
        self.calls.append(list(strokes))
        if self.error is not None:
            raise self.error
        return list(self.candidates)


def test_recognize_text_returns_whole_candidates():
    ink = FakeTextInk(
        [TextCandidate("四川", 1.0), TextCandidate("罒川", 0.6)]
    )
    service = LookupService(local_recognizer=ink)
    result = service.recognize_text([[(1.0, 1.0, 0.5)]])
    assert [candidate.text for candidate in result.candidates] == ["四川", "罒川"]
    assert result.warning is None
    assert ink.calls[0] == [[(1.0, 1.0, 0.5)]]


def test_recognize_text_without_recognizer_raises_multi_error():
    with pytest.raises(LocalMultiRecognitionError):
        LookupService().recognize_text([[(1.0, 1.0, 0.5)]])


def test_recognize_text_user_facing_error_propagates():
    ink = FakeTextInk(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    with pytest.raises(LocalRecognizerUnavailable, match="中文"):
        LookupService(local_recognizer=ink).recognize_text([[(1.0, 1.0, 0.5)]])


def test_recognize_text_unexpected_error_becomes_multi_error():
    ink = FakeTextInk(error=RuntimeError("ink broke"))
    with pytest.raises(LocalMultiRecognitionError):
        LookupService(local_recognizer=ink).recognize_text([[(1.0, 1.0, 0.5)]])
```

Add imports to the test file:

```python
from mobian.core.models import Candidate, RareCharEntry, Reading, TextCandidate
from mobian.services.lookup_service import (
    LookupItem,
    LookupService,
    TooManySegmentsError,
)
```

- [ ] **Step 2: Write the failing worker test**

Create `tests/ui/test_text_recognition_worker.py`:

```python
from mobian.core.models import TextCandidate
from mobian.services.lookup_service import TextRecognitionResult
from mobian.ui.worker import TextRecognitionWorker


class FakeService:
    def recognize_text(self, strokes):
        return TextRecognitionResult((TextCandidate("四川", 1.0),))


def test_text_recognition_worker_emits_candidates(qtbot):
    worker = TextRecognitionWorker(FakeService(), [[(1.0, 1.0, 0.5)]])
    with qtbot.waitSignal(worker.textCandidatesReady, timeout=2000) as blocker:
        worker.start()
    result = blocker.args[0]
    assert [candidate.text for candidate in result.candidates] == ["四川"]
    worker.wait(2.0)
```

- [ ] **Step 3: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/services/test_lookup_service.py tests/ui/test_text_recognition_worker.py -q
```

Expected: FAIL with missing `TextCandidate` import, `LookupService.recognize_text`, `TextRecognitionResult`, or `TextRecognitionWorker`.

- [ ] **Step 4: Add `TextRecognitionResult` and `recognize_text`**

In `src/mobian/services/lookup_service.py`, import `TextCandidate`:

```python
from mobian.core.models import Candidate, RareCharEntry, TextCandidate
```

Add after `LookupItem`:

```python
@dataclass(frozen=True)
class TextRecognitionResult:
    candidates: tuple[TextCandidate, ...]
    warning: str | None = None
```

Add to `LookupService`:

```python
    def recognize_text(
        self, strokes: Sequence[Stroke] | None
    ) -> TextRecognitionResult:
        if self.local_recognizer is None or not strokes:
            raise LocalMultiRecognitionError()
        try:
            candidates = self.local_recognizer.recognize_text(
                strokes, max_candidates=3
            )
            return TextRecognitionResult(tuple(candidates))
        except UserFacingError:
            raise
        except Exception as exc:
            _LOGGER.warning("多字整幅识别失败：%s", exc)
            raise LocalMultiRecognitionError() from exc
```

- [ ] **Step 5: Add `TextRecognitionWorker`**

In `src/mobian/ui/worker.py`, after `GroupRecognitionWorker`, add:

```python
class TextRecognitionWorker(QObject):
    textCandidatesReady = Signal(object)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        strokes: Sequence[Stroke] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.strokes = strokes
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name=f"text-recognize-{self.query_id}",
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def wait(self, timeout: float = 2.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        started = time.perf_counter()
        log_timing(
            "worker_start",
            0,
            query=self.query_id,
            mode="text-recognize",
        )
        try:
            if self.service is None:
                raise RuntimeError("TextRecognitionWorker 需要 LookupService")
            result = self.service.recognize_text(self.strokes)
            if not self._cancelled:
                self.textCandidatesReady.emit(result)
        except Exception as exc:
            log_timing(
                "worker_error",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
                error=type(exc).__name__,
            )
            if not self._cancelled:
                self.failed.emit(map_exception(exc))
        finally:
            log_timing(
                "worker_total",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
            )
            self.finished.emit()
```

- [ ] **Step 6: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/services/test_lookup_service.py tests/ui/test_text_recognition_worker.py -q
```

Expected: all selected tests pass.

- [ ] **Step 7: Commit**

```powershell
git add src/mobian/services/lookup_service.py src/mobian/ui/worker.py tests/services/test_lookup_service.py tests/ui/test_text_recognition_worker.py
git commit -m "feat: add whole-text recognition service and worker"
```

---

## Task 4: Candidate Panel Text Mode

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Modify: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Write the failing panel tests**

Add to `tests/ui/test_candidate_panel.py`:

```python
from mobian.core.models import TextCandidate


def test_text_candidates_show_vertical_buttons_and_emit_selection(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates(
        [TextCandidate("四川"), TextCandidate("罒川")]
    )
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert [
        button.text() for button in panel.text_group.candidate_buttons
    ] == ["四川", "罒川"]
    with qtbot.waitSignal(panel.textCandidateSelected, timeout=1000) as blocker:
        panel.text_group.candidate_buttons[1].click()
    assert blocker.args == ["罒川"]


def test_text_manual_input_emits_whole_text(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.text_group.manual_input.setText("重庆")
    with qtbot.waitSignal(panel.textManualSubmitted, timeout=1000) as blocker:
        panel.text_group.manual_button.click()
    assert blocker.args == ["重庆"]


def test_text_candidates_empty_shows_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([])
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert panel.text_group.candidate_buttons == []
    assert panel.text_group.manual_input is not None
    assert panel.text_group.empty_label.text() == "无本地候选，请手动输入"


def test_text_candidates_respect_max_height(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates(
        [
            TextCandidate("一" * 40),
            TextCandidate("二" * 40),
            TextCandidate("三" * 40),
        ]
    )
    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel._scroll.height() <= MAX_HEIGHT
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: FAIL with `AttributeError: 'CandidatePanel' object has no attribute 'set_text_candidates'` or missing `text_group`.

- [ ] **Step 3: Add `TextCandidateGroupWidget`**

In `src/mobian/ui/candidate_panel.py`, import `TextCandidate`:

```python
from mobian.core.models import Candidate, TextCandidate
```

Add before `CandidatePanel`:

```python
class TextCandidateGroupWidget(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)

    def __init__(
        self,
        candidates: tuple[TextCandidate, ...] = (),
        warning: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._busy = False
        self.candidate_buttons: list[QPushButton] = []
        self.manual_inputs: list[QLineEdit] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel("整体候选")
        layout.addWidget(self.label)

        self._candidates_layout = QVBoxLayout()
        layout.addLayout(self._candidates_layout)

        self.empty_label = QLabel("")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

        manual_row = QHBoxLayout()
        manual_row.addWidget(QLabel("都不是，手动输入整个词："))
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("输入一个词")
        self.manual_input.returnPressed.connect(self._submit_manual)
        self.manual_inputs.append(self.manual_input)
        self.manual_button = QPushButton("查词")
        self.manual_button.clicked.connect(self._submit_manual)
        manual_row.addWidget(self.manual_input)
        manual_row.addWidget(self.manual_button)
        layout.addLayout(manual_row)

        self.set_candidates(candidates, warning)

    def set_candidates(
        self,
        candidates: tuple[TextCandidate, ...],
        warning: str | None = None,
    ) -> None:
        self._clear_candidates()
        for candidate in candidates:
            button = QPushButton(candidate.text)
            button.setToolTip(candidate.text)
            button.clicked.connect(
                lambda _checked=False, text=candidate.text: self.candidateSelected.emit(
                    text
                )
            )
            button.setEnabled(not self._busy)
            self.candidate_buttons.append(button)
            self._candidates_layout.addWidget(button)
        self.empty_label.setText(
            "" if self.candidate_buttons else (warning or EMPTY_CANDIDATES_NOTICE)
        )

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self.candidate_buttons:
            button.setEnabled(not busy)
        self.manual_input.setEnabled(not busy)
        self.manual_button.setEnabled(not busy)

    def clear(self) -> None:
        self._clear_candidates()
        self.manual_input.clear()
        self.empty_label.clear()

    def _clear_candidates(self) -> None:
        while self._candidates_layout.count():
            item = self._candidates_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.candidate_buttons = []

    def _submit_manual(self) -> None:
        text = self.manual_input.text().strip()
        if text:
            self.manualSubmitted.emit(text)
```

- [ ] **Step 4: Extend `CandidatePanel`**

Add signals and state:

```python
class CandidatePanel(QWidget):
    groupSelected = Signal(int, str)
    candidateSelected = Signal(str)
    manualSubmitted = Signal(int, str)
    textCandidateSelected = Signal(str)
    textManualSubmitted = Signal(str)
```

In `__init__`, after `self.group_widgets`:

```python
        self._text_group: TextCandidateGroupWidget | None = None
```

Add property:

```python
    @property
    def text_group(self) -> TextCandidateGroupWidget | None:
        return self._text_group
```

Add method:

```python
    def set_text_candidates(
        self,
        candidates: list[TextCandidate],
        warning: str | None = None,
    ) -> None:
        self._clear_text_group()
        self._clear_groups()
        self._text_group = TextCandidateGroupWidget(tuple(candidates), warning)
        self._text_group.candidateSelected.connect(self.textCandidateSelected)
        self._text_group.manualSubmitted.connect(self.textManualSubmitted)
        self._text_group.set_busy(self._busy)
        self._groups_layout.addWidget(self._text_group)
        self._groups_layout.addStretch(1)
        self._state = CandidatePanelState.READY
        self._refresh_geometry()
```

Update `set_groups`, `set_state`, and `clear` to clear the text group:

```python
        self._clear_text_group()
```

Add helper:

```python
    def _clear_text_group(self) -> None:
        if self._text_group is None:
            return
        self._groups_layout.removeWidget(self._text_group)
        self._text_group.deleteLater()
        self._text_group = None
```

Update `group_count`:

```python
    @property
    def group_count(self) -> int:
        return len(self.group_widgets) + (1 if self._text_group is not None else 0)
```

Update `candidate_buttons` and `manual_inputs`:

```python
    @property
    def candidate_buttons(self) -> list[QPushButton]:
        buttons = [
            button
            for group_widget in self.group_widgets
            for button in group_widget.candidate_buttons
        ]
        if self._text_group is not None:
            buttons.extend(self._text_group.candidate_buttons)
        return buttons

    @property
    def manual_inputs(self) -> list[QLineEdit]:
        inputs = [
            manual_input
            for group_widget in self.group_widgets
            for manual_input in group_widget.manual_inputs
        ]
        if self._text_group is not None:
            inputs.extend(self._text_group.manual_inputs)
        return inputs
```

Update `manual_input`, `manual_button`, `error_label`:

```python
    @property
    def manual_input(self) -> QLineEdit | None:
        if self._text_group is not None:
            return self._text_group.manual_input
        if not self.group_widgets:
            return None
        return self.group_widgets[0].manual_input

    @property
    def manual_button(self) -> QPushButton | None:
        if self._text_group is not None:
            return self._text_group.manual_button
        if not self.group_widgets:
            return None
        return self.group_widgets[0].manual_button

    @property
    def error_label(self) -> QLabel | None:
        if not self.group_widgets:
            return None
        return self.group_widgets[0].error_label
```

Update `set_busy`:

```python
    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for group_widget in self.group_widgets:
            group_widget.set_busy(busy)
        if self._text_group is not None:
            self._text_group.set_busy(busy)
```

Update `_content_height`:

```python
        height += sum(widget.sizeHint().height() for widget in self.group_widgets)
        if self._text_group is not None:
            height += self._text_group.sizeHint().height()
        widget_count = len(self.group_widgets) + (
            1 if self._text_group is not None else 0
        )
        if widget_count:
            height += spacing * (widget_count - 1)
```

- [ ] **Step 5: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: all tests pass.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add whole-text candidate panel"
```

---

## Task 5: Word Card Recognized Text and Char View Button

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Modify: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_result_panel.py`:

```python
def test_word_card_not_found_shows_recognized_word(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_status(WordStatus.NOT_FOUND, "四川")
    assert panel.word_card.word_label.text() == "四川"
    assert panel.word_card.status_label.text() == "词语未收录"


def test_word_card_has_char_view_button(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(make_word_entry("四川"))
    assert panel.word_card.char_view_button.text() == "逐字查看"
    with qtbot.waitSignal(
        panel.word_card.charViewRequested, timeout=1000
    ):
        panel.word_card.char_view_button.click()


def test_word_card_char_view_button_toggles_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(make_word_entry("四川"))
    panel.word_card.set_char_view_expanded(True)
    assert panel.word_card.char_view_button.text() == "收起逐字"
    panel.word_card.set_char_view_expanded(False)
    assert panel.word_card.char_view_button.text() == "逐字查看"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: FAIL with missing `status_label`, `char_view_button`, `charViewRequested`, or `set_char_view_expanded`.

- [ ] **Step 3: Extend `WordResultCard`**

In `src/mobian/ui/result_panel.py`, change `WORD_STATUS_TEXT`:

```python
WORD_STATUS_TEXT = {
    WordStatus.WAITING: "等待文本",
    WordStatus.PENDING: "更新中",
    WordStatus.NOT_FOUND: "词语未收录",
    WordStatus.ERROR: "词语查询失败",
}
```

Add class attributes and widgets:

```python
class WordResultCard(QGroupBox):
    charViewRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("词语结果", parent)
        self.favorite_button: QToolButton | None = None
        self._entry: WordEntry | None = None
        self._status = WordStatus.WAITING
        self._word = ""
        self.field_labels: dict[str, QLabel] = {}
        self.word_label = QLabel()
        self.status_label = QLabel()
        self.pinyin_label = QLabel()
        self.definition_label = QLabel()
        self.definition_label.setTextFormat(Qt.TextFormat.PlainText)
        self.definition_label.setWordWrap(True)
        self.definition_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.definition_label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.source_label = QLabel()
        self.char_view_button = QPushButton("逐字查看")
        self.char_view_button.clicked.connect(self.charViewRequested.emit)
        layout = _make_card_layout(self)
        for name, value in self._field_rows():
            if isinstance(value, QLabel):
                value.setWordWrap(True)
            label = QLabel(name)
            label.setWordWrap(True)
            self.field_labels[name] = label
            layout.addWidget(label)
            layout.addWidget(value)
        layout.addWidget(self.char_view_button)
        self._refresh()
```

Update `_field_rows`:

```python
    def _field_rows(self) -> tuple[tuple[str, QLabel], ...]:
        return (
            ("词语", self.word_label),
            ("状态", self.status_label),
            ("拼音", self.pinyin_label),
            ("释义", self.definition_label),
            ("来源", self.source_label),
        )
```

Add status property and setters:

```python
    @property
    def status(self) -> WordStatus:
        return self._status

    def set_status(self, status: WordStatus, word: str | None = None) -> None:
        if status is WordStatus.READY:
            raise ValueError("READY 状态只能通过 set_word_result 设置")
        self._status = status
        self._entry = None
        if word is not None:
            self._word = word
        self._refresh()

    def set_entry(self, entry: WordEntry) -> None:
        self._entry = entry
        self._word = entry.word
        self._status = WordStatus.READY
        self._refresh()

    def clear(self) -> None:
        self._entry = None
        self._word = ""
        self._status = WordStatus.WAITING
        self._refresh()

    def set_char_view_expanded(self, expanded: bool) -> None:
        self.char_view_button.setText("收起逐字" if expanded else "逐字查看")
```

Replace `_refresh` with:

```python
    def _refresh(self) -> None:
        entry = self._entry
        if self._status is WordStatus.READY and entry is not None:
            self.word_label.setText(entry.word)
            self.status_label.clear()
            self.pinyin_label.setText(entry.pinyin)
            self.definition_label.setText("；".join(entry.definitions))
            source = _source_segment(
                entry.source, entry.source_version, entry.source_license
            )
            self.source_label.setText(source)
            for name, value in self._field_rows():
                visible = name != "状态"
                if name == "来源":
                    visible = bool(source)
                self.field_labels[name].setVisible(visible)
                value.setVisible(visible)
            return
        self.word_label.setText(self._word or "等待文本")
        self.status_label.setText(_word_status_text(self._status))
        self.field_labels["词语"].show()
        self.word_label.show()
        self.field_labels["状态"].show()
        self.status_label.show()
        for name, value in self._field_rows():
            if name in ("词语", "状态"):
                continue
            value.clear()
            self.field_labels[name].hide()
            value.hide()
```

Update `text()` to keep existing behavior:

```python
    def text(self) -> str:
        if self._status is WordStatus.READY and self._entry is not None:
            return self._entry.word
        return _word_status_text(self._status)
```

- [ ] **Step 4: Extend `ResultPanel`**

Add property:

```python
    @property
    def word_status(self) -> WordStatus:
        return self.word_card.status
```

Update `set_word_status`:

```python
    def set_word_status(
        self, status: WordStatus, word: str | None = None
    ) -> None:
        if status is WordStatus.READY:
            raise ValueError("READY 状态只能通过 set_word_result 设置")
        self.word_card.set_status(status, word)
        self.word_card.show()
```

Add:

```python
    def set_cards_visible(self, visible: bool) -> None:
        for card in self._cards:
            card.setVisible(visible)
```

- [ ] **Step 5: Update existing word-card tests**

Update the existing word-card tests:

- Replace every expected `"等待组字"` with `"等待文本"`:

```powershell
rg -n "等待组字" tests/ui/test_result_panel.py tests/ui/test_main_window.py
```

- `test_word_card_field_labels_keep_insertion_order` must expect `["词语", "状态", "拼音", "释义", "来源"]`.
- `test_word_card_rows_place_label_before_value` must include `("状态", card.status_label)` after the 词语 row.
- `test_word_card_ready_shows_labeled_values` must keep the 状态 row hidden while asserting the other rows are visible.
- `test_word_card_non_ready_shows_only_word_status_row` must assert `card.word_label.text() == "动脉"`, `card.status_label.text() == text`, and both the 状态 label and value are visible; rename it to `test_word_card_non_ready_shows_word_and_status_row`.

- [ ] **Step 6: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: all tests pass after the status text updates.

- [ ] **Step 7: Commit**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: show recognized word text and add char view action"
```

---

## Task 6: Multi Recognition and Candidate Routing

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`

- [ ] **Step 1: Add test fakes and failing tests**

Add to `tests/ui/test_main_window.py` imports:

```python
from mobian.core.models import TextCandidate
from mobian.services.lookup_service import TextRecognitionResult
from mobian.ui.worker import TextRecognitionWorker
```

Add after `FakeLookup`:

```python
class FakeTextService:
    def __init__(self, texts=("四川", "罒川")):
        self.texts = list(texts)
        self.text_calls = 0
        self.text_strokes = None
        self.lookup_chars = []

    def recognize_text(self, strokes):
        self.text_calls += 1
        self.text_strokes = strokes
        return TextRecognitionResult(
            tuple(TextCandidate(text, 1.0) for text in self.texts)
        )

    def lookup_confirmed(self, char, source_png=None):
        self.lookup_chars.append((char, source_png))
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="local-dictionary",
            confirmed_char=char,
        )
```

Add tests at the end of the file:

```python
def test_multi_query_shows_whole_candidates_and_word(qtbot):
    service = FakeTextService()
    word_dictionary = FakeWordDictionary({"四川": make_word_entry("四川")})
    window = make_window(
        qtbot, service, word_dictionary=word_dictionary
    )
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert [
        button.text()
        for button in window.candidate_panel.text_group.candidate_buttons
    ] == ["四川", "罒川"]
    qtbot.waitUntil(
        lambda: window.result_panel.word_card.word_label.text() == "四川",
        timeout=2000,
    )
    assert word_dictionary.calls[0] == "四川"
    assert service.text_calls == 1
    assert service.text_strokes == window._query_strokes


def test_multi_one_character_shows_single_result(qtbot):
    service = FakeTextService(texts=["四"])
    window = make_window(qtbot, service)
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert window.result_panel.word_card.isHidden()
    assert window.result_panel.item_at(0).confirmed_char == "四"


def test_multi_empty_candidates_show_manual_input(qtbot):
    service = FakeTextService(texts=[])
    window = make_window(qtbot, service)
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert window.candidate_panel.text_group.manual_input is not None
    assert window.result_panel.word_card.isHidden()


def test_multi_candidate_switch_requeries_word(qtbot):
    service = FakeTextService()
    word_dictionary = FakeWordDictionary(
        {
            "四川": make_word_entry("四川"),
            "罒川": make_word_entry("罒川"),
        }
    )
    window = make_window(
        qtbot, service, word_dictionary=word_dictionary
    )
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: word_dictionary.calls == ["四川"], timeout=2000
    )
    window.candidate_panel.text_group.candidate_buttons[1].click()
    qtbot.waitUntil(
        lambda: word_dictionary.calls[-1] == "罒川", timeout=2000
    )
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: new tests fail because `MainWindow` still uses `GroupRecognitionWorker` for multi and has no text candidate wiring.

- [ ] **Step 3: Add imports and state**

In `src/mobian/ui/main_window.py`, add imports:

```python
from mobian.core.models import Stroke, TextCandidate
from mobian.core.text import fallback_chars
from mobian.services.lookup_service import TextRecognitionResult
from mobian.ui.worker import TextRecognitionWorker
```

Update the recognition worker annotation in `__init__`:

```python
        self._recognition_worker: (
            GroupRecognitionWorker | TextRecognitionWorker | None
        ) = None
        self._current_text: str | None = None
        self._fallback_chars: list[str] = []
        self._char_view_expanded = False
        self._char_view_loaded = False
```

- [ ] **Step 4: Route multi queries through `TextRecognitionWorker`**

In `_on_query`, replace the single worker creation block with:

```python
        if mode == RecognitionMode.MULTI:
            worker = TextRecognitionWorker(
                self.lookup_service,
                self._query_strokes,
            )
            worker.textCandidatesReady.connect(
                lambda result, w=worker, t=token: self._on_text_candidates_ready(
                    w, t, result
                )
            )
        else:
            worker = GroupRecognitionWorker(
                self.lookup_service,
                mode,
                png,
                strokes=self._query_strokes,
                canvas_size=(self.canvas.width(), self.canvas.height()),
            )
            worker.groupsReady.connect(
                lambda groups, w=worker, t=token: self._on_groups_ready(
                    w, t, groups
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

- [ ] **Step 5: Add multi state reset and routing methods**

Add to `MainWindow`:

```python
    def _reset_multi_result(self) -> None:
        self._current_text = None
        self._fallback_chars = []
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_generations = []
        self._group_candidate_warnings = []
        self._group_recognition_warnings = []
        self._group_empty = []
        self._current_chars = []
        self._word_generation += 1
        self._cancel_word_worker()
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self.result_panel.set_group_states([], RecognitionMode.MULTI)
        self.result_panel.clear_word()
        self.result_panel.set_cards_visible(True)
        self.result_panel.word_card.set_char_view_expanded(False)

    def _on_text_candidates_ready(
        self,
        worker: TextRecognitionWorker,
        token: int,
        result: TextRecognitionResult,
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        self._reset_multi_result()
        self._favorite_chars, favorite_warning = self._load_favorite_chars()
        self.result_panel.set_favorite_chars(self._favorite_chars)
        self.candidate_panel.set_text_candidates(list(result.candidates))

        if not result.candidates:
            self.result_panel.set_group_states([], RecognitionMode.MULTI)
            self.result_panel.clear_word()
            self.statusBar().showMessage("无本地候选，请手动输入")
            return
        self._apply_multi_text(result.candidates[0].text)
        if favorite_warning:
            self.statusBar().showMessage(favorite_warning)

    def _apply_multi_text(self, text: str) -> None:
        self._current_text = text
        self._fallback_chars = []
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_generations = []
        self._group_candidate_warnings = []
        self._group_recognition_warnings = []
        self._group_empty = []
        self._current_chars = []
        self._word_generation += 1
        self._cancel_word_worker()
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self.result_panel.set_group_states([], RecognitionMode.MULTI)
        self.result_panel.clear_word()
        self.result_panel.set_cards_visible(True)
        self.result_panel.word_card.set_char_view_expanded(False)

        if len(text) == 1:
            self._start_char_lookups([text])
        else:
            self._start_word_lookup(text)
```

Add the word lookup methods:

```python
    def _start_word_lookup(self, text: str) -> None:
        self._word_generation += 1
        generation = self._word_generation
        self._cancel_word_worker()
        if self.word_dictionary is None:
            self.result_panel.set_word_status(WordStatus.ERROR, text)
            self._refresh_multi_status()
            return
        self.result_panel.set_word_status(WordStatus.PENDING, text)
        worker = WordLookupWorker(self.word_dictionary, generation, text)
        worker.resultReady.connect(self._on_word_result)
        worker.failed.connect(self._on_word_failed)
        worker.finished.connect(lambda w=worker: self._on_word_finished(w))
        self._word_worker = worker
        worker.start()
```

Update `_on_word_result`:

```python
    def _on_word_result(self, generation: int, entry: WordEntry | None) -> None:
        if generation != self._word_generation:
            return
        if entry is None:
            self.result_panel.set_word_status(
                WordStatus.NOT_FOUND, self._current_text or ""
            )
        else:
            self.result_panel.set_word_result(entry)
        self._refresh_multi_status()
```

Update `_on_word_failed`:

```python
    def _on_word_failed(self, generation: int, error: object) -> None:
        if generation != self._word_generation:
            return
        self.result_panel.set_word_status(
            WordStatus.ERROR, self._current_text or ""
        )
        self._refresh_multi_status()
```

- [ ] **Step 6: Add char lookup startup and status**

Add:

```python
    def _start_char_lookups(self, chars: list[str]) -> None:
        self._group_generations = [0] * len(chars)
        self._group_candidate_warnings = [None] * len(chars)
        self._group_recognition_warnings = [None] * len(chars)
        self._group_empty = [False] * len(chars)
        self._current_chars = list(chars)
        self.result_panel.set_group_states(
            [
                GroupResultView(index, GroupStatus.PENDING)
                for index in range(len(chars))
            ],
            RecognitionMode.SINGLE,
        )
        for index, char in enumerate(chars):
            self._start_group_lookup(index, char, self._query_png, auto=True)
        self._refresh_multi_status()

    def _refresh_multi_status(self) -> None:
        if not self._current_text:
            self.statusBar().showMessage("本地无候选，请重新书写")
            return
        if self._char_view_expanded and self._group_generations:
            total = len(self._group_generations)
            ready = sum(
                1
                for index in range(total)
                if self.result_panel.item_at(index) is not None
            )
            if ready < total:
                self.statusBar().showMessage(f"逐字查询中… {ready}/{total}")
            else:
                self.statusBar().showMessage(f"完成 {ready} 个字")
            return
        if len(self._current_text) == 1:
            item = self.result_panel.item_at(0)
            if item is None:
                self.statusBar().showMessage("查询中…")
            else:
                self.statusBar().showMessage(f"完成「{self._current_text}」")
            return
        status = self.result_panel.word_status
        if status is WordStatus.PENDING:
            self.statusBar().showMessage("查询词语…")
        elif status is WordStatus.READY:
            self.statusBar().showMessage(f"完成「{self._current_text}」")
        elif status is WordStatus.NOT_FOUND:
            self.statusBar().showMessage("词语未收录，可逐字查看")
        elif status is WordStatus.ERROR:
            self.statusBar().showMessage("词语查询失败，可逐字查看")
        else:
            self.statusBar().showMessage("准备就绪")
```

- [ ] **Step 7: Update mode/query reset and status routing**

In `_on_mode_toggled`, add `self._reset_multi_result()` before clearing results.

In `_on_clear`, add `self._reset_multi_result()`.

At the top of `_refresh_status`, add:

```python
        if self._query_mode == RecognitionMode.MULTI:
            self._refresh_multi_status()
            return
```

In `_refresh_word`, add an early return:

```python
        if self._query_mode == RecognitionMode.MULTI:
            return
```

Update `_cancel_workers` to accept either worker type; the existing `.cancel()` calls work.

Update `_on_recognition_finished` signature:

```python
    def _on_recognition_finished(
        self, worker: GroupRecognitionWorker | TextRecognitionWorker
    ) -> None:
```

- [ ] **Step 8: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: new tests pass; existing single-mode tests pass.

- [ ] **Step 9: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: route multi mode through whole-text recognition"
```

---

## Task 7: Wire the “逐字查看” Fallback

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/ui/test_main_window.py`:

```python
def test_char_view_expands_and_looks_up_unique_chars(qtbot):
    service = FakeTextService(texts=["四川"])
    word_dictionary = FakeWordDictionary({})
    window = make_window(
        qtbot, service, word_dictionary=word_dictionary
    )
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 2, timeout=2000
    )
    qtbot.waitUntil(
        lambda: all(
            window.result_panel.item_at(index) is not None
            for index in range(2)
        ),
        timeout=2000,
    )
    assert service.lookup_chars == [
        ("四", window._query_png),
        ("川", window._query_png),
    ]


def test_char_view_skips_punctuation_and_dedupes(qtbot):
    service = FakeTextService(texts=["一 心，一意"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 3, timeout=2000
    )
    qtbot.waitUntil(
        lambda: all(
            window.result_panel.item_at(index) is not None
            for index in range(3)
        ),
        timeout=2000,
    )
    assert [
        window.result_panel.item_at(index).confirmed_char
        for index in range(3)
    ] == ["一", "心", "意"]


def test_char_view_toggles_card_visibility(qtbot):
    service = FakeTextService(texts=["四川"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    button = window.result_panel.word_card.char_view_button
    button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 2, timeout=2000
    )
    assert not any(card.isHidden() for card in window.result_panel._cards)
    button.click()
    assert all(card.isHidden() for card in window.result_panel._cards)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: fallback tests fail because the word card button is not connected and no char lookups start.

- [ ] **Step 3: Connect the word card button**

In `MainWindow.__init__`, after connecting result panel signals:

```python
        self.result_panel.word_card.charViewRequested.connect(
            self._on_char_view_requested
        )
```

- [ ] **Step 4: Implement the fallback toggle**

Add to `MainWindow`:

```python
    def _on_char_view_requested(self) -> None:
        if not self._current_text or len(self._current_text) < 2:
            return
        self._char_view_expanded = not self._char_view_expanded
        self.result_panel.word_card.set_char_view_expanded(
            self._char_view_expanded
        )
        self.result_panel.set_cards_visible(self._char_view_expanded)
        if not self._char_view_expanded:
            self._refresh_multi_status()
            return
        if not self._char_view_loaded:
            chars = fallback_chars(self._current_text)
            if not chars:
                self._char_view_expanded = False
                self.result_panel.word_card.set_char_view_expanded(False)
                self.result_panel.set_cards_visible(False)
                self.statusBar().showMessage("没有可逐字查看的字")
                return
            self._fallback_chars = chars
            self._char_view_loaded = True
            self._start_char_lookups(chars)
        self._refresh_multi_status()
```

- [ ] **Step 5: Reset fallback on text changes**

Ensure `_apply_multi_text` and `_reset_multi_result` reset:

```python
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._fallback_chars = []
        self.result_panel.word_card.set_char_view_expanded(False)
        self.result_panel.set_cards_visible(True)
```

These lines are already added in Task 6; verify they remain before starting a new word/char lookup.

- [ ] **Step 6: Verify favorite and retry reuse**

No production change is needed: `_start_char_lookups` reuses `GroupLookupWorker`, and existing `_on_favorite` / `_on_retry` operate on `ResultPanel` items. Add a regression test:

```python
def test_char_view_favorite_saves_char(qtbot):
    service = FakeTextService(texts=["四川"])
    notebook = FakeNotebook()
    window = make_window(
        qtbot,
        service,
        notebook,
        word_dictionary=FakeWordDictionary({}),
    )
    window.mode_multi.setChecked(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    card = window.result_panel._cards[0]
    card.favorite_button.click()
    assert notebook.saved is not None
    assert notebook.saved[0]["字"] == "四"
```

- [ ] **Step 7: Run the tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py tests/ui/test_result_panel.py -q
```

Expected: all selected tests pass.

- [ ] **Step 8: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: add read-only per-character fallback"
```

---

## Task 8: Remove the Old Segmentation Path

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Modify: `src/mobian/services/lookup_service.py`
- Modify: `src/mobian/ui/main_window.py`
- Modify: `src/mobian/ui/worker.py`
- Modify/delete: segmentation tests in `tests/infra/test_image_renderer.py`, `tests/services/test_lookup_service.py`, `tests/ui/test_main_window.py`, `tests/integration/test_end_to_end.py`

- [ ] **Step 1: Find every remaining reference**

Run:

```powershell
rg -n "segment_strokes|segment_png|StrokeSegment|StrokeSegmentationResult|StrokeSegmentationError|TooManySegmentsError|lookup_multi|stroke_segmenter|max_segments|CONTENT_PADDING|SEGMENT_MARGIN" src tests --glob "!**/__pycache__/**"
```

Expected: references only in the files listed above, plus tests for the old multi flow.

- [ ] **Step 2: Remove segmentation from `image_renderer.py`**

Keep `DEFAULT_SCALE`, `DEFAULT_PADDING`, `_stroke_width`, and `render_strokes`. Delete:

```text
SEGMENT_MARGIN, CONTENT_PADDING
SegmentationResult, StrokeSegment, StrokeSegmentationResult, StrokeSegmentationError
_content_bbox, _encode_segment, _column_ranges, _crop_segment, _crop_ranges, _assign_range
segment_png, segment_strokes
```

Remove now-unused imports: `dataclass`, `Sequence`, `numpy as np`, `Image` (keep `ImageDraw`). Verify `render_strokes` still imports `io`, `Image`, `ImageDraw`, and `Stroke`.

- [ ] **Step 3: Remove segmentation from `lookup_service.py`**

Delete:

```text
TooManySegmentsError
StrokeSegmenter protocol
stroke_segmenter, max_segments fields and constructor parameters
imports of StrokeSegmentationResult and segment_strokes
build_recognition_plan MULTI branch
lookup_multi
```

Simplify `build_recognition_plan` to single mode:

```python
    def build_recognition_plan(
        self,
        mode: RecognitionMode,
        png: bytes,
        strokes: Sequence[Stroke] | None,
        canvas_size: tuple[int, int] | None = None,
    ) -> RecognitionPlan | None:
        if mode is not RecognitionMode.SINGLE:
            raise ValueError(mode)
        if self.local_recognizer is None or not strokes:
            return None
        group = RecognitionGroup(tuple(strokes), png)
        return RecognitionPlan(mode, (group,), auto_select=False)
```

- [ ] **Step 4: Remove old multi handling from `main_window.py` and `worker.py`**

In `main_window.py`:

- Remove `TooManySegmentsError` from imports.
- Remove the `isinstance(error, TooManySegmentsError)` branch in `_on_recognition_failed`.
- Keep `MULTI_CANDIDATE_WARNING` and its single-mode usage; single mode still warns when its one group has multiple candidates.

In `worker.py`:

- Remove `LocalMultiRecognitionError` from imports if no longer used.
- In `GroupRecognitionWorker._run`, remove the `if self.mode == RecognitionMode.MULTI: raise LocalMultiRecognitionError()` branch. The worker now serves single mode only.

- [ ] **Step 5: Delete or rewrite old segmentation tests**

In `tests/infra/test_image_renderer.py`:

- Keep `render_strokes` tests.
- Delete tests importing `segment_png`, `segment_strokes`, `StrokeSegmentationError`, `CONTENT_PADDING`, `SEGMENT_MARGIN`.

In `tests/services/test_lookup_service.py`:

- Delete tests that import or use `StrokeSegment`, `StrokeSegmentationError`, `StrokeSegmentationResult`, `segment_strokes`, `FakeSegmenter`, `TooManySegmentsError`, `lookup_multi`, or `build_recognition_plan(RecognitionMode.MULTI, ...)`.
- Keep single-mode `build_recognition_plan` tests, `recognize_plan` tests, and the new `recognize_text` tests.

In `tests/ui/test_main_window.py`:

- Delete tests that use `show_multi_groups`, `FakeGroupService` multi plans, `MultiFactsGroupService`, `lookup_multi`, `StrokeSegmentationResult`, `TooManySegmentsError`, and the old grouped multi flow.
- Keep single-mode tests and the new whole-text tests from Tasks 5 and 7.

In `tests/integration/test_end_to_end.py`:

- Delete multi tests that pass `stroke_segmenter` or build `StrokeSegment` groups.
- Rewrite any remaining multi end-to-end test to use a fake service with `recognize_text` returning `TextRecognitionResult`.

- [ ] **Step 6: Verify no dead references remain**

Run:

```powershell
rg -n "segment_strokes|segment_png|StrokeSegment|StrokeSegmentationResult|StrokeSegmentationError|TooManySegmentsError|lookup_multi|stroke_segmenter|max_segments|CONTENT_PADDING|SEGMENT_MARGIN" src tests --glob "!**/__pycache__/**"
```

Expected: no output.

- [ ] **Step 7: Run the affected tests**

Run:

```powershell
uv run pytest tests/infra/test_image_renderer.py tests/services/test_lookup_service.py tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q
```

Expected: all remaining tests pass.

- [ ] **Step 8: Commit**

```powershell
git add src/mobian/infra/image_renderer.py src/mobian/services/lookup_service.py src/mobian/ui/main_window.py src/mobian/ui/worker.py tests/infra/test_image_renderer.py tests/services/test_lookup_service.py tests/ui/test_main_window.py tests/integration/test_end_to_end.py
git commit -m "refactor: remove multi-character segmentation"
```

---

## Task 9: README, Full Gates, and Exe Smoke

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update the multi-mode README section**

Replace the current multi-mode description (lines 42-49) with:

```markdown
### 多字

1. 切到“多字”，一次写出多个字，点一次“查询”。
2. 系统把整幅画布笔迹一次交给 Windows Ink 识别，不再按横向空隙切分。
3. 候选面板纵向显示最多 3 个整体文本候选，并自动查询第 1 个候选；整幅文本只有 1 个字时直接显示该字的单字结果，2 个字及以上时显示词语卡。
4. 词语卡显示识别文本、拼音、释义和来源；词语未收录或查询失败时仍显示识别文本。
5. 词语卡始终提供“逐字查看”：展开后按识别文本拆字，跳过空白和标点，按首次出现顺序去重，并显示只读单字结果卡。逐字卡可收藏、写入 TSV 和重试，不提供单字修正。
6. 识别错误时只能换整体候选或手动输入整个词；单字模式仍用于逐字查询和修正。
7. 整幅识别没有候选时，候选面板保留整体手动输入；Ink 不可用或识别抛错时显示失败占位，不自动回退模型。
```

Also update the “手写识别” bullets that mention “按墨迹内容外接框裁剪” and “逐字分组” to remove segmentation claims:

```markdown
- 多字查询把整幅笔迹一次交给 Windows Ink，返回整体文本候选；不再做横向切分或逐字分组。
- 多字结果以词语卡为主；“逐字查看”按整体识别文本拆字，使用整幅画布作为 source PNG。
```

- [ ] **Step 2: Run the full test suite**

Run:

```powershell
uv run pytest -q
```

Expected: all tests pass. Record the exact count.

- [ ] **Step 3: Run static checks**

Run:

```powershell
uv run ruff check .
uv run mypy src
git diff --check
```

Expected: ruff “All checks passed!”, mypy “Success: no issues found”, diff-check no output.

- [ ] **Step 4: Build the executable**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Expected: exit 0 and `dist/mobian/mobian.exe` updated. Remove `mobian.spec` if the build leaves it.

- [ ] **Step 5: Run the startup smoke test**

Run:

```powershell
$smoke = Join-Path $env:TEMP ("mobian-whole-ink-smoke-" + [guid]::NewGuid().ToString("N"))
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

- [ ] **Step 6: Commit README and final changes**

```powershell
git add README.md
git commit -m "docs: document whole-ink multi recognition"
```

- [ ] **Step 7: Manual verification**

If a GUI environment is available:

1. Launch `dist/mobian/mobian.exe`.
2. Switch to 多字, write “四川”, query.
3. Verify the whole-text candidates appear vertically.
4. Verify “四川” shows a word card; “四川” is not in the dictionary, so verify the word card shows “四川” and “词语未收录”.
5. Click “逐字查看” and verify “四”“川” cards appear; favorite one and confirm TSV save.
6. Switch to 单字 and verify the existing single-character flow still works.

Record the result. If GUI handwriting is unavailable, report that only the startup smoke was verified.

---

## Plan Self-Review

**Spec coverage:**

- Whole Ink recognition → Task 2.
- Whole-text candidate panel → Task 4.
- Word card recognized text and “逐字查看” → Task 5.
- Multi routing and 1-character result → Task 6.
- Read-only fallback, dedupe, punctuation, favorites, retry → Task 7.
- Removal of segmentation → Task 8.
- README, gates, exe → Task 9.
- Single mode unchanged → Tasks 3, 5, 8 keep the existing group-of-one path and tests.

**Placeholder scan:** No TBD/TODO; every task has a concrete test, command, and expected outcome.

**Type consistency:** `TextCandidate.text`, `TextRecognitionResult.candidates`, `CandidatePanel.set_text_candidates`, `TextRecognitionWorker.textCandidatesReady`, `WordResultCard.status`, `ResultPanel.word_status`, and `MainWindow._current_text` are used consistently across tasks.
