# 统一识别执行模型 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不改变用户可见行为的前提下，用统一的 `RecognitionPlan`/分组执行模型替换单字/多字重复的识别编排。

**Architecture:** `core/recognition.py` 定义 mode/group/plan/group-candidates；`LookupService` 提供 `build_recognition_plan`/`recognize_plan`；单字 `RecognitionWorker` 和多字 `lookup_multi` 作为策略 adapter，分别保留候选确认+自动模型补充、自动首候选+整批 VLM 回退。

**Tech Stack:** Python 3.10、PySide6、pytest、Windows Ink。

**Spec:** `docs/superpowers/specs/2026-11-26-unify-recognition-execution-design.md`

## Global Constraints

- 纯重构；单字仍自动模型补充（15 秒），手动补找 60 秒。
- 单字候选确认、多字自动首候选/整批 VLM 回退、来源/警告/TSV 全部不变。
- 不合并 worker/UI，不自动推断模式，不新增依赖。
- 现有 `WindowsInkRecognizer`、`segment_strokes`、`lookup_confirmed` 不变。
- 每个任务先写失败测试，再实现、跑聚焦/全量测试、ruff/mypy、提交。

## Review Focus

1. 单字信号顺序保持：local candidates → modelStarted（如需要）→ final；15 秒 deadline、取消不变。
2. 多字任一组失败仍整批 VLM 回退，不返回部分本地结果。
3. Plan 的 source PNG、候选顺序和 warning 与现有路径一致。
4. 单字唯一/空候选/本地不可用/模型超时行为不变。
5. MainWindow/worker 接口和 UI 文案不回归。
6. 计划失败路径（无 strokes/local/分组失败）与现有错误/回退一致。

## File Structure

- `src/mobian/core/recognition.py`：`RecognitionMode`、`RecognitionGroup`、`RecognitionPlan`、`GroupCandidates`。
- `src/mobian/services/lookup_service.py`：plan 构建/识别；单/多 adapter。
- `src/mobian/ui/worker.py`：单字 worker adapter。
- `tests/core/test_recognition.py`、`tests/services/test_lookup_service.py`、`tests/ui/test_main_window.py`、`tests/integration/test_end_to_end.py`。
- `README.md`（仅内部实现说明，必要）。

---

### Task 1: 核心计划类型与 Service 执行

**Files:**
- Modify: `src/mobian/core/recognition.py`
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/core/test_recognition.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `RecognitionMode(str, Enum): SINGLE, MULTI`
- `RecognitionGroup(strokes: tuple[Stroke,...], source_png: bytes)`
- `RecognitionPlan(mode, groups: tuple[RecognitionGroup,...], auto_select: bool)`
- `GroupCandidates(group, candidates: tuple[Candidate,...], warning: str | None)`
- `LookupService.build_recognition_plan(mode, png, strokes, canvas_size) -> RecognitionPlan | None`
- `LookupService.recognize_plan(plan) -> list[GroupCandidates]`

- [ ] **Step 1: 写失败测试**

```python
def test_single_plan_has_one_group_and_source_png():
    service = LookupService(FakeClient(), local_recognizer=FakeLocal([]), prepare=lambda p: p)
    plan = service.build_recognition_plan(
        RecognitionMode.SINGLE, b"png", [[(1, 1, .5)]], (100, 100)
    )
    assert plan is not None
    assert plan.mode is RecognitionMode.SINGLE
    assert len(plan.groups) == 1
    assert plan.groups[0].source_png == b"png"
    assert plan.auto_select is False


def test_multi_plan_uses_segmenter_groups_and_auto_select():
    segment = StrokeSegment(([(10, 10, .5)],), b"seg")
    service = LookupService(
        FakeClient(), local_recognizer=FakeLocal([]),
        stroke_segmenter=FakeSegmenter([segment]), prepare=lambda p: p
    )
    plan = service.build_recognition_plan(
        RecognitionMode.MULTI, b"png", [[(1, 1, .5)]], (200, 100)
    )
    assert plan is not None
    assert plan.groups[0].source_png == b"seg"
    assert plan.auto_select is True


def test_recognize_plan_returns_group_candidates_in_order():
    class SequenceLocal:
        def __init__(self):
            self.results = iter([
                [Candidate("甲", 1.0, source="local")],
                [Candidate("乙", 1.0, source="local")],
            ])
        def recognize(self, strokes, *, max_candidates=3):
            return next(self.results)

    segments = [
        StrokeSegment(([(10, 10, .5)],), b"seg-1"),
        StrokeSegment(([(100, 10, .5)],), b"seg-2"),
    ]
    service = LookupService(
        FakeClient(), local_recognizer=SequenceLocal(),
        stroke_segmenter=FakeSegmenter(segments), prepare=lambda p: p
    )
    plan = service.build_recognition_plan(
        RecognitionMode.MULTI, b"png", [[(1, 1, .5)]], (200, 100)
    )
    results = service.recognize_plan(plan)
    assert [r.candidates[0].char for r in results] == ["甲", "乙"]
    assert [r.group.source_png for r in results] == [b"seg-1", b"seg-2"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_recognition.py tests/services/test_lookup_service.py -q`
