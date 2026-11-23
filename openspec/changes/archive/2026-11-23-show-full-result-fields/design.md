# Design

## Context

- `ResultCard` 当前为每个 TSV 列创建一个 `QLineEdit`；`edited_rows()` 用 `.text()` 收集值。
- 结果区是 `QScrollArea(widgetResizable=True)`，卡片纵向排列；长字段没有换行，只能横向滚动或被截断。
- 保存时 `TSVRepository._sanitize` 已把换行/制表符替换为空格，TSV 列结构不变。
- 不涉及服务、模型、数据格式；只改结果面板的字段控件与取值。

## Goals / Non-Goals

**Goals:**
- 长字段完整可读、可编辑；文本在卡片宽度内换行。
- 卡片高度有上限，超长内容在字段内滚动，避免单卡无限变高。
- 保存时保留完整文本；多字结果、本地/模型结果规则一致。

**Non-Goals:**
- 不做摘要+详情弹窗、左列表右详情、分页或字段折叠。
- 不改变 TSV 列、保存规则、查询流程或结果卡片数量。
- 不引入新依赖或富文本渲染。

## Decisions

### 1. 长字段改用可换行的 `QPlainTextEdit`

字段分类：

| 字段 | 控件 |
|---|---|
| 同音字、现代义项、文言语境例句、异体通假 | 可换行多行编辑器 |
| 字、拼音、专名读音、更新时间 | 单行 `QLineEdit` |

选择 `QPlainTextEdit` 而不是 `QTextEdit`/`QTextBrowser`：

- 纯文本足够，不需要 HTML/富文本；
- 可编辑，保存路径不需要单独的查看/编辑切换；
- 原生支持 `WidgetWidth` 换行和垂直滚动。

新增一个 `FieldEditor` 小类（或等价 helper）统一行为：

- `QPlainTextEdit`，`setLineWrapMode(QPlainTextEdit.WidgetWidth)`；
- 关闭水平滚动条；
- 最小高度 1 行，最大高度 8 行（约 140 px，按字体度量计算）；
- 内容变化时按文档高度调整控件高度，超过最大高度后由控件内部垂直滚动；
- 提供 `text()` / `setText()` 语义，内部用 `toPlainText()` / `setPlainText()`。

### 2. 结果区宽度与滚动

- `QScrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)`，卡片宽度被限制在视口内，长文本只能换行，不会横向溢出。
- 保留 `setWidgetResizable(True)` 和纵向滚动；多字结果各自成卡，整块结果区纵向滚动。
- 卡片不设置固定宽度；由布局拉伸到结果区宽度。

### 3. 读取编辑值

`ResultPanel.edited_rows()` 不再直接调用 `.text()`，改用统一的 `_field_text(widget)`：

- `QLineEdit` → `.text()`
- `QPlainTextEdit` → `.toPlainText()`

`set_edited_char()` 仍只操作 `字` 的 `QLineEdit`。`ResultCard.fields` 类型改为 `dict[str, QLineEdit | QPlainTextEdit]`。

### 4. 保存与显示的一致性

- 保存前保持现有 TSV 清洗规则：换行/制表符 → 空格；因此多行编辑在写入 TSV 后会变回单行，但内容不丢失。
- 本地 TSV 行与模型结果都走同一套 `display_row()` → 字段控件逻辑；来源标签、按字重查、失败重试不变。

## Risks / Trade-offs

- [自动高度计算导致布局抖动或递归] → 仅在 `textChanged`/文档尺寸变化时设置固定高度，使用最小/最大高度夹紧；测试覆盖长文本。
- [字段内部滚动与结果区滚动嵌套] → 仅在超过 8 行时出现内部滚动；短文本不出现嵌套滚动。
- [多行新内容写入 TSV 被压成一行] → 这是现有 TSV 规则；文档/测试明确说明，字段仍完整保存。
- [卡片变高导致多字结果滚动更多] → 高度上限 8 行，避免无限增长；多字结果仍按卡片纵向浏览。
- [现有测试依赖 `.text()`] → 更新测试 helper，仅对短字段继续 `.text()`；长字段用 `.toPlainText()`。

## Migration Plan

- 无数据/配置迁移；TSV 不变。
- 回滚只需恢复单行字段控件；已保存数据不受影响。

## Open Questions

无。
