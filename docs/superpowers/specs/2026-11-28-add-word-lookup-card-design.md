# Add Word Lookup Card Design

**Date:** 2026-11-28

**Status:** Approved for planning

## Context

多字模式目前把每个字组分别识别、自动查询首候选，并在结果区显示逐字卡。用户使用多字模式的主要目的是把连续写出的多个字作为一个词语，查询词语的拼音和含义；现有本地数据只有单字 Unihan 与 `汉语拼音辞典`，没有词语数据。

OpenSpec change: `openspec/changes/add-word-lookup-card/`.

## Goals

- 新增本地词语库，支持完整词精确查询。
- 多字模式在逐字卡上方显示只读词语卡。
- 词语由当前每组选中的字按 group index 顺序拼接。
- 候选出现即查询；用户改字时词语卡更新，旧结果作废。
- 词语未收录、词库失败、组字不完整时保留逐字结果。
- 词语卡展示全部拼音和义项。
- 词语不写入按字 TSV，不提供收藏星标。

## Non-Goals

- 不自动拆词，不自动尝试候选组合。
- 不做模糊搜索、拼音搜索、全文搜索。
- 不改变逐字识别、逐字查询、收藏、生词本或 TSV 格式。
- 不新增词语收藏表或词语编辑。
- 不调用网络或模型。

## Architecture

```text
多字识别
  -> 分组候选 + 逐字查询（现有）
  -> 当前每组选中字
  -> ''.join(chars)
  -> WordDictionary.lookup(word)
  -> WordResultCard（置顶）
```

新增职责边界：

```text
scripts/build_word_dictionary_data.py
  源数据 -> 精简压缩词库 + 许可证/来源元数据

src/mobian/infra/word_dictionary.py
  加载 word_dictionary.json.gz，缓存，完整词精确查询

src/mobian/ui/worker.py
  WordLookupWorker：后台加载/查询，避免首次加载阻塞 UI

src/mobian/ui/result_panel.py
  WordResultCard 与词语状态；位于逐字卡上方

src/mobian/ui/main_window.py
  组词、word generation、候选变化重查、stale 丢弃
```

## Data

### Source

```text
mapull/chinese-dictionary
  word/word.json
  MIT
```

原始 `word.json` 约 63.8 MB，顶层是 JSON 数组，字段包括 `word`、`pinyin`、`explanation`；源 README 明确说明 `word.json` 已包含全部成语，因此不重复导入 `idiom.json`。构建脚本只提取词、拼音、释义及来源元数据，去重后生成：

```text
src/mobian/data/word_dictionary.json.gz
```

内部格式：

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

构建必须验证源字段；空词条、词与键不一致、无拼音或无释义的记录跳过并记录 warning。随包提供源许可证和数据 README。

### Runtime model

```text
WordEntry
  word: str
  pinyin: str
  definitions: tuple[str, ...]
  source: str
  source_version: str
  source_license: str
```

`WordDictionary` 延迟加载词库，首次查询时读取并缓存为 `dict[word] -> WordEntry`。完整词精确匹配，不做自动纠错或拆词。

## UI

`ResultPanel` 顶部增加独立 `WordResultCard`，下面保持现有逐字卡：

```text
+--------------------------------------+
| 词语：龘靐                           |
| 拼音：dá bìng                        |
| 释义：...（全部读音/义项）            |
| 来源：本地词语库（mapull, MIT）       |
+--------------------------------------+
| 第 1 字 [逐字卡]                     |
| 第 2 字 [逐字卡]                     |
+--------------------------------------+
```

词语状态：

```text
WAITING     有组未选字或不足 2 字
PENDING     查询中
READY       命中
NOT_FOUND   完整词未收录
ERROR       词库加载/查询失败
```

词语卡只读，无收藏星标，不写入按字 TSV。全部拼音和义项参与展示；长内容按现有结果卡方式换行/滚动。

## MainWindow Flow

MainWindow 维护当前每组选中字：

```text
groups ready
  -> current_chars = [group.candidates[0].char or None]
  -> >= 2 non-empty groups => query word

用户选择候选/手动输入
  -> 更新 current_chars[index]
  -> word_generation += 1
  -> 词语卡 PENDING
  -> WordLookupWorker

word result
  -> only apply if token/generation matches
  -> READY / NOT_FOUND / ERROR
```

- 单字模式不创建词语卡。
- 任一 group 为空或总字数少于 2：`WAITING`，不查询。
- 改一组只更新词语卡，不取消其他逐字查询。
- 旧词结果晚到必须用 generation 丢弃。
- 逐字查询的 group generation 与词语 generation 独立。

## Error Handling

- 词库缺失/损坏/读取失败：`ERROR`，逐字卡保持可用。
- 词语未收录：`NOT_FOUND`，逐字卡保持可用。
- 词语查询 worker 失败：显示可读错误，不改变逐字结果。
- 词条缺少拼音或释义：构建阶段跳过；运行时不会出现空成功词卡。
- 词语卡无收藏/TSV 写入口。

## Testing

```text
构建:
  有效词条、全部读音/义项、重复词、空词、字段无效、许可证元数据

加载/查询:
  命中、未收录、缺失、损坏、缓存只加载一次

UI:
  词语卡置顶、全部内容、只读、五种状态、逐字卡顺序

MainWindow:
  2+ 字组词、空组 WAITING、单字无词卡
  改字 PENDING、旧词结果丢弃、其他组不受影响

集成:
  多字候选 -> 词语卡 -> 改字 -> 逐字结果保持不变
```

## Risks / Trade-offs

- **词库体积/首次加载延迟** → 构建精简压缩；延迟加载；后台 worker；实测体积和耗时。
- **词条覆盖不足（尤其生僻词）** → `NOT_FOUND` + 逐字 fallback。
- **源字段不统一** → 构建时严格验证并记录跳过项。
- **候选首字错误导致词语错误** → 用户改候选，词语卡重查。
- **用户误以为词语可收藏** → 词语卡只读且不显示星标。
- **许可证遗漏** → 数据包内提供 LICENSE 和 README 来源说明。

## Rollout

1. 构建并验证精简词语数据。
2. 新增词库加载与精确查询。
3. 新增词语卡和 MainWindow 组词/时序。
4. 补齐单元、UI、集成测试与 README。
5. 构建 exe，验证词语卡启动/查询 smoke；真实 GUI 手写交互单独记录。

回滚：移除词语卡、词语服务和新数据资源即可；逐字流程不受影响。

## Open Questions

无阻塞问题。`word.json` 的压缩体积在数据构建任务中验证，不改变本设计的完整词精确查询方案。
