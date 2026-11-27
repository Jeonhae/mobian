# Design

## Context

当前结果区底部有全局“保存全部成功项”和“取消”。保存逻辑在 `MainWindow._on_save`，按 `ResultPanel.edited_rows()` 批量 upsert；取消按钮只发出 `cancelRequested`，MainWindow 没有连接，实际是空操作。

结果卡由 `ResultCard` 生成，成功卡支持 `edited_row()`；生词本由 `NotebookService` + `TSVRepository` 管理，当前只有 upsert，没有删除。

## Goals / Non-Goals

**Goals:**

- 删除底部全局保存/取消按钮。
- 每张成功结果卡右上角显示 `☆`/`★`。
- 点击 `☆` 保存当前卡内容，点击 `★` 经确认后删除该字记录。
- 星标按当前卡中的字实时判断。
- 同字多卡同步，保存/删除后刷新生词本。
- 保留 TSV 列结构、原子写入和按字 upsert。

**Non-Goals:**

- 不改变识别、本地字库、模型按钮或结果字段。
- 不迁移已有 TSV 数据。
- 不提供“保存全部成功项”替代入口。
- 不改变生词本查看页的列或刷新按钮。
- 不新增独立收藏数据库；收藏就是生词本行存在与否。

## Decisions

### 1. 星标状态由生词本字符集合驱动

`MainWindow` 在结果展示时读取 `NotebookService.list_rows()`，构建 `favorite_chars: set[str]`，传给 `ResultPanel.set_items(items, favorite_chars)`。

`ResultPanel` 持有当前字符集合，`ResultCard` 通过 `panel.is_favorite(char)` 决定显示：

```text
char in favorite_chars -> ★
otherwise              -> ☆
```

- 不把 `favorite` 写死在 `LookupItem` 中，避免查询模型承担收藏状态。
- 不在每次编辑时读 TSV；结果展示时读一次，保存/删除后更新集合。
- TSV 读取失败时使用空集合并显示可读 warning，结果仍可见。

### 2. 卡片星标和编辑实时同步

`ResultCard` 增加 `favorite_button = QToolButton()`，文字 `☆`/`★`，tooltip “收藏”/“取消收藏”。

- 成功卡创建时按当前字设置。
- 可编辑的“字”字段 `textChanged` 时重新计算星标。
- `ResultPanel.refresh_favorites()` 遍历所有卡，同字多卡同步。
- 事实区的 `char_input` 是重查输入，不改变当前保存字；星标使用 `edited_row()["字"]` / authoritative char。
- 失败卡不创建星标。

### 3. 单卡保存与删除信号

`ResultPanel` 移除 `saveRequested`、`cancelRequested` 和底部按钮，新增：

```python
favoriteRequested = Signal(int, object)   # index, row dict
unfavoriteRequested = Signal(int, str)    # index, char
```

`ResultCard` 点击：

```text
result = panel.ensure_char(index)  # validate/normalize current row char
if not result: show error
if panel.is_favorite(char):
    emit unfavoriteRequested(index, char)
else:
    emit favoriteRequested(index, edited_row())
```

`MainWindow`：

- 收藏：`notebook_service.save_rows([row])` -> `favorite_chars.add(char)` -> `result_panel.set_favorite_chars(...)` -> refresh notebook view -> status.
- 取消收藏：`QMessageBox.question` 确认 -> `notebook_service.remove_char(char)` -> discard -> refresh -> status.
- 失败保留原星标并显示错误；保存/删除不改变其他卡。

### 4. TSV 删除 API

`TSVRepository` 增加：

```python
def delete_chars(self, chars: Sequence[str]) -> None
```

- 读取现有行，按 `字` 过滤；
- 用现有原子临时文件替换写入；
- 保留表头、其他行顺序；
- 文件不存在或目标字不存在时 no-op；
- 不改变 `upsert_rows` 的按字更新语义。

`NotebookService` 增加 `remove_char(char)` 和 `has_char` 辅助；`has_char` 可用 `list_rows` 或内部集合，由实现选择，但星标读取统一使用一次列表。

### 5. 卡片布局

```text
+-----------------------------------+
| 结果 1                       [☆]  |
+-----------------------------------+
| 字      一                        |
| 拼音    yī                        |
| ...                               |
+-----------------------------------+
```

星标放在卡片内容的首行右侧，不放在 QGroupBox 标题栏；避免平台标题栏定制差异。使用 `QToolButton` + Unicode 星字符，不新增图标资源。

## Risks / Trade-offs

- **误删**：`★` 删除需确认；删除失败显示错误，不更新星标。
- **编辑后旧收藏残留**：按设计旧字记录保留，星标跟随新字；用户可手动取消旧字（需去生词本或重新显示旧结果）。
- **同一字多卡**：集合驱动刷新，所有同字卡同步；删除会移除该字唯一 TSV 行。
- **生词本读取失败**：结果仍展示，星标暂为空；保存/删除仍会再次尝试并显示错误。
- **已收藏判定**：只要 TSV 有该字行即 `★`，不要求拼音/义项完整；收藏语义按行存在。
- **取消按钮删除**：原本就是空操作，删除按钮不改变数据处理行为。

## Migration Plan

1. 增加 TSV 删除和 NotebookService 删除接口。
2. ResultCard 加星标和实时判断；ResultPanel 移除底部按钮，新增收藏信号。
3. MainWindow 处理收藏/取消收藏、确认、集合同步和生词本刷新。
4. 更新测试：星标、保存、删除确认、实时字变化、重复字同步、TSV 删除。
5. 更新 README/UI 文案，跑全量测试与 exe smoke。

回滚：恢复底部按钮和 `saveRequested/cancelRequested`；删除 API 不影响旧数据。

## Open Questions

无阻塞问题。已确认星标跟随当前字，旧字收藏不自动删除。
