# 本地字库与取消模型解释 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `汉语拼音辞典` 接入本地多源字库，让字库命中/未命中的释义阶段完全不调用模型，并保留可保存的本地结果。

**Architecture:** 构建时把 `chinese-dictionary` 转成与 Unihan 同构的 gzip 数据；运行时用 `DictionaryRegistry` 按字段组合 Unihan（读音/结构）与中文字典（中文释义），Unihan 英文释义兜底。`LookupService` 的字库路径只读本地 registry，不再调用 `_explain_authoritative` 或 `_lookup_model`；识别阶段的模型逻辑不变。

**Tech Stack:** Python 3.10、PySide6、pytest、gzip JSON、MIT 数据。

**Spec:** `docs/superpowers/specs/2026-11-26-add-local-dictionary-no-model-explanation-design.md`（行为契约另见 `openspec/changes/add-local-dictionary-no-model-explanation/`）

## Global Constraints

- 本次只移除**释义阶段**模型调用；单字自动模型补充、多字 VLM 回退和模型配置门禁保持不变。
- Unihan 是读音、总笔画、结构主源；`汉语拼音辞典` 的拼音只用于 Unihan 完全没有该字时。
- 中文释义优先用 `汉语拼音辞典`；中文缺失时使用 Unihan 英文释义并明确标注“英文”。
- 两者都没有释义时显示“本地字库未提供释义”；字库未收录时显示“本地字库未收录”；不得调用模型补造。
- TSV 仍为 8 列：字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。
- 不导入 `word.json`/`idiom.json`；不在运行时访问 GitHub。
- `汉语拼音辞典` 使用 MIT；必须随包提供许可证和来源说明。
- 所有测试、ruff、mypy 必须通过；提交信息遵循仓库现有 `feat:`/`refactor:`/`test:`/`docs:` 风格。

## Review Focus

1. 字库命中、字库未命中、模型客户端抛错、多字 `lookup_confirmed` 都不能发起释义模型请求。
2. Unihan 有记录时，`汉语拼音辞典` 的中文释义必须覆盖 Unihan 英文释义；但它的拼音不能覆盖 Unihan 读音。
3. 中文字典没有释义时，必须显示 Unihan 英文释义并标明英文来源；两者都没有时显示缺失。
4. 字库-only 结果保存时，现代义项必须来自字库释义，不能因没有模型解释写空值。
5. 本地生词本优先、按字重查、多字结果顺序和识别阶段行为不能回归。
6. 单个字库源失败时其他源继续工作；许可证和来源必须可追溯。

---

### Task 1: 中文词典转换与内置数据

**Files:**
- Create: `scripts/build_chinese_dictionary_data.py`
- Create: `tests/scripts/test_build_chinese_dictionary_data.py`
- Create: `src/mobian/data/chinese_dictionary.json.gz`
- Create: `src/mobian/data/LICENSE-chinese-dictionary.txt`
- Modify: `src/mobian/data/README.md`

**Interfaces:**
- Consumes: 本地目录 `C:\Users\Jeonhae\Downloads\chinese-dictionary\character\{char_base,char_detail}.json`
- Produces: `build(input_dir: Path, output_path: Path, source_version: str, source_url: str | None = None) -> int`，输出 `meta` + `entries` 的 gzip JSON；entry 字段为 `char`、`readings`、`definitions`、`total_strokes`。

- [ ] **Step 1: 写转换失败的测试**

