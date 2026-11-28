# Add Word Lookup Card Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在多字模式顶部增加只读词语卡，用当前分组选中字组成完整词并查询本地词语库。

**Architecture:** 构建阶段把 `mapull/chinese-dictionary` 的 `word.json` 精简压缩为本地词库；运行时延迟加载并做完整词精确查询。`MainWindow` 维护当前每组选中字和独立的 word generation，`ResultPanel` 顶部显示词语卡，现有逐字卡保持不变。

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy, PyInstaller

---

## File Structure

```text
Create:
  scripts/build_word_dictionary_data.py
  src/mobian/infra/word_dictionary.py
  tests/scripts/test_build_word_dictionary_data.py
  tests/infra/test_word_dictionary.py

Modify:
  src/mobian/app.py                  # 注入 WordDictionary/MainWindow
  src/mobian/ui/worker.py            # WordLookupWorker
  src/mobian/ui/result_panel.py      # WordResultCard、词语状态
  src/mobian/ui/main_window.py       # 组词、时序、stale
  tests/ui/test_result_panel.py
  tests/ui/test_main_window.py
  tests/integration/test_end_to_end.py
  README.md
  src/mobian/data/README.md
  pyproject.toml                     # 仅在需要打包数据时
```

## Task 1: 构建词语数据

**Files:**
- Create: `scripts/build_word_dictionary_data.py`
- Create: `tests/scripts/test_build_word_dictionary_data.py`
- Modify: `src/mobian/data/README.md`

- [ ] **Step 1: Write the failing build test**

Create `tests/scripts/test_build_word_dictionary_data.py`:

```python
import gzip
import json
from pathlib import Path

from scripts.build_word_dictionary_data import build


def test_build_filters_deduplicates_and_writes_meta(tmp_path: Path):
    source = tmp_path / "word.json"
    source.write_text(
        json.dumps(
            [
                {"word": "动脉", "pinyin": "dòng mài", "explanation": "血管。"},
                {"word": "动脉", "pinyin": "dòng mài", "explanation": "重复。"},
                {"word": "阿", "pinyin": "ā", "explanation": "不宜单独收录。"},
                {"word": "阿Q", "pinyin": "ā Q", "explanation": ""},
                {"word": "一帆风顺", "pinyin": "yī fán fēng shùn", "explanation": "顺利。"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    output = tmp_path / "word_dictionary.json.gz"

    build(
        source,
        output,
        source_version="2021",
        source_url="https://github.com/mapull/chinese-dictionary",
    )

    payload = json.loads(gzip.decompress(output.read_bytes()).decode("utf-8"))
    assert payload["meta"]["license"] == "MIT"
    assert payload["meta"]["source"] == "汉语拼音辞典"
    assert payload["entries"] == {
        "动脉": {
            "word": "动脉",
            "pinyin": "dòng mài",
            "definitions": ["血管。"],
        },
        "一帆风顺": {
            "word": "一帆风顺",
            "pinyin": "yī fán fēng shùn",
            "definitions": ["顺利。"],
        },
    }
```

- [ ] **Step 2: Run the test and confirm failure**

Run:

```powershell
uv run pytest tests/scripts/test_build_word_dictionary_data.py -q
```

Expected: FAIL because `scripts.build_word_dictionary_data` does not exist.

- [ ] **Step 3: Write the build script**

Create `scripts/build_word_dictionary_data.py`:

