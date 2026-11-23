# Design

## Context

- 当前单字查询由 `LLMClient.lookup_image` 一次返回“识别字 + 释义”，`LookupService.lookup_single` 解析后交给 `ResultPanel`。
- `LookupItem` 目前只持有 `RareCharEntry`、错误和 `source_png`；`ResultPanel` 用 `entry.tsv_row()` 生成 8 个可编辑字段。
- `NotebookService` 已能读取 TSV 行；TSV 是扁平 8 列，无法无损还原结构化 `Reading`。
- 多字模式仍走 `lookup_multi` 的一次性逐段查询；本设计不改它。

## Goals / Non-Goals

**Goals:**
- 单字先识别 top-3 候选，用户确认后再查释义。
- 已保存的 TSV 记录优先本地读取；不完整才调用模型。
- 结果标注来源；识别/释义失败都保留上下文。

**Non-Goals:**
- 不在本次引入独立本地字典、数据授权或外部数据库。
- 不做多字逐字候选。
- 不自动查询 top1、不做模型微调、不做上下文输入。
- 不改变 TSV 列结构或生词本保存规则。

## Decisions

### 1. 两阶段的数据模型与提示词

新增：

```python
@dataclass(frozen=True)
class Candidate:
    char: str
    confidence: float  # 0..1，仅用于排序/展示
    evidence: str = ""

@dataclass
class RecognitionResult:
    candidates: list[Candidate]
```

`LLMClient.recognize_image(png) -> str` 使用独立的识别提示词，只返回：

```json
{"candidates": [
  {"char": "龘", "confidence": 0.82, "evidence": "三个龙，上下结构"},
  {"char": "龖", "confidence": 0.12, "evidence": "双龙"}
]}
```

`parse_candidates(text)` 复用容错 JSON 提取；候选必须是一个 Unicode 码位，按字去重，截断到 3 个，置信度夹到 0..1。没有有效候选时按识别失败处理。

Stage 2 继续使用 `lookup_text`，但新增文本专用提示词（不再说“识别图中的字”）；文本端点不支持时回退到 `lookup_with_hint(source_png, char)`。

### 2. 本地优先的表示：直接使用扁平 TSV 行

TSV 的拼音/同音字/义项是扁平字符串，无法可靠还原成多个 `Reading`。因此不把本地行硬转成 `RareCharEntry`，而是让结果项同时支持结构化 entry 和扁平行：

```python
@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None
    source: str = "model"                 # "local" | "model"
    row: dict[str, str] | None = None     # 本地行；模型结果可为 None
    def display_row(self) -> dict[str, str] | None
    def ok(self) -> bool
```

- 模型结果：`entry=...`，`row=None`，`source="model"`。
- 本地结果：`entry=None`，`row=本地行`，`source="local"`。
- `ResultCard` 用 `display_row()` 生成字段；保存仍走 `edited_rows()`。
- 这样生词本列结构、编辑和保存逻辑不变。

备选：把本地行转成结构化 entry（会丢失多音/义项对应关系），或新增 JSON 侧车缓存（额外文件，超出“用现有 TSV”的范围）。不选。

### 3. 本地完整性判定

`NotebookService.find_complete_row(char) -> dict[str, str] | None`：

- 读取 TSV，找到字匹配的行。
- 只有 `字`、`拼音`、`现代义项` 三列都非空才算完整；其他列允许为空。
- 生词本不存在 → `None`。
- 表头不匹配或读取失败 → 记录/提示“本地生词本不可读”，回退模型，不阻断查询。

### 4. `LookupService` 的新接口

- 构造函数增加 `local_lookup: Callable[[str], dict[str, str] | None] = lambda _: None`。
- `recognize_single(png) -> list[Candidate]`：`prepare_for_model` → `client.recognize_image` → `parse_candidates`。
- `lookup_confirmed(char, source_png: bytes | None) -> LookupItem`：
  1. `local_lookup(char)`；有完整行 → 返回本地 `LookupItem`，不调用模型。
  2. 否则 `client.lookup_text(char)`；文本不支持且 `source_png` 存在 → `lookup_with_hint(prepare(source_png), char)`。
  3. 解析后返回模型 `LookupItem`。
- 现有 `lookup_single`/`lookup_multi` 保留给多字与失败重试；单字 UI 不再直接用 `lookup_single`。
- 现有“按字重查”保留为**强制模型刷新**：直接调用 `relookup`（文本优先、图片回退），不查本地缓存；本地优先只用于首次确认。

### 5. UI 流程与状态

单字状态机：

```text
IDLE
  | 查询
  v
RECOGNIZING --失败--> ERROR（保留画布）
  |
  v
CANDIDATES --都不是/手动输入--> LOOKING_UP
  | 点选候选
  v
LOCAL_CHECK
  | 本地完整 --> RESULT（来源：本地生词本）
  | 不完整/缺失
  v
LOOKING_UP（模型） --> RESULT（来源：模型）
```

- 新增 `CandidatePanel`（或候选条）：显示字、置信度、简短说明；候选按钮 + “都不是” + 手动输入框。
- 候选出现后必须点选或手动输入，才进入释义查询；不自动查 top1。
- 释义查询期间禁用候选按钮与查询按钮；结果返回后保留候选条，允许换一个候选重新查询。
- 结果卡片增加来源标签；`LookupItem.source` 决定显示“本地生词本/模型”。
- 多字模式隐藏候选条，保持现有流程。

### 6. Worker

- 新增 `RecognitionWorker`（daemon thread，信号 `candidatesReady(list)`、`failed(object)`、`finished()`），复用现有 `LookupWorker` 的线程/取消/计时模式。
- Stage 2 复用 `LookupWorker` 的 `job` 能力，job 返回 `[service.lookup_confirmed(...)]`。
- 识别和释义共享 `_worker` 守卫，防止并发；窗口关闭时取消/最多等待 2 秒。

### 7. 失败与边界

- 识别失败：提示并保留画布，可重试。
- 候选为空/全无效：按识别失败处理。
- 释义失败：保留候选列表、当前选择/手动输入，允许重试或换候选。
- 手动输入必须经 `normalize_char`；空/多码位直接提示。
- 本地 TSV 不可读：回退模型，并在状态/结果中提示本地不可用。
- 本地命中不自动写入；保存仍由用户确认。
- 多字模式错误处理沿用现有逻辑。

## Risks / Trade-offs

- [top-3 仍不包含正确字] → 保留“都不是/手动输入”，并允许重写；不把候选当唯一入口。
- [本地记录可能过时/不完整] → 只把字+拼音+义项齐全的行当命中；来源标注明确；可手动重查。
- [多一次交互] → 准确率优先；候选出现后用户可快速点选，不自动展开错误 top1。
- [两阶段增加延迟] → 识别请求更短；本地命中免掉 Stage 2；需要计时日志验证。
- [本地 TSV 解析失败] → 回退模型并提示；不因缓存问题阻断查询。
- [候选置信度被误解] → 仅用于排序/展示，不自动保存或自动决定。
- [多字仍不改善] → 明确为本次非目标，后续可复用候选模型。

## Migration Plan

- TSV 结构不变；已有记录立即成为本地缓存，无需迁移。
- 旧的多字/重试路径保留；单字 UI 切换到两阶段。
- 回滚：恢复单字一次性调用即可，TSV 数据不受影响。

## Open Questions

无。
