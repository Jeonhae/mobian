# 单字两阶段识别 — 设计

日期：2026-11-20
状态：待确认
相关文档：`openspec/changes/add-two-stage-recognition/`（proposal、specs、design、tasks）

## Intent

把单字查询拆成“只识别候选”和“确认后查释义”两步，让模型不用在信息不足时硬猜；用户确认前不展开错误答案。已保存在本地 TSV 生词本的字优先本地读取，减少一次模型调用。

## Goals

- 单字：模型返回 top-3 候选（字、置信度、简短部件/结构说明），用户点选或手动输入后才查释义。
- 候选确认后：先查 TSV 本地记录；`字 + 拼音 + 现代义项` 齐全时直接展示，不调用模型。
- 结果标注来源：`本地生词本` / `模型`。
- 识别或释义失败时保留画布、候选和当前选择，可重试/换候选/手动输入。
- 多字模式保持现状；TSV 结构不变。

## Non-Goals

- 不引入独立本地字典、外部数据源或新数据库。
- 不做多字逐字候选。
- 不自动查 top1；不做模型微调、上下文输入、候选投票/多模型。
- 不改变 TSV 列、生词本保存规则或来源持久化格式。

## Anti-Goals

- 用户未确认候选时直接展示或保存某个候选的释义。
- 为了“本地优先”把扁平 TSV 行硬转成结构化 entry，导致多音/义项对应关系丢失。
- 候选失败后丢失画布或已选候选。
- 本地 TSV 不可读时阻塞整个查询。

## Constraints

- Python 3.10 + PySide6；单机 Windows；无新依赖。
- 模型仍是 OpenAI Chat Completions 兼容端点；使用现有 `LLMClient` 超时/错误映射/密钥脱敏。
- 单字仍先经 `prepare_for_model` 裁剪/缩放再发给模型。
- 多字 `lookup_multi` 的请求/结果结构不变。

## Approaches

- **两阶段 + TSV 本地缓存（选用）**：识别与释义分离；本地记录作为知识缓存；用户显式确认。最符合“提高准确率、减少重复调用、改动可控”。
- 一次性返回候选 + top1 释义：少一次请求，但模型仍同时做识别和释义，识别质量提升有限；不选。
- 独立本地字典/本地 OCR 先行：覆盖更广，但需要数据授权/字段完整性/模型能力，超出本次；不选。

## Design

### 1. 数据模型

`src/mobian/core/models.py` 新增：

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

`LookupItem` 扩展为同时支持结构化 entry 和本地扁平行：

```python
@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None
    source: str | None = None             # "local" | "model"；多字为 None
    row: dict[str, str] | None = None     # 本地 TSV 行；模型结果可为 None
    confirmed_char: str | None = None     # 单字 Stage 2 已确认的字，用于失败重试
    warning: str | None = None            # 本地缓存不可读等非致命提示

    def display_row(self) -> dict[str, str] | None
    def ok(self) -> bool                  # display_row() is not None
```

- 模型结果：`entry=...`、`row=None`、`source="model"`、`confirmed_char=...`。
- 本地结果：`entry=None`、`row=本地行`、`source="local"`、`confirmed_char=...`。
- 多字结果：沿用旧构造，`source=None`、`row=None`，因此 ResultCard 不显示来源标签（保持多字 UI 不变）。
- `ResultCard` 用 `display_row()` 生成字段；保存仍走 `edited_rows()`。

### 2. 候选识别协议

`src/mobian/infra/llm_client.py` 新增 `RECOGNITION_SYSTEM_PROMPT` 与：

```python
def recognize_image(self, png: bytes) -> str
```

提示词要求只识别字形、不解释，输出：

```json
{"candidates": [
  {"char": "龘", "confidence": 0.82, "evidence": "三个龙，上下结构"},
  {"char": "龖", "confidence": 0.12, "evidence": "双龙"},
  {"char": "龍", "confidence": 0.06, "evidence": "繁体龙"}
]}
```

