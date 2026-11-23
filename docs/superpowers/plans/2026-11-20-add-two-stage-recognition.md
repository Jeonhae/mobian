# 单字两阶段识别 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 单字查询改为“模型识别 top-3 候选 → 用户确认 → TSV 本地优先查释义 → 必要时模型查询”，并标注来源。

**Architecture:** 识别与释义拆成两个模型请求；候选确认由新增 UI 完成；本地 TSV 行作为扁平知识缓存；多字路径不变。

**Tech Stack:** Python 3.10、PySide6、httpx、Pillow、NumPy、pytest、pytest-qt。

**Spec:** `docs/superpowers/specs/2026-11-20-add-two-stage-recognition-design.md` 与 `openspec/changes/add-two-stage-recognition/`

## Global Constraints

- Python 3.10；不新增依赖；测试 headless。
- 单字：top-3 候选；必须点选候选或手动输入后才查释义；不自动查 top1。
- 本地命中条件：TSV 行中 `字`、`拼音`、`现代义项` 三列 strip 后都非空。
- 本地不可读：回退模型并给 `warning`；不阻断查询。
- 来源标签：单字 `local` → “来源：本地生词本”，`model` → “来源：模型”；多字 `source=None` 不显示。
- Stage 2 失败重试复用 `confirmed_char`；按字重查强制走模型；多字保持现状。
- TSV 列结构、保存规则、图片裁剪/尺寸规则不变。

## Review Focus

1. 候选去重/多码位/置信度夹紧/超过 3 个/无候选 — Task 1。
2. 本地行完整性、不可读回退与 warning — Task 4/5。
3. 未确认候选不得发释义请求；手动输入规范化 — Task 6/9。
4. Stage 2 失败重试复用已确认字；按字重查强制模型 — Task 5/9。
5. 多字不显示来源、仍走一次性查询 — Task 7/9。

---

### Task 1: 候选数据模型与校验

**Files:**
- Modify: `src/mobian/core/models.py`
- Modify: `src/mobian/core/validation.py`
- Test: `tests/core/test_validation.py`

**Interfaces:**
- Produces: `Candidate(char: str, confidence: float, evidence: str = "")`
- Produces: `RecognitionResult(candidates: list[Candidate])`
- Produces: `parse_candidates(text: str) -> RecognitionResult`

- [ ] **Step 1: 写失败测试**

在 `tests/core/test_validation.py` 追加：

```python
from mobian.core.validation import parse_candidates


def test_parse_candidates_dedupes_sorts_clamps_and_limits():
    text = (
        '{"candidates":['
        '{"char":"龘","confidence":0.82,"evidence":"三个龙"},'
        '{"char":"龘","confidence":0.6},'
        '{"char":"龖","confidence":1.7},'
        '{"char":"甲乙","confidence":0.5},'
        '{"char":"龍","confidence":-1}'
        ']}'
    )
    result = parse_candidates(text)
    assert [(c.char, c.confidence) for c in result.candidates] == [
        ("龖", 1.0),
        ("龘", 0.82),
        ("龍", 0.0),
    ]


def test_parse_candidates_accepts_fenced_json():
    text = '```json\n{"candidates":[{"char":"龘","confidence":0.5}]}\n```'
    assert parse_candidates(text).candidates[0].char == "龘"


def test_parse_candidates_requires_a_valid_candidate():
    with pytest.raises(ModelOutputError):
        parse_candidates('{"candidates":[{"char":"甲乙"}]}')
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_validation.py -q`
Expected: FAIL（`parse_candidates` 不存在）

- [ ] **Step 3: 实现模型与解析**

