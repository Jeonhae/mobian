# Design

## Context

- `Canvas.render_png()` 目前把整幅画布按 2x 渲染，并在 `render_strokes` 内把整幅图缩到最长边 1024 px；`LookupService` 把这个整幅图直接交给 `LLMClient`。
- 多字模式由 `segment_png` 按列投影切分，每个片段带 8 px 横向留白并各自缩到 1024 px。
- 结果是单字图里字形可能只占很小区域；多字片段也存在多余的纵向空白。

## Goals / Non-Goals

**Goals:**
- 单字与多字片段在发送前都裁剪到墨迹外接框，并保留固定内边距。
- 裁剪后按短边/长边规则缩放，保持宽高比，长边不超过 1024 px。
- 多字仍先按完整画布切分，再逐字裁剪，顺序不变。

**Non-Goals:**
- 不改变切分算法、模型提示词、连接测试图片、画布显示或 TSV 生词本。
- 不引入新依赖或配置项。

## Decisions

### 1. 在 `LookupService` 边界准备图片

新增 `prepare_for_model(png) -> bytes`（放在 `infra/image_renderer.py`），由 `LookupService` 在调用 `LLMClient` 前执行：

- 单字：`lookup_single` 对输入 PNG 调用 `prepare_for_model`。
- 多字：`lookup_multi` 仍先对完整画布切分，`lookup_segments` 对每个片段调用 `prepare_for_model`。
- 改字重查的图片回退：`lookup_with_hint` 前也对 `source_png` 调用 `prepare_for_model`；纯文本重查不受影响。

备选方案：在 `Canvas` 里裁剪（会让切分失去完整画布信息），或在 `LLMClient` 里裁剪（把模型适配逻辑耦合进客户端）。服务层是“提交给模型”的边界，最适合。

### 2. 渲染阶段不再提前压缩整幅图

`render_strokes` 去掉把整幅图缩到 1024 的逻辑，保留 2x 画布与 24 px 留白。`segment_png` 的片段编码也不再提前缩到 1024。这样 `prepare_for_model` 能在高分辨率原图上裁剪并决定最终尺寸，而不是先损失分辨率再放大。

### 3. 墨迹外接框与留白

- 以灰度亮度 `< 200` 判定墨迹；用 NumPy 找到所有墨迹像素的 `(left, top, right, bottom)`。
- 外扩 32 px（2x 渲染坐标，约等于 16 逻辑 px），并夹到图片边界。
- 若没有墨迹，返回原图；空画布在 UI/服务层已被拦截，不发请求。

### 4. 尺寸归一化

- 保持宽高比；短边目标 256 px，长边上限 1024 px。
- 先算放大比例 `max(1, 256 / short_side)`；若放大后长边 > 1024，则改用 `1024 / long_side`。
- 缩放使用 LANCZOS；不裁剪短边、不补白，极端长宽比（>4:1）以长边 1024 为优先，短边允许低于 256 px。
- 对已经是目标尺寸的图不重复缩放。

### 5. 重试与 source_png

`LookupItem.source_png` 保存准备前的片段/原图；重试时再次调用 `lookup_single`/`lookup_segments`，由服务重新准备。这样同一次查询与重试使用同一套准备规则，且不会重复叠加留白。

## Risks / Trade-offs

- [极端窄长笔画无法同时满足短边 256 与长边 1024] → 以长边 1024 为优先，短边可低于 256；这是规格中明确的例外。
- [小图放大会模糊] → 使用 LANCZOS，且放大只发生在墨迹本身很小的场景；比整幅图缩小后再识别更有利。
- [外接框被孤立墨点拉大] → 外接框仍包含全部笔画；孤立点属于用户笔迹，不丢弃。
- [多字片段边缘可能带入邻字] → 片段在切分时已按空白列切并留 8 px；准备阶段只在该片段内部扩边，不会跨越片段边界。
- [额外 CPU 开销] → 只处理一张小图，且在查询工作线程中执行，不影响 UI。

## Migration Plan

无数据或配置迁移。实现后可回滚到旧的整幅图提交方式，不影响生词本。

## Open Questions

无。
