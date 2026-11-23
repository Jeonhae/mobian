# Windows Ink 本地识别 + VLM 兜底 — 设计

日期：2026-11-20
状态：待确认
相关文档：`openspec/changes/add-windows-ink-recognition/`

## Intent

当前单字识别把笔迹渲染成图片交给通用视觉模型，丢掉了笔顺和压感；Windows 自带的 Windows Ink 可以直接识别在线笔迹，免费、本地。把 Windows Ink 作为本地首选候选源、现有 VLM 作为歧义/生僻字兜底，可以在不引入付费 SDK 的前提下明显改善识别效果。

## Goals

- 单字查询把 `Canvas.strokes`（点、压感、笔画顺序）交给 Windows Ink，获得有序候选。
- 唯一本地候选时直接展示；无候选或多个候选时自动用 VLM 补充并按字合并。
- 候选显示“本地识别/模型识别”，支持“模型再找找”。
- Windows Ink 不可用时提示并回退 VLM；VLM 失败时保留本地候选。
- 多字模式仍走现有 VLM 一次查询流程。

## Non-Goals

- 不做多字本地识别。
- 不提取商业输入法词典、不训练模型、不引入 MyScript 等付费 SDK。
- 不改候选确认、释义查询、TSV 保存、候选数量上限（3 个）。
- 不实现本地候选的增量 UI 更新（候选面板一次显示最终结果）。

## Anti-Goals

- 因为本地识别失败而丢掉画布或阻止 VLM 兜底。
- 把 Windows Ink 误当成“字典”，不发送笔迹序列而只发送图片。
- 在没有中文手写语言包时崩溃或静默失败。
- 让“模型再找找”失败清空已有本地候选。

## Constraints

- Windows 10/11；PySide6；Python 3.10。
- Windows Ink 使用 WinRT `Windows.UI.Input.Inking`；需要 Windows-only WinRT Python 投影包。
- 目标机器需要安装中文手写识别语言包；没有时回退 VLM。
- 现有 VLM 端点、模型配置、候选确认、释义与 TSV 流程保持可用。
- 无付费 SDK、无新数据源。

## Approaches

- **Windows Ink + VLM（选用）**：本地在线笔迹识别 + 模型兜底；免费、快、信息量比图片大。
- VLM-only：改动最小，但正是当前效果不佳的原因；不选。
- MyScript：效果可能更好，但商业授权；不选。
- 自训练在线手写模型：数据/授权/训练成本高、生僻字覆盖不确定；不选。

## Design

### 1. 笔迹数据与本地识别器

`Canvas.strokes` 已提供 `list[Stroke]`，每个点是 `(x, y, pressure)`，笔画顺序保留。单字查询同时保留 PNG（给 VLM 兜底）和 strokes（给 Windows Ink）。

新增 `src/mobian/infra/windows_ink.py`：

```python
class LocalHandwritingRecognizer(Protocol):
    def recognize(self, strokes: Sequence[Stroke], *, max_candidates: int = 3) -> list[Candidate]: ...

class LocalRecognizerUnavailable(UserFacingError): ...
class LocalRecognitionError(UserFacingError): ...

class WindowsInkRecognizer:
    def __init__(self) -> None: ...
    def recognize(self, strokes, *, max_candidates=3) -> list[Candidate]: ...
```

- WinRT：`InkStrokeBuilder` 构造 `InkStroke`，`InkRecognizerContainer.RecognizeAsync` 获取 `InkRecognitionResult`。
- 在 worker 线程里用 `asyncio.run` 驱动异步调用；识别器/语言包不存在时抛 `LocalRecognizerUnavailable`，调用异常/超时抛 `LocalRecognitionError`。
- Windows Ink 不提供数值置信度，因此使用**候选数量歧义信号**：
  - 1 个有效候选 → `confidence=1.0`（明确）
  - 2–3 个 → `confidence=0.6`（歧义）
  - 0 个 → `[]`
- 本地候选 `source="local"`；丢弃重复/多码位候选。
- 选择中文识别器：从系统识别器列表匹配中文名称；没有则视为不可用。

### 2. 候选模型与合并

`Candidate` 增加 `source: str = "model"`（`local`/`model`）。VLM 解析默认 `model`；本地适配器设置 `local`。

`RecognitionResult` 增加 `warning: str | None = None`，承载“本地不可用/模型补找失败但有本地候选”等非致命提示。

新增纯函数 `merge_candidates(local, model, limit=3)`：

- 本地候选在前，模型候选在后。
- 按字去重；同一字同时存在时保留本地来源。
- 截断到 3 个。
- **模型有有效候选时，至少保留 1 个模型候选**：本地最多占 2 个席位；若本地只有 1 个，模型补 2 个；本地 0 个则模型占 3 个。这样 VLM 补充不会被 3 个本地候选全部截掉。
- 若模型没有有效候选，则按本地候选填满最多 3 个。

### 3. 本地优先编排

