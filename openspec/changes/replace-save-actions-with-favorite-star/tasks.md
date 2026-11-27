# Tasks

## 1. 生词本删除能力

- [ ] 1.1 在 `TSVRepository` 增加按字删除并原子写回的方法；验证删除单字保留其他行/顺序、目标不存在时 no-op、表头与列结构不变。
- [ ] 1.2 在 `NotebookService` 增加 `remove_char(char)` 和收藏判定需要的查询接口；验证保存、删除、读取路径一致。
- [ ] 1.3 增加存储/服务测试，覆盖删除成功、删除不存在字、表头错误、写入失败保留原文件。

## 2. 结果卡星标

- [ ] 2.1 `ResultPanel` 删除底部“保存全部成功项”和“取消”按钮，删除 `saveRequested`/`cancelRequested` 及 `edited_rows()` 的批处理入口；验证不再生成按钮/信号。
- [ ] 2.2 `ResultCard` 右上角增加 `QToolButton` 星标：成功卡显示 `☆`/`★`，失败卡不显示；tooltip 区分收藏/取消收藏。
- [ ] 2.3 增加收藏状态集合和 `is_favorite(char)`/`set_favorite_chars()`/`refresh_favorites()`；星标按 `edited_row()["字"]` 或 authoritative char 实时判断，同字多卡同步；编辑“字”后重算。
- [ ] 2.4 增加失败路径测试：无字/多字校验失败不保存、星标不变；保存/删除失败保持原状态。

## 3. MainWindow 收藏交互

- [ ] 3.1 结果展示时读取生词本字符集合传给 ResultPanel；读取失败时结果仍展示并显示 warning。
- [ ] 3.2 处理 `favoriteRequested`：校验当前行、保存到生词本、更新星标集合、刷新生词本、显示状态。
- [ ] 3.3 处理 `unfavoriteRequested`：弹确认框；确认后删除 TSV 行、更新星标集合、刷新生词本；取消确认不修改。
- [ ] 3.4 增加 UI 测试：☆ 保存变 ★、★ 取消确认保持、确认删除变 ☆、同字多卡同步、失败不误改状态。

## 4. 文档、集成与门禁

- [ ] 4.1 更新 README/使用说明：删除底部按钮、星标收藏/取消收藏、实时字同步、确认删除和生词本行为。
- [ ] 4.2 更新集成测试，覆盖单卡收藏、取消收藏、保存后重新查询星标为 ★，以及 TSV 行删除。
- [ ] 4.3 跑全量 `pytest`、`ruff check .`、`mypy src`；构建 exe，验证星标收藏/取消收藏和生词本刷新。

## Workflow follow-up

- 评审通过后归档该 change，并确认主 specs 已同步。
- 本变更不改变识别、模型按钮、结果字段或 TSV 列结构。
