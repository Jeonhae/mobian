# 结果卡收藏星标 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 删除结果区底部全局保存/取消按钮，改为每张成功结果卡右上角 `☆`/`★` 收藏星标，并支持确认取消收藏。

**Architecture:** MainWindow 在展示结果时读取生词本字符集合，传给 ResultPanel 控制星标；每张 ResultCard 独立发出收藏/取消收藏信号；MainWindow 负责 TSV 保存、确认删除和生词本刷新。

**Tech Stack:** Python 3.10、PySide6、pytest、TSV。

**Spec:** `docs/superpowers/specs/2026-11-26-replace-save-actions-with-favorite-star-design.md`（行为契约见 `openspec/changes/replace-save-actions-with-favorite-star/`）

## Global Constraints

- 删除底部“保存全部成功项”和“取消”，不保留等价批处理入口。
- 只有成功结果卡显示星标；失败卡不显示。
- `☆` 点击保存当前卡编辑后的行；`★` 点击先确认再按字删除 TSV 行。
- 星标按当前字实时判断；编辑字后更新，旧字收藏不自动删除。
- 同字多卡同步；保存/删除后刷新生词本页。
- TSV 列结构、按字 upsert、原子写入不变。
- 权威结果的“修正识读字”输入框不立即改变星标；重查产生新结果后才按新字判断。
- 所有测试、ruff、mypy 必须通过。

## Review Focus

1. 收藏状态是否来自 TSV 真实行，而不是只存在 UI 会话状态。
2. 编辑本地结果的“字”后，星标是否按新字重算；旧字记录是否保留。
3. 保存失败、删除失败、确认取消时星标和 TSV 是否保持原状。
4. 同字多卡收藏/删除后是否全部同步。
5. 底部按钮和对应信号是否彻底移除，没有残留可触发的批处理路径。
6. 权威结果事实区只读；`char_input` 不改变当前收藏字。

---

### Task 1: TSV 与生词本删除

**Files:**
- Modify: `src/mobian/infra/tsv_repository.py`
- Modify: `src/mobian/services/notebook_service.py`
- Test: `tests/infra/test_tsv_repository.py`
- Test: `tests/services/test_notebook_service.py`

**Interfaces:**
- Add `TSVRepository.delete_chars(chars: Sequence[str]) -> None`.
- Add `NotebookService.remove_char(char: str) -> None`.
- Preserve `upsert_rows` semantics and TSV header/order.

- [ ] **Step 1: 写失败测试**

```python
def test_delete_chars_removes_only_requested_rows_and_preserves_order(tmp_path):
    path = tmp_path / "nb.tsv"
    repo = TSVRepository(path)
    repo.upsert_rows([
        {"字": "甲", "拼音": "jiǎ", "现代义项": "first"},
        {"字": "乙", "拼音": "yǐ", "现代义项": "second"},
        {"字": "丙", "拼音": "bǐng", "现代义项": "third"},
    ])
    repo.delete_chars(["乙"])
    assert [row["字"] for row in repo.read_all()] == ["甲", "丙"]
```

```python
def test_delete_missing_char_is_noop(tmp_path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([{"字": "甲", "拼音": "jiǎ", "现代义项": "first"}])
    repo.delete_chars(["乙"])
    assert [row["字"] for row in repo.read_all()] == ["甲"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_tsv_repository.py tests/services/test_notebook_service.py -q`
Expected: FAIL，delete API 不存在。

- [ ] **Step 3: 实现删除**

- 抽取/复用原子写回逻辑，按「字」过滤现有行。
- 保留表头和其他行顺序；目标不存在时 no-op。
- 表头/格式错误沿用现有读取异常。
- `NotebookService.remove_char` 调用 repo 删除。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_tsv_repository.py tests/services/test_notebook_service.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/infra/tsv_repository.py src/mobian/services/notebook_service.py tests/infra/test_tsv_repository.py tests/services/test_notebook_service.py
git commit -m "feat: support removing notebook characters"
```

---

### Task 2: ResultPanel 星标

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- Remove `saveRequested`, `cancelRequested`, `save_button`, `cancel_button`, `edited_rows()`.
- Add:
  - `favoriteRequested = Signal(int, object)`
  - `unfavoriteRequested = Signal(int, str)`
  - `ResultPanel.set_favorite_chars(chars: set[str])`
  - `ResultPanel.is_favorite(char: str) -> bool`
  - `ResultPanel.refresh_favorites()`
  - `ResultCard.favorite_button: QToolButton`
  - `ResultCard.current_char() -> str`

- [ ] **Step 1: 写失败测试**

```python
def test_result_panel_has_no_global_save_or_cancel_buttons(qtbot):
    panel = ResultPanel()
    panel.set_items([make_item("甲")])
    assert not hasattr(panel, "save_button")
    assert not hasattr(panel, "cancel_button")