```python
# tests/scripts/test_build_chinese_dictionary_data.py
import gzip
import json

from scripts.build_chinese_dictionary_data import build


def test_build_chinese_dictionary_data(tmp_path):
    source = tmp_path / "source"
    (source / "character").mkdir(parents=True)
    (source / "character" / "char_base.json").write_text(
        '\n'.join([
            json.dumps({"char": "车", "strokes": 4, "pinyin": ["chē", "jū"]}, ensure_ascii=False) + ",",
            json.dumps({"char": "㐀", "strokes": 5, "pinyin": ["qiū"]}, ensure_ascii=False) + ",",
        ]),
        encoding="utf-8",
    )
    (source / "character" / "char_detail.json").write_text(
        '\n'.join([
            json.dumps({
                "char": "车",
                "pronunciations": [
                    {"pinyin": "chē", "explanations": [{"content": "车子。"}]},
                    {"pinyin": "jū", "explanations": [{"content": "棋子。"}]},
                ],
            }, ensure_ascii=False) + ",",
            json.dumps({
                "char": "㐀",
                "pronunciations": [{"pinyin": "qiū", "explanations": [{"simplified": "丘"}]}],
            }, ensure_ascii=False) + ",",
        ]),
        encoding="utf-8",
    )
    output = tmp_path / "chinese_dictionary.json.gz"
    count = build(source, output, "2021", "https://github.com/mapull/chinese-dictionary")
    payload = json.loads(gzip.decompress(output.read_bytes()))
    assert count == 1
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["meta"]["source_version"] == "2021"
    assert payload["meta"]["license"] == "MIT"
    assert payload["entries"]["车"]["readings"] == ["chē", "jū"]
    assert payload["entries"]["车"]["definitions"] == ["chē：车子。", "jū：棋子。"]
    assert "㐀" not in payload["entries"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/scripts/test_build_chinese_dictionary_data.py -q`
Expected: FAIL，`scripts.build_chinese_dictionary_data` 不存在。

- [ ] **Step 3: 实现 BUILD**

在 `scripts/build_chinese_dictionary_data.py` 实现：

- 逐行读取 JSONL，去掉行尾空白和尾逗号；坏行 warning 后跳过。
- `char_base` 建立 `char -> {readings, total_strokes}`；缺失读音跳过。
- `char_detail` 提取 `pronunciations[].explanations[].content`；每条形如 `f"{pinyin}：{content}"`；去重。
- 没有 `content`、只有 `simplified`/`modern` 的记录不产生释义；没有释义的字符跳过。
- 输出 `meta`：`source="汉语拼音辞典"`、`source_version`、`source_url`、`license="MIT"`、`license_url`、`generated_at`。
- 用 gzip 写 UTF-8 JSON，打印写入条数。
- 命令行参数：`--input-dir`、`--output`、`--source-version`、可选 `--source-url`。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/scripts/test_build_chinese_dictionary_data.py -q`
Expected: PASS。

- [ ] **Step 5: 生成真实内置数据**

```powershell
uv run --no-sync python scripts/build_chinese_dictionary_data.py `
  --input-dir "C:\Users\Jeonhae\Downloads\chinese-dictionary" `
  --output "src/mobian/data/chinese_dictionary.json.gz" `
  --source-version "2021" `
  --source-url "https://github.com/mapull/chinese-dictionary"
```

验证输出约 21,000 条；确认没有 `word.json`/`idiom.json` 内容。复制仓库 `LICENSE` 为 `src/mobian/data/LICENSE-chinese-dictionary.txt`，在 `src/mobian/data/README.md` 记录来源、版本、许可证、字段策略和生成命令。

- [ ] **Step 6: 提交**

```bash
git add scripts/build_chinese_dictionary_data.py tests/scripts/test_build_chinese_dictionary_data.py src/mobian/data/chinese_dictionary.json.gz src/mobian/data/LICENSE-chinese-dictionary.txt src/mobian/data/README.md
git commit -m "feat: add local Chinese dictionary data"
```

---

### Task 2: DictionaryEntry 来源字段与规范加载

**Files:**
- Modify: `src/mobian/core/dictionary.py`
- Modify: `src/mobian/infra/unihan.py`
- Test: `tests/core/test_dictionary.py`
- Test: `tests/infra/test_unihan.py`

**Interfaces:**
- Consumes: Task 1 的 `meta`/`entries` schema。
- Produces: `DictionaryEntry` 新增 `definition_source`、`definition_source_version`、`definition_source_license`、`definition_language`、`source_license`；`UnihanDictionary(data_path=None, resource_name="data/unihan.json.gz")` 能读取 meta 的 `license` 并填入每个 entry。

- [ ] **Step 1: 写失败的字段/loader 测试**

```python
def test_dictionary_entry_tracks_definition_source():
    entry = DictionaryEntry(
        "车", ("chē",), ("chē：车子。",),
        source="Unihan", source_license="Unicode License V3",
        definition_source="汉语拼音辞典",
        definition_source_version="2021",
        definition_source_license="MIT",
        definition_language="zh",
    )
    assert entry.definition_source == "汉语拼音辞典"
    assert entry.definition_language == "zh"
