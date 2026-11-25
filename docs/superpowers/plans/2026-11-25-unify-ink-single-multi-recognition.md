# 单字/多字统一 Windows Ink Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 多字按笔迹分组成有序字组，每组复用单字的 Windows Ink 识别器，自动采用首个候选；任一字组失败时整批回退 VLM。

**Architecture:** `segment_strokes` 复用现有渲染/列投影生成 `StrokeSegment`；`LookupService.lookup_multi` 本地优先、每组 `recognize`→首个候选→`lookup_confirmed`；Ink 不可用/分组失败/空候选时整体走现有 VLM 多字路径。Worker/MainWindow 传递 strokes 和 canvas size；单字不变。

**Tech Stack:** Python 3.10、PySide6、Windows Ink/WinRT、pytest、pytest-qt。

**Spec:** `docs/superpowers/specs/2026-11-25-unify-ink-single-multi-recognition-design.md`

## Global Constraints

- 多字优先 Windows Ink；单字候选确认不变。
- 每组自动采用首个候选；多候选 warning；不做逐字候选确认。
- 任一字组空候选、分组不可靠或本地异常，整批回退 VLM，不混合本地/模型结果。
- 每字保留 source PNG 和 confirmed char，支持按字重查。
- VLM 回退结果标为模型来源，不冒充本地识别。
- 不新增运行时依赖；不改单字、权威字库、TSV 和模型超时。
- 测试使用主 venv + worktree `PYTHONPATH` 和 `uv run --no-sync`。

## Review Focus

1. 横向分组顺序和字内笔画顺序正确；source PNG 不串字。
2. 多候选采用首个且 warning 可见；不能静默丢候选。
3. 任一字组失败时整批回退 VLM，不返回部分本地结果。
4. 多字结果来源/事实/解释卡片正确，按字重查使用正确 source PNG。
5. 单字流程、VLM 回退顺序和错误处理不回归。
6. 分组坐标映射与 `render_strokes` 的 scale/padding 一致。

## File Structure

- `src/mobian/infra/image_renderer.py`：`StrokeSegment`、`StrokeSegmentationResult`、`segment_strokes`，共享列范围。
- `src/mobian/services/lookup_service.py`：`lookup_multi` 本地优先/整批回退、VLM 回退来源。
- `src/mobian/ui/worker.py`：multi 传 strokes/canvas_size。
- `src/mobian/ui/main_window.py`：多字查询传画布参数。
- `tests/infra/test_image_renderer.py`、`tests/services/test_lookup_service.py`、`tests/ui/test_main_window.py`、`tests/integration/test_end_to_end.py`。

---

### Task 1: 笔迹分组与 source PNG

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Test: `tests/infra/test_image_renderer.py`

**Interfaces:**
- `StrokeSegment(strokes: tuple[Stroke, ...], png: bytes)`
- `StrokeSegmentationResult(segments: list[StrokeSegment], excessive: bool)`
- `segment_strokes(strokes: Sequence[Stroke], size: tuple[int,int], *, max_segments: int = 12) -> StrokeSegmentationResult`
- 失败/无法归属抛 `StrokeSegmentationError(RuntimeError)`。

- [ ] **Step 1: 写失败测试**

```python
def test_segment_strokes_preserves_order_and_source_png():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(120, 20, 0.5), (150, 20, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 2
    assert result.excessive is False
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1],)
    assert result.segments[0].png
    assert result.segments[1].png


def test_segment_strokes_keeps_multiple_strokes_in_one_group():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(10, 40, 0.5), (40, 40, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 1
    assert result.segments[0].strokes == (strokes[0], strokes[1])
```

再加：空 strokes 返回空结果；无法归属/超限的行为测试。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: FAIL，`segment_strokes` 不存在。

- [ ] **Step 3: 实现**

抽取 `segment_png` 的列范围逻辑为共享 helper；用 `render_strokes(strokes, size)` 生成图片并得到范围。把每个 stroke 的 x 映射到图片坐标，按最大横向重叠分配；无重叠/无法归属抛 `StrokeSegmentationError`；按 stroke 原顺序分组。每组裁剪 source PNG（与 `segment_png` 的边距规则一致）。空范围返回空结果；超过 `max_segments` 设置 `excessive=True`；无法归属/越界抛 `StrokeSegmentationError`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py
git commit -m "feat: segment strokes into character groups"
```

---

### Task 2: LookupService 多字本地优先与整批回退

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `LookupService.lookup_multi(png: bytes, strokes: Sequence[Stroke] | None = None, canvas_size: tuple[int,int] | None = None) -> list[LookupItem]`
- 构造函数增加 `stroke_segmenter: StrokeSegmenter = segment_strokes`，调用时传 `max_segments=self.max_segments`，便于测试。
- 本地成功：每字 `local_recognizer.recognize` → 首个候选 → `lookup_confirmed(char, segment.png)`。
- 多候选 warning：`本地识别有多个候选，已采用第一个，可按字重查`。
- 回退 warning：`多字本地识别不可用或失败，已改用模型识别`；VLM 回退 source=`model-unverified`。

- [ ] **Step 1: 写失败测试**

使用 fake segmenter/local/service：

```python
class FakeSegmenter:
    def __init__(self, segments, excessive=False):
        self.result = StrokeSegmentationResult(segments, excessive)

    def __call__(self, strokes, size, *, max_segments=12):
        return self.result


class FakeInk:
    def __init__(self, results):
        self.results = iter(results)
        self.calls = []

    def recognize(self, strokes, *, max_candidates=3):
        self.calls.append(list(strokes))
        return next(self.results)