- `models.py` 增加 `Candidate`、`RecognitionResult`。
- `validation.py` 的 `parse_candidates`：复用 `extract_json_object`；每个候选要求 `char` 经 `normalize_char` 后恰好一个码位；无效项丢弃；按字去重（保留第一次）；`confidence` 缺失为 0.0，夹到 0..1；按置信度降序排序；截断 3 个；空列表抛 `ModelOutputError`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_validation.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/core/models.py src/mobian/core/validation.py tests/core/test_validation.py
git commit -m "feat: parse recognition candidates"
```

---

### Task 2: 识别与文本提示词

**Files:**
- Modify: `src/mobian/infra/llm_client.py`
- Test: `tests/infra/test_llm_client.py`

**Interfaces:**
- Produces: `RECOGNITION_SYSTEM_PROMPT`
- Produces: `TEXT_SYSTEM_PROMPT`
- Produces: `LLMClient.recognize_image(png: bytes) -> str`
- `lookup_text` 使用 `TEXT_SYSTEM_PROMPT`；`lookup_image`/`lookup_with_hint` 保持视觉提示词。

- [ ] **Step 1: 写失败测试**

在 `tests/infra/test_llm_client.py` 追加：

```python
def test_recognize_image_sends_image_and_recognition_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert make_client(handler).recognize_image(PNG) == "{}"
    body = seen["body"]
    assert "候选" in body["messages"][0]["content"]
    content = body["messages"][-1]["content"]
    assert any(part["type"] == "image_url" for part in content)


def test_lookup_text_uses_text_prompt_not_vision_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    make_client(handler).lookup_text("龘")
    system = seen["body"]["messages"][0]["content"]
    assert "解释" in system
    assert "识别图中的字" not in system
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_llm_client.py -q`
Expected: FAIL（`recognize_image` 不存在；文本提示词仍是视觉版本）

- [ ] **Step 3: 实现提示词与请求**

- `RECOGNITION_SYSTEM_PROMPT`：只识别字形，输出 `{"candidates":[{"char","confidence","evidence"}]}`，不输出读音/义项。
- `TEXT_SYSTEM_PROMPT`：文本释义专用，保留原 JSON 字段结构，不写“识别图中的字”。
- `recognize_image` 构造系统消息 + 用户文本“只识别图中的字，给出候选。” + `image_url`，调用 `_post(messages, image_bytes=len(png))`。
- `lookup_text` 改用 `TEXT_SYSTEM_PROMPT`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_llm_client.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/llm_client.py tests/infra/test_llm_client.py
git commit -m "feat: add recognition prompt and text prompt"
```

---

### Task 3: 识别服务

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: `parse_candidates`, `RecognitionResult`, `RecognitionResult.candidates`
- Produces: `LookupService.recognize_single(png: bytes) -> RecognitionResult`

- [ ] **Step 1: 写失败测试**

在 `tests/services/test_lookup_service.py`：

- 给 `FakeClient` 增加 `recognize_seen` 和 `recognize_image(png)`；后者记录 png 并返回：
  `'{"candidates":[{"char":"龘","confidence":0.9},{"char":"龖","confidence":0.1}]}'`。
- 增加测试：

```python
def test_recognize_single_prepares_and_parses_candidates():
    client = FakeClient()
    prepared = []

    def prepare(png):
        prepared.append(png)
        return b"prepared"

    service = LookupService(client, prepare=prepare)
    result = service.recognize_single(b"raw")
    assert prepared == [b"raw"]
    assert client.recognize_seen == [b"prepared"]
    assert [c.char for c in result.candidates] == ["龘", "龖"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL（`recognize_single` 不存在）

- [ ] **Step 3: 实现**

`recognize_single`：`self._prepare(png, mode="recognize")` → `self.client.recognize_image` → `parse_candidates`；异常沿用 `UserFacingError`/`map_exception` 规则。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: add single character recognition service"
```

---

### Task 4: 本地生词本按字读取

**Files:**
- Modify: `src/mobian/services/notebook_service.py`
- Test: `tests/services/test_notebook_service.py`

**Interfaces:**
- Produces: `class LocalCacheUnavailable(Exception)`
- Produces: `NotebookService.find_complete_row(char: str) -> dict[str, str] | None`

- [ ] **Step 1: 写失败测试**

追加：

```python
import pytest
from mobian.infra.tsv_repository import NotebookFormatError
from mobian.services.notebook_service import LocalCacheUnavailable


def row(char, pinyin="dá", meaning="义"):
    return {"字": char, "拼音": pinyin, "现代义项": meaning}


def test_find_complete_row_requires_pinyin_and_meaning():
    repo = FakeRepo()
    repo.rows = [row("甲"), row("乙", pinyin=""), row("丙", meaning="")]
    service = NotebookService(repo)
    assert service.find_complete_row("甲")["字"] == "甲"
    assert service.find_complete_row("乙") is None
    assert service.find_complete_row("丙") is None
    assert service.find_complete_row("丁") is None


def test_find_complete_row_raises_when_cache_unreadable():
    class BrokenRepo(FakeRepo):
        def read_all(self):
            raise NotebookFormatError("bad header")

    with pytest.raises(LocalCacheUnavailable):
        NotebookService(BrokenRepo()).find_complete_row("甲")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_notebook_service.py -q`
