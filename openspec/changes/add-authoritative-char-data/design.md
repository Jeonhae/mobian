# Design

## Context

当前单字释义路径是：

```text
lookup_confirmed(char)
  -> local TSV complete row? -> return local
  -> lookup_text(char) -> model JSON -> structural validation -> display
```

`lookup_text()` 只把字符和通用提示词交给模型，`parse_entry()` 只检查 JSON 结构。实测 `㺷` 时，模型可返回 `yù/犬名`，直接问同端点可返回 `zhū` 或 `sù`；汉典/Unihan 记录为 `xù`、同“珬”、玉名。模型输出没有权威事实约束，结构化校验无法发现这种错误。

本次变更把释义的来源改成“本地生词本 / 权威字库事实 / 受约束的模型解释”。

## Goals / Non-Goals

**Goals:**

- 内置离线权威字库，按字提供读音、基本释义、结构和版本信息。
- 本地生词本优先；其次权威字库；模型只在字库事实上做解释。
- 校验模型读音，冲突时以字库为准，不把模型猜测当权威结果。
- 字库未收录时明确标记模型解释为“未校验”。
- 字库有记录但模型解释失败时，仍展示字库事实。
- 结果来源和字库版本可追溯；数据可更新、可打包。

**Non-Goals:**

- 不实现联网字库搜索，不抓取汉典/中华字海等网页。
- 不保证模型补充的例句、专名用法一定正确；这些仍是解释性内容，不是权威事实。
- 不改变多字查询、候选识别、生词本保存格式和本地生词本优先逻辑。
- 不解决所有字的异体、通假和专名读音；只使用字库实际提供的字段。
- 不改变模型供应商或网络超时策略。

## Decisions

### 1. 权威数据源：内置 Unihan 子集

选用 Unicode Unihan 作为默认权威源，原因是：

- 可离线分发，无运行时网络依赖；
- 有明确的 Unicode 版本和许可证；
- 覆盖大量生僻字；
- 提供 `kMandarin`（读音）、`kDefinition`（基本释义）、`kTotalStrokes`、`kRSUnicode` 等稳定字段。

不选汉典/中华字海：当前没有稳定的离线授权数据和可复现更新链路。以后可以增加其他 `AuthoritativeDictionary` 实现，但不属于本次范围。

数据构建：

- 新增离线生成脚本，输入官方 `Unihan.zip`，输出压缩 JSON（例如 `src/mobian/data/unihan.json.gz`）。
- 每条记录至少包含：字符、码位、`readings`、`definitions`、`total_strokes`、`radical_stroke`、`source`、`source_version`。
- 数据文件记录来源 URL、Unicode 版本、许可证和生成时间；生成脚本可复现。
- 运行时通过 `importlib.resources` 读取；加载失败时字典不可用，但应用仍能启动并按未校验模型路径工作。
- PyInstaller 构建收集 `mobian` 包数据。

### 2. 新增字典数据接口

在核心层定义数据对象和协议，避免服务层依赖具体文件格式：

```python
@dataclass(frozen=True)
class DictionaryEntry:
    char: str
    readings: tuple[str, ...]
    definitions: tuple[str, ...]
    total_strokes: int | None = None
    radical_stroke: str | None = None
    source: str = "Unihan"
    source_version: str = ""

class AuthoritativeDictionary(Protocol):
    def lookup(self, char: str) -> DictionaryEntry | None: ...
```

`UnihanDictionary` 负责加载、索引和查询；`LookupService` 只依赖协议，测试可注入 fake。

### 3. 释义流程

```text
confirmed char
  |
  +--> local TSV complete? ---- yes --> 本地生词本
  |
  +--> authoritative dictionary?
          |
          +-- yes --> facts (readings + definitions)
          |             |
          |             +--> model explains
          |             |      |
          |             |      +--> validate readings
          |             |      +--> model failure? keep dictionary facts
          |             |
          |             +--> source: 权威字库 + 模型解释 / 权威字库
          |
          +-- no ---> model explanation
                         source: 模型解释（未校验）
```