```

```python
def test_unihan_loader_reads_source_license(tmp_path):
    path = tmp_path / "dictionary.json.gz"
    write_data(
        path,
        meta={"source": "Unihan", "source_version": "18.0.0", "license": "Unicode License V3"},
    )
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.source_license == "Unicode License V3"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: FAIL，未知参数/字段不存在。

- [ ] **Step 3: 实现字段与 loader**

- 在 `DictionaryEntry` 加上述字段，默认值保持现有兼容性；`__post_init__` 只接受 `definition_language in {"zh","en"}`。
- `UnihanDictionary.__init__` 增加 `resource_name: str = "data/unihan.json.gz"`；`_read_bytes` 使用该资源名。
- `_load` 读取 `meta.get("license", "")`；传给 `_parse_entry`，设置 `source_license`。
- 对中文词典文件也使用同一 loader（通过 `resource_name="data/chinese_dictionary.json.gz"`），不新增运行时网络读取。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/core/dictionary.py src/mobian/infra/unihan.py tests/core/test_dictionary.py tests/infra/test_unihan.py
git commit -m "feat: track dictionary source metadata"
```

---

### Task 3: DictionaryRegistry 多源解析

**Files:**
- Modify: `src/mobian/core/dictionary.py`
- Test: `tests/core/test_dictionary.py`

**Interfaces:**
- Consumes: `AuthoritativeDictionary.lookup(char) -> DictionaryEntry | None`；Task 2 的来源字段。
- Produces:

```python
class DictionaryRegistry:
    def __init__(
        self,
        primary: AuthoritativeDictionary,
        secondaries: Sequence[AuthoritativeDictionary] = (),
    ) -> None: ...
    def lookup(self, char: str) -> DictionaryEntry | None: ...
```

- [ ] **Step 1: 写失败的 registry 测试**

```python
def test_registry_uses_unihan_readings_and_chinese_definitions():
    unihan = FakeDictionary(DictionaryEntry(
        "车", ("chē",), ("a vehicle",),
        source="Unihan", source_version="18.0.0",
        source_license="Unicode License V3",
    ))
    chinese = FakeDictionary(DictionaryEntry(
        "车", ("chē",), ("chē：车子。",),
        source="汉语拼音辞典", source_version="2021",
        source_license="MIT",
    ))
    entry = DictionaryRegistry(unihan, [chinese]).lookup("车")
    assert entry.readings == ("chē",)
    assert entry.definitions == ("chē：车子。",)
    assert entry.definition_source == "汉语拼音辞典"
    assert entry.definition_language == "zh"
    assert entry.source_license == "Unicode License V3"
```

再覆盖：

- 中文字典无释义 -> Unihan 英文释义，`definition_language == "en"`。
- 只有中文字典存在 -> 使用其读音和释义。
- 两源都无 -> `None`。
- 主源抛 `UnihanDataError` -> 仍能返回中文字典结果。
- 中文源抛错 -> 保留 Unihan 结果。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_dictionary.py -q`
Expected: FAIL，`DictionaryRegistry` 不存在。

- [ ] **Step 3: 实现 Registry**

