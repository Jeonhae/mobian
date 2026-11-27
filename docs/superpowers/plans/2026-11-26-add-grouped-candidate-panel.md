# 分组候选面板 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 单字/多字共用画布下方的分组候选面板，每组显示候选、一份手动输入和编号；两组都自动首查候选 1，结果按 group index 流式填入，支持逐组切换、更新中状态和空组占位。

**Architecture:** 识别阶段产出 `GroupCandidates[]`；分组候选面板负责每组候选和手动输入；每个 group 用独立查询 worker 和 generation token，结果按 group index 更新；结果卡只读，移除字符修正/按字重查。

**Tech Stack:** Python 3.10、PySide6、pytest、Windows Ink。

**Spec:** `docs/superpowers/specs/2026-11-26-add-grouped-candidate-panel-design.md`

## Global Constraints

- 单字 1 组无编号；多字 N 组显示“第 N 字”。
- 每组最多 3 个本地候选、一份手动输入。
- 单字/多字都自动查询每组候选 1；首候选未命中不自动试 2/3。
- 候选面板先于自动结果出现；结果按 group index 流式填入。
- 用户切换/手动输入后该组进入“更新中”，旧自动结果丢弃；其他组不变。
- 空组保留手动输入和同编号等待占位卡。
- 结果卡移除“修正识读字 / 按字重查”；保留事实、收藏、失败重试。
- 不改变识别/切分/字库/TSV/收藏/无模型边界。
- 全量测试、ruff、mypy 必须通过。

## Review Focus

1. 单字和多字是否真正共用分组候选面板，单字只是 1 组特例。
2. 自动首查是否只查一次，首候选未命中不自动试 2/3。
3. 候选结果是否按 group index 绑定，重复字不串组。
4. 用户切换/手动输入后，旧自动结果是否被丢弃，其他组是否不受影响。
5. 空组是否有手动输入和结果占位，不导致整批失败。
6. 结果卡是否完全不提供字符修正/按字重查。

---

### Task 1: 分组候选面板

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

**Interfaces:**
- `CandidatePanel.set_groups(groups: list[GroupCandidates], mode: RecognitionMode)`
- `groupSelected = Signal(int, str)` and `manualSubmitted = Signal(int, str)` (replace/augment single signals).
- `group_count`/`group_widgets` for tests.
- Each group widget: `第 N 字` only MULTI; up to 3 candidate buttons; one manual input; empty label.

- [ ] **Step 1: 写失败测试**

```python
def test_single_group_panel_has_no_number(qtbot):
    panel = CandidatePanel()
    panel.set_groups([group("甲", ["甲", "甲2"])], RecognitionMode.SINGLE)
    assert panel.group_count == 1
    assert "第 1 字" not in panel.group_widgets[0].label.text()


def test_multi_groups_are_numbered_with_one_manual_input(qtbot):
    panel = CandidatePanel()
    panel.set_groups([
        group("甲", ["甲", "由"]), group("乙", ["乙"]),
    ], RecognitionMode.MULTI)
    assert panel.group_widgets[0].label.text().startswith("第 1 字")
    assert panel.group_widgets[1].label.text().startswith("第 2 字")
    assert len(panel.group_widgets[0].manual_inputs) == 1
    assert len(panel.group_widgets[0].candidate_buttons) == 2
```

```python
def test_group_signal_carries_index(qtbot):
    panel = CandidatePanel()
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    with qtbot.waitSignal(panel.groupSelected) as blocker:
        panel.group_widgets[0].candidate_buttons[0].click()
    assert blocker.args == [0, "甲"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: FAIL，分组 API/信号不存在。

- [ ] **Step 3: 实现分组面板**

- 泛化 CandidatePanel 为可滚动组列表。
- 每组显示编号、候选按钮（最多 3）、唯一手动输入和空候选提示。
- 信号带 group index。
- 单字不显示编号；多字“第 N 字”。
- 保留 busy/error 行为；不引入模型 UI。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add grouped candidate panel"
```

---

### Task 2: 组识别与组查询 Worker

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `GroupRecognitionWorker(service, mode, png, strokes, canvas_size)`:
  - `groupsReady = Signal(object)` (`list[GroupCandidates]`)
  - `failed`, `finished`
- `GroupLookupWorker(service, group_index, char, source_png)`:
  - `resultReady = Signal(int, object)` (`index, LookupItem`)
  - `failed = Signal(int, object)`, `finished`
- Single/multi both use these; no model.

- [ ] **Step 1: 写失败测试**

```python
def test_group_recognition_worker_returns_all_groups(qtbot):
    worker = GroupRecognitionWorker(fake_service, RecognitionMode.MULTI, b"png", strokes, (200, 100))
    with qtbot.waitSignal(worker.groupsReady, timeout=2000) as blocker:
        worker.start()
    groups = blocker.args[0]
    assert [len(g.candidates) for g in groups] == [2, 1]
```

