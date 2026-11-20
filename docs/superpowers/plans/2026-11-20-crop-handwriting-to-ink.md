# 画布紧贴墨迹裁剪 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在把画布图片发给视觉模型前，裁剪到墨迹外接框并归一化尺寸，让字形占据更多像素。

**Architecture:** 在 `image_renderer` 新增 `prepare_for_model`；`LookupService` 在单字、多字片段、图片回退重查调用模型前执行它；渲染与片段编码不再提前缩到 1024。

**Tech Stack:** Python 3.10、Pillow、NumPy、pytest；Windows 单机。

**Spec:** `docs/superpowers/specs/2026-11-20-crop-handwriting-to-ink-design.md` 与 `openspec/changes/crop-handwriting-to-ink/`

## Global Constraints

- Python 3.10；不新增依赖；测试 headless。
- 裁剪按 2x 渲染坐标，外扩 32 px；无墨迹返回原图。
- 保持宽高比；长边 ≤1024 px；长边不超限时短边目标 256 px；极端长宽比以长边为优先。
- 多字仍先对完整画布切分，再逐字准备；`source_png` 保存准备前的图片。
- 画布显示、切分算法、连接测试图片、TSV 生词本不变。

## Review Focus

1. 墨迹贴边时 padding 被正确夹到边界，笔画不被裁断 — Task 1。
2. 极小墨迹放大与极端长宽比（长边优先） — Task 1。
3. 无墨迹图片返回原图而不是崩溃 — Task 1。
4. 多字逐段准备时顺序与 `source_png` 保持准备前内容 — Task 2。
5. 图片回退重查也使用准备后的图，纯文本重查不受影响 — Task 2。

---

### Task 1: 图片准备原语与取消提前压缩

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Test: `tests/infra/test_image_renderer.py`

**Interfaces:**
- Produces: `prepare_for_model(png: bytes, *, padding: int = 32, min_short_side: int = 256, max_side: int = 1024) -> bytes`
- `render_strokes` / `segment_png` 保持原签名；不再提前把结果缩到 1024。

- [ ] **Step 1: 写失败测试**

在 `tests/infra/test_image_renderer.py` 末尾追加：

```python
from mobian.infra.image_renderer import prepare_for_model


def _ink_png(width, height, box):
    image = Image.new("RGB", (width, height), "white")
    ImageDraw.Draw(image).rectangle(box, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _size(png):
    return Image.open(io.BytesIO(png)).size


def test_prepare_crops_to_ink_with_padding():
    png = _ink_png(200, 120, [50, 30, 79, 59])
    assert _size(prepare_for_model(png, padding=10, min_short_side=0)) == (50, 50)


def test_prepare_clamps_padding_at_edges():
    png = _ink_png(100, 100, [0, 0, 9, 9])
    assert _size(prepare_for_model(png, padding=10, min_short_side=0)) == (20, 20)


def test_prepare_upscales_small_ink_to_short_side():
    png = _ink_png(100, 100, [10, 10, 19, 19])
    assert _size(prepare_for_model(png, padding=0)) == (256, 256)


def test_prepare_downscales_long_side():
    png = _ink_png(2000, 1000, [0, 0, 1999, 999])
    assert _size(prepare_for_model(png, padding=0)) == (1024, 512)


def test_prepare_extreme_aspect_prioritizes_long_side():
    png = _ink_png(2000, 100, [0, 0, 1999, 99])
    width, height = _size(prepare_for_model(png, padding=0))
    assert width == 1024
    assert height < 256


def test_prepare_preserves_aspect_ratio():
    png = _ink_png(200, 100, [50, 25, 149, 74])
    assert _size(prepare_for_model(png, padding=0)) == (512, 256)


def test_prepare_no_ink_returns_original_bytes():
    image = Image.new("RGB", (100, 100), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    png = buffer.getvalue()
    assert prepare_for_model(png, padding=10) == png


def test_render_strokes_does_not_pre_shrink():
    png = render_strokes([[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]], (900, 700))
    assert _size(png) == (1848, 1448)


def test_segment_png_does_not_pre_shrink():
    image = Image.new("RGB", (100, 2000), "white")
    ImageDraw.Draw(image).rectangle([10, 10, 90, 1990], fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = segment_png(buffer.getvalue())
    assert max(_size(result.segments[0])) == 2000
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: FAIL（`prepare_for_model` 不存在；提前压缩测试的尺寸为 1024）

- [ ] **Step 3: 实现 `prepare_for_model` 并取消提前压缩**

在 `src/mobian/infra/image_renderer.py`：

- 删除 `render_strokes` 末尾的 `thumbnail` 块。
- 删除 `_encode_segment` 的 `thumbnail` 块。
- 新增：

```python
def prepare_for_model(
    png: bytes,
    *,
    padding: int = 32,
    min_short_side: int = 256,
    max_side: int = 1024,
) -> bytes:
    image = Image.open(io.BytesIO(png)).convert("L")
    ink = np.asarray(image) < 200
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return png
    left = max(0, int(xs.min()) - padding)
    top = max(0, int(ys.min()) - padding)
    right = min(image.width, int(xs.max()) + 1 + padding)
    bottom = min(image.height, int(ys.max()) + 1 + padding)
    crop = image.crop((left, top, right, bottom)).convert("RGB")
    short = min(crop.size)
    long = max(crop.size)
    scale = max(1.0, min_short_side / short)
    if long * scale > max_side:
        scale = max_side / long
    if scale != 1.0:
        crop = crop.resize(
            (max(1, round(crop.width * scale)), max(1, round(crop.height * scale))),
            Image.Resampling.LANCZOS,
        )
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG")
    return buffer.getvalue()
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_image_renderer.py -q`
Expected: 全部 passed；既有渲染/切分测试不回归

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py
git commit -m "feat: crop model images to ink bounds"
```

