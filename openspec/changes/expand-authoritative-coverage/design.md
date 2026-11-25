# Design

## Context

当前 Unihan 构建要求 `kMandarin` 和 `kDefinition` 同时存在，只收录 22,169 条；Unicode 18.0.0 中有读音的记录有 44,355 条，扩展 B 区及以后可从 1,354 条提升到 16,289 条。许多有读音的生僻字没有英文定义，当前会退化为“模型解释（未校验）”。

当前 `RareCharEntry` 把字库事实和模型释义混在一起，无法表达“读音是字库的、释义是模型的”。本次变更扩大读音覆盖，并采用完整拆分：事实区只读，模型解释可编辑，最终保存行由两者组合。

## Goals / Non-Goals

**Goals:**

- 以 `kMandarin` 为必需、`kDefinition` 为可选，收录有读音的字。
- `DictionaryEntry.definitions` 可为空；字库字段允许部分完整。
- `LookupItem` 分开保存 `authoritative` 和 `explanation`。
- UI 的事实区只读；模型解释区可编辑；最终 8 列 TSV 行组合生成。
- 保留修正识别字并重查的能力。
- 模型不能把缺失释义补造成权威事实；读音仍限制在字库集合。

**Non-Goals:**

- 不收录只有 `kDefinition`、没有读音的 1,141 条记录。
- 不引入中文授权词典，不让模型成为主答案源。
- 不改变多字、识别、候选、模型连接和超时。
- 不新增 TSV 列；最终保存行仍使用现有 8 列。

## Decisions

### 1. 数据覆盖策略

```text
kMandarin 存在 -> 收录，readings 非空
kDefinition 缺失 -> definitions = []
kMandarin 缺失 -> 跳过，即使有 kDefinition
```

预期：44,355 条；扩展 B+ 16,289；仅定义跳过 1,141。

`DictionaryEntry`：readings 必需；definitions 可为空；提供 `has_definitions`。`UnihanDictionary` 接收空 definitions 记录。

### 2. LookupItem 数据模型

```python
authoritative: DictionaryEntry | None = None
explanation: RareCharEntry | None = None
```

- `entry` 仍是最终保存行，保持 TSV 兼容。
- `authoritative` 只在字库命中时存在。
- `explanation` 是模型解析结果；模型失败/未采用时为空。
- 本地记录：两个新字段都为空。
- 字库未命中：authoritative 为空，explanation 为模型结果，source=`model-unverified`。

`lookup_confirmed`/`relookup_item` 统一生成这些字段。

### 3. 部分字段模型约束

- facts 传给模型：读音、已有定义（无则“字库未提供释义”）、结构。
- `merge_dictionary_explanation` 允许空 definitions；无模型释义且无字库释义时 meanings 为空。
- 模型读音必须属于字库读音集合。
- 只有读音时，模型解释只进入 explanation，不进入 DictionaryEntry 事实。
- 模型失败：保留字库读音，释义为空；来源 `authoritative`，warning。

### 4. ResultCard 完整拆分

字库命中时：

```text
字库事实（只读）
  字、拼音、已有释义/“字库未提供释义”、笔画、来源版本

修正识别字：[输入] [按字重查]

模型解释（可编辑）
  同音字、现代义项、例句、异体、专名
```

- 事实区只读；不能直接编辑 char/pinyin/definitions。
- 修正字输入独立；`按字重查` 使用该输入，保留“可修正识别字”能力。
- `explanation is None` 时显示“未采用模型解释”，不显示可编辑空壳。
- 本地生词本/模型未命中沿用旧卡片，不显示字库事实区。

### 5. 编辑与保存

`ResultCard.edited_row()`：

- facts 路径：`字`/`拼音`来自事实；其余字段来自可编辑解释区；`更新时间`使用结果时间。
- local/model-only：沿用现有 8 列字段。
- `ResultPanel.edited_rows()` 使用 `edited_row`，保持 8 列 TSV。
- `set_edited_char`/`request_relookup` 在 facts 路径操作修正字输入；其他路径操作 `字` 字段。
- 修正后调用 `relookup_item` 替换卡片。

### 6. 来源与 warning

来源仍为 `local`、`authoritative+model`、`authoritative`、`model-unverified`。部分记录增加 warning：

- “字库未提供释义；模型解释未校验”
- “字库仅提供读音，未提供基本释义”

事实区必须显式显示缺失字段。

### 7. 测试与打包

- 数据：reading-only 收录、definitions-only 跳过；`U+20003` 读音、`㺷` 完整。
- Loader：空 definitions 合法。
- Service：facts/explanation 分离；模型失败保留 facts；只有读音 warning。
- UI：事实只读、解释可编辑、修正字重查、保存 8 列组合行；local/model-only 不回归。
- 集成：`U+20003` + fake 模型；PyInstaller `--collect-data mobian`。

## Risks / Trade-offs

- 卡片结构变大；事实区需保持紧凑。
- 事实不可编辑；修正必须重查。
- 只有读音时保存行释义可能为空；不伪造。
- 模型解释仍可能错误；warning/未校验标记必须可见。
- 现有 ResultCard 测试/编辑/重查逻辑改动较大。

## Migration Plan

1. 放宽 DictionaryEntry/loader，构建 reading-only 数据。
2. 增加 LookupItem 事实/解释字段，更新 service/relookup。
3. 调整 merge helper 支持空 definitions。
4. 重构 ResultCard/ResultPanel 的事实/解释/修正/保存路径。
5. 更新 README、数据说明、测试和打包 smoke。

## Open Questions

无阻塞问题。范围固定为 readings 必需、definitions 可选；仅有定义的记录不纳入。
