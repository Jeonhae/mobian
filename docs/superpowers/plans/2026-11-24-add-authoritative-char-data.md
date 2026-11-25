# 权威字库校验 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 用离线 Unihan 数据提供生僻字读音和基本释义事实，模型只生成受约束的中文解释；冲突、模型失败和字库未收录都明确标注。

**Architecture:** 构建时把 Unihan.zip 转成压缩 JSON；运行时 `UnihanDictionary` 懒加载为内存索引；`LookupService` 按“本地生词本 -> 权威字库 -> 模型解释”编排；新增模型上下文提示词和读音校验；`ResultPanel` 显示四种来源。

**Tech Stack:** Python 3.10、PySide6、pytest、PyInstaller、Unicode Unihan、现有 OpenAI 兼容文本模型。

**Spec:** `docs/superpowers/specs/2026-11-24-add-authoritative-char-data-design.md`

## Global Constraints

- Windows 10/11；PySide6；Python 3.10。
- Unihan 数据必须离线打包，查询不依赖网络；Unicode License v3 声明必须保留。
- Unihan `kDefinition` 是英文；模型负责中文解释，模型失败时允许显示英文原文并明确标记。
- 本地生词本完整记录优先级最高，其次权威字库，最后才是模型解释。
- 字库读音/基本义是事实字段；模型读音只能是字库读音子集，冲突时以字库为准。
- 字库未收录时，模型结果必须标记“模型解释（未校验）”，不得标为权威字库。
- 不新增运行时网络依赖；不改变多字查询、候选识别和 TSV 格式。
- 所有测试先失败再实现；每个任务完成后运行对应测试并提交。

## Review Focus

1. 字库数据缺失/损坏时应用仍能启动，释义回退为未校验模型且 warning 可见。
2. 模型读音与字库冲突时，最终读音必须是字库读音，不能被模型覆盖。
3. 字库有记录但模型失败时，字库读音/英文原文仍展示，来源和重试入口正确。
4. 字库未命中和字库不可用不能显示“权威字库”来源。
5. 本地生词本仍高于字库和模型；`relookup` 与 `lookup_confirmed` 使用同一套校验。
6. 打包后的 exe 能通过 `importlib.resources` 找到 `unihan.json.gz`。

## File Structure

- `src/mobian/core/dictionary.py`：`DictionaryEntry`、`AuthoritativeDictionary`、读音合并纯函数。
- `src/mobian/infra/unihan.py`：Unihan JSON 加载器和按字查询。
- `src/mobian/data/unihan.json.gz`：构建产物，随包分发。
- `scripts/build_unihan_data.py`：Unihan.zip -> 压缩 JSON。
- `src/mobian/infra/llm_client.py`：受约束模型解释提示词。
- `src/mobian/services/lookup_service.py`：本地/字库/模型编排和来源。
- `src/mobian/ui/result_panel.py`：来源标签。
- `src/mobian/app.py`：构造并注入 `UnihanDictionary`。
- `tests/core/test_dictionary.py`、`tests/infra/test_unihan.py`、`tests/infra/test_unihan_data.py`、`tests/infra/test_llm_client.py`、`tests/services/test_lookup_service.py`、`tests/ui/test_result_panel.py`、`tests/integration/test_end_to_end.py`。
- `scripts/build.ps1`、`README.md`：数据收集和用户文档。

---

### Task 1: 字典契约与 Unihan 加载器

**Files:**
- Create: `src/mobian/core/dictionary.py`
- Create: `src/mobian/infra/unihan.py`
- Test: `tests/core/test_dictionary.py`
- Test: `tests/infra/test_unihan.py`

**Interfaces:**
- `DictionaryEntry(char: str, readings: tuple[str, ...], definitions: tuple[str, ...], total_strokes: int | None = None, radical_stroke: str | None = None, source: str = "Unihan", source_version: str = "")`
- `AuthoritativeDictionary.lookup(char: str) -> DictionaryEntry | None`
- `UnihanDictionary(data_path: Path | None = None)`
- `UnihanDataError(RuntimeError)`

- [x] **Step 1: 写失败测试**