Stage 2 使用文本专用提示词 `TEXT_SYSTEM_PROMPT`，`lookup_text` 不再使用“识别图中的字”的视觉提示词；`lookup_with_hint` 保持图片提示词。

### 3. 候选校验

`src/mobian/core/validation.py` 新增：

```python
def parse_candidates(text: str) -> RecognitionResult
```

规则：

- 复用 `extract_json_object` 的容错提取。
- `char` 必须恰好一个 Unicode 码位；无效候选丢弃。
- 按字去重，保留第一次出现。
- 按 `confidence` 降序排序，截断到 3 个。
- `confidence` 缺失按 0.0，夹到 0..1；`evidence` 缺失为空串。
- 没有有效候选 → `ModelOutputError`。

### 4. 本地 TSV 缓存

`src/mobian/services/notebook_service.py` 新增：

```python
class LocalCacheUnavailable(Exception): ...

def find_complete_row(self, char: str) -> dict[str, str] | None
```

- 读取现有 TSV 行，找到 `字 == char` 的行。
- 只有 `字`、`拼音`、`现代义项` 三列在 strip 后都非空才算完整。
- 文件不存在/无匹配 → `None`。
- 表头不匹配或读取失败 → 抛 `LocalCacheUnavailable`；`lookup_confirmed` 捕获后回退模型，并给 `LookupItem.warning` 写入“本地生词本不可读，已改用模型”，由状态栏展示。缓存问题不阻断查询。

### 5. 服务接口

`LookupService` 新增：

```python
def __init__(
    ...,
    local_lookup: Callable[[str], dict[str, str] | None] = lambda _: None,
) -> None
```

- `recognize_single(png) -> RecognitionResult`：
  `prepare_for_model(png)` → `client.recognize_image` → `parse_candidates`。
- `lookup_confirmed(char, source_png: bytes | None = None) -> LookupItem`：
  1. `local_lookup(char)`；有完整行 → 本地 `LookupItem`，不调用模型。
  2. 否则 `client.lookup_text(char)`；`UnsupportedContentError` 且 `source_png` 存在 →
     `lookup_with_hint(prepare(source_png), char)`。
  3. 解析后返回模型 `LookupItem`；`entry.with_char(char)`。
- 现有 `lookup_single`/`lookup_multi` 保留给多字和失败重试；单字 UI 不再直接用 `lookup_single`。
- 本地优先只用于**首次确认**（点选候选/手动输入）。现有“按字重查”保留为**强制模型刷新**：直接调用 `relookup`（文本优先、图片回退），不查本地缓存。这样本地记录过时时有明确刷新入口，不需要新增按钮。
- 单字 Stage 2 失败时，错误项保存 `confirmed_char`；结果卡“重试”对该字重新调用 `lookup_confirmed`，不会重新识别图片。多字失败重试仍走 `lookup_single(source_png)`。

### 6. UI 流程

新增 `CandidatePanel`（`src/mobian/ui/candidate_panel.py`）：

```python
class CandidatePanel(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)
    def set_candidates(self, candidates: list[Candidate]) -> None
    def set_busy(self, busy: bool) -> None
    def clear(self) -> None
```

- 每个候选显示：字、置信度百分比、简短说明；按钮点击发 `candidateSelected(char)`。
- 提供“都不是/手动输入”输入框与“查释义”按钮；提交经 `normalize_char` 后发 `manualSubmitted(char)`。
- busy 时禁用候选与手动输入；空输入提示。

`MainWindow` 单字状态机：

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

- 候选出现后必须点选/手动输入才查释义；不自动查 top1。
- 释义进行中禁用候选面板与查询按钮；结果返回后保留候选条，允许换候选重新查询。
- 多字模式隐藏候选面板，走现有流程。
- 单字结果卡片显示来源标签；多字结果的 `source=None`，不显示来源，保持原 UI。
- 本地行与模型 entry 都通过 `display_row()` 展示。

