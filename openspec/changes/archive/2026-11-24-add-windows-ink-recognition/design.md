# Design

## Context

- 画布 `Canvas.strokes` 已保存 `(x, y, pressure)` 和笔画顺序；当前提交只渲染 PNG，识别用 `LLMClient.recognize_image`。
- 现有单字流程：`RecognitionWorker` → `LookupService.recognize_single` → `parse_candidates`；候选选择后走本地 TSV/模型释义。
- 应用仅 Windows 10/11；无付费 SDK；VLM 端点已存在，作为兜底。
- 需要新增 Windows Ink 适配器与本地/模型候选合并，但不改变 TSV、释义流程和多字路径。

## Goals / Non-Goals

**Goals:**
- 用笔迹序列调用 Windows Ink，获得本地 top-3 候选。
- 本地高置信时快速返回；低置信/无候选时自动用 VLM 补充并按字合并。
- 候选标注“本地识别/模型识别”，支持“模型再找找”。
- Windows Ink 不可用时清楚提示并回退 VLM。

**Non-Goals:**
- 不做多字本地识别（多字仍走现有 VLM 一次查询）。
- 不提取商业输入法词典、不训练模型、不引入 MyScript 等付费 SDK。
- 不改候选确认、释义、TSV 保存和来源标签规则。
- 不做本地候选的增量 UI 更新（先返回本地或合并后的最终结果）。

## Decisions

### 1. Windows Ink 接入方式

采用 WinRT `Windows.UI.Input.Inking`（Python 的 WinRT 投影包，Windows-only）：

- 用 `InkStrokeBuilder` 把 `Canvas.strokes` 转成 `InkStroke`：每个点包含 x/y/压感，保持笔画顺序。
- 用 `InkRecognizerContainer` 选择中文识别器并调用 `RecognizeAsync(strokes, maxCandidates=3)`。
- 在识别 worker 的线程里用 `asyncio.run` 驱动 WinRT 异步调用。
- Windows Ink 不提供数值置信度；适配器按候选数量生成内部歧义信号：唯一候选=明确（confidence=1.0）、多个=歧义（confidence=0.6）、空=无（0.0）。该值只用于流程判断，不作为概率展示。

备选 COM `Microsoft.Ink`：更老、可用性不确定；不选。备选 MyScript：效果更好但付费；本次不选。

新增依赖（Windows-only）：`winrt-runtime`、`winrt-Windows.UI.Input.Inking`、`winrt-Windows.Foundation`、`winrt-Windows.Foundation.Collections`（以实际 WinRT 投影包名为准）。

### 2. 本地识别器接口

新增 `infra/windows_ink.py`：

```python
class LocalHandwritingRecognizer(Protocol):
    def recognize(self, strokes: Sequence[Stroke], *, max_candidates: int = 3) -> list[Candidate]: ...

class LocalRecognizerUnavailable(UserFacingError): ...
class LocalRecognitionError(UserFacingError): ...
```

- 无中文识别器/语言包 → `LocalRecognizerUnavailable("未安装中文手写识别语言包")`。
- 调用异常/超时 → `LocalRecognitionError`。
- 返回候选 `source="local"`；空结果返回 `[]`。

`WindowsInkRecognizer` 实现该接口；应用启动时构造，失败则构造为 `None` 并由 UI 提示。

### 3. 候选模型与合并

`Candidate` 增加 `source: str = "model"`（`"local"` / `"model"`）；VLM 解析默认 `model`，本地识别器设置 `local`。

`RecognitionResult` 增加 `warning: str | None = None`，用于“本地识别不可用/模型补找失败但有本地候选”等非致命提示。

新增纯函数：

```python
def merge_candidates(local: list[Candidate], model: list[Candidate], limit: int = 3) -> list[Candidate]
```

- 本地候选在前，模型候选在后。
- 按字去重；同一个字重复时保留本地来源。
- 截断到 3 个。
- 模型有有效候选时至少保留 1 个模型席位；本地候选最多占 2 个席位。

### 4. 本地优先编排

