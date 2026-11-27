# Design

## Context

当前程序只有一个 `UnihanDictionary`，`LookupService.dictionary` 是单个 `AuthoritativeDictionary`。字库命中后 `lookup_confirmed` 会调用 `_explain_authoritative` 请求模型，字库未命中后会调用 `_lookup_model`。

本地 `chinese-dictionary` 副本的实际数据：

- `character/char_base.json`：21,056 条，含字、拼音、笔画、部首、结构、繁体/异体。
- `character/char_detail.json`：21,041 条，按拼音分组的解释；部分记录只有 `simplified`，没有释义。
- 与 Unihan 重叠 21,046 字；只有 10 字不在 Unihan。
- 可补 Unihan 缺失释义 6,359 字；两者都无释义 15,827 字。
- 文件是“一行一个 JSON 对象 + 行尾逗号”的 JSONL 变体，不是标准 JSON 数组。
- 许可证为 MIT。

## Goals / Non-Goals

**Goals:**

- 新增 `汉语拼音辞典` 本地字库源，离线加载。
- 建立多源字库解析层，字段优先级明确。
- 中文释义优先，Unihan 英文释义兜底，缺失明确显示。
- 字库命中/未命中都不再调用模型生成释义。
- 字库结果可保存为现有 8 列 TSV，不因没有模型解释写入空释义。
- 字段来源可追溯，展示 Unihan 与中文字典各自的来源和版本。

**Non-Goals:**

- 不改变单字自动模型补充、多字 VLM 回退或模型配置门禁；识别阶段仍按现状使用模型。
- 不实现“没有模型也能启动/识别”的完整本地模式。
- 不导入 `word.json`、`idiom.json`，不处理词/成语查询。
- 不实现任意用户目录的动态挂载；本次只内置第二个字库源。
- 不改变 TSV 列结构、生词本去重规则或本地记录优先顺序。
- 不让 `汉语拼音辞典` 的拼音覆盖 Unihan 读音。

## Decisions

### 1. 使用显式多源解析，而不是“按优先级首命中”

选择 `DictionaryRegistry`：先取得各源记录，再按字段策略组合。

```text
Unihan
  readings / total_strokes / radical_stroke

汉语拼音辞典
  definitions（中文）
  readings 仅用于 Unihan 完全没有该字时

合并规则
  readings        Unihan 优先，Unihan 缺失才用中文字典
  definitions     中文字典优先
  definitions 兜底 Unihan 英文
  两者都缺        None
```

不采用“第一个有记录的源直接返回”，因为中文字典只有 21,056 字，按首命中会让 23,309 个仅 Unihan 收录的字失去中文字典能提供的其他价值；也不采用“所有源读音/释义求并集”，因为会产生没有单一来源的混合事实。

### 2. 在 `DictionaryEntry` 上增加释义来源

`DictionaryEntry` 保留现有字段，并增加：

```python
definition_source: str | None = None
definition_source_version: str | None = None
definition_source_license: str | None = None
definition_language: str = "en"  # "zh" | "en"
source_license: str = ""
```

- `source`/`source_version` 继续表示读音和结构的主来源。
- `definition_source` 表示 `definitions` 的实际来源。
- Unihan 自身释义为 `definition_language="en"`；中文字典释义为 `"zh"`。
- 来源许可证由 registry/loader 填入，结果卡显示已使用源的名称、版本和许可证。
- 不新增任意字段级 provenance 字典，避免为当前两源过度设计；未来更多来源需要时再扩展。

`DictionaryRegistry` 实现现有 `AuthoritativeDictionary` 协议，因此 `LookupService` 不需要改变字典接口，只需要替换注入对象。

### 3. 两个字库使用同一套规范化离线数据格式

新增构建脚本，把 `chinese-dictionary` 转成与现有 `unihan.json.gz` 同构的：

```text
src/mobian/data/chinese_dictionary.json.gz
```

`meta` 包含：

```json
{
  "source": "汉语拼音辞典",
  "source_version": "<导入版本>",
  "source_url": "https://github.com/mapull/chinese-dictionary",
  "license": "MIT",
  "license_url": "...",
  "generated_at": "..."
}
```

`entries` 字段：

```json
{
  "字": {
    "char": "字",
    "readings": ["..."],
    "definitions": ["..."],
    "total_strokes": 6
  }
}
```

导入规则：