```python
# tests/core/test_dictionary.py
from mobian.core.dictionary import DictionaryEntry


def test_dictionary_entry_is_frozen_and_keeps_facts():
    entry = DictionaryEntry(
        char="㺷",
        readings=("xù",),
        definitions=("(same as 珬) a kind of jade",),
        total_strokes=9,
        radical_stroke="96.4-6",
        source_version="test",
    )
    assert entry.readings == ("xù",)
    assert entry.source == "Unihan"


def test_dictionary_entry_rejects_multichar_without_silent_fix():
    import pytest
    with pytest.raises(ValueError):
        DictionaryEntry(char="甲乙", readings=("jiǎ",), definitions=("x",))
```

`DictionaryEntry.__post_init__` 要拒绝空/多字符 `char`、空读音、空定义和非 `None` 的非正数笔画。

```python
# tests/infra/test_unihan.py
import gzip
import json
from pathlib import Path

import pytest

from mobian.infra.unihan import UnihanDataError, UnihanDictionary


def write_data(path: Path, entries=None, meta=None):
    payload = {
        "meta": meta or {"source": "Unihan", "source_version": "test"},
        "entries": entries or {
            "㺷": {
                "char": "㺷",
                "readings": ["xù"],
                "definitions": ["(same as 珬) a kind of jade"],
                "total_strokes": 9,
                "radical_stroke": "96.4-6",
            }
        },
    }
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)


def test_lookup_returns_entry(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    entry = UnihanDictionary(data_path=path).lookup("㺷")
    assert entry is not None
    assert entry.readings == ("xù",)
    assert entry.source_version == "test"


def test_lookup_unknown_char_returns_none(tmp_path):
    path = tmp_path / "unihan.json.gz"
    write_data(path)
    assert UnihanDictionary(data_path=path).lookup("甲") is None


def test_missing_data_raises_unihan_data_error(tmp_path):
    with pytest.raises(UnihanDataError):
        UnihanDictionary(data_path=tmp_path / "missing.json.gz").lookup("㺷")
```

再加坏记录测试：entries 中一条多字符/空读音记录应被跳过，不影响好记录查询。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: FAIL，模块/类型不存在。

- [x] **Step 3: 实现**

`core/dictionary.py` 定义 frozen dataclass、`__post_init__` 校验和 Protocol。`infra/unihan.py`：

- `UnihanDictionary` 保存 `data_path`；首次 `lookup` 时懒加载。
- 默认路径通过 `importlib.resources.files("mobian").joinpath("data/unihan.json.gz").read_bytes()`。
- 解析 JSON 的 `meta`/`entries`；`meta.source_version` 填入每个 `DictionaryEntry`。
- 读取失败、JSON 解码失败、顶层结构错误抛 `UnihanDataError`。
- 单条记录不是单字符、readings/definitions 类型错误、空值时跳过并记录 warning。
- `lookup(char)` 对空/多字符返回 `None`，不做模型补全。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/core/dictionary.py src/mobian/infra/unihan.py tests/core/test_dictionary.py tests/infra/test_unihan.py
git commit -m "feat: load authoritative dictionary entries"
```

---

### Task 2: Unihan 数据生成与真实数据回归

**Files:**
- Create: `scripts/build_unihan_data.py`
- Create: `src/mobian/data/unihan.json.gz`
- Create: `src/mobian/data/README.md`
- Test: `tests/infra/test_unihan_data.py`

**Interfaces:**
- 脚本参数：`--input <Unihan.zip>`、`--output <json.gz>`、`--source-version <string>`、可选 `--source-url <url>`。
- 输出结构：Task 1 的 `meta`/`entries` JSON。
- 生成字段：`kMandarin` -> `readings`，`kDefinition` -> `definitions`，`kTotalStrokes` -> `total_strokes`，`kRSUnicode` -> `radical_stroke`。

- [x] **Step 1: 写失败测试**

用一个小型 fixture zip 验证构建脚本。测试通过 `subprocess.run` 运行脚本，避免依赖 `scripts` 是否是可导入包：

```python
# tests/infra/test_unihan_data.py
import gzip
import json
import subprocess
import sys
import zipfile
from pathlib import Path


