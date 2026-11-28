# Design

## Context

多字模式目前复用分组候选和逐字查询：每个 group 自动查询首候选，结果按 group index 流式显示。现有本地数据只有单字 Unihan 与 `汉语拼音辞典`，没有词语数据，因此无法回答“这个词怎么读、是什么意思”。

`mapull/chinese-dictionary` 的 `word/word.json` 约 63.8 MB，顶层是 JSON 数组，字段包括 `word`、`pinyin`、`explanation`；源 README 说明它已包含全部成语，因此不重复导入 `idiom.json`。许可证为 MIT，当前项目尚未导入这些文件。

## Goals / Non-Goals

**Goals:**

- 新增本地词语库，支持完整词精确查询。
- 多字模式在逐字卡上方显示一个只读词语卡。
- 使用当前每组选中的字组词；候选变化时只更新词语卡。
- 词语未收录、查询失败、组字不完整时都有明确状态，并保留逐字结果。
- 词语不进入现有按字 TSV，不提供词语收藏。

**Non-Goals:**

- 不自动分词，不自动尝试其他候选组合。
- 不做词语模糊搜索、拼音搜索或全文搜索。
- 不改变逐字识别、逐字查询、收藏和 TSV 格式。
- 不做词语收藏表或词语编辑。
- 不调用网络或模型。

## Decisions

### 1. 独立词语数据模型与精确索引

新增独立的词语记录，不复用 `DictionaryEntry`（它要求单字符）：

```text
WordEntry
  word: str
  pinyin: str
  definitions: tuple[str, ...]
  source: str
  source_version: str
  source_license: str
```

运行时使用 `dict[word] -> WordEntry` 做完整词精确查找。不自动拆词、不尝试候选组合；同一词只返回一条规范化记录。

备选方案是把词语塞进现有字库 registry；但 `DictionaryEntry.char`、来源合并和单字结果卡语义都会变得混乱，因此不采用。

### 2. 构建时生成精简压缩词语库

构建脚本读取 `mapull/chinese-dictionary` 的 `word.json`（已包含成语），只保留词语、拼音、释义和来源元数据，去重后输出 `word_dictionary.json.gz`。

目标格式：

```json
{
  "meta": {
    "source": "汉语拼音辞典",
    "source_version": "...",
    "source_url": "...",
    "license": "MIT",
    "license_url": "..."
  },
  "entries": {
    "龘靐": {
      "word": "龘靐",
      "pinyin": "dá bìng",
      "definitions": ["..."]
    }
  }
}
```

不把 63.8 MB 原始 JSON 直接打包。构建脚本负责验证源字段、丢弃空词条、去重和压缩；源许可证随数据一起打包。

### 3. 词语数据延迟加载

词语库不在应用启动时强制加载，而是在首次多字组词查询时加载并缓存，避免给单字用户增加启动成本。

如果实测压缩后数据仍导致明显首次查询延迟，再评估 SQLite 或分段索引；首版不提前引入数据库。

### 4. 词语卡是独立 UI 组件

`ResultPanel` 增加独立的词语区域，位于逐字卡列表上方：

```text
ResultPanel
  WordResultCard
  ResultCard[0]
  ResultCard[1]
  ...
```

词语状态：

```text
WAITING     有组未选字，暂不组词
PENDING     词语查询中
READY       命中
NOT_FOUND   完整词未收录
ERROR       词语库读取/查询失败
```

词语卡只读，字段为词、拼音、释义、来源；不显示收藏星标。逐字卡仍按原索引维护。

### 5. MainWindow 负责组词与 stale 保护

MainWindow 维护当前每组选中的字。分组候选就绪后，用每组首候选组词；用户切换候选或手动输入后重新组词。词语查询使用独立的 `word_generation`：

```text
group change
  -> current_word = ''.join(current_chars)
  -> word_generation += 1
  -> word card PENDING
  -> query word dictionary
  -> only apply result if generation still current
```

逐字查询的 group generation 保持不变；改一个字不会取消其他逐字结果。

组数少于 2、任一 group 为空时，词语卡为 `WAITING`，不查询。

### 6. 完整词匹配，不做自动纠错

当前组合不在词语库时显示 `NOT_FOUND`，保留逐字结果。系统不自动拆分、不尝试候选 2/3 组合、不把多个单字释义拼成词语释义。

## Risks / Trade-offs

- **词库体积和首次查询延迟** → 构建时精简/压缩；延迟加载；在真实数据上测量。
- **源数据字段不统一** → 构建脚本先解析并报告无效记录；只保留可验证的词、拼音、释义。
- **词语覆盖不全是生僻词** → `NOT_FOUND` 是明确状态，逐字结果兜底。
- **候选首字错误导致词语错误** → 用户可切换逐字候选，词语卡随当前选择重查。
- **用户误以为词语可收藏** → 词语卡明确只读，不显示星标。
- **许可证/归属遗漏** → 随包提供源许可证和来源说明，并写入数据 README。

## Migration Plan

1. 先构建并验证精简词语数据，确认词条数量和压缩体积。
2. 新增词语数据加载与精确查询，不影响现有字库。
3. 增加词语卡 UI 和 MainWindow 组词时序。
4. 补充词语数据、服务、UI、集成测试和 README。
5. 回滚策略：移除词语卡、词语服务和新数据资源即可；逐字流程不受影响。

## Open Questions

- 压缩后体积需要在数据构建任务中确认；这不改变词语卡和精确查询的产品方案。