Expected: FAIL（`LocalCacheUnavailable`/`find_complete_row` 不存在）

- [ ] **Step 3: 实现**

`find_complete_row` 调用 `repo.read_all()`；捕获 `NotebookFormatError`、`OSError`、`UnicodeDecodeError` 并抛 `LocalCacheUnavailable`；遍历行，匹配 `字 == char` 且 `字`/`拼音`/`现代义项` strip 后非空时返回该行；否则 `None`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_notebook_service.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/notebook_service.py tests/services/test_notebook_service.py
git commit -m "feat: read complete local notebook rows"
```

---

### Task 5: LookupItem 与本地优先确认查询

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: `NotebookService.find_complete_row`, `LocalCacheUnavailable`, `LookupItem`
- Produces: `LookupItem.source: str | None`, `LookupItem.row`, `LookupItem.confirmed_char`, `LookupItem.warning`, `LookupItem.display_row()`
- Produces: `LookupService(..., local_lookup: Callable[[str], dict[str, str] | None] = lambda _: None)`
- Produces: `LookupService.lookup_confirmed(char: str, source_png: bytes | None = None) -> LookupItem`

- [ ] **Step 1: 写失败测试**

追加：

```python
def test_lookup_item_display_row_supports_entry_and_local_row():
    entry = RareCharEntry("龘", [Reading("dá", [], ["义"])], updated_at="t")
    assert LookupItem(entry=entry, error=None, source_png=None).display_row()["字"] == "龘"
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    item = LookupItem(entry=None, error=None, source_png=None, source="local", row=local)
    assert item.display_row() == local
    assert item.ok() is True


def test_lookup_confirmed_uses_local_row_without_model():
    local = {"字": "甲", "拼音": "jiǎ", "现代义项": "义"}
    client = FakeClient()
    client.lookup_text = lambda char: (_ for _ in ()).throw(AssertionError("model called"))
    service = LookupService(client, local_lookup=lambda char: local)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.source == "local" and item.row == local


def test_lookup_confirmed_falls_back_to_text_model():
    service = LookupService(FakeClient(), local_lookup=lambda char: None)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.source == "model" and item.confirmed_char == "甲"


def test_lookup_confirmed_carries_warning_when_local_cache_unreadable():
    def broken(char):
        raise LocalCacheUnavailable("bad")

    service = LookupService(FakeClient(), local_lookup=broken)
    item = service.lookup_confirmed("甲")
    assert item.ok() and item.warning and item.source == "model"


def test_lookup_confirmed_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    client = TextUnsupported()
    service = LookupService(client, local_lookup=lambda char: None)
    item = service.lookup_confirmed("甲", source_png=b"img")
    assert item.ok() and item.source == "model"
    assert client.hint_calls and client.hint_calls[0][1] == "甲"


def test_lookup_confirmed_returns_error_item_with_confirmed_char():
    class Broken(FakeClient):
        def lookup_text(self, char):
            raise UserFacingError("释义失败")

    service = LookupService(Broken(), local_lookup=lambda char: None)
    item = service.lookup_confirmed("乙")
    assert not item.ok()
    assert item.error is not None
    assert item.confirmed_char == "乙"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL（`local_lookup`/`lookup_confirmed` 不存在）

- [ ] **Step 3: 实现**

- 扩展 `LookupItem`；`display_row` 优先 `row`，否则 `entry.tsv_row()`；`ok()` 用 `display_row`。
- `LookupService.__init__` 增加 `local_lookup`。
- `lookup_confirmed`：
  - 尝试 `local_lookup(char)`；完整行返回本地 item（`source="local"`, `row=...`, `confirmed_char=char`）。
  - 捕获 `LocalCacheUnavailable`，记录 warning，继续模型。
  - 模型：`lookup_text(char)` → 解析；`UnsupportedContentError` 且有 `source_png` 时用 `lookup_with_hint(prepare(source_png), char)`；返回模型 item（`source="model"`, `entry=entry.with_char(char)`, `confirmed_char=char`, `warning`）。
  - 任何 `UserFacingError`/其他异常：返回 `LookupItem(entry=None, error=..., source="model", source_png=..., confirmed_char=char, warning=...)`，不抛出。
