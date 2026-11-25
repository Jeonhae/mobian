# 权威字库覆盖与事实/解释分离设计

日期：2026-11-25
状态：待确认
相关文档：`openspec/changes/expand-authoritative-coverage/`

## Intent

当前 Unihan 数据只保留同时有 `kMandarin` 和 `kDefinition` 的字，共 22,169 条；Unicode 18.0.0 中有读音的字有 44,355 条，扩展 B 区及以后从 1,354 条可提升到 16,289 条。大量生僻字因此仍落到“模型解释（未校验）”。

当前 `RareCharEntry` 把字库事实和模型解释混在一起。字库只有读音时，用户看不出“读音来自字库、释义来自模型”；结果编辑也无法区分事实和解释。本次变更扩大读音覆盖，并把结果拆成独立的事实区和解释区。

## Goals

- 以 `kMandarin` 为必需、`kDefinition` 为可选，收录有读音的字。
- 数据覆盖率从 22,169 提升到 44,355；扩展 B+ 从 1,354 提升到 16,289。
- `DictionaryEntry` 允许空 definitions；字库事实可以部分完整。
- `LookupItem` 分开保存 `authoritative`（DictionaryEntry）与 `explanation`（RareCharEntry）。
- UI 的事实区只读；模型解释区可编辑；最终 8 列 TSV 行由两者组合。
- 保留“修正识别字并重查”的能力。
- 字库未收录/模型失败/部分字段都有明确状态和 warning。

## Non-Goals

- 不收录仅有 `kDefinition`、没有读音的 1,141 条记录。
- 不引入中文授权词典，不让模型成为主答案源。
- 不改变 Windows Ink、候选识别、多字查询、模型连接设置、15/60 秒超时。
- 不新增 TSV 列；最终保存仍使用现有 8 列。
- 不把字库事实做成可编辑文本；事实只能通过重新查询修正。

## Anti-Goals

- 让用户编辑事实区的读音/字库释义，导致保存行与字库事实不一致。
- 字库只有读音时，把模型释义填入事实区。
- 模型失败时清空字库事实。
- 把仅有定义的记录静默当成有读音记录。
- 为了 UI 分离而破坏“按字重查”或 TSV 保存。

## Constraints

- Windows 10/11、PySide6、Python 3.10。
- Unihan 18.0.0、Unicode License V3、离线加载、PyInstaller `--collect-data mobian`。
- 当前范围：readings 必需，definitions 可空；definitions-only 跳过。
- 结果卡片仍能生成现有 8 列 TSV 行。
- 本地生词本完整记录仍然最高优先。

## Approaches

1. **最小拆分 A**：`LookupItem` 增加 facts/explanation，但 UI 只加只读摘要，现有字段继续作为最终编辑行。改动小，但事实/解释仍会在最终字段中混合。
2. **完整拆分 B（选用）**：事实区只读；模型解释区可编辑；最终保存行由事实 + 解释组合。事实不可直接编辑，修正字通过独立输入重查。改动集中在 ResultCard/edited_rows 和 LookupItem，TSV 8 列保持。
3. **只加来源说明 C**：保留当前合并行，仅增加来源说明条。改动最小，但不满足“分开显示”和部分字段表达。

选 B。它真正把事实与解释分开，同时不必重做保存格式；代价是结果卡片的编辑/重查逻辑需要重构。

## Design

### 1. 数据覆盖策略

构建脚本：

```text
kMandarin 存在 -> 收录，readings 非空
kDefinition 缺失 -> definitions = []
kMandarin 缺失 -> 跳过，即使有 kDefinition
```

预期：

```text
总收录      44,355
扩展 B+     16,289
跳过仅定义   1,141
```

`DictionaryEntry`：

- `readings` 必须非空；
- `definitions` 可为空；
- 增加 `has_definitions`；
- 空 definitions 是合法记录，不再是坏记录。

### 2. LookupItem 数据模型

```python
@dataclass
class LookupItem:
    entry: RareCharEntry | None          # 最终保存行（兼容）
    error: UserFacingError | None
    source_png: bytes | None
    source: str | None = None
    row: dict[str, str] | None = None
    confirmed_char: str | None = None
    warning: str | None = None
    authoritative: DictionaryEntry | None = None
    explanation: RareCharEntry | None = None
```

- 本地生词本：`authoritative=None`, `explanation=None`, `row` 为本地行。
- 字库命中：`authoritative=DictionaryEntry`；模型成功时 `explanation=模型结果`；`entry` 是最终组合行。
- 模型失败：`authoritative` 保留，`explanation=None`，`entry` 只含字库事实。
- 字库未命中：`authoritative=None`, `explanation=模型结果`, source=`model-unverified`。
- `lookup_confirmed` 和 `relookup_item` 都填这些字段。