Expected: FAIL，类型/方法不存在。

- [ ] **Step 3: 实现**

`core/recognition.py` 加 dataclass/enum（frozen）。`LookupService`：

- `build_recognition_plan`:
  - SINGLE：`strokes` 空/无 local -> None；否则 1 group，source_png=png，auto_select=False。
  - MULTI：无 local/strokes/size -> None；调用 `stroke_segmenter`；excessive -> `TooManySegmentsError`；空/异常 -> None（由多字 adapter 回退 VLM）。
- `recognize_plan`: 每组调用 `recognize_local(group.strokes)`，返回 `GroupCandidates`（保留 warning）。
- 不调用模型/VLM/释义。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_recognition.py tests/services/test_lookup_service.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/core/recognition.py src/mobian/services/lookup_service.py tests/core/test_recognition.py tests/services/test_lookup_service.py
git commit -m "refactor: add unified recognition plan"
```

---

### Task 2: 多字 adapter 接入计划

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`
- Test: `tests/integration/test_end_to_end.py`

**Interfaces:**
- `lookup_multi` uses `build_recognition_plan(MULTI)` + `recognize_plan`, then auto top + `lookup_confirmed`.

- [ ] **Step 1: 写失败测试**

- 多字计划路径：两组本地候选 → 顺序/首候选/source PNG/多候选 warning。
- 任一组空候选/识别异常/分组失败 → 一次整批 VLM，不调用 `lookup_confirmed`。
- 现有 `lookup_multi` 行为测试（本地成功、VLM 回退、excessive）保持通过。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services tests/integration -q`
Expected: 新计划路径断言先失败。

- [ ] **Step 3: 实现**

`lookup_multi`:

```text
plan = build_recognition_plan(RecognitionMode.MULTI, png, strokes, canvas_size)
if plan is None: VLM fallback
groups = recognize_plan(plan)
if any empty: VLM fallback
for group: top + warning; lookup_confirmed(char, group.source_png)
```

保留 `_lookup_multi_vlm`、source/warning/order 和 `TooManySegmentsError`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services tests/integration -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py tests/integration/test_end_to_end.py
git commit -m "refactor: route multi lookup through recognition plan"
```

---

### Task 3: 单字 Worker 接入计划

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `RecognitionWorker._run` uses `build_recognition_plan(SINGLE)`/`recognize_plan`; keeps `localCandidatesReady`/`modelStarted`/`candidatesReady`, model deadline/cancel.

- [ ] **Step 1: 写失败测试**

- Fake service plan returns one group with multiple candidates → local signal first, then modelStarted/final.
- Unique local → no modelStarted.
- Plan None/local unavailable → existing model-only behavior.
- 15 秒 deadline/cancel/pre-modelStarted selection tests keep passing.

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: 新 plan fake/断言先失败。

- [ ] **Step 3: 实现**

`RecognitionWorker._run` 单字路径：

```text
plan = service.build_recognition_plan(SINGLE, png, strokes, None)
groups = service.recognize_plan(plan) if plan else []
local = groups[0] if groups else empty RecognitionResult
```

之后保持现有唯一候选、模型补充、deadline、取消和信号顺序；多字 `existing_candidates` 路径不变。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/worker.py tests/ui/test_main_window.py
git commit -m "refactor: route single recognition through plan"
```

---

### Task 4: 回归、文档与门禁

**Files:**
- Modify: `tests/integration/test_end_to_end.py` (only if needed)
- Modify: `README.md` (only if internal behavior note needed)
- Verify: full project / exe

- [ ] **Step 1: 跑完整行为回归**

重点：

- 单字唯一/多候选/空/本地不可用/15 秒超时/取消/选择预 modelStarted。
- 多字本地首候选/多候选 warning/整批 VLM/too many segments。
- 权威字库、事实/解释、TSV、UI 来源。

- [ ] **Step 2: 完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过。

- [ ] **Step 3: 打包 smoke**

构建 exe，验证单字候选确认、自动模型补充、多字批量结果和 VLM 回退与重构前一致；记录结果。

- [ ] **Step 4: 提交**

```bash
git add tests/integration/test_end_to_end.py README.md
git commit -m "docs: document unified recognition execution"
```

## Workflow follow-up

- 纯重构保持 `skip_specs: true`；评审通过后归档，并确认主 specs 未发生非预期变更。