- 现有 `lookup_single`/`lookup_multi`/`relookup` 行为保留；`relookup` 继续强制模型，不在本任务改。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: add local-first confirmed lookup"
```

---

### Task 6: CandidatePanel

**Files:**
- Create: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

**Interfaces:**
- Consumes: `Candidate`, `normalize_char`
- Produces: `CandidatePanel(QWidget)` with `candidateSelected = Signal(str)`, `manualSubmitted = Signal(str)`, `set_candidates(list[Candidate])`, `set_busy(bool)`, `clear()`
- Produces for tests: `candidate_buttons: list[QPushButton]`, `manual_input: QLineEdit`, `manual_button: QPushButton`, `error_label: QLabel`

- [ ] **Step 1: 写失败测试**

```python
from mobian.core.models import Candidate
from mobian.ui.candidate_panel import CandidatePanel


def test_candidate_button_emits_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82, "三个龙"), Candidate("龖", 0.1)])
    with qtbot.waitSignal(panel.candidateSelected, timeout=1000) as blocker:
        panel.candidate_buttons[0].click()
    assert blocker.args == ["龘"]


def test_manual_input_emits_normalized_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText(" 甲 ")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000) as blocker:
        panel.manual_button.click()
    assert blocker.args == ["甲"]


def test_empty_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    with qtbot.assertNotEmitted(panel.manualSubmitted):
        panel.manual_button.click()
    assert panel.error_label.text() != ""


def test_busy_disables_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.8)])
    panel.set_busy(True)
    assert all(not button.isEnabled() for button in panel.candidate_buttons)
    assert not panel.manual_button.isEnabled()
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现**

候选按钮文本 `f"{char} {confidence:.0%}"`，点击发 `candidateSelected(char)`；`manual_button` 用 `normalize_char` 校验，空/多码位在 `error_label` 提示且不发信号；`set_busy` 禁用候选/输入；`clear` 清空候选与手动输入。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add recognition candidate panel"
```

---

### Task 7: ResultPanel 本地行与来源标签

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- Consumes: `LookupItem.display_row()`, `LookupItem.source`
- Produces: `ResultCard.source_label: QLabel | None`；本地行与模型 entry 都可展示；`source=None` 不显示来源。

- [ ] **Step 1: 写失败测试**

追加：

```python
把 `tests/ui/test_result_panel.py` 的 `make_item` 改为：

```python
def make_item(char="龘", source=None):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img", source=source)
```

from mobian.core.models import TSV_HEADER

LOCAL_ROW = {column: "" for column in TSV_HEADER}
LOCAL_ROW.update({"字": "甲", "拼音": "jiǎ", "现代义项": "义", "更新时间": "t"})


def test_local_row_is_displayed_with_source_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    item = LookupItem(entry=None, error=None, source_png=b"", source="local", row=LOCAL_ROW)
    card = ResultCard(item, 0, None)
    qtbot.addWidget(card)
    assert card.fields["字"].text() == "甲"
    assert card.source_label is not None
    assert "本地生词本" in card.source_label.text()

    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    assert panel.edited_rows()[0]["字"] == "甲"


def test_model_source_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source="model"), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is not None
    assert "模型" in card.source_label.text()


def test_multi_item_without_source_has_no_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source=None), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is None
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL（本地行无法展示 / `source_label` 不存在）

- [ ] **Step 3: 实现**