### 3. 部分字段与模型约束

字库只有读音时：

- 事实区显示读音 + “字库未提供释义”。
- 模型 facts 输入明确写“字库释义：未提供”。
- 模型解释只进入 `explanation`，不得写入 `DictionaryEntry.definitions`。
- `merge_dictionary_explanation` 允许空 definitions；无模型释义时 meanings 为空。
- 模型读音仍必须是字库读音子集。
- 模型失败时，最终行保留字库读音，释义为空。

### 4. ResultCard 结构

有 `authoritative` 时：

```text
+----------------------------------------------+
| 字库事实（只读）                              |
| 字：㐃  拼音：qí  笔画：3                     |
| 字库释义：字库未提供释义                      |
| 来源：Unihan 18.0.0                          |
+----------------------------------------------+
| 修正识别字：[ qí? ] [按字重查]                |
+----------------------------------------------+
| 模型解释（可编辑）                            |
| 同音字 / 现代义项 / 例句 / 异体 / 专名         |
+----------------------------------------------+
```

- 事实区：`字`、`拼音`、`字库释义`、`笔画/结构`、`来源/版本`，全部只读。
- 修正字输入：独立于事实区；默认 `item.confirmed_char`，`按字重查` 使用它。这样事实只读但保留纠错/重查。
- 模型解释区：现有可编辑字段但去掉 `字`/`拼音`；如果 `explanation is None`，显示“未采用模型解释”，不显示可编辑空壳。
- 最终保存行：
  - `字`、`拼音`：来自事实（或修正后重查得到的新 item）。
  - `同音字`、`现代义项`、`文言语境例句`、`异体通假`、`专名读音`：来自可编辑解释字段；模型无内容时为空。
  - `更新时间`：当前结果时间。
- 字库未命中/本地生词本：
  - 不显示字库事实区；沿用现有 8 列字段/编辑行为。
  - 模型未命中仍显示“模型解释（未校验）”。

### 5. ResultPanel 编辑/保存

- `ResultCard.edited_row()`：
  - facts 路径：组合事实 char/readings + 解释字段；不读取只读事实文本。
  - local/model-only 路径：沿用现有 8 列字段。
- `ResultPanel.edited_rows()` 使用 card 的 `edited_row`。
- `set_edited_char(index, char)`：
  - facts 路径：写修正字输入；
  - local/model-only：写 `字` 字段（保持旧行为）。
- `request_relookup(index)`：
  - facts 路径：读修正字输入；
  - local/model-only：读 `字` 字段。
- 修正后调用 `LookupService.relookup_item`，生成新的 facts/explanation，替换卡片。

### 6. 来源和 warning

来源枚举不变：

- `local`
- `authoritative+model`
- `authoritative`
- `model-unverified`

部分字库记录增加 warning：

```text
字库未提供释义；模型解释未校验
```

事实区必须显式显示缺失字段；来源标签不再暗示事实完整。

### 7. 测试与打包

- 数据：reading-only 收录、definitions-only 跳过；`U+20003` 读音、`㺷` 完整。
- Loader：空 definitions 合法。
- Service：facts/explanation 分离；模型失败保留 facts；只有读音路径 warning。
- UI：
  - 事实区只读；
  - 缺失释义显示；
  - 模型解释区可编辑；
  - 修正字输入/按字重查；
  - 保存出的 8 列 TSV 读音来自字库、义项来自解释；
  - local/model-only 不回归。
- 集成：`U+20003` + fake 模型；打包 exe 可查询。

## Risks / Trade-offs

- **卡片结构变大**：事实区 + 修正行 + 解释区；需要控制视觉密度，事实区保持紧凑。
- **事实不可编辑**：用户不能直接改拼音/字库释义；必须通过修正字重查。符合“事实不被编辑”的目标。
- **模型解释可能错误**：分离展示但仍需 warning/未校验标记。
- **只有读音时保存行释义可能为空**：不伪造；用户可以编辑模型解释或重新查询。
- **TSV 兼容**：最终行仍用 8 列；`entry` 仍保留给 `ok()`/旧调用。
- **测试改动大**：现有 `ResultCard` 字段断言、`edited_rows`、`set_edited_char`、`relookup` 都要覆盖新路径。

## Migration Plan

1. 放宽 `DictionaryEntry`/loader，生成 reading-only 数据。
2. 增加 `LookupItem.authoritative/explanation`，更新 service/relookup。
3. 调整 merge helper 处理空 definitions。
4. 重构 ResultCard/ResultPanel 的事实/解释/修正/保存路径。
5. 更新 README、数据说明、集成/UI 测试和打包 smoke。

## Open Questions

无阻塞问题。范围固定为 readings 必需、definitions 可选；仅有定义的记录不纳入。