```

```python
def test_star_is_hollow_for_unfavorited_and_filled_for_favorited(qtbot):
    panel = ResultPanel()
    panel.set_items([make_item("甲")], favorite_chars={"甲"})
    assert panel._cards[0].favorite_button.text() == "★"
    panel.set_favorite_chars(set())
    assert panel._cards[0].favorite_button.text() == "☆"
```

```python
def test_star_follows_edited_char_and_emits_favorite_request(qtbot):
    panel = ResultPanel()
    panel.set_items([make_item("甲")], favorite_chars={"甲"})
    card = panel._cards[0]
    card.fields["字"].setText("乙")
    assert card.favorite_button.text() == "☆"
    with qtbot.waitSignal(panel.favoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args[0] == 0
    assert blocker.args[1]["字"] == "乙"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL，按钮/信号/星标不存在。

- [ ] **Step 3: 实现星标**

- 卡片内容首行右侧添加 `QToolButton`；成功卡 `☆`/`★`，失败卡不创建。
- 删除底部按钮、`saveRequested`/`cancelRequested` 和 `edited_rows()`。
- `ResultPanel` 保存 `_favorite_chars`；`set_items(items, favorite_chars=None)`、`set_favorite_chars` 和 `replace_item` 触发 `refresh_favorites`。
- `current_char` 对 authoritative 使用 `item.entry`/authoritative char，对本地行使用 `edited_row()["字"]`。
- 本地“字”字段变化时重算星标。
- 点击 `☆` 发 `favoriteRequested(index, edited_row())`；点击 `★` 发 `unfavoriteRequested(index, current_char)`。
- 星标使用 Unicode `☆`/`★`，tooltip “收藏”/“取消收藏”。
- 空字/多字/无效字点击 `☆` 时不得发出 `favoriteRequested`；显示可读错误并保持 `☆`。
- 同字多卡的 `favorite_button` 通过 `refresh_favorites` 同步。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: add per-result favorite stars"
```

---

### Task 3: MainWindow 收藏交互

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/integration/test_end_to_end.py`

**Interfaces:**
- Remove `saveRequested`/`cancelRequested` wiring and batch `_on_save` entry.
- Connect `favoriteRequested`/`unfavoriteRequested`.
- Load favorite chars from `notebook_service.list_rows()` when showing items.

- [ ] **Step 1: 写失败测试**

```python
def test_favorite_star_saves_single_result(qtbot):
    window = make_window(qtbot)
    show_item(window, make_item("甲"))
    assert window.result_panel._cards[0].favorite_button.text() == "☆"
    window.result_panel._cards[0].favorite_button.click()
    wait_until(lambda: window.notebook_service.list_rows())
    assert window.result_panel._cards[0].favorite_button.text() == "★"
```

```python
def test_unfavorite_requires_confirmation_and_deletes(qtbot, monkeypatch):
    window = make_window(qtbot)
    window.notebook_service.save_rows([{"字": "甲", "拼音": "jiǎ", "现代义项": "x"}])
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    show_item(window, make_item("甲"), favorite_chars={"甲"})
    window.result_panel._cards[0].favorite_button.click()
    assert not window.notebook_service.list_rows()
    assert window.result_panel._cards[0].favorite_button.text() == "☆"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q`
Expected: FAIL，收藏信号未连接。

- [ ] **Step 3: 实现 MainWindow**

- `_on_items` 读取生词本字集合；读取失败显示 warning，使用空集合。
- `result_panel.set_items(items, favorite_chars=...)`。
- `_on_favorite(index, row)`：`normalize_char` -> `notebook_service.save_rows([row])` -> 加入集合 -> `set_favorite_chars` -> `notebook_view.refresh()` -> 状态。
- `_on_unfavorite(index, char)`：确认框 -> `remove_char` -> 移除集合 -> 刷新 -> 状态；取消无变化。
- 删除旧 `_on_save` 和底部按钮连接；保留其他查询/重查逻辑。
- 保存/删除失败显示错误且不改星标。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/integration/test_end_to_end.py
git commit -m "feat: wire per-result favorites to notebook"
```

---

### Task 4: 文档与全量门禁

**Files:**
- Modify: `README.md`
- Verify: full project / exe

- [ ] **Step 1: 更新 README**

记录：

```text
结果卡右上角 ☆/★ 收藏
☆ 保存当前卡；★ 确认后取消收藏
星标跟随当前字，旧收藏不自动删除
底部批量保存/取消已移除
```

- [ ] **Step 2: 全量门禁**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

- [ ] **Step 3: exe smoke**

构建 exe，验证：结果卡星标收藏/取消收藏、生词本刷新、重新查询同字显示 `★`；不声称未实际运行的交互。

- [ ] **Step 4: 提交**

```bash
git add README.md
git commit -m "docs: describe result favorite stars"
```

## Workflow follow-up

- 评审通过后归档该 change，并确认主 specs 已同步。
- 本变更不改变识别、本地字库、模型按钮或 TSV 列结构。