### 7. Worker

新增 `RecognitionWorker`（`src/mobian/ui/worker.py`）：

```python
class RecognitionWorker(QObject):
    candidatesReady = Signal(object)  # RecognitionResult
    failed = Signal(object)
    finished = Signal()
    def start(self) -> None
    def cancel(self) -> None
    def wait(self, timeout: float = 2.0) -> None
```

- daemon thread；复用现有 query id/计时/错误映射模式。
- Stage 2 复用 `LookupWorker` 的 `job` 能力，job 返回 `[service.lookup_confirmed(...)]`。
- 识别/释义共享 `MainWindow._worker` 守卫；窗口关闭时取消并最多等待 2 秒。

### 8. 失败与边界

- 识别失败：提示并保留画布，可重试。
- 候选为空/全无效：按识别失败处理。
- 释义失败：保留候选、当前选择/手动输入，可重试/换候选。
- 手动输入：`normalize_char`；空/多码位提示，不请求。
- 本地 TSV 不可读：回退模型；状态栏提示本地缓存不可用。
- 本地命中不自动写入；保存仍由用户确认。
- 多字模式错误处理不变。

### 9. 测试

- `parse_candidates`：围栏/前后缀、去重、多码位丢弃、>3 截断、置信度夹紧、无候选报错。
- `LLMClient.recognize_image`：请求含图片 data URL 与识别提示词；`lookup_text` 使用文本提示词。
- `LookupService.recognize_single`：先 prepare，再识别，返回候选。
- `NotebookService.find_complete_row`：完整/缺拼音/缺义项/不存在/格式错误。
- `LookupService.lookup_confirmed`：本地命中不调模型、来源 local；不完整走文本；文本不支持回退 hint；来源 model；本地不可读时 warning 且回退模型。
- `LookupItem.display_row`/`ok`：entry 与 row 两种来源。
- `CandidatePanel`：候选按钮、手动输入、busy。
- `ResultPanel`：本地行展示、单字来源标签、多字不显示来源、编辑/保存。
- `MainWindow`：单字先候选不查释义；点选后才查；本地命中直接结果；Stage 2 失败重试复用 confirmed_char；按字重查强制模型；多字不变。
- 集成：假 HTTP 服务识别 → 选候选 → 本地命中不发第二次请求 / 未命中发文本请求。

## Risks

- [top-3 不含正确字] → “都不是/手动输入”与重写入口；不把候选当唯一入口。
- [本地记录过时] → 只把三字段齐全当命中；来源标注；可手动重查。
- [本地 TSV 不可读] → 回退模型 + 状态提示；不阻断主流程。
- [两阶段延迟] → 识别请求更短；本地命中省掉 Stage 2；用现有 timing 日志观察。
- [候选置信度误导] → 仅排序/展示，不自动保存或决定。
- [多字不改善] → 明确非目标，后续可复用候选协议。

## Left to the Builder

- 候选面板的具体布局、字体、说明截断方式。
- `RecognitionWorker` 与 `LookupWorker` 是否抽取公共线程基类（避免过度抽象）。
- 本地 TSV 读取失败时状态提示的具体文案。
- 计时日志中新增阶段的命名细节。

## Builder check resolutions

1. **本地记录刷新**：不新增按钮；“按字重查”强制走模型，本地优先只用于首次确认。过时记录有明确刷新入口。
2. **Stage 2 失败重试**：错误项保存 `confirmed_char`；单字重试对该字调用 `lookup_confirmed`，不重新识别；多字仍重试原图。
3. **本地不可读提示**：`find_complete_row` 抛 `LocalCacheUnavailable`；`lookup_confirmed` 捕获并回退模型，`LookupItem.warning` 由状态栏展示。
4. **多字来源标签**：`LookupItem.source=None`，ResultCard 只在 source 非空时显示；多字 UI 不变。

## Open Questions

无。