`ResultCard` 使用 `item.display_row()`；有来源时添加 `QLabel("来源：本地生词本"/"来源：模型")`；`source=None` 不添加。成功项字段构建、重查按钮、`edited_rows` 行为不变。`make_item` 的模型 item 需设置 `source="model"` 才能显示标签；多字 item 保留 `source=None`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: show local rows and result source"
```

---

### Task 8: RecognitionWorker

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Test: `tests/ui/test_main_window.py`（worker 测试）

**Interfaces:**
- Produces: `RecognitionWorker(QObject)`：`candidatesReady = Signal(object)`、`failed = Signal(object)`、`finished = Signal()`、`start()`、`cancel()`、`wait(timeout=2.0)`

- [ ] **Step 1: 写失败测试**

在 `tests/ui/test_main_window.py` 追加：

```python
from mobian.ui.worker import RecognitionWorker


class FakeRecognition:
    def recognize_single(self, png):
        return RecognitionResult([Candidate("龘", 0.9)])


def test_recognition_worker_emits_candidates(qtbot):
    results = []
    worker = RecognitionWorker(FakeRecognition(), b"png")
    worker.candidatesReady.connect(results.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert [c.char for c in results[0].candidates] == ["龘"]


def test_recognition_worker_reports_failure(qtbot):
    class Broken:
        def recognize_single(self, png):
            raise UserFacingError("识别失败")

    failures = []
    worker = RecognitionWorker(Broken(), b"png")
    worker.failed.connect(failures.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert failures[0].message == "识别失败"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: FAIL（`RecognitionWorker` 不存在）

- [ ] **Step 3: 实现**

daemon thread；`_run` 调用 `service.recognize_single(png)`，成功发 `candidatesReady(result)`，异常发 `failed(map_exception(exc))`，`finally` 发 `finished()`；复用 `LookupWorker` 的 query id/thread name/计时模式。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/worker.py tests/ui/test_main_window.py
git commit -m "feat: add recognition worker"
```

---

### Task 9: MainWindow 两阶段接入

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `src/mobian/app.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `CandidatePanel`, `RecognitionWorker`, `LookupService.recognize_single/lookup_confirmed`, `NotebookService.find_complete_row`
- Produces: 单字查询先显示候选；选择/手动输入后查释义；本地/模型来源；Stage 2 失败重试复用 `confirmed_char`；按字重查强制模型；多字路径不变。

- [ ] **Step 1: 写失败测试**

更新 `FakeLookup`（保留 `calls` 供既有测试使用）：

```python
from mobian.core.models import Candidate, RareCharEntry, Reading, RecognitionResult, TSV_HEADER

LOCAL_ROW = {column: "" for column in TSV_HEADER}
LOCAL_ROW.update({"字": "甲", "拼音": "jiǎ", "现代义项": "义"})

class FakeLookup:
    def __init__(self):
        self.calls = 0
        self.lookup_calls = 0
        self.recognize_calls = 0
        self.multi_calls = 0
        self.confirmed_chars = []
        self.relookup_calls = []

    def recognize_single(self, png):
        self.recognize_calls += 1
        return RecognitionResult([Candidate("龘", 0.9, "三个龙"), Candidate("龖", 0.1)])

    def lookup_confirmed(self, char, source_png=None):
        self.confirmed_chars.append(char)
        if char == "甲":
            return LookupItem(entry=None, error=None, source_png=source_png,
                              source="local", row=LOCAL_ROW, confirmed_char=char)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(entry=entry, error=None, source_png=source_png,
                          source="model", confirmed_char=char)

    def lookup_multi(self, png):
        self.multi_calls += 1
        return [LookupItem(RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"), None, png)]

    def lookup_single(self, png):
        self.calls += 1
        self.lookup_calls += 1
        return RareCharEntry("龘", [Reading("x", [], ["义"])], updated_at="t")

    def relookup(self, char, source_png=None):
        self.relookup_calls.append(char)
        return RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
```

既有“切分过碎”测试使用独立的 `TooManyLookup` 子类（`lookup_multi` 抛 `TooManySegmentsError`），不要改回 FakeLookup 默认行为。

追加测试：

```python
def _candidates(window):
    return window.candidate_panel.candidate_buttons


def test_single_query_shows_candidates_without_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    assert window.result_panel._items == []
    assert lookup.confirmed_chars == []


def test_selecting_candidate_triggers_confirmed_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    _candidates(window)[0].click()
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘"], timeout=2000)
    assert window.result_panel._items[0].confirmed_char == "龘"


def test_local_result_shows_source(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    assert window.result_panel._cards[0].source_label is not None
    assert "本地生词本" in window.result_panel._cards[0].source_label.text()


def test_stage2_error_retry_uses_confirmed_char(qtbot):
    class FailingConfirm(FakeLookup):
        def __init__(self):
            super().__init__()
            self.fail_next = True

        def lookup_confirmed(self, char, source_png=None):
            if self.fail_next:
                self.fail_next = False
                self.confirmed_chars.append(char)
                return LookupItem(entry=None, error=UserFacingError("释义失败"),
                                  source_png=source_png, source="model",
                                  confirmed_char=char)
            return super().lookup_confirmed(char, source_png)

    lookup = FailingConfirm()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    _candidates(window)[0].click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.request_retry(0)
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘", "龘"], timeout=2000)
    assert lookup.lookup_calls == 0


def test_relookup_forces_model(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.set_edited_char(0, "乙")
    window.result_panel.request_relookup(0)
    qtbot.waitUntil(lambda: lookup.relookup_calls == ["乙"], timeout=2000)
    assert window.result_panel._items[0].source == "model"


def test_multi_still_uses_one_shot_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.multi_calls == 1, timeout=2000)
    assert lookup.recognize_calls == 0
    assert window.candidate_panel.candidate_buttons == []
```

同步更新现有测试：

- `test_single_lookup_shows_result`：删除或改为“先出现候选，再点选候选”。
- `test_failed_query_with_modal_warning_reenables_button`：让失败 fake 的 `recognize_single` 抛错。
- `test_relookup_updates_item`：先用候选/手动输入得到一个结果，再编辑字并重查。
- `test_multi_confirm_then_lookup_segments`：保留一个 `TooManyLookup` 子类（`lookup_multi` 抛 `TooManySegmentsError`），不要改回 `FakeLookup` 默认行为。
- 既有 worker、重试、来源、重建测试按新 API 调整，不断言未变化的细节。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q`
Expected: FAIL（候选面板/两阶段流程不存在）

- [ ] **Step 3: 实现**

- `MainWindow` 创建 `CandidatePanel`，单字查询走 `RecognitionWorker`，多字走原 `LookupWorker`。
- 候选成功后显示候选面板；`_on_finished` 使候选面板可交互；点选/手动输入启动 Stage 2 `LookupWorker(job=lambda: [service.lookup_confirmed(char, png)])`。
- 结果项 warning 显示到状态栏；本地/模型来源由 ResultCard 展示。
- Stage 2 失败项的 `confirmed_char` 用于重试；按字重查继续调用 `service.relookup`（强制模型）。
- 多字隐藏候选面板，保持一次性查询。
- `app.main` 先创建 `NotebookService`，再构造 `LookupService(..., local_lookup=notebook_service.find_complete_row)`；`MainWindow._rebuild_lookup` 也按同样顺序注入。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/test_app.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/main_window.py src/mobian/app.py tests/ui/test_main_window.py tests/test_app.py
git commit -m "feat: wire two-stage recognition flow"
```

---

### Task 10: 文档、集成与质量门禁

**Files:**
- Modify: `README.md`
- Test: `tests/integration/test_end_to_end.py`
- Test: full suite

**Interfaces:**
- Consumes: `LookupService.recognize_single/lookup_confirmed`, `NotebookService.find_complete_row`

- [ ] **Step 1: 更新 README**

把单字使用流程改为：写一个字 → 查询 → 点选候选/手动输入 → 查看来源与释义 → 确认保存；说明本地命中不会调用模型、多字仍一次查询。

- [ ] **Step 2: 写集成测试**

在 `tests/integration/test_end_to_end.py` 增加假 HTTP 处理器：第一次返回候选 JSON，第二次返回释义 JSON。断言：

- 本地命中：`recognize_single` 1 次请求；`lookup_confirmed` 不再请求。
- 本地未命中：`lookup_confirmed` 发文本请求，总请求数为 2。

Run: `uv run pytest tests/integration/test_end_to_end.py -q`
Expected: 全部 passed

- [ ] **Step 3: 完整门禁**

Run: `uv run pytest`
Expected: 全部 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 4: 提交**

```powershell
git add README.md tests/integration/test_end_to_end.py
git commit -m "test: cover two-stage recognition flow"
```
