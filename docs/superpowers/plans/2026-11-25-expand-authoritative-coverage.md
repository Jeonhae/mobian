# 权威字库覆盖与事实/解释分离 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 扩大 Unihan 读音覆盖到有 `kMandarin` 的字，并把结果卡片的字库事实区（只读）与模型解释区（可编辑）完整分开，最终仍生成现有 8 列 TSV。

**Architecture:** 构建脚本以 `kMandarin` 必需、`kDefinition` 可选生成部分字段数据；`DictionaryEntry` 允许空 definitions；`LookupItem` 分开保存 `authoritative`/`explanation`；`ResultCard` 事实只读、解释可编辑、最终行组合；修正字通过独立输入重查。

**Tech Stack:** Python 3.10、PySide6、pytest、PyInstaller、Unicode Unihan 18.0.0。

**Spec:** `docs/superpowers/specs/2026-11-25-expand-authoritative-coverage-design.md`

## Global Constraints

- 当前范围：`kMandarin` 必需，`kDefinition` 可选；仅有定义的 1,141 条不收录。
- 目标覆盖：44,355 条；扩展 B+ 16,289；Unihan 18.0.0 + Unicode License V3。
- 字库事实区只读；模型解释区可编辑；事实 char/readings/definitions 不得被解释字段覆盖。
- 最终保存仍使用现有 8 列 TSV：字/拼音来自事实，解释字段来自模型/编辑区。
- 本地生词本完整记录仍最高优先；模型未命中仍标记“模型解释（未校验）”。
- 不改变 Windows Ink、候选识别、多字查询、模型连接和 15/60 秒超时。
- 不新增运行时依赖；PyInstaller 继续收集 `mobian` 数据。
- 每个任务先写失败测试，再实现、跑聚焦测试、全量门禁并提交。

## Review Focus

1. 编辑模型解释不会改变字库事实区的字/读音/定义，也不会改变最终保存行的字/拼音。
2. 字库只有读音时，事实区显示“字库未提供释义”，模型解释不得伪装成字库事实。
3. 修正字输入在 facts 路径触发重查；事实区的字/拼音不可直接编辑。
4. 本地生词本、模型未命中、模型失败仍保持旧的编辑/保存行为。
5. 最终保存行始终是现有 8 列，读音来自字库，义项/例句/异体/专名来自可编辑解释区。
6. 数据 loader 接受空 definitions，坏记录仍跳过。

## File Structure

- `src/mobian/core/dictionary.py`：允许部分 definitions、`has_definitions`、merge helper。
- `src/mobian/infra/unihan.py`：加载 reading-only 记录。
- `scripts/build_unihan_data.py`：kMandarin 必需、kDefinition 可选。
- `src/mobian/data/unihan.json.gz`、`src/mobian/data/README.md`：新覆盖率数据/说明。
- `src/mobian/services/lookup_service.py`：`LookupItem.authoritative/explanation`，service/relookup。
- `src/mobian/ui/result_panel.py`：事实/解释分区、修正字输入、最终行组合。
- `tests/core/test_dictionary.py`、`tests/infra/test_unihan.py`、`tests/infra/test_unihan_data.py`、`tests/services/test_lookup_service.py`、`tests/ui/test_result_panel.py`、`tests/integration/test_end_to_end.py`。
- `README.md`。

---

### Task 1: 部分字段 DictionaryEntry 与 loader

**Files:**
- Modify: `src/mobian/core/dictionary.py`
- Modify: `src/mobian/infra/unihan.py`
- Test: `tests/core/test_dictionary.py`
- Test: `tests/infra/test_unihan.py`

**Interfaces:**
- `DictionaryEntry(char, readings: tuple[str,...], definitions: tuple[str,...] = ())`
- `DictionaryEntry.has_definitions: bool`
- readings 必须非空；definitions 可为空；无效 char/读音仍拒绝。
- `UnihanDictionary` 接受 definitions=[] 的记录。

- [x] **Step 1: 写失败测试**

```python
def test_entry_allows_reading_only():
    entry = DictionaryEntry("㐃", ("qí",), ())
    assert entry.has_definitions is False
    assert entry.readings == ("qí",)


def test_entry_requires_readings():
    import pytest
    with pytest.raises(ValueError):
        DictionaryEntry("㐃", (), ("jade",))


def test_entry_has_definitions_true():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",))
    assert entry.has_definitions is True
```