```python
import argparse
import gzip
import json
import logging
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("mobian.build_word_dictionary")
SOURCE_NAME = "汉语拼音辞典"
SOURCE_LICENSE = "MIT"
SOURCE_LICENSE_URL = (
    "https://github.com/mapull/chinese-dictionary/blob/main/LICENSE"
)


def _read_records(path: Path) -> list[Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("word.json 顶层必须是数组")
    return data


def _record_value(record: dict[str, Any], key: str) -> str | None:
    value = record.get(key)
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def build(
    input_path: Path,
    output_path: Path,
    *,
    source_version: str,
    source_url: str,
) -> None:
    entries: dict[str, dict[str, object]] = {}
    for record in _read_records(input_path):
        if not isinstance(record, dict):
            continue
        word = _record_value(record, "word")
        pinyin = _record_value(record, "pinyin")
        explanation = _record_value(record, "explanation")
        if word is None or len(word) < 2 or pinyin is None or explanation is None:
            continue
        entries[word] = {
            "word": word,
            "pinyin": pinyin,
            "definitions": [explanation],
        }

    payload = {
        "meta": {
            "source": SOURCE_NAME,
            "source_version": source_version,
            "source_url": source_url,
            "license": SOURCE_LICENSE,
            "license_url": SOURCE_LICENSE_URL,
        },
        "entries": entries,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(
        gzip.compress(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
                "utf-8"
            )
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build mobian word dictionary data")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source-version", default="2021")
    parser.add_argument(
        "--source-url",
        default="https://github.com/mapull/chinese-dictionary",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    build(
        args.input,
        args.output,
        source_version=args.source_version,
        source_url=args.source_url,
    )
    LOGGER.info("built %s", args.output)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the build test**

Run:

```powershell
uv run pytest tests/scripts/test_build_word_dictionary_data.py -q
```

Expected: PASS.

- [ ] **Step 5: Document the data source**

In `src/mobian/data/README.md`, add a section documenting:

```text
source: mapull/chinese-dictionary word/word.json
license: MIT
input field: word, pinyin, explanation
output: src/mobian/data/word_dictionary.json.gz
notes: word.json already includes idiom entries; do not import idiom.json separately
build command:
uv run --no-sync python scripts/build_word_dictionary_data.py \
  --input C:\path\to\word.json \
  --output src/mobian/data/word_dictionary.json.gz \
  --source-version 2021 \
  --source-url https://github.com/mapull/chinese-dictionary
```

Also copy the repository LICENSE to `src/mobian/data/LICENSE-chinese-dictionary.txt` if it is not already present.

- [ ] **Step 6: Build the real compressed word data**

Using a local `mapull/chinese-dictionary` checkout:

```powershell
uv run --no-sync python scripts/build_word_dictionary_data.py `
  --input "C:\path\to\chinese-dictionary\word\word.json" `
  --output "src/mobian/data/word_dictionary.json.gz" `
  --source-version "2021" `
  --source-url "https://github.com/mapull/chinese-dictionary"
```

Verify the output is valid gzip/JSON, contains at least `动脉` and `一帆风顺`, and record its size. Do not commit the 63.8 MB raw `word.json`.

- [ ] **Step 7: Commit**

```powershell
git add scripts/build_word_dictionary_data.py tests/scripts/test_build_word_dictionary_data.py src/mobian/data/README.md src/mobian/data/word_dictionary.json.gz
git commit -m "feat: build local word dictionary data"
```

## Task 2: Word Data Loader and Exact Lookup

**Files:**
- Create: `src/mobian/infra/word_dictionary.py`
- Test: `tests/infra/test_word_dictionary.py`

- [ ] **Step 1: Write failing loader tests**

Create `tests/infra/test_word_dictionary.py`:

```python
import gzip
import json
from pathlib import Path

import pytest

from mobian.infra.word_dictionary import WordDataError, WordDictionary, WordEntry