- 对每个源分别调用 `lookup(char)`；捕获异常并记录 warning，不让单源失败中断。
- 有 primary：读音/笔画/结构用 primary；`secondary.definitions` 非空时替换 definitions 并填 `definition_source*`，语言 `"zh"`；否则保留 primary definitions，语言 `"en"`。
- 无 primary 但有 secondary：返回 secondary，填 `definition_source=secondary.source`，语言 `"zh"`。
- 都无：返回 `None`。
- 使用 `dataclasses.replace`，不修改源 entry。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/core/test_dictionary.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/core/dictionary.py tests/core/test_dictionary.py
git commit -m "feat: add multi-source dictionary registry"
```

---

### Task 4: 释义服务移除模型调用

**Files:**
- Modify: `src/mobian/core/errors.py`
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: `DictionaryRegistry` 和 `DictionaryEntry` 的来源字段。
- Produces: 字库命中返回 `LookupItem(source="local-dictionary", authoritative=entry, entry=<本地事实>)`；未命中返回 `LookupItem(error=LocalDictionaryMiss(...))`；`relookup*` 同样不调用模型。

- [ ] **Step 1: 写失败测试**

```python
def test_lookup_confirmed_dictionary_hit_is_local_and_skips_model():
    dictionary = FakeDictionary(jue_entry())
    client = FakeClient()
    client.explain_text = lambda *args: (_ for _ in ()).throw(AssertionError("model called"))
    item = LookupService(client, dictionary=dictionary).lookup_confirmed("㺷")
    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.authoritative is not None
    assert item.entry is not None
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["jade"]
```

```python
def test_lookup_confirmed_dictionary_miss_is_local_miss_without_model():
    client = FakeClient()
    client.lookup_text = lambda *args: (_ for _ in ()).throw(AssertionError("model called"))
    client.lookup_with_hint = lambda *args: (_ for _ in ()).throw(AssertionError("model called"))
    item = LookupService(client, dictionary=FakeDictionary(None)).lookup_confirmed("甲")
    assert not item.ok()
    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.error.message == "本地字库未收录"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q -k "dictionary_hit or dictionary_miss or relookup"`
Expected: FAIL，旧路径仍调用模型/未返回本地结果。

- [ ] **Step 3: 实现本地释义路径**

- 在 `core/errors.py` 增加 `LocalDictionaryMiss(UserFacingError)`，消息固定为 `"本地字库未收录"`。
- `lookup_confirmed` 字典命中：
  - 用现有 `_dictionary_only_entry` 生成 `entry`；
  - 返回 `source="local-dictionary"`、`authoritative=dictionary_entry`、`explanation=None`；
  - warning 保留 `_dictionary_char_warning` 和 `_reading_only_warning`，`READING_ONLY_WARNING` 改为“字库未提供释义”。
- 字典未命中：返回 `LookupItem(entry=None, error=LocalDictionaryMiss(), source_png=..., confirmed_char=char, warning=...)`，不调用 `_lookup_model`。
- `relookup_item` 同规则；`relookup` 命中返回 `_dictionary_only_entry(...).with_char(char)`，未命中抛 `LocalDictionaryMiss`。
- 删除/停止释义路径的 `_explain_authoritative` 和 `_lookup_model` 调用；模型客户端仍供识别阶段使用。
- 保留本地生词本优先、`source_png`、`confirmed_char`、多字 `lookup_confirmed` 行为。

- [ ] **Step 4: 替换旧模型解释测试**

删除或重写断言 `authoritative+model`、`model-unverified`、模型读音冲突、模型 hint 的释义测试；保留 `recognize_*`、`lookup_multi`、本地生词本测试。新增服务测试覆盖：

- 字库命中不调用 `explain_text`/`explain_with_hint`；
- 字库未命中不调用 `lookup_text`/`lookup_with_hint`；
- 模型客户端抛异常不影响本地结果；
- `relookup`/`relookup_item` 同样不调用模型；
- 多字每个本地候选都走本地字库结果。

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/core/errors.py src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "refactor: make dictionary explanations local-only"
```

---

### Task 5: 结果卡来源与本地保存

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- Consumes: `LookupItem.source="local-dictionary"`、`DictionaryEntry.definition_source/definition_language/definition_source_license`。
- Produces: 字库事实卡显示来源/版本/许可证；`edited_row()` 在无模型解释时用 `authoritative.definitions` 填充“现代义项”。

- [ ] **Step 1: 写失败 UI 测试**

```python
def test_local_dictionary_card_marks_chinese_definition_source(qtbot):
    item = LookupItem(
        entry=None, error=None, source_png=None, source="local-dictionary",
        confirmed_char="车",
        authoritative=DictionaryEntry(
            "车", ("chē",), ("chē：车子。",),
            source="Unihan", source_version="18.0.0",
            source_license="Unicode License V3",
            definition_source="汉语拼音辞典",
            definition_source_version="2021",
            definition_source_license="MIT",
            definition_language="zh",
        ),
    )
    panel = ResultPanel()
    panel.set_items([item])
    card = panel._cards[0]
    assert card.source_label is not None
    assert "本地字库" in card.source_label.text()
    assert "汉语拼音辞典" in card.fact_labels["字库释义"].text()
    assert "模型解释" not in card.explanation_label.text()
```

