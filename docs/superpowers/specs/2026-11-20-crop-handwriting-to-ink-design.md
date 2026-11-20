# 画布紧贴墨迹裁剪 — 设计

日期：2026-11-20
状态：已批准
相关文档：`openspec/changes/crop-handwriting-to-ink/`（proposal、spec、design、tasks）

## Intent

当前单字查询把整幅白色画布缩到最长边 1024px 后发给视觉模型，真正写字的部分可能只占很小区域，字形分辨率不足，容易识别失败或认错。本次把发送给模型的图片裁剪到墨迹外接框，并保证字形有足够像素。

## Goals

- 单字提交、多字切分后的每个字符块、图片回退重查，都使用紧贴墨迹的裁剪图。
- 裁剪图保持宽高比，长边不超过 1024px；在长边不超限时短边达到至少 256px。
- 多字仍先按完整画布切分，保持书写顺序；画布显示与切分算法不变。

## Non-Goals

- 不改变画布 UI、切分算法、模型提示词、连接测试图片、TSV 生词本。
- 不新增依赖或配置项。
- 不处理非 RGB/非白底输入；本次只服务画布渲染出的 PNG。

## Anti-Goals

- 裁剪切掉笔画边缘，或把孤立墨点丢掉。
- 为了紧贴而把图片缩到模型难以识别的小尺寸。
- 先缩整幅图再裁剪，导致放大后模糊。

## Constraints

- Python 3.10 + PySide6 + Pillow + NumPy；Windows 单机。
- 渲染坐标为 2x；画布四周已有 24px 渲染留白。
- 模型图片最长边 ≤1024px；短边目标 256px。
- 裁剪与缩放在查询工作线程执行，不阻塞 UI。

## Approaches

- **在 `LookupService` 边界准备（选用）**：服务是“提交给模型”的边界，单字、多字、重查都经过它；不改画布，也不把模型适配耦合进 `LLMClient`。
- 在 `Canvas` 裁剪：会让多字切分失去完整画布信息，且重试/重查需要重新渲染。
- 在 `LLMClient` 裁剪：把业务准备逻辑耦合进网络客户端，连接测试等场景也会被影响。

## Design

### 1. 新增图片准备函数

`src/mobian/infra/image_renderer.py` 增加：

```python
def prepare_for_model(
    png: bytes,
    *,
    padding: int = 32,
    min_short_side: int = 256,
    max_side: int = 1024,
) -> bytes
```

- 打开 PNG，转灰度；亮度 `< 200` 视为墨迹。
- 用 NumPy 计算墨迹外接框 `(left, top, right, bottom)`。
- 外扩 `padding`，并夹到图片边界。
- 无墨迹时返回原 PNG（空画布在服务/UI 层已被拦截）。
- 缩放规则：
  - 保持宽高比。
  - `scale = max(1, min_short_side / short_side)`。
  - 若 `long_side * scale > max_side`，改用 `scale = max_side / long_side`。
  - `scale == 1` 时不缩放；否则用 LANCZOS。
- 输出 PNG 字节。

### 2. 渲染阶段不再提前压缩

- `render_strokes` 去掉“整幅图最长边缩到 1024”的逻辑；保留 2x 与 24px 留白。
- `segment_png` 的片段编码不再提前缩到 1024；片段保持渲染分辨率，交给 `prepare_for_model` 决定最终尺寸。
- `Canvas.render_png()` 行为不变（仍返回整幅画布 PNG）；裁剪在服务层完成。

### 3. 服务接入

`LookupService`：

- `lookup_single(png)`：`self.client.lookup_image(prepare_for_model(png))`。
- `lookup_segments(segments)`：每个片段先 `prepare_for_model`，再查询；`LookupItem.source_png` 保存准备前的片段，重试时重新准备。
- `relookup(char, source_png)`：纯文本重查不变；`lookup_with_hint(source_png, char)` 前对 `source_png` 调用 `prepare_for_model`。
- 多字切分仍对完整画布执行 `segment_png`，再逐段准备。

### 4. 测试

- `prepare_for_model`：墨迹外接框 + 32px 留白；短边放大到 256；长边缩到 1024；极端长宽比以长边 1024 为优先；无墨迹返回原图；宽高比保持。
- `LookupService`：假客户端记录收到的 PNG，断言单字图片小于整幅画布、多字按顺序逐段裁剪、图片回退重查也使用准备后的图。
- 既有渲染/切分/服务测试不回归；全量 `pytest`、`ruff`、`mypy` 通过。

## Risks

- [极端窄长笔画无法同时满足短边 256 与长边 1024] → 以长边 1024 为优先，短边可低于 256；规格已明确。
- [小图放大会模糊] → LANCZOS，且只发生在墨迹本身很小的场景。
- [外接框被孤立墨点拉大] → 保留全部笔迹，不丢弃用户墨点。
- [多字片段带入邻字] → 准备只在片段内部扩边，不跨越切分边界。

## Left to the Builder

- 具体像素级测试夹具与期望尺寸。
- 是否把 `prepare_for_model` 的常量提取为模块级常量。
- 缩放实现的内部细节（NumPy 边界计算方式）。

## Open Questions

无。