---

### Task 2: 接入 LookupService

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: `prepare_for_model`
- Produces: `LookupService(..., prepare: Callable[[bytes], bytes] = prepare_for_model)`
- `lookup_single`、`lookup_segments`、`relookup` 的对外签名不变。

- [ ] **Step 1: 写失败测试**

在 `tests/services/test_lookup_service.py` 中：

- 给 `FakeClient` 增加 `self.seen = []`，`lookup_image` 和 `lookup_with_hint` 都记录收到的 `png`（后者加到 `seen`，同时保留 `hint_calls`）。
- 既有使用 `b"png"`/`b"a"`/`b"b"`/`b"img"` 的测试，在构造 `LookupService` 时传入 `prepare=lambda p: p`（这些测试不验证准备逻辑）。
- 追加：

```python
def _ink_png(width, height, box):
    from PIL import Image, ImageDraw
    import io

    image = Image.new("RGB", (width, height), "white")
    ImageDraw.Draw(image).rectangle(box, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _size(png):
    from PIL import Image
    import io

    return Image.open(io.BytesIO(png)).size


def test_lookup_single_prepares_image_before_sending():
    full = _ink_png(400, 300, [100, 100, 129, 129])
    client = FakeClient()
    LookupService(client, now=fixed_now).lookup_single(full)
    assert _size(client.seen[0]) == (256, 256)


def test_lookup_multi_prepares_each_segment_in_order():
    square = _ink_png(200, 100, [50, 40, 69, 59])
    wide = _ink_png(200, 100, [40, 40, 79, 49])
    client = FakeClient([JSON, JSON])
    service = LookupService(
        client,
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([square, wide], excessive=False),
    )
    items = service.lookup_multi(b"full")
    assert [_size(p) for p in client.seen] == [(256, 256), (360, 256)]
    assert items[0].source_png == square
    assert items[1].source_png == wide


def test_relookup_image_hint_uses_prepared_source():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    full = _ink_png(400, 300, [100, 100, 129, 129])
    client = TextUnsupported()
    LookupService(client, now=fixed_now).relookup("甲", source_png=full)
    assert _size(client.seen[0]) == (256, 256)
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL（新增测试收到的是整幅图/原始片段，不是 256x256）

- [ ] **Step 3: 实现服务准备**

在 `src/mobian/services/lookup_service.py`：

- 导入 `prepare_for_model`。
- 构造函数增加 `prepare: Callable[[bytes], bytes] = prepare_for_model`，保存为 `self.prepare`。
- `lookup_single`：`self.client.lookup_image(self.prepare(png))`。
- `lookup_segments`：`prepared = self.prepare(segment)`；调用 `lookup_image(prepared)`；`LookupItem.source_png` 仍保存 `segment`。
- `relookup` 的 `lookup_with_hint(source_png, char)` 前：`self.prepare(source_png)`；纯文本分支不变。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: prepare images before model calls"
```

---

### Task 3: 集成回归与质量门禁

**Files:**
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: Task 1 的 `render_strokes`/`prepare_for_model`、Task 2 的 `LookupService.prepare`。

- [ ] **Step 1: 写服务级回归测试**

追加：

```python
def test_full_canvas_submission_sends_smaller_tight_image():
    from mobian.infra.image_renderer import render_strokes

    full = render_strokes(
        [[(100.0, 100.0, 1.0), (160.0, 160.0, 1.0)]],
        (900, 700),
    )
    client = FakeClient()
    LookupService(client, now=fixed_now).lookup_single(full)
    sent = _size(client.seen[0])
    assert max(sent) <= 1024
    assert min(sent) >= 256
    assert sent != _size(full)
```

- [ ] **Step 2: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py::test_full_canvas_submission_sends_smaller_tight_image -q`
Expected: PASS

- [ ] **Step 3: 完整门禁**

Run: `uv run pytest`
Expected: 全部 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 4: 提交**

```powershell
git add tests/services/test_lookup_service.py
git commit -m "test: cover tight-crop submission"
```
