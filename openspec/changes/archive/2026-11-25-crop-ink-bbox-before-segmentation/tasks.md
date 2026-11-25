# Tasks

## 1. 内容 bbox 与图片分段

- [x] 1.1 为内容 bbox helper 写测试：多块墨迹返回联合外框、padding 保留、空墨迹返回 None；运行 `uv run pytest tests/infra/test_image_renderer.py -q` 先失败
- [x] 1.2 在 `image_renderer` 实现 `CONTENT_PADDING`/内容 bbox helper，并让 `segment_png` 先按内容区域裁剪再做列投影；运行图片渲染测试通过
- [x] 1.3 验证 `segment_png` 在宽画布小字场景使用内容宽度阈值，源图顺序和空墨迹行为不变

## 2. 笔画分段坐标与源图

- [x] 2.1 为 `segment_strokes` 写失败测试：宽画布小字仍按内容区域分组，stroke 与 source PNG 不串字，content_left 映射正确
- [x] 2.2 修改 `segment_strokes`：完整渲染图 -> 内容 bbox 裁剪 -> 内容图列投影 -> 减去 content_left 映射 strokes -> 每组从内容图裁剪 source PNG
- [x] 2.3 验证无法归组/空范围仍抛 `StrokeSegmentationError`，字组顺序和字内笔画顺序不变；运行 `uv run pytest tests/infra -q` 通过

## 3. 多字服务/回退验证

- [x] 3.1 增加服务测试：宽画布/小字多字本地路径仍得到预期字组；VLM 回退分段也基于内容区域
- [x] 3.2 验证 `segment_strokes`/`segment_png` 的内容裁剪不改变 source PNG 到 `lookup_confirmed`/`prepare_for_model` 的语义
- [x] 3.3 运行 `uv run pytest tests/services tests/ui -q` 通过

## 4. 集成、文档与门禁

- [x] 4.1 增加集成测试：小幅居中书写在宽画布上仍按内容宽度切分，结果顺序/source PNG 正确
- [x] 4.2 更新 README/设计说明：多字切分先整体墨迹裁剪，再做内容区域列切分；说明 padding 和 VLM 回退
- [x] 4.3 构建 exe，手工验证宽画布小字多字切分；记录结果
- [x] 4.4 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，确认通过

## Workflow follow-up

- 评审通过后归档该变更，并确认 `handwriting-input` 主 spec 已包含内容区域切分和 VLM 回退要求。