在 `tests/infra/test_unihan.py` 增加 reading-only fixture：

```python
def test_loader_accepts_empty_definitions(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path, entries={
        "㐃": {
            "char": "㐃", "readings": ["qí"], "definitions": [],
        }
    })
    entry = UnihanDictionary(data_path=path).lookup("㐃")
    assert entry is not None
    assert entry.readings == ("qí",)
    assert entry.definitions == ()
    assert entry.has_definitions is False
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: FAIL，空 definitions 被拒绝或 `has_definitions` 不存在。

- [x] **Step 3: 实现**

`DictionaryEntry.__post_init__` 只要求 readings；definitions 可空但仍必须是字符串 tuple（元素非空）。增加 `has_definitions` property。

`UnihanDictionary._string_tuple`/`_parse_entry` 接受空列表并返回 `()`；不要把空 definitions 当坏记录。坏 key、坏 readings、非字符串元素仍跳过。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/core/dictionary.py src/mobian/infra/unihan.py tests/core/test_dictionary.py tests/infra/test_unihan.py
git commit -m "feat: allow reading-only dictionary entries"
```

---

### Task 2: 扩大 Unihan 数据覆盖

**Files:**
- Modify: `scripts/build_unihan_data.py`
- Modify: `src/mobian/data/README.md`
- Regenerate: `src/mobian/data/unihan.json.gz`
- Test: `tests/infra/test_unihan_data.py`

**Interfaces:**
- 构建规则：`kMandarin` 必需，`kDefinition` 可选，缺 `kMandarin` 跳过。
- 数据目标：约 44,355 条；扩展 B+ 约 16,289。
- 真实回归：`U+20003` 有读音无定义，`㺷` 有读音+定义。

- [x] **Step 1: 写失败测试**

```python
def test_build_includes_reading_only_and_skips_definition_only(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Unihan_Readings.txt",
            "U+20003\tkMandarin\tqiě\nU+4E00\tkDefinition\tonly definition\n",
        )
        archive.writestr("Unihan_IRGSources.txt", "")
    output = tmp_path / "unihan.json.gz"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/build_unihan_data.py",
            "--input", str(zip_path),
            "--output", str(output),
            "--source-version", "test",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    with gzip.open(output, "rt", encoding="utf-8") as f:
        data = json.load(f)
    assert data["entries"]["\U00020003"]["readings"]
    assert data["entries"]["\U00020003"]["definitions"] == []
    assert "一" not in data["entries"]


def test_real_data_has_reading_only_entry():
    entry = UnihanDictionary().lookup("\U00020003")
    assert entry is not None
    assert entry.readings
    assert entry.definitions == ()

def test_real_data_keeps_known_complete_entry():
    entry = UnihanDictionary().lookup("㺷")
    assert entry is not None
    assert "xù" in entry.readings
    assert entry.definitions
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_unihan_data.py -q`
Expected: FAIL，reading-only 数据当前被过滤。

- [x] **Step 3: 实现**

修改构建脚本输出条件：至少一个 reading；definitions 可为空。保留 kTotalStrokes/kRSUnicode 可选。更新 README 条数/策略/跳过 definitions-only 数量。

重新生成数据（固定 Unicode 18.0.0）：