```python
def test_local_dictionary_row_keeps_definitions_when_saved(qtbot):
    item = LookupItem(
        entry=None, error=None, source_png=None, source="local-dictionary",
        confirmed_char="车",
        authoritative=DictionaryEntry(
            "车", ("chē",), ("chē：车子。",),
            source="Unihan", source_version="18.0.0",
            source_license="Unicode License V3",
            definition_source="汉语拼音辞典",
            definition_source_version="2021",
            definition_source_license="MIT",
            definition_language="zh",
        ),
    )
    panel = ResultPanel()
    panel.set_items([item])
    assert panel._cards[0].edited_row()["现代义项"] == "chē：车子。"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q -k "local_dictionary or save_local"`
Expected: FAIL，来源映射/保存行为缺失。

- [ ] **Step 3: 实现 UI 与保存**

- `ResultCard._SOURCE_TEXT` 增加 `"local-dictionary": "来源：本地字库"`。
- `_build_facts`：
  - 字库释义标签追加来源：`字库释义（汉语拼音辞典）` 或 `字库释义（Unihan，英文）`；
  - `来源/版本` 显示 primary source/version/license 和 definition source/version/license；
  - 没有模型解释时不显示模型解释占位，不显示 `authoritative+model` 分支。
- `edited_row()`：authoritative 且没有 `explanation_fields` 时，将 `authoritative.definitions` 用 `；` 填入“现代义项”，拼音用 authoritative.readings；保留更新时间逻辑。
- 失败卡识别 `LocalDictionaryMiss` 时显示“本地字库未收录”，保留重查/手动输入。

- [ ] **Step 4: 运行 UI 测试确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q`
Expected: PASS，更新旧模型解释 UI 断言。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py tests/ui/test_main_window.py
git commit -m "feat: show local dictionary sources and save facts"
```

---

### Task 6: App 接线、集成与门禁

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `README.md`
- Test: `tests/integration/test_end_to_end.py`
- Verify: full project

**Interfaces:**
- Consumes: `DictionaryRegistry`, `UnihanDictionary(resource_name=...)`, `LocalDictionaryMiss`.
- Produces: app 启动时加载 Unihan + 中文词典 registry；单源失败提示；字库-only 集成结果不触发释义模型。

- [ ] **Step 1: 写集成/启动测试**

- 用 fake client 记录 `explain_text`/`explain_with_hint`/`lookup_text`/`lookup_with_hint`，验证字库命中/未命中都不调用。
- 用 registry 注入 fake Unihan + fake 中文词典，验证结果字段来源和英文兜底。
- 验证单个源加载失败时另一源仍可用，且启动 warning 包含失败源。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/integration/test_end_to_end.py -q`
Expected: FAIL，app 尚未接 registry/旧路径仍调用模型。

- [ ] **Step 3: 实现接线**

`app.py`：

```python
unihan = UnihanDictionary()
chinese = UnihanDictionary(resource_name="data/chinese_dictionary.json.gz")
registry = DictionaryRegistry(unihan, [chinese])
# 分别 ensure_loaded，失败源进入 warnings，其他源继续
lookup_service = LookupService(..., dictionary=registry)
```

- `dictionary` 类型从单一 `UnihanDictionary` 改为 `DictionaryRegistry`。
- 启动 warning 包含失败的字库源名称；全部失败时仍显示本地字库不可用。
- MainWindow 的 `dictionary` 参数类型改为 `DictionaryRegistry | None`（或 `Any`）。
- 更新 README：数据来源、版本、MIT、字段策略、英文兜底、生成命令、模型边界（识别仍使用模型）。

- [ ] **Step 4: 全量门禁与打包**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

构建 exe，验证 `chinese_dictionary.json.gz` 和许可证被 `--collect-data mobian` 收集；运行字库-only smoke，确认 `explain_text`/`explain_with_hint` 未被调用。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/app.py README.md tests/integration/test_end_to_end.py
git commit -m "feat: wire local dictionary registry"
```

## Workflow follow-up

- 评审通过后归档 `add-local-dictionary-no-model-explanation`，确认主 specs 已更新。
- 识别阶段去模型化另立变更；本计划不修改 `_on_query` 门禁、`RecognitionWorker` 自动补充或多字 VLM 回退。