def test_build_script_creates_expected_data(tmp_path):
    zip_path = tmp_path / "Unihan.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr(
            "Unihan_Readings.txt",
            "U+3EB7\tkMandarin\txù\nU+3EB7\tkDefinition\t(same as 珬) a kind of jade\n",
        )
        archive.writestr(
            "Unihan_IRGSources.txt",
            "U+3EB7\tkTotalStrokes\t9\nU+3EB7\tkRSUnicode\t96.4-6\n",
        )
    output = tmp_path / "unihan.json.gz"
    result = subprocess.run(
        [
            sys.executable,
            "scripts/build_unihan_data.py",
            "--input", str(zip_path),
            "--output", str(output),
            "--source-version", "test-version",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    with gzip.open(output, "rt", encoding="utf-8") as f:
        data = json.load(f)
    assert data["meta"]["source_version"] == "test-version"
    assert data["entries"]["㺷"]["readings"] == ["xù"]
```

再增加真实数据回归：

```python
def test_real_unihan_contains_jue_char():
    from mobian.infra.unihan import UnihanDictionary
    entry = UnihanDictionary().lookup("㺷")
    assert entry is not None
    assert "xù" in entry.readings
    assert any("jade" in definition.lower() for definition in entry.definitions)
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_unihan_data.py -q`
Expected: FAIL，脚本/数据文件不存在。

- [x] **Step 3: 实现**

编写脚本，解析 Unihan 两个文本文件的 `U+XXXX\tfield\tvalue` 行，按字符聚合；只保留需要的字段；输出 gzip JSON，meta 包含 `source`、`source_version`、`source_url`、`license`、`generated_at`。坏行跳过并报告 warning。

生成真实数据：

```powershell
# 从 Unicode 官方下载固定版本的 Unihan.zip；把实际 URL/版本写在 data/README
uv run python scripts/build_unihan_data.py --input Unihan.zip --output src/mobian/data/unihan.json.gz --source-version "<实际版本>" --source-url "<实际URL>"
```

在 `src/mobian/data/README.md` 记录：数据来源、Unicode 版本、下载 URL、Unicode License v3 文本/链接、生成命令和字段含义。提交 `unihan.json.gz`。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_unihan_data.py -q`
Expected: PASS，`㺷` 包含 `xù` 和 jade 定义。

- [x] **Step 5: 提交**

```bash
git add scripts/build_unihan_data.py src/mobian/data tests/infra/test_unihan_data.py
git commit -m "feat: bundle Unihan authoritative data"
```

---

### Task 3: 受约束模型提示词与读音合并

**Files:**
- Modify: `src/mobian/infra/llm_client.py`
- Modify: `src/mobian/core/dictionary.py`
- Test: `tests/infra/test_llm_client.py`
- Test: `tests/core/test_dictionary.py`

**Interfaces:**
- `LLMClient.explain_text(char: str, facts: str) -> str`
- `merge_dictionary_explanation(entry: DictionaryEntry, explanation: RareCharEntry) -> tuple[RareCharEntry, str | None, bool]`
- 合并结果保留字库每个读音；模型读音不在字库集合中的丢弃；返回 warning 和 `used_model` 标志。

- [x] **Step 1: 写失败测试**

在 `tests/infra/test_llm_client.py` 用 MockTransport 捕获请求：

```python
def test_explain_text_sends_dictionary_facts_and_constraints():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert make_client(handler).explain_text("㺷", "读音：xù\n定义：jade") == "{}"
    text = json.dumps(seen["body"], ensure_ascii=False)
    assert "㺷" in text
    assert "xù" in text
    assert "不得新增" in text or "不能新增" in text
```

在 `tests/core/test_dictionary.py`：

```python
def test_merge_keeps_dictionary_reading_on_conflict():
    entry = DictionaryEntry(
        char="㺷",
        readings=("xù",),
        definitions=("(same as 珬) a kind of jade",),
        source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷",
        readings=[Reading("yù", meanings=["犬名"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert [r.pinyin for r in merged.readings] == ["xù"]
    assert warning
    assert used_model is False
    assert "jade" in merged.readings[0].meanings[0]


def test_merge_keeps_model_meanings_when_reading_matches():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",),
        definitions=("jade",), source_version="test",
    )
    explanation = RareCharEntry(
        char="㺷", readings=[Reading("xù", meanings=["同珬，玉名"])],
        updated_at="t",
    )
    merged, warning, used_model = merge_dictionary_explanation(entry, explanation)
    assert merged.readings[0].meanings == ["同珬，玉名"]
    assert warning is None
    assert used_model is True
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_llm_client.py tests/core/test_dictionary.py -q`
Expected: FAIL，`explain_text`/`merge_dictionary_explanation` 不存在。

- [x] **Step 3: 实现**

`llm_client.py` 增加 `DICTIONARY_SYSTEM_PROMPT` 和 `explain_text`；消息中传入 `char` 与 `facts`，明确“只能依据字库事实解释，不得新增或改写读音”。继续调用 `_post(..., text_only=True)`。

`core/dictionary.py`：

- 规范化读音时仅做 `strip()`；不做模糊声调/拼音猜测。
- 遍历字库读音，查找模型同读音；有匹配时使用模型 homophones/meanings，否则使用字库 definitions。
- 丢弃不在字库集合中的模型读音；有丢弃时 warning 包含“模型读音与字库不一致”。
- 最终 char 固定为字库 char；没有匹配模型内容时仍返回字库事实。
- examples/variants/proper_name 可保留模型值作为解释性内容；不得改变字库读音/定义。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_llm_client.py tests/core/test_dictionary.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/infra/llm_client.py src/mobian/core/dictionary.py tests/infra/test_llm_client.py tests/core/test_dictionary.py
git commit -m "feat: constrain model explanations to dictionary facts"
```

---

### Task 4: LookupService 字库编排与来源

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `LookupService(..., dictionary: AuthoritativeDictionary | None = None)`
- `LookupItem.source`: `local`、`authoritative+model`、`authoritative`、`model-unverified`
- `lookup_confirmed` 和 `relookup` 共用字库/模型校验。

- [x] **Step 1: 写失败测试**

使用 fake dictionary 和 fake client：

```python
class FakeDictionary:
    def __init__(self, entry=None, error=None):
        self.entry = entry
        self.error = error
        self.calls = []

    def lookup(self, char):
        self.calls.append(char)
        if self.error:
            raise self.error
        return self.entry


def test_lookup_confirmed_uses_authoritative_facts_and_explanation():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",),
        source_version="test",
    )
    dictionary = FakeDictionary(entry)
    client = FakeClient()
    client.explain_text = lambda char, facts: (
        '{"char":"㺷","readings":[{"pinyin":"xù","homophones":[],'
        '"meanings":["同珬，玉名"]}],"classical_examples":[],'
        '"variants":[],"proper_name_reading":""}'
    )
    service = LookupService(client, dictionary=dictionary)
    item = service.lookup_confirmed("㺷")
    assert item.source == "authoritative+model"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["同珬，玉名"]


def test_lookup_confirmed_drops_model_reading_conflict():
    entry = DictionaryEntry(
        char="㺷", readings=("xù",), definitions=("jade",),
        source_version="test",
    )
    client = FakeClient()
    client.explain_text = lambda char, facts: (
        '{"char":"㺷","readings":[{"pinyin":"yù","homophones":[],'
        '"meanings":["犬名"]}],"classical_examples":[],'
        '"variants":[],"proper_name_reading":""}'
    )
    item = LookupService(client, dictionary=FakeDictionary(entry)).lookup_confirmed("㺷")
    assert item.source == "authoritative"
    assert item.entry.readings[0].pinyin == "xù"
    assert item.warning
```

追加测试：

- 本地完整记录命中：不调用 dictionary/model。
- 字库未命中：source=`model-unverified`。
- 字库有记录但模型抛 `UserFacingError`：source=`authoritative`，保留字库 facts，warning。
- 字典 lookup 抛 `UnihanDataError`：source=`model-unverified`，warning。
- `relookup("㺷")` 最终 char 为 `㺷`，读音 `xù`。

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL，dictionary 参数/source 不存在。

- [x] **Step 3: 实现**

在 `LookupService.__init__` 保存 `dictionary`。新增辅助：

```python
def _lookup_authoritative(self, char) -> DictionaryEntry | None: ...
def _explain_authoritative(self, char, entry) -> tuple[RareCharEntry, str | None, bool]: ...
```

`lookup_confirmed` 顺序：

1. 本地 TSV 完整记录直接返回 `source="local"`。
2. 字典命中：调用 `explain_text` + `merge_dictionary_explanation`；`used_model=True` 时 `authoritative+model`，否则 `authoritative`。
3. 字典未命中/不可用：现有模型路径，`source="model-unverified"`。
4. 模型失败且无字典：保留现有错误项。

`relookup` 复用同样的字典/模型逻辑，但最终 char 使用用户传入的 `char`；如果字典 char 不同，记录 warning 并保留用户修正字。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: prefer authoritative dictionary facts"
```

---

### Task 5: 应用注入与来源 UI

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/test_app.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- `app.main` 构造 `UnihanDictionary`；失败时传 `None` 并记录 warning。
- `ResultCard._SOURCE_TEXT` 映射四种来源。

- [x] **Step 1: 写失败测试**

`tests/test_app.py` 更新 fake `FakeLookupService` 接受 `dictionary`，断言注入同一个对象；增加 `UnihanDictionary` 抛 `UnihanDataError` 时 `dictionary is None` 且 app 仍返回 0。

`tests/ui/test_result_panel.py`：

```python
def test_result_panel_labels_authoritative_sources(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative+model",
    )
    panel.set_items([item])
    assert "权威字库 + 模型解释" in panel._cards[0].source_label.text()


def test_result_panel_labels_unverified_model(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="model-unverified",
    )
    panel.set_items([item])
    assert "模型解释（未校验）" in panel._cards[0].source_label.text()
```

- [x] **Step 2: 运行确认失败**

Run: `uv run pytest tests/test_app.py tests/ui/test_result_panel.py -q`
Expected: FAIL，dictionary 注入/来源文案不存在。

- [x] **Step 3: 实现**

`app.main`：

```python
try:
    dictionary = UnihanDictionary()
except UnihanDataError:
    dictionary = None
```

把 `dictionary=...` 传给 `LookupService`；字典不可用时在状态栏提示“权威字库不可用，模型解释未校验”。

`ResultPanel._SOURCE_TEXT` 增加四个值；未知来源继续回退为 `来源：{source}`。不在来源文案中写模型置信度。

- [x] **Step 4: 运行确认通过**

Run: `uv run pytest tests/test_app.py tests/ui/test_result_panel.py -q`
Expected: PASS。

- [x] **Step 5: 提交**

```bash
git add src/mobian/app.py src/mobian/ui/result_panel.py tests/test_app.py tests/ui/test_result_panel.py
git commit -m "feat: show authoritative dictionary sources"
```

---

### Task 6: 集成、打包、文档与完整门禁

**Files:**
- Modify: `tests/integration/test_end_to_end.py`
- Modify: `scripts/build.ps1`
- Modify: `README.md`
- Verify: full project

**Interfaces:**
- 不新增生产接口；验证 Task 1–5 的组合行为和数据打包。

- [x] **Step 1: 增加 㺷 集成测试**

使用真实 `UnihanDictionary()` + fake model：

```python
def test_jue_keeps_authoritative_reading_when_model_hallucinates():
    class HallucinatingClient:
        def explain_text(self, char, facts):
            return (
                '{"char":"㺷","readings":[{"pinyin":"yù","homophones":[],'
                '"meanings":["犬名"]}],"classical_examples":[],'
                '"variants":[],"proper_name_reading":""}'
            )

    service = LookupService(
        HallucinatingClient(),
        prepare=lambda p: p,
        dictionary=UnihanDictionary(),
    )
    item = service.lookup_confirmed("㺷")
    assert item.ok()
    assert item.entry.readings[0].pinyin == "xù"
    assert item.source == "authoritative"
    assert item.warning
    assert any("jade" in meaning.lower() for meaning in item.entry.readings[0].meanings)
```

- [x] **Step 2: 更新打包脚本和 README**

`scripts/build.ps1` 的 PyInstaller 命令增加 `--collect-data mobian`。README 说明：

- Unihan 来源、版本、许可证
- 本地生词本、权威字库、模型解释的优先级
- 模型失败时显示英文原文并标记“权威字库（未采用模型解释）”
- 字库未收录时“模型解释（未校验）”
- `build_unihan_data.py` 的更新方式
- 数据不保证中文释义是权威原文，中文表达由模型整理

- [x] **Step 3: 完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过，mypy 输出 `Success: no issues found`。

- [x] **Step 4: 构建并 smoke exe**

Run: `powershell -ExecutionPolicy Bypass -File scripts/build.ps1`

启动 `dist/mobian/mobian.exe`，查询 `㺷`：

- 结果读音必须是 `xù`
- 来源必须是“权威字库 + 模型解释”或“权威字库（未采用模型解释）”
- 模型失败时仍能看到字库英文定义
- 记录实际结果

- [x] **Step 5: 提交**

```bash
git add tests/integration/test_end_to_end.py scripts/build.ps1 README.md
git commit -m "docs: document authoritative character data"
```

## Workflow follow-up

- 评审通过后归档 `add-authoritative-char-data`，确认主 specs 包含离线权威数据和未校验模型解释要求。
