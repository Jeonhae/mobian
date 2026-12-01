# Tasks

## 1. 渲染器支持偏移渲染

- [x] 1.1 在 `tests/infra/test_image_renderer.py` 先写 `origin` 偏移测试：同一组笔迹使用不同 origin 时，墨迹相对位置一致；不传 origin 时输出与当前行为一致。运行 `uv run pytest tests/infra/test_image_renderer.py -q`，确认新测试先失败
- [x] 1.2 为 `render_strokes` 增加 `origin: tuple[float, float] = (0.0, 0.0)` 并在绘制时平移所有点，运行同一测试通过
- [x] 1.3 运行 `uv run ruff check src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py` 与 `uv run mypy src`，确认无告警

## 2. 画布按笔迹包围盒渲染

- [x] 2.1 在 `tests/ui/test_canvas.py` 先写：空画布返回 `b""`；单点与极小笔迹仍可解码；缩小画布后 `render_png()` 的输出尺寸符合“包围盒 × 2 + padding”，且包围盒内的笔迹未被裁掉。运行 `uv run pytest tests/ui/test_canvas.py -q`，确认新测试先失败
- [x] 2.2 在 `Canvas.render_png()` 计算全部笔迹点的包围盒（向下取整、向上取整，零宽高取 1），调用 `render_strokes(..., origin=(min_x, min_y))`，运行 `tests/ui/test_canvas.py` 通过
- [x] 2.3 运行 `uv run ruff check src/mobian/ui/canvas.py tests/ui/test_canvas.py` 与 `uv run mypy src`，确认无告警

## 3. 画布填满窗口剩余高度

- [x] 3.1 更新 `tests/ui/test_main_window.py` 与 `tests/integration/test_candidate_panel_lifecycle.py`（固定高度契约改为压缩但不低于 400）：删除/改写固定 400 断言，覆盖画布最小 400、窗口增高时画布增高、窗口缩到最小时画布不低于 400、候选面板展开时画布被压缩但不低于 400、左侧布局末尾不再有 stretch。运行 `uv run pytest tests/ui/test_main_window.py -q`，确认测试先失败
- [x] 3.2 修改 `src/mobian/ui/main_window.py`：`setFixedHeight(400)` 改为 `setMinimumHeight(400)`，垂直策略改为 `Expanding`，删除 `left_layout.addStretch(1)`，运行 `tests/ui/test_main_window.py` 通过
- [x] 3.3 更新 `README.md` 的布局说明：画布最小 400、窗口增高时画布增高、缩窗后显示可能裁剪但查询使用完整笔迹
- [x] 3.4 运行 `uv run ruff check src/mobian/ui/main_window.py tests/ui/test_main_window.py` 与 `uv run mypy src`，确认无告警

## 4. 集成验证

- [x] 4.1 运行 `uv run pytest -q`，确认全量测试通过
- [x] 4.2 运行 `uv run ruff check .`、`uv run mypy src`、`git diff --check`，确认全部通过
- [x] 4.3 运行 `openspec validate --all --strict`，确认全部规格与 change 通过
- [x] 4.4 运行 `scripts/build.ps1` 重建 exe，并用临时 `APPDATA` + `MOBIAN_SMOKE_TEST=1` 做启动 smoke，记录退出码与产物大小；删除生成的 `mobian.spec`

## Workflow follow-up

- 在真实数位板环境中手动验证：窗口增高后画布变大、候选面板展开不把画布压到 400 以下、缩窗后查询仍识别出完整笔迹。
- 手动验证通过后再归档本 change 并同步主规格。
