# 结果卡收藏星标设计

日期：2026-11-26
状态：待确认
相关变更：`openspec/changes/replace-save-actions-with-favorite-star/`

## Intent

结果区底部的“保存全部成功项”只能整批保存；“取消”没有连接处理逻辑，实际是空操作。改成每张成功结果卡右上角的收藏星标，让用户逐字收藏，并直接从 `☆`/`★` 看出该字是否已在生词本。

## Goals

- 删除底部“保存全部成功项”和“取消”按钮。
- 每张成功结果卡右上角显示 `☆`（未收藏）或 `★`（已收藏）。
- 点击 `☆` 保存当前卡片编辑后的行。
- 点击 `★` 经确认后删除该字 TSV 记录。
- 星标状态按当前字实时判断；编辑字后按新字更新，旧收藏保留。
- 同字多卡同步；保存/删除后刷新生词本页。
- 保留现有 TSV 列结构、按字 upsert 和原子写入。

## Non-Goals

- 不改变识别、模型按钮、本地字库或结果字段。
- 不改变 TSV 列结构或已有数据格式。
- 不提供“保存全部成功项”等其他批处理入口。
- 不新增独立收藏存储；收藏就是生词本行存在。
- 不改变“修正识读字”输入框的重查语义。

## Approaches

1. **每卡星标 + 生词本行状态（选用）**：星标状态从 TSV 行集合派生；点击单卡保存/确认删除。用户目标最直接，数据仍只有一份。
2. **每卡星标 + 额外收藏表**：需要新的收藏存储和同步逻辑，复杂且与生词本重复。
3. **保留底部按钮 + 增加星标**：入口重复，用户明确要求删除底部按钮，不采用。

选择 1。

## Design

### 1. 收藏状态来源

MainWindow 在结果展示时读取 `NotebookService.list_rows()`，构建 `favorite_chars: set[str]`，传给 ResultPanel：

```text
favorite_chars = {row["字"] for row in notebook_service.list_rows()}
```

- 将集合传给 `ResultPanel.set_items(items, favorite_chars)`。
- TSV 读取失败时使用空集合，结果仍展示，并显示 warning；保存/删除时仍会再次尝试。
- 每次保存/删除后更新集合并调用 `refresh_favorites()`。

### 2. 卡片星标

`ResultCard` 增加：

```text
QToolButton [☆/★]
```

- 成功卡才创建；失败卡不创建。
- `☆` tooltip “收藏”，`★` tooltip “取消收藏”。
- 放在卡片内容首行右侧，不放在 QGroupBox 标题栏。
- 使用 Unicode 星字符，不新增图标资源。

星标判断：

```text
ResultCard.current_char()
  authoritative -> item.entry.char if entry else authoritative.char
  local row     -> edited_row()["字"]
```

- 本地结果“字”字段变化时重新计算。
- 权威结果的“修正识读字”输入框不会立即改变星标；只有按字重查产生新结果后才按新字判断。
- 同字多卡通过集合刷新同步。

### 3. 收藏与取消收藏

ResultPanel 新增信号：

```python
favoriteRequested = Signal(int, object)   # index, row
unfavoriteRequested = Signal(int, str)    # index, char
```

删除 `saveRequested`、`cancelRequested` 和底部按钮。

卡片点击：

```text
char = validate current char
if panel.is_favorite(char):
    emit unfavoriteRequested(index, char)
else:
    emit favoriteRequested(index, edited_row())
```

MainWindow：

- 收藏：校验字 -> `NotebookService.save_rows([row])` -> 加入集合 -> 刷新星标 -> 刷新生词本 -> 状态“已收藏「字」”。
- 取消收藏：弹出确认框“从生词本移除「字」？” -> 确认后 `NotebookService.remove_char(char)` -> 移除集合 -> 刷新星标和生词本；取消则不变。
- 保存/删除失败：显示可读错误，星标保持原状态。

### 4. TSV 删除

`TSVRepository.delete_chars(chars)`：

- 读取现有行，按字过滤；
- 保持表头和其他行顺序；
- 用现有临时文件 + `os.replace` 原子写回；
- 目标不存在时 no-op；
- 表头/格式错误按现有读取错误处理。

`NotebookService.remove_char(char)` 封装删除；不改变 `save_rows`/按字 upsert 语义。

### 5. 校验与边界

- 收藏前复用 `normalize_char`；空字/多字/无效字显示错误，不保存。
- 权威结果保存使用 `edited_row()` 现有组合，不改变事实字段。
- 编辑字后旧字记录保留；星标跟随新字，不自动删除旧记录。
- 同字多卡删除后全部变 `☆`；收藏后全部变 `★`。
- 底部“取消”原本无处理逻辑，删除不影响数据行为。

## Risks / Trade-offs

- **误删** → 删除必须确认；取消确认不修改。
- **编辑后旧收藏残留** → 明确显示当前字状态，用户可重新显示旧字再取消。
- **生词本读取失败** → 结果仍可用，星标暂为空；操作失败显示错误。
- **同字多卡删除** → 只保留一条 TSV 行，删除会同时影响所有同字卡；通过同步刷新避免视觉不一致。
- **收藏判定为行存在** → 不要求拼音/释义完整；这是“已收藏”的明确语义。
- **按钮删除** → 取消按钮本来无行为，移除不损失功能。

## Testing

- TSV 删除：单字、目标不存在、保留其他行、表头错误、写入失败。
- 星标：已收藏/未收藏、编辑字后实时变化、同字多卡同步、失败卡无星标。
- 收藏：单卡保存、保存失败保持 `☆`、刷新生词本。
- 取消收藏：确认删除、取消确认保持 `★`、删除失败保持 `★`。
- 重新查询同一字后星标为 `★`。
- 全量 pytest、ruff、mypy；exe 星标收藏/取消收藏 smoke。

## Migration / Rollback

1. 增加 TSV 删除和 NotebookService 删除接口。
2. ResultCard 星标和 ResultPanel 收藏信号；删除底部按钮。
3. MainWindow 读取收藏集合、处理收藏/取消收藏、刷新。
4. 更新测试和文档，跑门禁。
5. 回滚：恢复底部按钮与批处理信号；删除 API 不影响已有 TSV。

## Open Questions

无阻塞问题。权威结果的星标跟随已确认/已保存字；“修正识读字”输入框不会立即改变星标。
