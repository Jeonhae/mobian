# Tasks

## 1. 图片准备原语

- [ ] 1.1 为 `image_renderer.prepare_for_model` 写失败测试：墨迹外接框裁剪 + 32px 留白、短边放大到 256、长边缩小到 1024、极端长宽比以长边 1024 为优先、无墨迹返回原图；验证 `uv run pytest tests/infra/test_image_renderer.py -q` 出现预期失败
- [ ] 1.2 实现 `prepare_for_model`，并移除 `render_strokes`/片段编码中提前缩到 1024 的逻辑；验证 `uv run pytest tests/infra/test_image_renderer.py -q` 通过，既有渲染/切分测试不回归

## 2. 接入查询服务

- [ ] 2.1 为 `LookupService` 写失败测试：单字发送前裁剪、多字每个片段分别裁剪且顺序不变、图片回退重查也使用裁剪后的图；用假客户端记录收到的 PNG 尺寸，验证测试先失败
- [ ] 2.2 在 `lookup_single`、`lookup_segments`、`lookup_with_hint` 调用模型前接入 `prepare_for_model`，并让 `source_png` 仍保存准备前的片段/原图；验证 `uv run pytest tests/services/test_lookup_service.py -q` 通过

## 3. 集成与质量门禁

- [ ] 3.1 增加一个端到端/服务级回归测试：画布整幅图提交后，假客户端收到的图片明显小于整幅图，且包含墨迹与留白；验证该测试通过
- [ ] 3.2 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，验证全部无错误

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/handwriting-input/spec.md` 已包含裁剪与尺寸归一化要求。