`LookupService` 构造函数增加 `local_recognizer: LocalHandwritingRecognizer | None = None`。

`recognize_single(png, strokes=None) -> RecognitionResult`：

| 本地结果 | 行为 |
|---|---|
| 唯一候选（明确） | 直接返回本地候选，不调用 VLM |
| 无候选或多个候选（歧义） | 调用 VLM，`merge_candidates(local, model)`，返回合并结果 |
| 本地不可用/失败 | 调用 VLM；本地错误写入 `warning`；返回模型结果 |
| VLM 失败且本地有候选 | 返回本地候选 + `warning` |
| VLM 失败且本地无候选 | 抛 `UserFacingError` |

`recognize_single` 不传 `strokes` 或没有本地识别器时，行为等同于当前 VLM-only 流程。单字查询仍要求 VLM 已配置；Windows Ink 不替代模型配置。

新增 `recognize_with_model(png, existing_candidates) -> RecognitionResult`：

- 供“模型再找找”使用；强制请求 VLM，`merge_candidates(existing, model)`。
- VLM 失败时返回 `existing_candidates` + `warning`，不清空候选。

### 5. Worker 与 UI

`RecognitionWorker` 增加 `strokes`、`existing_candidates` 参数：

- 初始查询：调用 `recognize_single(png, strokes)`。
- 手动补找：调用 `recognize_with_model(png, existing_candidates)`。
- 现有 `candidatesReady/failed/finished` 信号不变。

`CandidatePanel`：

- 每个候选显示字与来源（“本地识别/模型识别”）；模型候选可显示置信度，本地候选不把内部歧义值当概率展示。
- 增加“模型再找找”按钮和 `modelRequested = Signal()`；busy 时禁用。
- 现有候选点击/手动输入/selection 行为不变。

`MainWindow`：

- 查询时保存 `self._query_png`、`self._query_strokes`、`self._candidates`。
- 单字查询把 strokes 传给 `RecognitionWorker`；候选返回后更新面板；`RecognitionResult.warning` 显示到状态栏。
- “模型再找找”用现有 worker 启动 `recognize_with_model`，合并后更新候选。
- 多字仍走现有 `LookupWorker`，候选面板隐藏。
- 候选来源与释义来源分别展示：候选区“本地识别/模型识别”，结果卡片仍“本地生词本/模型”。

### 6. 失败与边界

- Windows Ink 不可用：状态栏提示原因；自动走 VLM；无 VLM 配置时仍按现有引导设置。
- VLM 未配置：单字查询仍按现有门禁引导设置，不执行本地识别。
- 本地识别失败：保留笔迹；自动 VLM；若 VLM 也失败则按现有错误处理。
- 本地高置信但用户想找更多：点“模型再找找”强制合并。
- VLM 补找失败：保留本地候选 + 提示。
- 笔画为空/无效：不调用本地识别；按空画布校验处理。
- 多字模式不调用 Windows Ink。

## Risks / Trade-offs

- [WinRT Python 投影/异步调用复杂或包不可用] → 适配器隔离；不可用时回退 VLM；先做 Windows Ink smoke。
- [未安装中文手写语言包] → 明确提示；VLM-only 仍可用。
- [Windows Ink 生僻字覆盖不足] → VLM 自动/手动兜底；候选合并。
- [“唯一候选=明确”可能过严或过松] → 多候选自动走 VLM；用户也可手动补找；规则简单可解释。
- [新增 Windows-only 依赖影响打包] → PyInstaller 收集 WinRT 模块；非 Windows 不适用（项目本已 Windows-only）。
- [本地与模型候选顺序/重复] → 纯函数合并测试覆盖 local 优先、去重、最多 3 个。
- [多字不改善] → 明确非目标，后续可复用适配器。

## Migration Plan

- 无数据/配置迁移；TSV 不变。
- 新依赖加入 `pyproject.toml`；构建产物需要 Windows 语言包环境。
- 回滚：设置 `local_recognizer=None` 即回到 VLM-only 流程。

## Open Questions

无。WinRT 调用细节与本地候选的显示细节留给实现者，不改变规格。