```powershell
uv run --no-sync python scripts/build_unihan_data.py `
  --input <Unihan-18.0.0.zip> `
  --output src/mobian/data/unihan.json.gz `
  --source-version "18.0.0" `
  --source-url "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
```

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_unihan_data.py tests/infra/test_unihan.py -q`
Expected: PASS；`U+20003` 有读音无定义，`㺷` 完整。

- [x] **Step 5: 提交**

```bash
git add scripts/build_unihan_data.py src/mobian/data tests/infra/test_unihan_data.py
git commit -m "feat: include reading-only Unihan entries"
```

---

### Task 3: 空 definitions 的模型合并

**Files:**
- Modify: `src/mobian/core/dictionary.py`
- Test: `tests/core/test_dictionary.py`

**Interfaces:**
- `merge_dictionary_explanation(entry, explanation) -> (RareCharEntry, warning, used_model)`
- 空 definitions 合法；无模型释义时 meanings 为空；模型读音仍按字库过滤。

- [x] **Step 1: 写失败测试**

```python
def test_merge_reading_only_uses_model_meanings():
    entry = DictionaryEntry("㐃", ("qí",), ())
    explanation = RareCharEntry(
        "㐃", [Reading("qí", meanings=["模型释义"])], updated_at="t"
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == ["模型释义"]
    assert merged.readings[0].pinyin == "qí"
    assert warning is None
    assert used_model is True


def test_merge_reading_only_without_model_keeps_meanings_empty():
    entry = DictionaryEntry("㐃", ("qí",), ())
    explanation = RareCharEntry("㐃", [Reading("qí")], updated_at="t")
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == []
    assert merged.readings[0].pinyin == "qí"
    assert used_model is False
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_dictionary.py -q`
Expected: FAIL，空 definitions 抛错或 meanings 逻辑不允许。

- [x] **Step 3: 实现**

删除 merge helper 对 `entry.definitions` 非空的假设：没有模型 meanings 且没有字库 definitions 时，meanings 为空；有模型匹配读音时仍使用模型 meanings；`used_model` 规则保持。不要用模型内容填 `DictionaryEntry`。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_dictionary.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/core/dictionary.py tests/core/test_dictionary.py
git commit -m "feat: merge explanations for partial dictionary facts"
```

---

### Task 4: LookupItem 事实/解释分离

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `LookupItem.authoritative: DictionaryEntry | None = None`
- `LookupItem.explanation: RareCharEntry | None = None`
- `entry` 仍是最终组合行；`row`/error/local 行为不变。
- facts 路径 source/warning 保持：字库命中 `authoritative+model` 或 `authoritative`；未命中 `model-unverified`。

- [x] **Step 1: 写失败测试**

```python
def test_lookup_item_separates_facts_and_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")
    client = FakeClient()
    client.explain_text = lambda char, facts: (
        '{"char":"㺷","readings":[{"pinyin":"xù","homophones":[],'
        '"meanings":["同珬，玉名"]}],"classical_examples":[],'
        '"variants":[],"proper_name_reading":""}'
    )
    item = LookupService(client, dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.authoritative is entry
    assert item.explanation is not None
    assert item.entry.readings[0].pinyin == "xù"


def test_dictionary_only_has_facts_and_no_explanation():
    entry = DictionaryEntry("㺷", ("xù",), ("jade",), source_version="test")
    class Broken(FakeClient):
        def explain_text(self, char, facts):
            raise UserFacingError("模型失败")
    item = LookupService(Broken(), dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.authoritative is entry
    assert item.explanation is None
    assert item.source == "authoritative"
    assert item.entry.readings[0].pinyin == "xù"
```

追加测试：本地行 facts/explanation 均为 None；字库未命中 explanation 非空、facts None；`relookup_item` 同样分离。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL，新字段不存在。

- [x] **Step 3: 实现**

给 `LookupItem` 增加两个默认 None 字段。`lookup_confirmed`/`relookup_item`：

- 本地：`row` 路径不变，facts/explanation 为空。
- 字库命中：facts=DictionaryEntry；解析模型后 explanation=模型 RareCharEntry；entry=最终合并行；模型失败 explanation=None。
- 字库未命中：facts=None，explanation=模型 entry。
- 保持 `source`、warning、`confirmed_char`、`source_png`。
- 部分字库记录 warning：“字库未提供释义；模型解释未校验”。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: separate authoritative facts from explanations"
```

---

### Task 5: ResultCard 完整拆分与修正字

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `ResultCard` facts 路径：`fact_labels` 只读、`explanation_fields` 可编辑、`char_input` 修正字。
- `ResultCard.edited_row() -> dict[str,str]`
- `ResultPanel.set_edited_char`/`request_relookup` 在 facts 路径使用 `char_input`。
- local/model-only 路径保留现有 `fields` 行为。

- [x] **Step 1: 写失败测试**

```python
def test_facts_block_is_read_only_and_model_block_is_editable(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None, source_png=None, source="authoritative+model",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert "xù" in card.fact_labels["拼音"].text()
    assert card.explanation_fields["现代义项"].toPlainText() == "玉名"
    assert "字" not in card.fields
    assert "拼音" not in card.fields


def test_reading_only_fact_shows_missing_definition(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㐃", [Reading("qí")], updated_at="t"),
        error=None, source_png=None, source="authoritative+model",
        authoritative=DictionaryEntry("㐃", ("qí",), ()),
        explanation=RareCharEntry("㐃", [Reading("qí", meanings=["模型释义"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    assert "字库未提供释义" in panel._cards[0].fact_labels["字库释义"].text()


def test_facts_edited_row_uses_facts_char_and_pinyin(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None, source_png=None, source="authoritative+model",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    panel.set_edited_char(0, "龘")
    with qtbot.waitSignal(panel.relookupRequested, timeout=1000) as blocker:
        panel.request_relookup(0)
    assert blocker.args == [0, "龘"]
    row = panel.edited_rows()[0]
    assert row["字"] == "㺷"
    assert row["拼音"] == "xù"
    assert row["现代义项"] == "玉名"
```

再加：`set_edited_char` facts 路径改 `char_input`；`request_relookup` 读取修正字；local/model-only 仍使用 `fields["字"]`。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -q`
Expected: FAIL，事实/解释分区/修正字不存在。

- [x] **Step 3: 实现**

- facts 路径显示只读 `fact_labels`：字、拼音、字库释义（空则“字库未提供释义”）、结构/笔画、来源版本。
- 增加 `char_input` + “按字重查”；默认 `confirmed_char` 或事实字。
- `explanation_fields` 使用现有 FieldEditor/QLineEdit，只包含同音字、现代义项、例句、异体、专名；不创建事实 char/pinyin 编辑框。
- `explanation is None` 显示“未采用模型解释”，不创建空可编辑字段。
- `edited_row()`：facts 路径读事实 char/pinyin + explanation_fields；local/model-only 使用现有 fields。
- `ResultPanel.set_edited_char`/`request_relookup` 根据 card 类型选择 `char_input`/fields；`edited_rows` 调 `edited_row`。
- 保持长字段、来源标签、失败/重试卡片。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py tests/ui/test_main_window.py
git commit -m "feat: separate fact and explanation editing"
```

---

### Task 6: 集成、文档、打包与门禁

**Files:**
- Modify: `tests/integration/test_end_to_end.py`
- Modify: `README.md`
- Verify: full project / exe

**Interfaces:**
- 不新增生产接口；验证 Task 1–5 的组合行为。

- [x] **Step 1: 增加部分字段集成测试**

```python
def test_reading_only_entry_keeps_fact_and_model_explanation():
    class FakeClient:
        def explain_text(self, char, facts):
            return (
                '{"char":"\U00020003","readings":[{"pinyin":"qiě",'
                '"homophones":[],"meanings":["模型释义"]}],'
                '"classical_examples":[],"variants":[],"proper_name_reading":""}'
            )
    service = LookupService(FakeClient(), prepare=lambda p: p,
                            dictionary=UnihanDictionary())
    item = service.lookup_confirmed("\U00020003")
    assert item.authoritative is not None
    assert item.authoritative.definitions == ()
    assert item.explanation is not None
    assert item.entry.readings[0].pinyin == "qiě"
    assert item.warning
```

- [x] **Step 2: 更新 README**

说明：

- 覆盖 44,355 条；reading-only 的释义缺失行为
- 字库事实只读、模型解释可编辑、最终 8 列保存
- 事实区/解释区分开展示；只有读音时显示“字库未提供释义”
- 修正字独立输入重查
- 仅有定义记录暂不覆盖
- 数据版本/许可证/更新命令

- [x] **Step 3: 打包验证**

确认 `scripts/build.ps1` 仍含 `--collect-data mobian`，构建 exe，启动并查询 `U+20003` / `㺷`，确认事实区/解释区和数据读取。

- [x] **Step 4: 完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过，mypy `Success: no issues found`。

- [x] **Step 5: 提交**

```bash
git add tests/integration/test_end_to_end.py README.md
git commit -m "docs: document partial authoritative facts"
```

## Workflow follow-up

- 评审通过后归档 `expand-authoritative-coverage`，确认主 specs 已包含部分字段、事实只读和最终行组合要求。