def test_multi_prefers_local_top_candidate_without_vlm():
    segments = [
        StrokeSegment(([(10, 10, 0.5)],), b"png-1"),
        StrokeSegment(([(100, 10, 0.5)],), b"png-2"),
    ]
    ink = FakeInk([
        [Candidate("甲", 1.0, source="local"), Candidate("由", 0.6, source="local")],
        [Candidate("乙", 1.0, source="local")],
    ])
    service = LookupService(
        FakeClient(),
        local_recognizer=ink,
        stroke_segmenter=FakeSegmenter(segments),
        local_lookup=lambda char: {"字": char, "拼音": "x", "现代义项": "义"},
        prepare=lambda p: p,
    )
    items = service.lookup_multi(b"png", [[(1, 1, .5)]], (200, 100))
    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert items[0].warning
    assert items[0].source_png == b"png-1"
    assert items[1].source_png == b"png-2"
    assert len(ink.calls) == 2
```

补测：

- 首候选/多候选 warning、source PNG 传给 `lookup_confirmed`；
- 本地空候选 → 不返回部分结果，整批 VLM；不调用 `lookup_confirmed`；
- 本地异常/Ink 未配置/strokes/尺寸缺失 → VLM；
- VLM 回退结果 source=`model-unverified` 且 warning；
- excessive 分组 → `TooManySegmentsError`；
- 单字路径不回归。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL，新签名/本地路径不存在。

- [ ] **Step 3: 实现**

构造函数保存 `stroke_segmenter`。`lookup_multi`：

1. 无 local/strokes/size → `_lookup_multi_vlm(png, warning)`；
2. `segment_strokes`；`StrokeSegmentationError` → 整批 `_lookup_multi_vlm`；`excessive` → `TooManySegmentsError([s.png ...])`；
3. 遍历组：`candidates=recognize`；空/异常 → 整批 `_lookup_multi_vlm`；
4. 选首个；多候选 warning；
5. `lookup_confirmed(char, segment.png)`；合并 warning；
6. 返回全部本地结果。
7. VLM 回退调用现有 `segmenter`/`lookup_segments`，设置 source=`model-unverified` 和回退 warning；保持顺序，不混合。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: prefer local Ink for multi-character lookup"
```

---

### Task 3: Worker/MainWindow 传递多字笔迹

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `LookupWorker(..., strokes: Sequence[Stroke] | None = None, canvas_size: tuple[int,int] | None = None)`
- multi 分支调用 `service.lookup_multi(png, strokes, canvas_size)`。
- MainWindow multi 分支传 `list(canvas.strokes)` 和 `(canvas.width(), canvas.height())`。

- [ ] **Step 1: 写失败测试**

```python
def test_multi_query_passes_strokes_and_canvas_size(qtbot):
    class FakeLookup:
        def __init__(self):
            self.args = None
        def lookup_multi(self, png, strokes=None, canvas_size=None):
            self.args = (png, strokes, canvas_size)
            return [LookupItem(entry=None, error=None, source_png=None)]

    lookup = FakeLookup()
    window = MainWindow(FakeSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.args is not None, timeout=2000)
    assert lookup.args[1]
    assert lookup.args[2] == (window.canvas.width(), window.canvas.height())
```

补测 `LookupWorker` 直接调用 multi 传递参数；单字 worker 不回归。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "multi_query or lookup_worker"`
Expected: FAIL，参数不存在。

- [ ] **Step 3: 实现**

`LookupWorker` 增加参数和 `_run` multi 调用；MainWindow 多字分支传参。保留 job/segments/single 路径。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "multi_query or lookup_worker"`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/worker.py src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: pass strokes to multi-character lookup"
```

---

### Task 4: 多字结果来源、警告与重查

**Files:**
- Verify/Modify: `src/mobian/ui/result_panel.py` (only if needed)
- Test: `tests/ui/test_main_window.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- 多字本地结果使用 `LookupItem.authoritative/explanation/source`。
- 每字 `warning` 可见；按字重查使用该字 source PNG。
- VLM 回退 source=`model-unverified`，不显示本地来源。

- [ ] **Step 1: 写测试**

- 多字本地结果卡片显示事实/解释和来源。
- 多候选 warning 在状态栏/卡片可见。
- `按字重查` 传递该字 `source_png` 和修正字，其他结果不变。
- VLM 回退卡片来源为模型未校验，状态有回退 warning。

- [ ] **Step 2: 运行确认失败/通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/ui/test_result_panel.py -q`
Expected: 新断言先失败，必要时修 ResultPanel/MainWindow。

- [ ] **Step 3: 实现**

只补缺失的来源/警告/重查行为；不改事实/解释分区设计。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/ui/test_result_panel.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py tests/ui/test_main_window.py
git commit -m "test: cover multi-word local result flow"
```

---

### Task 5: 集成、文档、打包与门禁

**Files:**
- Modify: `tests/integration/test_end_to_end.py`
- Modify: `README.md`
- Verify: exe

- [ ] **Step 1: 增加集成测试**

fake 多字笔迹分组 + fake Windows Ink 首选候选 + faux dictionary/client；断言 VLM 未被调用、结果顺序正确、每字 source PNG/来源。增加本地不可用回退 VLM 测试。

- [ ] **Step 2: 更新 README**

说明多字优先 Windows Ink、自动首候选、warning/按字重查、整批回退 VLM、单字不变。

- [ ] **Step 3: 完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过。

- [ ] **Step 4: 打包 smoke**

构建 `dist/mobian/mobian.exe`，手写多字验证本地识别；模拟 Ink 不可用时回退 VLM；记录结果。

- [ ] **Step 5: 提交**

```bash
git add tests/integration/test_end_to_end.py README.md
git commit -m "docs: document unified Ink multi-word flow"
```

## Workflow follow-up

- 评审通过后归档 `unify-ink-single-multi-recognition`，确认三个主 specs 已包含多字 Ink、自动首候选和整批回退要求。