`LookupService` 构造函数增加 `local_recognizer: LocalHandwritingRecognizer | None = None`。

`recognize_single(png, strokes=None) -> RecognitionResult`：

| 本地结果 | 行为 |
|---|---|
| 唯一候选（明确） | 直接返回本地候选，不调用 VLM |
| 无候选或多个候选（歧义） | 调用 VLM，`merge_candidates(local, model)` |
| 本地不可用/失败 | 调用 VLM；错误写入 `warning` |
| VLM 失败且本地有候选 | 返回本地候选 + `warning` |
| VLM 失败且本地无候选 | 抛 `UserFacingError` |

无 `strokes` 或无本地识别器时，行为与当前 VLM-only 流程一致。

**配置门禁不变**：单字查询仍要求 VLM 已配置；Windows Ink 是本地候选源，不替代模型配置。VLM 未配置时仍按现有流程引导用户去设置，不执行本地识别。

新增 `recognize_with_model(png, existing_candidates) -> RecognitionResult`：

- 强制请求 VLM，`merge_candidates(existing, model)`。
- VLM 失败时返回 existing + `warning`，不清空候选。

### 4. Worker

`RecognitionWorker` 增加参数：

```python
RecognitionWorker(service, png, strokes=None, existing_candidates=None)
```

- 初始查询：`recognize_single(png, strokes)`。
- “模型再找找”：`recognize_with_model(png, existing_candidates)`。
- 现有 `candidatesReady/failed/finished` 信号不变；共享 `_worker` 守卫和关闭等待逻辑。

### 5. UI

`CandidatePanel`：

- 候选显示字与来源：“本地识别”/“模型识别”；模型候选可显示置信度，本地候选不把内部歧义值当概率展示。
- 新增“模型再找找”按钮和 `modelRequested = Signal()`；busy 时禁用。
- 现有候选点击、手动输入、错误提示行为不变。

`MainWindow`：

- 查询时保存 `_query_png`、`_query_strokes`、`_candidates`。
- 单字查询把 strokes 传给 `RecognitionWorker`；候选返回后更新面板；`RecognitionResult.warning` 显示到状态栏。
- “模型再找找”启动 worker 走 `recognize_with_model`，合并后更新候选。
- 多字仍走 `LookupWorker`，候选面板隐藏，不调用 Windows Ink。
- 候选来源与释义来源分开显示：候选区“本地识别/模型识别”，结果卡片仍“本地生词本/模型”。

### 6. 应用注入与依赖

- `app.main` 构造 `WindowsInkRecognizer`；初始化失败时传 `None` 并在状态栏提示。
- `LookupService(..., local_recognizer=recognizer)`；`_rebuild_lookup` 同样注入。
- `pyproject.toml` 增加 Windows-only WinRT 投影依赖；具体包名以可用的 `Windows.UI.Input.Inking` 投影为准。
- PyInstaller 构建时收集 WinRT 模块；非 Windows 不适用。

### 7. 失败与边界

- 无中文手写语言包/识别器：提示原因，自动 VLM；VLM 也未配置时按现有设置引导。
- VLM 未配置：单字查询仍按现有门禁引导设置，不执行本地识别。
- 本地识别调用异常/超时：保留笔迹，自动 VLM；VLM 失败且无本地候选时显示现有错误。
- 本地唯一候选但用户想找更多：点“模型再找找”。
- VLM 补找失败：保留本地候选并提示。
- 空画布：不调用本地识别，按现有空画布校验。
- 多字：不调用本地识别。

## Risks / Trade-offs

- [WinRT Python 投影/异步调用复杂或包不可用] → 适配器隔离、失败回退 VLM；先做 Windows Ink smoke。
- [未安装中文手写语言包] → 明确提示 + VLM-only。
- [Windows Ink 生僻字覆盖不足] → VLM 自动/手动兜底。
- [唯一候选视作明确可能误判] → 用户可“模型再找找”；规则简单可解释。
- [候选来源/顺序混乱] → `merge_candidates` 纯函数测试 local 优先、去重、最多 3 个，并验证模型至少保留 1 席。
- [3 个本地候选挤掉模型候选] → 合并时本地最多 2 席，模型至少 1 席。
- [WinRT 打包遗漏] → PyInstaller 收集 + 打包后 smoke。
- [多字不改善] → 明确非目标，后续可复用适配器。

## Left to the Builder

- WinRT 投影包的具体名称、`InkStrokeBuilder`/`InkRecognizerContainer` 的精确调用与异步等待方式。
- 中文识别器检测方式与语言包提示文案。
- 本地候选来源标签/置信度显示细节。
- Windows Ink smoke 的具体测试字集。

## Builder check resolutions

1. **VLM 未配置时是否允许本地识别**：不允许；保留现有配置门禁，Windows Ink 不替代模型配置。
2. **3 个本地候选挤掉模型候选**：合并时本地最多占 2 席，模型有有效候选时至少保留 1 席。

## Open Questions

无。
