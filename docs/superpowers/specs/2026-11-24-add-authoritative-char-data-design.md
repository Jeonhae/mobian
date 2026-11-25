# 权威字库校验设计

日期：2026-11-24
状态：待确认
相关文档：`openspec/changes/add-authoritative-char-data/`

## Intent

当前程序把已确认字符直接交给生成式模型生成释义，只校验 JSON 结构，不校验事实。实测 `㺷`（U+3EB7）时，程序路径返回 `yù/犬名`，直接问同一端点得到 `zhū/犬名`，无系统提示词时又得到 `sù/玉名`；汉典/Unihan 记录为 `xù`、同“珬”、玉名。模型可以生成结构合法的错误事实。

本次改动把 Unihan 作为离线事实源，模型只负责把字库事实整理成中文解释；读音冲突以字库为准，字库未收录时明确标记模型解释“未校验”。

## Goals

- 随程序提供离线、版本化、可追溯的 Unihan 数据。
- 按字查询 Unihan 读音、基本释义、笔画和结构信息。
- 本地生词本优先，其次权威字库，最后才是未校验模型解释。
- 模型提示词包含字库事实；模型不得新增或改写字库读音。
- 模型读音冲突、模型失败、字库未收录都可见、可区分、可重试。
- 字库数据在 PyInstaller 打包后可用。
- 用 `㺷` 做回归，防止错误读音再次被当成成功结果。

## Non-Goals

- 不引入汉典、中华字海、汉语大字典等中文词典数据；Unihan 的 `kDefinition` 仍是英文。
- 不抓取网页，不联网查询字库，不做在线数据更新。
- 不保证模型补充的例句、专名用法正确；它们是解释性内容，不是权威事实。
- 不改变候选识别、多字查询、TSV 保存和本地生词本格式。
- 不解决所有异体、通假、古音；只展示字库实际提供的字段。

## Anti-Goals

- 字库有事实时，仍让模型决定读音。
- 字库未收录时，把模型内容标成“权威字库”。
- 模型失败时丢掉字库读音和基本释义。
- 数据缺失/损坏时阻止程序启动或让查询崩溃。
- 为了覆盖率用模型补造读音或基本义。

## Constraints

- Windows 10/11、PySide6、Python 3.10。
- 运行时无新增网络依赖；Unihan 数据随安装包分发。
- Unihan 使用 Unicode License v3，必须保留版权/许可声明。
- `kDefinition` 是英文；模型负责中文表达，模型失败时允许显示英文原文并明确标注。
- 字库读音是事实字段；模型输出只可作为解释。
- 时间预算：中等规模改动，不做数据库、不做多字库管理后台。

## Approaches

考虑过三种数据落地方式：

1. **构建时预生成压缩 JSON（选用）**：Unihan.zip → 生成脚本 → `unihan.json.gz` → 运行时内存索引。启动和查询快，格式可控，数据版本/许可证在生成时固化；需要一个可复现生成脚本。
2. **运行时直接解析 Unihan 官方文本**：不需要预生成文件，更新直接；但每次启动解析较大文本，启动变慢、内存更高，官方格式变化直接影响运行时。
3. **预生成 SQLite**：查询最快，便于未来多数据源；但安装包更大，需要建表、迁移和数据库异常处理，对当前只读单字库偏重。

选择方案 1。当前需求是“一个只读字库、按字查找、随包离线”，预生成 JSON 的复杂度最低，且和现有 Python/PyInstaller 打包方式最贴合。

## Design

### 1. Unihan 数据文件与生成

新增构建脚本，输入官方 `Unihan.zip`，输出：

```text
src/mobian/data/unihan.json.gz
```

文件结构：

```json
{
  "meta": {
    "source": "Unicode Unihan",
    "source_version": "Unicode 17.0.0",
    "source_url": "https://www.unicode.org/Public/.../Unihan.zip",
    "license": "Unicode License v3",
    "generated_at": "2026-11-24T00:00:00+08:00"
  },
  "entries": {
    "㺷": {
      "char": "㺷",
      "codepoint": "U+3EB7",
      "readings": ["xù"],
      "definitions": ["(same as 珬) a kind of jade"],
      "total_strokes": 9,
      "radical_stroke": "96.4-6"
    }
  }
}
```

生成规则：

- 只保留 UTF-8 单字符键。
- `kMandarin` 按空白拆分；`kDefinition` 保留原文，多个定义按字库字段处理。
- `kCantonese`、`kTotalStrokes`、`kRSUnicode` 有则记录，无则为空。
- 不把英文定义翻译成中文；翻译由模型在受约束提示词下完成。
- 生成脚本写入来源、版本、许可证、生成时间；可重复运行，输出应稳定。
- 数据文件必须包含在源码包和 PyInstaller 安装包中；构建脚本增加 `--collect-data mobian`。

### 2. 字典接口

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

`UnihanDictionary`：

