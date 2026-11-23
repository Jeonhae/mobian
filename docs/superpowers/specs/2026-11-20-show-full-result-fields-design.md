# 结果面板完整显示长字段 — 设计

日期：2026-11-20
状态：已批准
相关文档：`openspec/changes/show-full-result-fields/`（proposal、spec、design、tasks）

## Intent

结果卡片目前把 8 个字段都用单行 `QLineEdit` 显示；现代义项、文言语境例句、同音字、异体通假往往很长，单行控件不会换行，内容被截断或藏进水平滚动条。用户需要能在卡片里完整阅读并编辑这些字段。

## Goals

- 长字段按卡片宽度换行，完整可读。
- 多行控件高度随内容增长，但不超过约 8 行；超过后在字段内部垂直滚动。
- 编辑后的完整文本进入保存行；TSV 列结构不变。
- 本地记录与模型结果规则一致；多字结果仍按卡片纵向浏览。

## Non-Goals

- 不做摘要+详情弹窗、左列表右详情、分页、字段折叠或结果区重构。
- 不改变 TSV 列、保存规则、查询流程、来源标签或结果卡片数量。
- 不引入新依赖或富文本/HTML 渲染。

## Approach

只有一条合适路线：按字段长度选择控件。长字段用可换行的多行编辑器，短字段保持单行；结果区关闭水平滚动，强制文本在卡片宽度内换行。

备选：摘要+详情弹窗/左列表右详情更适合“结果很多”的场景，但对本次“长字段被截断”属于过度设计；只调布局不能解决单行不换行。

## Decisions

### 1. 字段分类

| 字段 | 控件 |
|---|---|
| 同音字、现代义项、文言语境例句、异体通假 | 可换行多行编辑器 |
| 字、拼音、专名读音、更新时间 | 单行 `QLineEdit` |

### 2. 多行控件

新增 `FieldEditor`（或等价 helper）：

- 基于 `QPlainTextEdit`；纯文本足够，不需要 `QTextEdit`/`QTextBrowser` 的富文本或只读查看/编辑切换。
- `setLineWrapMode(QPlainTextEdit.WidgetWidth)`；关闭水平滚动条。
- 最小高度 1 行，最大高度约 8 行（按字体度量计算）；内容变化时调整固定高度，超过上限后由控件内部垂直滚动。
- 对外提供 `text()` / `setText()` 语义（内部 `toPlainText()` / `setPlainText()`），方便 `ResultCard` 和测试使用。

### 3. 结果区与取值

- `QScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)`，保留 `widgetResizable=True` 与纵向滚动。
- `ResultCard.fields` 类型为 `dict[str, QLineEdit | QPlainTextEdit]`。
- `ResultPanel.edited_rows()` 用统一 `_field_text(widget)`：`QLineEdit` → `.text()`，多行控件 → `.toPlainText()`。
- `set_edited_char()` 仍只操作 `字` 的 `QLineEdit`。

### 4. 保存一致性

- TSV 保存仍走现有 `_sanitize`：换行/制表符 → 空格；多行编辑保存后变回单行，但内容不丢失。
- 本地行与模型结果都走同一套 `display_row()` → 字段控件逻辑；来源标签、按字重查、重试不变。

## Constraints

- Python 3.10 + PySide6；无新依赖；Qt 测试 headless。
- 不改变 TSV 8 列、查询流程或多字布局。
- 现有测试中 `字` 等短字段仍可继续用 `.text()`；长字段测试改用完整文本取值。

## Risks

- [自动高度计算导致布局抖动/递归] → 仅在内容变化时调整固定高度，用最小/最大高度夹紧；测试覆盖长文本。
- [字段内部滚动与结果区滚动嵌套] → 只在上限以上出现内部滚动；短文本无嵌套。
- [多行内容写入 TSV 被压成一行] → 现有 TSV 规则；字段内容完整保留。
- [多字结果卡片变高] → 高度上限 8 行，结果区纵向滚动。
- [现有测试依赖 `.text()`] → 按短字段/长字段分别更新 helper。

## Left to the Builder

- 自动高度的精确像素计算与最大行数（约 8 行）。
- `FieldEditor` 的命名与是否提取为独立文件。
- 测试中如何断言换行/滚动行为的具体方式。

## Open Questions

无。