def write_data(path: Path, entries: dict[str, dict[str, object]]) -> None:
    payload = {
        "meta": {
            "source": "汉语拼音辞典",
            "source_version": "2021",
            "source_url": "https://example.test",
            "license": "MIT",
            "license_url": "https://example.test/license",
        },
        "entries": entries,
    }
    path.write_bytes(
        gzip.compress(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    )


def test_lookup_exact_word(tmp_path: Path):
    path = tmp_path / "word.json.gz"
    write_data(
        path,
        {"动脉": {"word": "动脉", "pinyin": "dòng mài", "definitions": ["血管。"]}},
    )
    dictionary = WordDictionary(data_path=path)
    entry = dictionary.lookup("动脉")
    assert entry == WordEntry(
        word="动脉",
        pinyin="dòng mài",
        definitions=("血管。",),
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def test_lookup_missing_word_returns_none(tmp_path: Path):
    path = tmp_path / "word.json.gz"
    write_data(path, {})
    assert WordDictionary(data_path=path).lookup("不存在") is None


def test_missing_data_raises_word_data_error(tmp_path: Path):
    with pytest.raises(WordDataError):
        WordDictionary(data_path=tmp_path / "missing.json.gz").lookup("动脉")


def test_corrupt_data_raises_word_data_error(tmp_path: Path):
    path = tmp_path / "word.json.gz"
    path.write_bytes(b"not gzip")
    with pytest.raises(WordDataError):
        WordDictionary(data_path=path).lookup("动脉")
```

- [ ] **Step 2: Run tests and confirm failure**

Run:

```powershell
uv run pytest tests/infra/test_word_dictionary.py -q
```

Expected: FAIL because the module does not exist.

- [ ] **Step 3: Implement the loader**

Create `src/mobian/infra/word_dictionary.py`:

```python
import gzip
import json
import zlib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


class WordDataError(RuntimeError):
    pass


@dataclass(frozen=True)
class WordEntry:
    word: str
    pinyin: str
    definitions: tuple[str, ...]
    source: str
    source_version: str
    source_license: str


class WordDictionary:
    def __init__(
        self,
        data_path: Path | None = None,
        resource_name: str = "data/word_dictionary.json.gz",
    ) -> None:
        self._data_path = data_path
        self._resource_name = resource_name
        self._entries: dict[str, WordEntry] | None = None

    def lookup(self, word: str) -> WordEntry | None:
        if not isinstance(word, str) or len(word) < 2:
            return None
        return self._ensure_loaded().get(word)

    def _ensure_loaded(self) -> dict[str, WordEntry]:
        if self._entries is None:
            self._entries = self._load()
        return self._entries

    def _read_bytes(self) -> bytes:
        if self._data_path is not None:
            try:
                return self._data_path.read_bytes()
            except OSError as exc:
                raise WordDataError("无法读取本地词语数据") from exc
        try:
            resource = resources.files("mobian").joinpath(self._resource_name)
            return resource.read_bytes()
        except (OSError, ModuleNotFoundError) as exc:
            raise WordDataError("无法读取内置词语数据") from exc

    def _load(self) -> dict[str, WordEntry]:
        try:
            payload = json.loads(
                gzip.decompress(self._read_bytes()).decode("utf-8")
            )
        except (
            OSError,
            EOFError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            zlib.error,
        ) as exc:
            raise WordDataError("词语数据无法解析") from exc
        if not isinstance(payload, dict):
            raise WordDataError("词语数据顶层必须是对象")
        meta = payload.get("meta")
        entries_data = payload.get("entries")
        if not isinstance(meta, dict) or not isinstance(entries_data, dict):
            raise WordDataError("词语数据缺少有效的 meta 或 entries")
        source = str(meta.get("source", "汉语拼音辞典"))
        version = str(meta.get("source_version", ""))
        license_name = str(meta.get("license", ""))
        entries: dict[str, WordEntry] = {}
        for key, record in entries_data.items():
            if not isinstance(key, str) or len(key) < 2:
                continue
            if not isinstance(record, dict):
                continue
            word = record.get("word")
            pinyin = record.get("pinyin")
            definitions = record.get("definitions")
            if (
                not isinstance(word, str)
                or word != key
                or not isinstance(pinyin, str)
                or not pinyin.strip()
                or not isinstance(definitions, list)
                or not all(isinstance(item, str) and item.strip() for item in definitions)
                or not definitions
            ):
                continue
            entries[key] = WordEntry(
                word=word,
                pinyin=pinyin,
                definitions=tuple(definitions),
                source=source,
                source_version=version,
                source_license=license_name,
            )
        return entries
```

- [ ] **Step 4: Run loader tests**

Run:

```powershell
uv run pytest tests/infra/test_word_dictionary.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/infra/word_dictionary.py tests/infra/test_word_dictionary.py
git commit -m "feat: add local word dictionary lookup"
```

## Task 3: Word Card UI

**Files:**
- Modify: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

- [ ] **Step 1: Write failing WordResultCard tests**

Add to `tests/ui/test_result_panel.py`:

```python
def test_word_card_is_above_group_cards_and_read_only(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry(
            word="动脉",
            pinyin="dòng mài",
            definitions=("血管。", "比喻重要的交通干线。"),
            source="汉语拼音辞典",
            source_version="2021",
            source_license="MIT",
        )
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )
    assert panel.word_card is not None
    assert panel.word_card.word_label.text() == "动脉"
    assert panel.word_card.pinyin_label.text() == "dòng mài"
    assert "比喻重要的交通干线。" in panel.word_card.definition_label.text()
    assert panel.word_card.favorite_button is None
    assert panel._layout.indexOf(panel.word_card) < panel._layout.indexOf(panel._scroll)


def test_word_card_states(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_status(WordStatus.WAITING)
    assert panel.word_card.text() == "等待组字"
    panel.set_word_status(WordStatus.PENDING)
    assert panel.word_card.text() == "更新中"
    panel.set_word_status(WordStatus.NOT_FOUND)
    assert panel.word_card.text() == "词语未收录"
    panel.set_word_status(WordStatus.ERROR)
    assert panel.word_card.text() == "词语查询失败"
```

- [ ] **Step 2: Run tests and confirm failure**

Run:

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: FAIL because `WordStatus`, `set_word_result`, `word_card` do not exist.

- [ ] **Step 3: Implement word card state and widget**

In `src/mobian/ui/result_panel.py`, add:

```python
class WordStatus(Enum):
    WAITING = "waiting"
    PENDING = "pending"
    READY = "ready"
    NOT_FOUND = "not_found"
    ERROR = "error"


WORD_STATUS_TEXT = {
    WordStatus.WAITING: "等待组字",
    WordStatus.PENDING: "更新中",
    WordStatus.NOT_FOUND: "词语未收录",
    WordStatus.ERROR: "词语查询失败",
}


class WordResultCard(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("词语", parent)
        self.word_label = QLabel()
        self.pinyin_label = QLabel()
        self.definition_label = QLabel()
        self.definition_label.setWordWrap(True)
        self.source_label = QLabel()
        self.favorite_button = None
        layout = QVBoxLayout(self)
        layout.addWidget(self.word_label)
        layout.addWidget(self.pinyin_label)
        layout.addWidget(self.definition_label)
        layout.addWidget(self.source_label)

    def text(self) -> str:
        for label in (self.word_label, self.pinyin_label, self.definition_label):
            if label.text():
                return label.text()
        return ""

    def show_entry(self, entry: WordEntry) -> None:
        self.word_label.setText(entry.word)
        self.pinyin_label.setText(entry.pinyin)
        self.definition_label.setText("；".join(entry.definitions))
        self.source_label.setText(
            f"来源：{entry.source} {entry.source_version}（{entry.source_license}）"
        )

    def show_status(self, status: WordStatus) -> None:
        text = WORD_STATUS_TEXT[status]
        self.word_label.setText(text)
        self.pinyin_label.clear()
        self.definition_label.clear()
        self.source_label.clear()
```

Import `WordEntry` from `mobian.infra.word_dictionary`.

Modify `ResultPanel.__init__`:

```python
        self.word_card = WordResultCard(self)
        self.word_card.setVisible(False)
        self._layout.addWidget(self.word_card)
        self._layout.addWidget(self._scroll)
```

Add methods:

```python
    def set_word_status(self, status: WordStatus) -> None:
        self.word_card.setVisible(True)
        self.word_card.show_status(status)

    def set_word_result(self, entry: WordEntry) -> None:
        self.word_card.setVisible(True)
        self.word_card.show_entry(entry)

    def clear_word(self) -> None:
        self.word_card.setVisible(False)
```

- [ ] **Step 4: Run UI tests**

Run:

```powershell
uv run pytest tests/ui/test_result_panel.py -q
```

Expected: PASS. Fix card order/labels if the existing ResultPanel layout differs.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: add read-only word result card"
```

## Task 4: MainWindow 组词与 Stale 保护

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

- [ ] **Step 1: Write failing MainWindow tests**

Add this helper and tests to `tests/ui/test_main_window.py`:

```python
class FakeWordDictionary:
    def __init__(self, entries=None):
        self.entries = dict(entries or {})
        self.calls = []

    def lookup(self, word):
        self.calls.append(word)
        return self.entries.get(word)


def make_word_entry(word, pinyin="p", meaning="释义"):
    from mobian.infra.word_dictionary import WordEntry

    return WordEntry(
        word=word,
        pinyin=pinyin,
        definitions=(meaning,),
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def show_multi_groups(window, groups):
    class Worker:
        pass

    worker = Worker()
    window._recognition_worker = worker
    window._query_mode = RecognitionMode.MULTI
    window._on_groups_ready(worker, window._query_token, groups)


def test_multi_groups_show_word_card_for_current_chars(qtbot):
    dictionary = FakeWordDictionary({"动脉": make_word_entry("动脉", "dòng mài")})
    window = MainWindow(
        FakeSettings(), FakeGroupService(), FakeNotebook(),
        word_dictionary=dictionary,
    )
    qtbot.addWidget(window)
    window.show()
    show_multi_groups(
        window,
        [
            GroupCandidates(RecognitionGroup((), b"one"), (Candidate("动", 1.0),)),
            GroupCandidates(RecognitionGroup((), b"two"), (Candidate("脉", 1.0),)),
        ],
    )
    qtbot.waitUntil(
        lambda: window.result_panel.word_card.word_label.text() == "动脉",
        timeout=2000,
    )
    assert dictionary.calls == ["动脉"]
    assert not window.result_panel.word_card.isHidden()
    assert window.result_panel.word_card.favorite_button is None


def test_empty_group_shows_waiting_word_card(qtbot):
    window = MainWindow(
        FakeSettings(), FakeGroupService(), FakeNotebook(),
        word_dictionary=FakeWordDictionary(),
    )
    qtbot.addWidget(window)
    window.show()
    show_multi_groups(
        window,
        [
            GroupCandidates(RecognitionGroup((), b"one"), (Candidate("动", 1.0),)),
            GroupCandidates(RecognitionGroup((), b"two"), ()),
        ],
    )
    assert window.result_panel.word_card.text() == "等待组字"
    assert window._word_worker is None


def test_word_not_found_keeps_group_results(qtbot):
    window = MainWindow(
        FakeSettings(), FakeGroupService(), FakeNotebook(),
        word_dictionary=FakeWordDictionary(),
    )
    qtbot.addWidget(window)
    window.show()
    show_multi_groups(
        window,
        [
            GroupCandidates(RecognitionGroup((), b"one"), (Candidate("动", 1.0),)),
            GroupCandidates(RecognitionGroup((), b"two"), (Candidate("脉", 1.0),)),
        ],
    )
    qtbot.waitUntil(
        lambda: window.result_panel.word_card.text() == "词语未收录",
        timeout=2000,
    )
    assert len(window.result_panel._cards) == 2
```

Add a separate stale test by calling `window._on_word_result(old_generation, make_word_entry("旧词"))` after changing a group, and assert the card is not replaced. Use `window._word_generation` to obtain the current generation and pass `generation - 1`.

- [ ] **Step 2: Run tests and confirm failure**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: FAIL because MainWindow has no word behavior.

- [ ] **Step 3: Add WordLookupWorker**

In `src/mobian/ui/worker.py`, add a worker following the existing worker pattern:

```python
class WordLookupWorker(QObject):
    resultReady = Signal(int, object)
    failed = Signal(int, object)
    finished = Signal()

    def __init__(
        self,
        dictionary: WordDictionary,
        generation: int,
        word: str,
    ) -> None:
        super().__init__()
        self.dictionary = dictionary
        self.generation = generation
        self.word = word

    def _run(self) -> None:
        try:
            entry = self.dictionary.lookup(self.word)
        except Exception as exc:
            self.failed.emit(self.generation, map_exception(exc))
        else:
            self.resultReady.emit(self.generation, entry)
        finally:
            self.finished.emit()
```

Use the same start/cancel/wait scaffold as the existing workers.

- [ ] **Step 4: Wire MainWindow**

Add `word_dictionary: WordDictionary | None = None` to the constructor. Initialize:

```python
self.word_dictionary = word_dictionary
self._word_generation = 0
self._word_worker: WordLookupWorker | None = None
self._current_chars: list[str | None] = []
```

When groups are ready, set `_current_chars` from each group's first candidate or `None`, then call `_refresh_word()`. On group selection/manual input, update `_current_chars[index]` and call `_refresh_word()`.

Implement:

```python
def _refresh_word(self) -> None:
    if self._query_mode != RecognitionMode.MULTI:
        self.result_panel.clear_word()
        return
    if len(self._current_chars) < 2 or any(char is None for char in self._current_chars):
        self.result_panel.set_word_status(WordStatus.WAITING)
        return
    word = "".join(char for char in self._current_chars if char is not None)
    self._word_generation += 1
    generation = self._word_generation
    self.result_panel.set_word_status(WordStatus.PENDING)
    if self.word_dictionary is None:
        self.result_panel.set_word_status(WordStatus.ERROR)
        return
    if self._word_worker is not None:
        self._word_worker.cancel()
    worker = WordLookupWorker(self.word_dictionary, generation, word)
    worker.resultReady.connect(self._on_word_result)
    worker.failed.connect(self._on_word_failed)
    worker.finished.connect(self._on_word_finished)
    self._word_worker = worker
    worker.start()

def _on_word_result(self, generation: int, entry: WordEntry | None) -> None:
    if generation != self._word_generation:
        return
    if entry is None:
        self.result_panel.set_word_status(WordStatus.NOT_FOUND)
    else:
        self.result_panel.set_word_result(entry)

def _on_word_failed(self, generation: int, error: object) -> None:
    if generation != self._word_generation:
        return
    self.result_panel.set_word_status(WordStatus.ERROR)
```

Cancel the word worker in `_cancel_workers`, `closeEvent`, and clear paths. Do not alter `_group_generations`.

- [ ] **Step 5: Run focused MainWindow tests**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/ui/worker.py src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: add multi-character word lookup"
```

## Task 5: App Injection, Integration, Docs, and Gates

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `tests/integration/test_end_to_end.py`
- Modify: `README.md`
- Modify: `scripts/build.ps1` / packaging data collection if required

- [ ] **Step 1: Inject WordDictionary**

In `app.py` construct:

```python
word_dictionary = WordDictionary()
```

Pass it to `MainWindow`. If loading is lazy, do not call `ensure_loaded()` at startup. If the resource is missing, the word card shows `ERROR`; recognition and per-character lookup must still start.

Add an app test using a fake `WordDictionary` to prove injection and that startup does not load word data eagerly.

- [ ] **Step 2: Add integration coverage**

In `tests/integration/test_end_to_end.py`, use a temporary word data file and a fake/real `WordDictionary` to verify:

```text
two groups -> word card with word/pinyin/definitions
word missing -> NOT_FOUND + both group cards
change group -> word changes, old result ignored
```

- [ ] **Step 3: Update README and data docs**

Document:

```text
多字模式新增置顶词语卡
词语由当前逐字选择拼接
完整词精确匹配，不自动拆词
词语未收录时保留逐字结果
词语卡只读，不收藏、不写入 TSV
词语数据来源 mapull/chinese-dictionary word.json, MIT
```

- [ ] **Step 4: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all pass.

- [ ] **Step 5: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Run the exe with a temporary APPDATA and verify it starts. If the packaged word data is missing, fix `--collect-data mobian` or the PyInstaller spec. Record whether real handwriting/word lookup was interactively executed; do not claim it if not.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/app.py tests/integration/test_end_to_end.py README.md src/mobian/data/README.md
git commit -m "docs: document local word lookup"
```

## Workflow Follow-up

- Run `openspec validate add-word-lookup-card --strict` before review/archive.
- Archive the change and sync `word-lookup` after review.