- 默认通过 `importlib.resources` 加载包内数据。
- 支持注入数据路径，便于测试。
- 首次查询时懒加载，建立 `dict[str, DictionaryEntry]` 索引。
- 数据缺失/损坏/格式异常时抛出内部可读异常，由 `app.main` 捕获并传 `None`。
- 加载时校验单字符、读音/定义字段类型和元数据；坏记录跳过并记录 warning，不让单条坏数据拖垮全部查询。

### 3. 模型提示词与校验

新增：

```python
LLMClient.explain_text(char: str, facts: str) -> str
```

`facts` 至少包含：

```text
字符：㺷
Unihan 读音：xù
Unihan 定义：same as 珬, a kind of jade
结构：96.4-6，9 画
```

提示词约束：

- 只能依据给定字库事实解释，不得新增或修改读音。
- 不得声称字库提供了未提供的例句或专名。
- 允许把英文定义翻译/整理成中文，允许补充解释性说明。
- 仍返回现有结构化 JSON。

校验规则：

- 模型读音规范化后必须属于字库读音集合；否则丢弃并加 warning。
- 最终结果保留字库的每个读音；模型解释匹配到对应读音时使用，否则使用字库英文释义。
- 字库字符固定为最终字符，不允许模型 `with_char` 改变。
- 模型失败时使用字库读音 + 英文释义构造结果并加 warning；不弹普通解析错误作为唯一结果。
- 字库没有读音时，不要求模型补读音；结果明确标记“字库未提供读音，未校验”。

### 4. 释义编排与来源

`LookupService.lookup_confirmed`：

```text
local complete? -> local
  -> dictionary.lookup(char)?
       yes -> facts + constrained model
              success -> source "authoritative+model"
              failure -> source "authoritative"
       no  -> model-only -> source "model-unverified"
```

`lookup`/`relookup` 的“按字重查”走同一套逻辑；用户修正后的字符仍以修正字为准。

来源文案：

```text
local                      -> 来源：本地生词本
authoritative+model        -> 来源：权威字库 + 模型解释
authoritative              -> 来源：权威字库（未采用模型解释）
model-unverified           -> 来源：模型解释（未校验）
```

字库来源和版本通过结果 tooltip 或 timing log 记录，不新增 TSV 列。

### 5. 失败处理

- 数据文件缺失/损坏：应用启动不失败；字典为 None；模型解释标记 `model-unverified`，警告“权威字库不可用”。
- 字库无记录：模型解释标 `model-unverified`。
- 字库有记录、模型超时/鉴权/解析失败，或模型读音全部与字库冲突而未被采用：展示字库读音和英文原文，标 `authoritative`（未采用模型解释），允许重试解释。
- 模型读音冲突：保留字库读音，警告“模型读音与字库不一致，已采用字库”。
- 模型新增义项：保留为解释性内容，但来源仍为 `authoritative+model`，不把中文解释冒充字库原文。

### 6. 测试与验收

- 字典 loader：命中、缺失、坏记录、版本元数据、`㺷` 数据回归。
- 真实数据：`㺷` 读音包含 `xù`，定义包含 `珬`/`jade`。
- 模型 prompt：包含字符、读音、定义和禁止改写读音的约束。
- 服务：本地优先、字库命中、冲突读音、模型失败、字库未命中、字库不可用、relookup。
- UI：四种来源文案。
- 集成：`㺷` + fake 模型返回 `yù`，最终仍为 `xù`，来源正确，warning 存在。
- 打包：exe 能找到 `unihan.json.gz`，完成 `㺷` 查询。
- 完整门禁：pytest、ruff、mypy。

## Risks / Trade-offs

- **Unihan 定义是英文**：中文释义仍依赖模型表达；模型失败时显示英文，可能不符合中文用户预期。这是第一版接受的边界。
- **模型可能误译/曲解英文定义**：只能约束读音和来源，无法完全自动校验中文语义；来源标签必须诚实。
- **Unihan 覆盖不完整**：部分字没有读音或定义；按缺失处理，不用模型伪造。
- **数据文件体积**：提交压缩数据会增加仓库体积；生成脚本和数据版本说明让更新可控。
- **模型冲突过滤可能丢掉有用的异读**：只保留字库读音；用户可看到 warning，但需要后续数据源补充异读。
- **PyInstaller 数据路径**：必须验证打包后 `importlib.resources` 能读到数据，否则生产环境退回未校验模型。
- **版权/许可证**：必须随数据保留 Unicode License v3 文本和版本信息。

## Left to the Builder

- 具体生成脚本的字段解析细节和 fixture 结构。
- 数据文件的最终版本号、URL、生成时间和大小。
- `facts` 字符串的具体排版和模型提示词措辞。
- 来源 tooltip 的具体样式。
- 是否需要额外的“字库原文”展示位置；当前只要求来源和 warning 可见。

## Open Questions

无阻塞问题。第一版固定采用构建时预生成 Unihan JSON，不引入中文授权词典或运行时联网数据源。