```python
def test_group_lookup_worker_carries_index(qtbot):
    worker = GroupLookupWorker(fake_service, 2, "乙", b"seg")
    with qtbot.waitSignal(worker.resultReady) as blocker:
        worker.start()
    assert blocker.args[0] == 2
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k group_recognition or group_lookup`
Expected: FAIL。

- [ ] **Step 3: 实现 Worker**

- GroupRecognitionWorker 调用 plan/recognize，发 groupsReady；不查询释义。
- GroupLookupWorker 调用 `lookup_confirmed(char, source_png)`，发 index/item。
- 单字/多字使用同一 worker；多字不再 `lookup_multi` 直接丢弃候选。
- 错误发可读本地错误；不调用模型。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/worker.py tests/ui/test_main_window.py tests/services/test_lookup_service.py
git commit -m "feat: add group recognition workers"
```

---

### Task 3: 结果卡组状态与占位

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- `GroupResultView(index, status, item=None)` in UI layer, statuses `PENDING/UPDATING/READY/EMPTY/ERROR`.
- `ResultPanel.set_group_states(states)`
- `ResultPanel.set_group_result(index, item)`
- `ResultPanel.set_group_status(index, status)`
- Remove `char_input`/“按字重查” and `request_relookup`.

- [ ] **Step 1: 写失败测试**

```python
def test_pending_and_empty_cards(qtbot):
    panel = ResultPanel()
    panel.set_group_states([
        GroupResultView(0, GroupStatus.PENDING),
        GroupResultView(1, GroupStatus.EMPTY),
    ])
    assert panel._cards[0].placeholder_text() == "更新中"
    assert panel._cards[1].placeholder_text().startswith("第 2 字")
    assert panel._cards[1].favorite_button is None
```

```python
def test_result_card_has_no_char_correction(qtbot):
    panel = ResultPanel()
    panel.set_group_result(0, item)
    assert panel._cards[0].char_input is None
    assert not hasattr(panel, "request_relookup")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL。

- [ ] **Step 3: 实现结果状态**

- 增加 pending/updating/empty/error 占位卡。
- 结果卡正常状态保留事实、收藏、失败重试。
- 移除 `char_input`、按字重查、`request_relookup`。
- 占位卡无收藏/重查；更新中/等待手动输入文案按 group index。
- 正常结果替换指定 index 占位。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: add grouped result placeholders"
```

---

### Task 4: MainWindow 分组执行与交互

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- On query: GroupRecognitionWorker -> groupsReady -> candidate panel.
- Auto launch GroupLookupWorker for each non-empty group candidate[0].
- Track per-group generation; group selection/manual increments generation and launches new GroupLookupWorker.
- Empty groups set result EMPTY; pending groups PENDING; user action UPDATING.
- Remove `_on_relookup`, card correction wiring, multi hiding.
- Keep query/clear/settings, favorite, failure retry.

- [ ] **Step 1: 写失败测试**

```python
def test_multi_query_shows_numbered_groups_before_results(qtbot):
    window = make_window_with_groups([[c("甲",1)], [c("乙",1)]])
    draw_and_query(window, mode="multi")
    assert window.candidate_panel.group_count == 2
    assert window.result_panel.group_count == 2
```

```python
def test_user_change_while_auto_pending_ignores_old_result(qtbot):
    # auto group 0 pending; user selects candidate 2; old auto result arrives
    # assert group 0 shows user result, not old result
    ...
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q`
Expected: FAIL。

- [ ] **Step 3: 实现 MainWindow**

- 统一单/多查询的分组识别路径。
- 显示候选后立即启动每组首查；结果按 index 更新。
- 每组 generation token 丢弃旧自动结果；其他组不取消。
- 切换/手动输入设该组 UPDATING，再启动新查询；空组 EMPTY。
- 删除 `_on_relookup` 和结果卡修正。
- 结果/候选按 group index 对应。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/integration/test_end_to_end.py
git commit -m "feat: wire grouped candidates and streamed results"
```

---

### Task 5: 文档、门禁与 exe smoke

**Files:**
- Modify: `README.md`
- Verify: full project / exe

- [ ] **Step 1: 更新 README**

记录：

```text
单字/多字统一分组候选面板
每组候选 1..3 + 唯一手动输入
自动首查候选 1；不自动试 2/3
结果按第 N 字流式显示
切换后该组更新中，旧结果忽略
空组等待手动输入占位
结果卡无修正/按字重查
```

- [ ] **Step 2: 全量门禁**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

- [ ] **Step 3: exe smoke**

构建 exe，验证单字 1 组、多字 N 组、候选先显示、自动首查、空组占位、切换候选/手动更新、结果卡无重查。不声称未运行的真实交互。

- [ ] **Step 4: 提交**

```bash
git add README.md
git commit -m "docs: document grouped candidate panel"
```

## Workflow follow-up

- 评审通过后归档 `add-grouped-candidate-panel`，确认主 specs 同步。
- 本变更不改变识别/切分/字库/TSV/收藏/无模型边界。