- 从 `char_base.json` 读取 `char`、`pinyin`、`strokes`；`readings` 只作为 Unihan 缺失时的回退。
- 从 `char_detail.json` 提取每个 pronunciation 下 `explanations[].content`，作为 `definitions`；保留拼音前缀以避免多音字释义丢失：
  `"chē：..."`
- 只有 `simplified`/`modern` 而没有 `content` 的记录不当作释义。
- 跳过空字符、多码位字符、空读音、空释义记录；记录 warning。
- 不导入 `word.json`/`idiom.json`，避免 88MB 无关数据和运行时内存开销。
- 新增 `LICENSE-chinese-dictionary.txt` 与数据 README 来源说明。

### 4. 字库加载失败隔离

`DictionaryRegistry` 按源独立加载。单个源失败时：

- 记录失败源与 warning；
- 其他源继续提供结果；
- 如果所有源都不可用，返回“本地字库未收录”，不是静默当作字库不存在。

`app.py` 的启动 warning 从“单一字典是否可用”改为 registry 的源失败列表。保留现有 `UnihanDataError` 类型作为底层加载错误。

### 5. 释义阶段移除模型调用

`lookup_confirmed`、`relookup`、`relookup_item` 的字库路径改为：

```text
本地生词本
  -> DictionaryRegistry.lookup
       -> 有记录：本地字库结果，source="local-dictionary"
       -> 无记录：本地未收录结果
  -> 保存/重查
```

- 删除/停止调用 `_explain_authoritative`、`_lookup_model` 作为释义回退。
- 不产生 `authoritative+model` 或 `model-unverified` 的解释结果。
- 保留 `_lookup_model` 所需代码时，不能从释义路径调用；模型客户端仍供识别阶段使用。
- 字库未收录时使用新的本地未收录结果，不用 `LookupItem.error` 伪装成模型错误；结果卡显示“本地字库未收录”，保留重查/手动输入。

### 6. 结果展示与保存

- `ResultPanel` 字库事实区继续只读。
- 字库释义标签区分：
  - `字库释义（汉语拼音辞典）`
  - `字库释义（Unihan，英文）`
  - `字库未提供释义`
- `来源/版本` 显示实际使用的源、版本和许可证；`LookupItem.source="local-dictionary"` 映射为“本地字库”。
- `ResultCard.edited_row()` 在字库结果没有模型解释字段时，用 `authoritative.definitions` 填入生词本的“现代义项”，拼音用 `authoritative.readings`；不再产生空释义覆盖。
- 非字库、非本地生词本的结果保留现有失败/重试行为。

## Risks / Trade-offs

- **mapull 准确性和覆盖率有限** → 只作为中文字典源，保留来源标签和英文兜底；不覆盖 Unihan 读音；对 15,827 个无释义字显示明确缺失。
- **多源字段来源复杂** → 只增加释义来源和语言两个字段，保持事实区简单；未来需要更多字段时再扩展。
- **数据文件体积** → 只导入 character 数据并 gzip；不导入 word/idiom。
- **保存行为回归** → 明确用字库释义填充现代义项，增加“无模型字库结果保存”测试。
- **模型仍用于识别** → 本次不改变识别模型路径；避免把“取消解释模型”误解成“完全无模型”。
- **数据转换格式非标准** → 构建脚本逐行解析并跳过脏记录；转换测试覆盖 trailing comma、空 content、simplified-only、多音字。
- **许可证** → MIT 允许分发；随包附许可证和来源说明，界面显示具体源。

## Migration Plan

1. 新增转换脚本和内置数据；运行脚本生成 `chinese_dictionary.json.gz`，提交数据、许可证和 README 说明。
2. 扩展 `DictionaryEntry` 的释义来源字段；新增 `DictionaryRegistry` 和中文词典加载测试。
3. 把 `app.py` 的单个字典替换成 Unihan + 中文词典 registry，保留单源失败隔离。
4. 修改 `LookupService` 的释义路径，移除模型解释/模型未命中回退；更新来源和未收录结果。
5. 修改 `ResultPanel` 的来源标签和保存行组合；补无模型字库结果保存测试。
6. 更新现有测试和文档，跑全量 pytest/ruff/mypy，并做 exe 数据打包验证。

回滚方式：恢复 `LookupService` 的单一字典注入和模型解释路径，移除新数据文件；TSV 列结构和已保存数据不受影响。

## Open Questions

无阻塞问题。`source_version` 使用导入时指定的仓库版本/日期字符串；转换脚本要求显式传入。
