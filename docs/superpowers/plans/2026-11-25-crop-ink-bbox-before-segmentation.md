# 多字整体墨迹裁剪 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 多字切分前先求整体墨迹 bbox，在内容区域按内容宽度做列投影，避免宽画布/小字导致切分失真。

**Architecture:** `image_renderer` 增加共享 `_content_bbox`；`segment_png` 和 `segment_strokes` 都先裁剪内容区域再做列切分；`segment_strokes` 用 `content_left` 修正 stroke 坐标，source PNG 从内容区域裁剪。单字和服务编排不变。

**Tech Stack:** Python 3.10、Pillow、NumPy、pytest、Windows Ink。

**Spec:** `docs/superpowers/specs/2026-11-25-crop-ink-bbox-before-segmentation-design.md`

## Global Constraints

- 固定 `CONTENT_PADDING = 16`。
- 保留现有 `DEFAULT_SCALE=2.0`、`DEFAULT_PADDING=24`。
- 切分阈值相对内容区域宽度，而不是完整画布宽度。
- 空墨迹保持现有空结果/错误语义。
- 内容 bbox 裁剪后 stroke 与 source PNG 坐标必须一致。
- 单字、Ink 识别逻辑、服务编排、权威字库和 TSV 保存不变。
- 无新增运行时依赖。
- 每任务先失败测试，再实现、聚焦/全量测试、ruff/mypy、提交。

## Review Focus

1. 宽画布居中写字时阈值按内容宽度，而不是整张画布。
2. `segment_strokes` 的 `content_left` 映射正确，stroke 与 source PNG 不串字。
3. 内容 padding 不裁掉边缘笔画；空墨迹/无范围行为不变。
4. VLM 回退的 `segment_png` 也使用内容区域切分。
5. 单字、Ink 识别、服务和 TSV 不回归。
6. 窄字/细笔画不会被内容裁剪后的阈值误过滤。

## File Structure

- `src/mobian/infra/image_renderer.py`：`CONTENT_PADDING`、`_content_bbox`、`segment_png`、`segment_strokes`。
- `tests/infra/test_image_renderer.py`：bbox/图片分段/笔画分段测试。
- `tests/services/test_lookup_service.py`、`tests/integration/test_end_to_end.py`：多字/VLM 回退验证。
- `README.md`：行为说明。

---

### Task 1: 内容 bbox 与图片分段

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Test: `tests/infra/test_image_renderer.py`

**Interfaces:**
- `CONTENT_PADDING = 16`
- `_content_bbox(image: Image.Image, padding: int = CONTENT_PADDING) -> tuple[int,int,int,int] | None`
- `segment_png` 先裁剪内容区域，再做 `_column_ranges`。

- [x] **Step 1: 写失败测试**

```python
def test_content_bbox_unions_ink_and_padding():
    image = Image.new("L", (200, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([50, 20, 80, 40], fill="black")
    draw.rectangle([120, 60, 140, 80], fill="black")
    assert _content_bbox(image) == (34, 4, 156, 96)
```

再加：

```python
def test_segment_png_uses_content_width_for_centered_small_text():
    # 宽画布，两个小字居中，旧全图阈值会偏大
    image = Image.new("RGB", (2000, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([800, 100, 840, 140], fill="black")
    draw.rectangle([860, 100, 900, 140], fill="black")
    buffer = io.BytesIO(); image.save(buffer, format="PNG")
    result = segment_png(buffer.getvalue())
    assert len(result.segments) == 2
    # source PNG 来自内容区域，不是完整 2000px 宽
    for segment in result.segments:
        with Image.open(io.BytesIO(segment)) as crop:
            assert crop.width < 300
```

另加空墨迹测试：`segment_png(white_png)` 返回 `segments=[]`。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: FAIL，`_content_bbox`/内容裁剪不存在，或宽画布返回 1 段。

- [x] **Step 3: 实现**