- 本地生词本完整记录仍直接返回，不查字典、不调模型。
- 字库命中时，字库读音和基本释义是事实字段；模型提示词包含这些事实。
- 字库未命中时保留现有模型路径，但来源必须变为“模型解释（未校验）”。
- 字典不可用与字库未命中的用户可见结果相同：未校验模型解释 + warning；不崩溃。

### 4. 模型提示词与结果校验

新增带上下文的模型方法：

```python
def explain_text(self, char: str, facts: str) -> str: ...
```

提示词包含：

- 字符；
- 字库读音（全部）；
- 字库释义原文；
- 结构/笔画（如有）；
- 严格约束：只能依据字库事实解释，不得新增或改写读音，不得把模型补充标成字库事实。

校验规则：

- 模型读音规范化后必须属于字库读音集合；不在集合中的读音丢弃并产生 warning。
- 字库的每个读音都在最终结果中保留；有模型解释时使用模型解释，没有则使用字库释义。
- 若模型没有给出任何可用读音/内容，使用字库事实作为结果（source=权威字库，未采用模型解释），并提示模型解释失败或内容未被采用。
- 模型不得执行 `with_char` 改变字符；最终字符固定为权威字库字符。
- 模型补充的例句、专名用法保留为解释性内容，但来源标签仍强调“模型解释”而非权威事实。

### 5. 来源标签

`LookupItem.source` 扩展为：

- `local` → “本地生词本”
- `authoritative+model` → “权威字库 + 模型解释”
- `authoritative` → “权威字库（未采用模型解释）”
- `model-unverified` → “模型解释（未校验）”

`ResultCard` 使用来源文案；`dictionary_source`/version 通过 source tooltip 或日志记录，不新增 TSV 列。

### 6. 数据处理和失败策略

- 数据缺失/损坏：`UnihanDictionary` 初始化失败时返回 `None`；应用记录 warning，释义走 `model-unverified`。
- 字库查询异常：按字库未命中处理，不阻断释义，但 warning 提示“权威字库不可用”。
- 模型超时/鉴权/解析失败且字库有记录：展示字库读音和原始释义（英文原文需要明确标注），提供“重试解释”。
- 模型成功但读音冲突：保留字库读音，warning 说明模型读音被忽略。
- 对没有 `kMandarin` 的字，不强行让模型补读音；字库读音为空时，模型解释路径要明确标记“字库未提供读音，未校验”。

## Risks / Trade-offs

- **Unihan `kDefinition` 是英文**：模型负责中文解释；模型失败时只能展示英文原文，需要 UI 标记。替代方案（汉典/中华字海）需要额外授权或联网，暂不采用。
- **Unihan 覆盖和字段不完整**：部分字没有读音或释义；按缺失处理，不用模型伪造。
- **模型仍可能编造例句/专名**：这些内容继续标记为解释性，不作为权威事实；本次优先守住读音和基本义。
- **数据文件增大安装包**：只打包必要字段并压缩，构建时记录大小；可接受。
- **数据更新滞后**：生成脚本和版本字段使更新可复现；不自动联网更新。
- **字库读音与模型/用户习惯不同**：权威字库优先；冲突通过 warning 暴露，不静默覆盖。

## Migration Plan

1. 先加入 Unihan 数据生成脚本和离线数据，不改变现有释义路径。
2. 加入字典协议/加载器和注册测试。
3. 在 `LookupService` 中插入字典阶段，先覆盖 `lookup_confirmed`；`relookup` 复用相同事实校验。
4. 增加模型上下文方法、读音校验和来源标签。
5. 更新 ResultPanel、README、PyInstaller 数据收集和 `㺷` 回归测试。
6. 完整门禁和打包 smoke；旧数据/旧生词本无需迁移。

## Open Questions

无阻塞问题。默认采用 Unihan 离线子集；如果后续需要汉典/中华字海等中文词典，作为新的数据源变更处理。