增加 `CONTENT_PADDING` 和 `_content_bbox`：灰度阈值 `<200`，无墨迹 `None`，四边加 padding 并 clamp。`segment_png` 解码后先 `_content_bbox`，有则裁剪；`_column_ranges`/`_crop_segment` 在裁剪图上运行。空墨迹返回 `SegmentationResult([], False)`。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py
git commit -m "feat: crop ink content before image segmentation"
```

---

### Task 2: 笔画分段坐标与源图

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Test: `tests/infra/test_image_renderer.py`

**Interfaces:**
- `segment_strokes` 先求渲染图内容 bbox；在裁剪图上列投影；stroke x 映射为 `x*scale+padding - content_left`；source PNG 从裁剪图生成。

- [x] **Step 1: 写失败测试**

```python
def test_segment_strokes_uses_content_crop_for_wide_canvas():
    strokes = [
        [(800, 100, 0.5), (840, 100, 0.5)],
        [(860, 100, 0.5), (900, 100, 0.5)],
    ]
    result = segment_strokes(strokes, (2000, 300))
    assert len(result.segments) == 2
    assert [len(s.strokes) for s in result.segments] == [1, 1]
    # source PNG 宽度来自内容区域，不可能接近完整画布
    for segment in result.segments:
        with Image.open(io.BytesIO(segment.png)) as crop:
            assert crop.width < 300
```

再加：

- 纯竖笔画与横向笔画同组（content_left 映射与 half-width 不丢）；
- PNG↔strokes 对应（每段 source PNG 只包含该组墨迹，宽度比例不同）；
- 空 strokes 返回空；非空无 bbox/无法归组仍 `StrokeSegmentationError`。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: FAIL，宽画布分组/源图不符合。

- [x] **Step 3: 实现**

`segment_strokes`：

1. `render_strokes` 完整图；
2. `_content_bbox`，无 bbox 时按空/异常语义处理；
3. 裁剪内容图；
4. `_column_ranges(cropped)`；
5. stroke x 映射减 `content_left`（仍加 half width）；
6. 分组、source PNG 从 cropped 图裁剪；
7. 保持顺序和现有 `StrokeSegmentationError` 规则。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py
git commit -m "feat: crop content before stroke segmentation"
```

---

### Task 3: 多字服务/VLM 回退验证

**Files:**
- Modify: `tests/services/test_lookup_service.py` (tests only if needed)
- Modify: `tests/integration/test_end_to_end.py`
- Test: same

**Interfaces:**
- 不新增生产接口；验证 `segment_strokes`/`segment_png` 内容裁剪对多字本地与 VLM 回退的语义不变。

- [x] **Step 1: 写集成/服务测试**

- 宽画布居中多字本地路径：真实 `segment_strokes` + fake Ink，断言两字顺序/source PNG。
- VLM 回退：`segment_png` 内容裁剪后每个 source PNG/Fake client 仍按顺序；准备图不被破坏。
- 无墨迹多字仍按现有空/错误路径。

- [x] **Step 2: 运行确认失败/通过**

Run: `uv run pytest tests/services tests/integration -q`
Expected: 必要新断言先失败；实现已在 Task 1/2 时可直接通过。

- [x] **Step 3: 如有代码缺失，只补内容裁剪接线**

不改服务编排、候选、字库或 UI。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services tests/integration -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add tests/services/test_lookup_service.py tests/integration/test_end_to_end.py
git commit -m "test: cover content-cropped multi segmentation"
```

---

### Task 4: 文档、打包与完整门禁

**Files:**
- Modify: `README.md`
- Verify: full project / exe

- [x] **Step 1: 更新 README**

说明：

- 多字先整体墨迹 bbox 内容裁剪，再按内容宽度切分
- `CONTENT_PADDING=16`
- source PNG 来自内容区域
- VLM 回退也使用内容区域
- 单字路径不变

- [x] **Step 2: 完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过。

- [x] **Step 3: 打包 smoke**

构建 exe，在宽画布上小幅居中写多个字，验证能稳定切分；再验证 VLM 回退路径仍可用。记录结果。

- [x] **Step 4: 提交**

```bash
git add README.md
git commit -m "docs: document content-cropped multi segmentation"
```

## Workflow follow-up

- 评审通过后归档 `crop-ink-bbox-before-segmentation`，确认 `handwriting-input` 主 spec 已包含内容区域切分和 VLM 回退要求。

