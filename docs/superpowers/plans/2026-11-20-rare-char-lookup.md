# mobian 生僻字查询工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个 Windows 单机桌面工具：数位板手写生僻字 → OpenAI 兼容视觉模型 → 结构化读音/义项/例句 → 确认后写入按字去重的 TSV 生词本。

**Architecture:** Python 3.10 + PySide6；`core` 纯业务模型与校验、`infra` 网络/文件 IO、`services` 用例编排、`ui` 展示；查询在守护线程执行，结果经 Qt 信号回主线程；TSV 以原子替换写入。

**Tech Stack:** Python 3.10、PySide6、httpx、Pillow、numpy、keyring、pytest、pytest-qt、ruff、mypy、PyInstaller。

**Spec:** `docs/superpowers/specs/2026-11-20-rare-char-lookup-design.md`（及其引用的 OpenSpec 文档）

## Global Constraints

- Python `>=3.10,<3.13`；用 `uv` 管理环境；Windows 10/11 单机运行。
- 应用显示名、Python 包、配置目录、keyring service 均为 `mobian`；OpenSpec 变更名保持 `rare-char-lookup-tool`。
- 只支持 OpenAI Chat Completions 兼容端点；请求 `POST {base_url}/chat/completions`。
- TSV 固定 8 列：字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间；按“字”去重；写入 `utf-8-sig`；原子替换。
- API Key 只进 keyring，不写入 `config.json`，不出现在日志/错误里。
- UI 文案用中文；测试在 `QT_QPA_PLATFORM=offscreen` 下运行。
- 每个行为先写失败测试；每个任务结束跑 `uv run pytest` 并提交。
- 实施前需配置 git `user.name`/`user.email`（当前仓库未配置）。
- 不做：安装器、自动更新、TTS、云同步、离线模型、复习算法、窗口置顶/撤销。

## Review Focus

这些是规格暗示、但单个任务测试容易漏掉的输入/失败模式；每个都要在所属任务里有测试：

1. 非 BMP 生僻字（如 `𠀀`，U+20000）在识别、去重、TSV 写入与读回中的处理 — Task 2/3/9。
2. 兼容端点返回非标准 JSON（代码围栏、前后缀文本、缺可选字段）— Task 3/6。
3. 多字连笔/无空隙导致切分合并成 1 段，或过碎 >12 段 — Task 7/8。
4. TSV 被 Excel 占用导致 `os.replace` 失败 — Task 9。
5. 查询中途关闭窗口、请求超时或端点不可达 — Task 6/14。

---

### Task 1: 项目脚手架与质量门禁

**Files:**
- Create: `pyproject.toml`
- Create: `.gitignore`
- Create: `README.md`
- Create: `src/mobian/__init__.py`
- Create: `src/mobian/__main__.py`
- Create: `src/mobian/app.py`
- Create: `src/mobian/core/__init__.py`
- Create: `src/mobian/services/__init__.py`
- Create: `src/mobian/infra/__init__.py`
- Create: `src/mobian/ui/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`
- Create: `tests/test_smoke.py`

**Interfaces:**
- Produces: `mobian.app.main(argv: Sequence[str] | None = None) -> int`（本任务先返回 0，后续替换）。

- [ ] **Step 1: 写冒烟测试**

创建 `tests/test_smoke.py`：

```python
import mobian
from mobian.app import main


def test_package_imports_and_main_is_callable():
    assert mobian.__version__ == "0.1.0"
    assert callable(main)
```

创建 `tests/conftest.py`：

```python
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_smoke.py -v`
Expected: FAIL（`ModuleNotFoundError: No module named 'mobian'` 或 `__version__` 不存在）

- [ ] **Step 3: 创建 pyproject 与包骨架**

`pyproject.toml`：

```toml
[project]
name = "mobian"
version = "0.1.0"
description = "Handwritten rare-character lookup for classical Chinese reading"
requires-python = ">=3.10,<3.13"
dependencies = [
  "PySide6>=6.6,<7",
  "httpx>=0.27,<1",
  "Pillow>=10,<12",
  "numpy>=1.26,<3",
  "keyring>=25,<26",
]

[project.optional-dependencies]
dev = [
  "pytest>=8,<9",
  "pytest-qt>=4.4,<5",
  "ruff>=0.6,<1",
  "mypy>=1.11,<2",
  "pyinstaller>=6,<7",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/mobian"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.10"
disallow_untyped_defs = true
ignore_missing_imports = true
exclude = ["tests"]
```

`src/mobian/__init__.py`：

```python
__version__ = "0.1.0"
```

`src/mobian/app.py`：

```python
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    return 0
```

`src/mobian/__main__.py`：

```python
from mobian.app import main

raise SystemExit(main())
```

`.gitignore`：

```gitignore
.venv/
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
.mypy_cache/
build/
dist/
*.egg-info/
.superpowers/
.worktrees/
```

`README.md` 先写：

~~~markdown
# mobian

Windows 单机生僻字查询工具：数位板手写 → OpenAI 兼容视觉模型 → TSV 生词本。

## 开发

```powershell
uv sync --extra dev
uv run python -m mobian
```
~~~

- [ ] **Step 4: 同步依赖并验证**

Run: `uv sync --extra dev`
Expected: 成功创建 `.venv` 并安装依赖

Run: `uv run python -c "import PySide6, httpx, PIL, numpy, keyring; import mobian; print(mobian.__version__)"`
Expected: 输出 `0.1.0`

- [ ] **Step 5: 跑完整门禁**

Run: `uv run pytest`
Expected: 1 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 6: 提交**

```powershell
git add pyproject.toml .gitignore README.md src tests
git commit -m "chore: scaffold mobian project"
```

---

### Task 2: 核心数据模型与 TSV 行序列化

**Files:**
- Create: `src/mobian/core/models.py`
- Create: `tests/core/__init__.py`
- Test: `tests/core/test_models.py`

**Interfaces:**
- Produces:
  - `Point = tuple[float, float, float]`
  - `Stroke = list[Point]`
  - `Reading(pinyin: str, homophones: list[str], meanings: list[str])`
  - `RareCharEntry(char, readings, examples, variants, proper_name_reading, updated_at)`
  - `RareCharEntry.with_char(char: str) -> RareCharEntry`
  - `RareCharEntry.tsv_fields() -> tuple[str, ...]`（8 项）
  - `RareCharEntry.tsv_row() -> dict[str, str]`

- [ ] **Step 1: 写失败测试**

`tests/core/test_models.py`：

```python
from mobian.core.models import RareCharEntry, Reading


def test_multi_reading_tsv_serialization():
    entry = RareCharEntry(
        char="行",
        readings=[
            Reading("xíng", ["形", "刑"], ["行走", "实行"]),
            Reading("háng", ["航", "杭"], ["行列", "行业"]),
        ],
        examples=["三人行，必有我师焉。"],
        variants=["通“形”"],
        proper_name_reading="",
        updated_at="2026-11-20T10:00:00+08:00",
    )
    assert entry.tsv_fields() == (
        "行",
        "xíng / háng",
        "xíng：形、刑；háng：航、杭",
        "xíng：行走；实行；háng：行列；行业",
        "三人行，必有我师焉。",
        "通“形”",
        "",
        "2026-11-20T10:00:00+08:00",
    )


def test_optional_fields_are_empty_strings():
    entry = RareCharEntry("龘", [Reading("dá", [], ["龙飞之貌"])])
    row = entry.tsv_row()
    assert row["同音字"] == ""
    assert row["文言语境例句"] == ""
    assert row["异体通假"] == ""
    assert row["专名读音"] == ""


def test_non_bmp_char_is_preserved():
    entry = RareCharEntry("𠀀", [Reading("hē", ["诃"], ["古同“诃”"])])
    assert entry.tsv_row()["字"] == "𠀀"


def test_with_char_changes_only_char():
    entry = RareCharEntry("甲", [Reading("jiǎ", [], ["天干第一位"])])
    fixed = entry.with_char("乙")
    assert fixed.char == "乙"
    assert fixed.readings == entry.readings
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_models.py -v`
Expected: FAIL（`ModuleNotFoundError: mobian.core.models`）

- [ ] **Step 3: 实现模型**

`src/mobian/core/models.py`：

```python
from dataclasses import dataclass, field

Point = tuple[float, float, float]
Stroke = list[Point]

TSV_HEADER: tuple[str, ...] = (
    "字",
    "拼音",
    "同音字",
    "现代义项",
    "文言语境例句",
    "异体通假",
    "专名读音",
    "更新时间",
)


@dataclass
class Reading:
    pinyin: str
    homophones: list[str] = field(default_factory=list)
    meanings: list[str] = field(default_factory=list)


@dataclass
class RareCharEntry:
    char: str
    readings: list[Reading]
    examples: list[str] = field(default_factory=list)
    variants: list[str] = field(default_factory=list)
    proper_name_reading: str = ""
    updated_at: str = ""

    def with_char(self, char: str) -> "RareCharEntry":
        return RareCharEntry(
            char=char,
            readings=self.readings,
            examples=self.examples,
            variants=self.variants,
            proper_name_reading=self.proper_name_reading,
            updated_at=self.updated_at,
        )

    def tsv_fields(self) -> tuple[str, ...]:
        pinyin = " / ".join(r.pinyin for r in self.readings)
        homophones = "；".join(
            f"{r.pinyin}：{'、'.join(r.homophones)}" for r in self.readings if r.homophones
        )
        meanings = "；".join(
            f"{r.pinyin}：{'；'.join(r.meanings)}" for r in self.readings if r.meanings
        )
        return (
            self.char,
            pinyin,
            homophones,
            meanings,
            "；".join(self.examples),
            "；".join(self.variants),
            self.proper_name_reading,
            self.updated_at,
        )

    def tsv_row(self) -> dict[str, str]:
        return dict(zip(TSV_HEADER, self.tsv_fields(), strict=True))
```

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/core/test_models.py -v`
Expected: 4 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/core/models.py tests/core
git commit -m "feat: add rare char data model and tsv serialization"
```

---

### Task 3: 模型输出解析与结构校验

**Files:**
- Create: `src/mobian/core/validation.py`
- Test: `tests/core/test_validation.py`

**Interfaces:**
- Consumes: `RareCharEntry`, `Reading`
- Produces:
  - `class ModelOutputError(ValueError)`，带 `.message: str`
  - `extract_json_object(text: str) -> dict[str, object]`
  - `normalize_char(raw: str) -> str`
  - `parse_entry(text: str, *, now: datetime | None = None) -> RareCharEntry`
  - `parse_entry_dict(data: dict[str, object], *, now: datetime | None = None) -> RareCharEntry`

- [ ] **Step 1: 写失败测试**

`tests/core/test_validation.py`：

```python
from datetime import datetime, timezone

import pytest

from mobian.core.validation import (
    ModelOutputError,
    extract_json_object,
    normalize_char,
    parse_entry,
)

VALID = {
    "char": "龘",
    "readings": [{"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}],
    "classical_examples": ["龘龘，龙行貌。"],
    "variants": ["同“龖”"],
    "proper_name_reading": "",
}


def test_extracts_fenced_json_with_surrounding_text():
    text = '说明如下：\n```json\n{"char": "龘"}\n```\n以上。'
    assert extract_json_object(text) == {"char": "龘"}


def test_extracts_json_without_fence():
    assert extract_json_object('前缀 {"char": "龘"} 后缀') == {"char": "龘"}


def test_invalid_json_raises_model_output_error():
    with pytest.raises(ModelOutputError):
        extract_json_object("not json")


def test_parse_entry_returns_structured_entry():
    now = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    import json

    entry = parse_entry(json.dumps(VALID, ensure_ascii=False), now=now)
    assert entry.char == "龘"
    assert entry.readings[0].pinyin == "dá"
    assert entry.updated_at == "2026-11-20T10:00:00+00:00"


@pytest.mark.parametrize("bad_char", ["", "两个字", "  "])
def test_char_must_be_exactly_one_code_point(bad_char):
    with pytest.raises(ModelOutputError):
        normalize_char(bad_char)


def test_non_bmp_char_is_one_code_point():
    assert normalize_char("𠀀") == "𠀀"


def test_missing_readings_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test({"char": "龘", "readings": []})


def test_reading_without_pinyin_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test({"char": "龘", "readings": [{"pinyin": ""}]})


def test_no_meanings_raises():
    with pytest.raises(ModelOutputError):
        parse_entry_dict_for_test(
            {"char": "龘", "readings": [{"pinyin": "dá", "meanings": []}]}
        )


def test_missing_optional_fields_default_to_empty():
    entry = parse_entry_dict_for_test({"char": "龘", "readings": [{"pinyin": "dá", "meanings": ["x"]}]})
    assert entry.examples == []
    assert entry.variants == []
    assert entry.proper_name_reading == ""


def parse_entry_dict_for_test(data):
    from mobian.core.validation import parse_entry_dict

    return parse_entry_dict(data)
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_validation.py -v`
Expected: FAIL（`ModuleNotFoundError: mobian.core.validation`）

- [ ] **Step 3: 实现解析与校验**

`src/mobian/core/validation.py`：

```python
import json
import re
from datetime import datetime
from typing import Any

from mobian.core.models import RareCharEntry, Reading


class ModelOutputError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def extract_json_object(text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ModelOutputError("模型没有返回 JSON")
        candidate = text[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ModelOutputError("模型返回的 JSON 无法解析") from exc
    if not isinstance(data, dict):
        raise ModelOutputError("模型返回的 JSON 不是对象")
    return data


def normalize_char(raw: str) -> str:
    char = raw.strip()
    if len(char) != 1:
        raise ModelOutputError("识别结果必须恰好是一个字，请修正后重试")
    return char


def _string_list(value: object, field_name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ModelOutputError(f"字段 {field_name} 必须是字符串数组")
    return [item for item in value if item.strip()]


def parse_entry(text: str, *, now: datetime | None = None) -> RareCharEntry:
    return parse_entry_dict(extract_json_object(text), now=now)


def parse_entry_dict(data: dict[str, Any], *, now: datetime | None = None) -> RareCharEntry:
    if "char" not in data:
        raise ModelOutputError("模型返回缺少 char 字段")
    char = normalize_char(str(data["char"]))

    raw_readings = data.get("readings")
    if not isinstance(raw_readings, list) or not raw_readings:
        raise ModelOutputError("模型返回缺少 readings 字段")
    readings: list[Reading] = []
    for item in raw_readings:
        if not isinstance(item, dict):
            raise ModelOutputError("readings 中的项必须是对象")
        raw_pinyin = item.get("pinyin")
        if not isinstance(raw_pinyin, str) or not raw_pinyin.strip():
            raise ModelOutputError("readings 中存在空拼音")
        pinyin = raw_pinyin.strip()
        readings.append(
            Reading(
                pinyin=pinyin,
                homophones=_string_list(item.get("homophones"), "homophones"),
                meanings=_string_list(item.get("meanings"), "meanings"),
            )
        )
    if not any(reading.meanings for reading in readings):
        raise ModelOutputError("模型返回缺少现代义项")

    timestamp = now or datetime.now().astimezone()
    return RareCharEntry(
        char=char,
        readings=readings,
        examples=_string_list(data.get("classical_examples"), "classical_examples"),
        variants=_string_list(data.get("variants"), "variants"),
        proper_name_reading=str(data.get("proper_name_reading", "") or ""),
        updated_at=timestamp.isoformat(timespec="seconds"),
    )
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_validation.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/core/validation.py tests/core/test_validation.py
git commit -m "feat: parse and validate model output"
```

---

### Task 4: HTTP 错误映射与密钥脱敏

**Files:**
- Create: `src/mobian/core/errors.py`
- Test: `tests/core/test_errors.py`

**Interfaces:**
- Produces:
  - `class UserFacingError(Exception)`，`.message: str`
  - `class UnsupportedContentError(UserFacingError)`
  - `redact_secret(text: str, secret: str | None) -> str`
  - `map_http_error(status_code: int, body: str = "", *, secret: str | None = None) -> UserFacingError`
  - `map_exception(exc: Exception, *, secret: str | None = None) -> UserFacingError`

- [ ] **Step 1: 写失败测试**

`tests/core/test_errors.py`：

```python
import httpx

from mobian.core.errors import map_exception, map_http_error, redact_secret


def test_401_and_403_mention_api_key():
    assert "API Key" in map_http_error(401).message
    assert "API Key" in map_http_error(403).message


def test_404_mentions_base_url_and_model():
    message = map_http_error(404).message
    assert "base URL" in message and "模型" in message


def test_429_mentions_rate_limit():
    assert "限流" in map_http_error(429).message


def test_server_error_contains_status():
    assert "500" in map_http_error(500).message


def test_timeout_maps_to_timeout_message():
    assert "超时" in map_exception(httpx.ReadTimeout("slow")).message


def test_connect_error_maps_to_network_message():
    assert "无法连接" in map_exception(httpx.ConnectError("down")).message


def test_secret_is_redacted():
    text = "Authorization: Bearer sk-test-123 failed for sk-test-123"
    assert "sk-test-123" not in redact_secret(text, "sk-test-123")
    assert text.count("***") >= 2
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_errors.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现错误映射**

`src/mobian/core/errors.py`：

```python
import httpx


class UserFacingError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnsupportedContentError(UserFacingError):
    pass


def redact_secret(text: str, secret: str | None) -> str:
    if not secret:
        return text
    return text.replace(f"Bearer {secret}", "Bearer ***").replace(secret, "***")


def map_http_error(status_code: int, body: str = "", *, secret: str | None = None) -> UserFacingError:
    if status_code in (401, 403):
        return UserFacingError("API Key 无效或无权限，请检查设置")
    if status_code == 404:
        return UserFacingError("端点路径或模型不存在，请检查 base URL 与模型名")
    if status_code == 429:
        return UserFacingError("请求被限流或配额不足，请稍后重试")
    if status_code >= 500:
        return UserFacingError(f"模型服务暂时不可用（HTTP {status_code}）")
    snippet = redact_secret(body.strip()[:200], secret)
    return UserFacingError(f"请求失败（HTTP {status_code}）：{snippet}")


def map_exception(exc: Exception, *, secret: str | None = None) -> UserFacingError:
    if isinstance(exc, UserFacingError):
        return exc
    if isinstance(exc, httpx.TimeoutException):
        return UserFacingError("请求超时，请检查网络或稍后重试")
    if isinstance(exc, httpx.ConnectError):
        return UserFacingError("无法连接到模型端点，请检查网络与 base URL")
    return UserFacingError(redact_secret(f"请求出错：{exc}", secret))
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_errors.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/core/errors.py tests/core/test_errors.py
git commit -m "feat: map model errors and redact secrets"
```

---

### Task 5: 配置存储、URL 规范化与密钥存储

**Files:**
- Create: `src/mobian/infra/config_store.py`
- Create: `src/mobian/infra/secret_store.py`
- Test: `tests/infra/__init__.py`
- Test: `tests/infra/test_config_store.py`
- Test: `tests/infra/test_secret_store.py`

**Interfaces:**
- Produces:
  - `AppConfig(base_url: str = "", model: str = "", notebook_path: str = "")`
  - `normalize_base_url(url: str) -> str`
  - `ConfigStore(path: Path)`：`load() -> AppConfig`、`save(config: AppConfig) -> None`
  - `SecretStore(service="mobian", username="api-key", backend=None)`：`get() -> str | None`、`set(secret: str)`、`delete()`

- [ ] **Step 1: 写失败测试**

`tests/infra/test_config_store.py`：

```python
import json
from pathlib import Path

from mobian.infra.config_store import AppConfig, ConfigStore, normalize_base_url


def test_normalize_adds_chat_completions():
    assert normalize_base_url("https://api.example.com/v1") == (
        "https://api.example.com/v1/chat/completions"
    )


def test_normalize_strips_trailing_slash():
    assert normalize_base_url("https://api.example.com/v1/") == (
        "https://api.example.com/v1/chat/completions"
    )


def test_normalize_keeps_full_url():
    full = "https://api.example.com/v1/chat/completions"
    assert normalize_base_url(full) == full


def test_normalize_empty_stays_empty():
    assert normalize_base_url("  ") == ""


def test_missing_file_returns_defaults(tmp_path: Path):
    assert ConfigStore(tmp_path / "config.json").load() == AppConfig()


def test_round_trip(tmp_path: Path):
    store = ConfigStore(tmp_path / "config.json")
    store.save(AppConfig("https://x/v1", "model-a", "C:/nb.tsv"))
    assert store.load() == AppConfig("https://x/v1", "model-a", "C:/nb.tsv")


def test_corrupt_file_returns_defaults(tmp_path: Path):
    path = tmp_path / "config.json"
    path.write_text("{bad", encoding="utf-8")
    assert ConfigStore(path).load() == AppConfig()


def test_saved_config_contains_no_api_key(tmp_path: Path):
    path = tmp_path / "config.json"
    ConfigStore(path).save(AppConfig("https://x/v1", "model-a", ""))
    assert "api_key" not in json.loads(path.read_text(encoding="utf-8"))
```

`tests/infra/test_secret_store.py`：

```python
from mobian.infra.secret_store import SecretStore


class FakeBackend:
    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


def test_set_get_delete():
    store = SecretStore(backend=FakeBackend())
    assert store.get() is None
    store.set("sk-test")
    assert store.get() == "sk-test"
    store.delete()
    assert store.get() is None
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_config_store.py tests/infra/test_secret_store.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现配置与密钥存储**

`src/mobian/infra/config_store.py`：

```python
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class AppConfig:
    base_url: str = ""
    model: str = ""
    notebook_path: str = ""


def normalize_base_url(url: str) -> str:
    value = url.strip().rstrip("/")
    if not value:
        return ""
    if value.endswith("/chat/completions"):
        return value
    return f"{value}/chat/completions"


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppConfig:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return AppConfig()
        if not isinstance(data, dict):
            return AppConfig()
        return AppConfig(
            base_url=str(data.get("base_url", "")),
            model=str(data.get("model", "")),
            notebook_path=str(data.get("notebook_path", "")),
        )

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(asdict(config), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
```

`src/mobian/infra/secret_store.py`：

```python
from typing import Any

import keyring


class SecretStore:
    def __init__(
        self,
        *,
        service: str = "mobian",
        username: str = "api-key",
        backend: Any | None = None,
    ) -> None:
        self.service = service
        self.username = username
        self.backend = backend or keyring

    def get(self) -> str | None:
        return self.backend.get_password(self.service, self.username)

    def set(self, secret: str) -> None:
        self.backend.set_password(self.service, self.username, secret)

    def delete(self) -> None:
        try:
            self.backend.delete_password(self.service, self.username)
        except Exception:
            pass
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_config_store.py tests/infra/test_secret_store.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/config_store.py src/mobian/infra/secret_store.py tests/infra
git commit -m "feat: add config and secret storage"
```

---

### Task 6: OpenAI 兼容视觉模型客户端

**Files:**
- Create: `src/mobian/infra/llm_client.py`
- Test: `tests/infra/test_llm_client.py`

**Interfaces:**
- Consumes: `UserFacingError`, `UnsupportedContentError`, `map_http_error`, `map_exception`
- Produces:
  - `LLMConfig(base_url: str, model: str, api_key: str)`
  - `LLMClient(config, *, transport=None, timeout=60.0)`
  - `lookup_image(png: bytes) -> str`（返回模型原始文本）
  - `lookup_text(char: str) -> str`
  - `lookup_with_hint(png: bytes, char: str) -> str`
  - `test_connection() -> None`

- [ ] **Step 1: 写失败测试**

`tests/infra/test_llm_client.py`：

```python
import base64
import json

import httpx
import pytest

from mobian.core.errors import UnsupportedContentError, UserFacingError
from mobian.infra.llm_client import LLMClient, LLMConfig

CONFIG = LLMConfig("https://api.example.com/v1/chat/completions", "qwen-vl", "sk-test")
PNG = b"\x89PNG\r\n\x1a\nfakepng"


def make_client(handler):
    return LLMClient(CONFIG, transport=httpx.MockTransport(handler))


def test_lookup_image_sends_data_url_and_auth():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert make_client(handler).lookup_image(PNG) == "ok"
    assert seen["auth"] == "Bearer sk-test"
    content = seen["body"]["messages"][-1]["content"]
    image_part = next(part for part in content if part["type"] == "image_url")
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")
    assert base64.b64encode(PNG).decode() in image_part["image_url"]["url"]


def test_lookup_text_sends_corrected_char():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    make_client(handler).lookup_text("龘")
    assert "龘" in json.dumps(seen["body"], ensure_ascii=False)


def test_text_unsupported_status_raises_unsupported_content():
    client = make_client(lambda request: httpx.Response(422, text="no text only"))
    with pytest.raises(UnsupportedContentError):
        client.lookup_text("龘")


def test_http_401_becomes_user_facing_error():
    client = make_client(lambda request: httpx.Response(401, text="denied"))
    with pytest.raises(UserFacingError) as exc:
        client.lookup_image(PNG)
    assert "API Key" in exc.value.message


def test_timeout_becomes_user_facing_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(UserFacingError) as exc:
        make_client(handler).lookup_image(PNG)
    assert "超时" in exc.value.message


def test_malformed_response_raises_user_facing_error():
    client = make_client(lambda request: httpx.Response(200, json={"choices": []}))
    with pytest.raises(UserFacingError):
        client.lookup_image(PNG)


def test_test_connection_sends_one_by_one_png():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    make_client(handler).test_connection()
    assert "data:image/png;base64," in json.dumps(seen["body"])
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_llm_client.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现客户端**

`src/mobian/infra/llm_client.py`：

```python
import base64
from dataclasses import dataclass

import httpx

from mobian.core.errors import (
    UnsupportedContentError,
    UserFacingError,
    map_exception,
    map_http_error,
)

SYSTEM_PROMPT = (
    "你是中文古籍与文字学助手。识别图中的字，只输出 JSON，不要 Markdown。"
    "JSON 结构：{char, readings:[{pinyin,homophones,meanings}],"
    "classical_examples,variants,proper_name_reading}。"
    "char 必须恰好一个字；不要编造；例句尽量注明出处。"
)

ONE_BY_ONE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZQmcAAAAASUVORK5CYII="
)


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    api_key: str


class LLMClient:
    def __init__(
        self,
        config: LLMConfig,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.config = config
        self._client = httpx.Client(transport=transport, timeout=timeout)

    def _post(self, messages: list[dict], *, text_only: bool = False) -> str:
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        try:
            response = self._client.post(
                self.config.base_url,
                headers=headers,
                json={"model": self.config.model, "messages": messages, "temperature": 0.2},
            )
        except Exception as exc:
            raise map_exception(exc, secret=self.config.api_key) from exc
        if response.status_code in (400, 415, 422) and text_only:
            raise UnsupportedContentError("端点不支持纯文本查询")
        if response.status_code >= 400:
            raise map_http_error(
                response.status_code, response.text, secret=self.config.api_key
            )
        try:
            return response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise UserFacingError("模型返回格式异常，请检查端点是否兼容") from exc

    def lookup_image(self, png: bytes) -> str:
        data_url = "data:image/png;base64," + base64.b64encode(png).decode()
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请识别并解释图中的字。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages)

    def lookup_text(self, char: str) -> str:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"请解释这个字：{char}"},
        ]
        return self._post(messages, text_only=True)

    def lookup_with_hint(self, png: bytes, char: str) -> str:
        data_url = "data:image/png;base64," + base64.b64encode(png).decode()
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"图中的字应为 {char}，请以该字为准解释。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages)

    def test_connection(self) -> None:
        data_url = "data:image/png;base64," + base64.b64encode(ONE_BY_ONE_PNG).decode()
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "回复 OK"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]
        self._post(messages)
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_llm_client.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/llm_client.py tests/infra/test_llm_client.py
git commit -m "feat: add openai-compatible vision client"
```

---

### Task 7: 手写渲染与多字列投影切分

**Files:**
- Create: `src/mobian/infra/image_renderer.py`
- Test: `tests/infra/test_image_renderer.py`

**Interfaces:**
- Consumes: `Stroke`
- Produces:
  - `SegmentationResult(segments: list[bytes], excessive: bool)`
  - `render_strokes(strokes, size, *, scale=2.0, padding=24) -> bytes`（PNG）
  - `segment_png(png, *, max_segments=12, min_gap_ratio=0.02, min_width_ratio=0.02) -> SegmentationResult`

- [ ] **Step 1: 写失败测试**

`tests/infra/test_image_renderer.py`：

```python
import io

from PIL import Image, ImageDraw

from mobian.infra.image_renderer import render_strokes, segment_png


def test_render_strokes_white_background_black_ink():
    png = render_strokes([[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]], (100, 100))
    image = Image.open(io.BytesIO(png)).convert("RGB")
    assert image.getpixel((0, 0)) == (255, 255, 255)
    colors = image.getcolors(maxcolors=100000)
    assert any(color == (0, 0, 0) for _, color in colors)


def test_render_size_includes_padding():
    png = render_strokes([[(5.0, 5.0, 1.0), (15.0, 15.0, 1.0)]], (50, 40), scale=2.0, padding=10)
    image = Image.open(io.BytesIO(png))
    assert image.size == (120, 100)


def _bars_png(widths, gap):
    image = Image.new("RGB", (sum(widths) + gap * (len(widths) - 1), 100), "white")
    draw = ImageDraw.Draw(image)
    x = 0
    for width in widths:
        draw.rectangle([x, 10, x + width, 90], fill="black")
        x += width + gap
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_segments_two_characters_in_order():
    result = segment_png(_bars_png([30, 30], 30))
    assert len(result.segments) == 2
    assert result.excessive is False


def test_no_gap_returns_single_segment():
    result = segment_png(_bars_png([60], 0))
    assert len(result.segments) == 1


def test_many_segments_flagged_excessive():
    result = segment_png(_bars_png([10] * 13, 10))
    assert result.excessive is True
    assert len(result.segments) == 13
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_image_renderer.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现渲染与切分**

`src/mobian/infra/image_renderer.py`：

```python
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from mobian.core.models import Stroke

MAX_SIDE = 1024


@dataclass
class SegmentationResult:
    segments: list[bytes]
    excessive: bool


def _stroke_width(pressure: float, scale: float) -> int:
    return max(1, round((1.5 + 2.5 * max(0.0, min(1.0, pressure))) * scale))


def render_strokes(
    strokes: list[Stroke],
    size: tuple[int, int],
    *,
    scale: float = 2.0,
    padding: int = 24,
) -> bytes:
    width = round(size[0] * scale) + 2 * padding
    height = round(size[1] * scale) + 2 * padding
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    for stroke in strokes:
        if not stroke:
            continue
        if len(stroke) == 1:
            x, y, pressure = stroke[0]
            radius = _stroke_width(pressure, scale) / 2
            cx, cy = x * scale + padding, y * scale + padding
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill="black")
            continue
        points = [(x * scale + padding, y * scale + padding) for x, y, _ in stroke]
        draw.line(points, fill="black", width=_stroke_width(stroke[-1][2], scale), joint="curve")
    if max(image.size) > MAX_SIDE:
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _encode_segment(image: Image.Image) -> bytes:
    crop = image.copy()
    if max(crop.size) > MAX_SIDE:
        crop.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG")
    return buffer.getvalue()


def segment_png(
    png: bytes,
    *,
    max_segments: int = 12,
    min_gap_ratio: float = 0.02,
    min_width_ratio: float = 0.02,
) -> SegmentationResult:
    image = Image.open(io.BytesIO(png)).convert("L")
    ink = np.asarray(image) < 200
    column_ink = ink.sum(axis=0)
    width = image.width
    min_gap = max(2, round(width * min_gap_ratio))
    min_width = max(2, round(width * min_width_ratio))

    ranges: list[tuple[int, int]] = []
    run_start: int | None = None
    gap = 0
    for x, count in enumerate(column_ink):
        if count > 0:
            if run_start is None:
                run_start = x
            gap = 0
        elif run_start is not None:
            gap += 1
            if gap >= min_gap:
                ranges.append((run_start, x - gap + 1))
                run_start = None
                gap = 0
    if run_start is not None:
        ranges.append((run_start, width))

    ranges = [(start, end) for start, end in ranges if end - start >= min_width]
    segments = [
        _encode_segment(image.crop((max(0, start - 8), 0, min(width, end + 8), image.height)))
        for start, end in ranges
    ]
    return SegmentationResult(segments=segments, excessive=len(segments) > max_segments)
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_image_renderer.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py
git commit -m "feat: render strokes and segment multi-character images"
```

---

### Task 8: 查询服务（单字、多字、改字重查）

**Files:**
- Create: `src/mobian/services/lookup_service.py`
- Test: `tests/services/__init__.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- Consumes: `LLMClient`, `parse_entry`, `segment_png`, `SegmentationResult`, `UserFacingError`, `UnsupportedContentError`
- Produces:
  - `LookupItem(entry: RareCharEntry | None, error: UserFacingError | None, source_png: bytes | None)`，`ok() -> bool`
  - `TooManySegmentsError(UserFacingError)`，带 `.segments: list[bytes]`、`.count: int`
  - `LookupService(client, *, now=None, segmenter=segment_png)`
  - `lookup_single(png) -> RareCharEntry`
  - `segment(png) -> SegmentationResult`
  - `lookup_segments(segments) -> list[LookupItem]`
  - `lookup_multi(png) -> list[LookupItem]`（>max 段抛 `TooManySegmentsError`）
  - `relookup(char, source_png=None) -> RareCharEntry`

- [ ] **Step 1: 写失败测试**

`tests/services/test_lookup_service.py`：

```python
from datetime import datetime, timezone

import pytest

from mobian.core.errors import UnsupportedContentError, UserFacingError
from mobian.core.models import RareCharEntry, Reading
from mobian.infra.image_renderer import SegmentationResult
from mobian.services.lookup_service import LookupService, TooManySegmentsError

JSON = (
    '{"char":"龘","readings":[{"pinyin":"dá","homophones":["达"],"meanings":["龙飞之貌"]}],'
    '"classical_examples":[],"variants":[],"proper_name_reading":""}'
)


class FakeClient:
    def __init__(self, replies=None):
        self.replies = list(replies or [JSON])

    def lookup_image(self, png):
        return self.replies.pop(0)

    def lookup_text(self, char):
        return JSON.replace('"龘"', f'"{char}"')

    def lookup_with_hint(self, png, char):
        return JSON.replace('"龘"', f'"{char}"')


def fixed_now():
    return datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)


def test_lookup_single_parses_entry():
    service = LookupService(FakeClient(), now=fixed_now)
    entry = service.lookup_single(b"png")
    assert entry.char == "龘"
    assert entry.updated_at == "2026-11-20T10:00:00+00:00"


def test_lookup_multi_preserves_order_and_partial_failure():
    client = FakeClient([JSON, "bad json"])
    service = LookupService(
        client,
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a", b"b"], excessive=False),
    )
    items = service.lookup_multi(b"png")
    assert items[0].ok() and items[0].entry.char == "龘"
    assert not items[1].ok() and items[1].error is not None
    assert items[1].source_png == b"b"


def test_lookup_multi_raises_when_too_many_segments():
    service = LookupService(
        FakeClient(),
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a"] * 13, excessive=True),
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.lookup_multi(b"png")
    assert exc.value.count == 13
    assert len(exc.value.segments) == 13


def test_relookup_uses_text_and_overrides_char():
    service = LookupService(FakeClient(), now=fixed_now)
    entry = service.relookup("甲")
    assert entry.char == "甲"


def test_relookup_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    service = LookupService(TextUnsupported(), now=fixed_now)
    entry = service.relookup("乙", source_png=b"img")
    assert entry.char == "乙"


def test_relookup_without_image_reraises_unsupported():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    service = LookupService(TextUnsupported(), now=fixed_now)
    with pytest.raises(UnsupportedContentError):
        service.relookup("乙")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现查询服务**

`src/mobian/services/lookup_service.py`：

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from mobian.core.errors import UnsupportedContentError, UserFacingError, map_exception
from mobian.core.models import RareCharEntry
from mobian.core.validation import parse_entry
from mobian.infra.image_renderer import SegmentationResult, segment_png
from mobian.infra.llm_client import LLMClient


@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None

    def ok(self) -> bool:
        return self.entry is not None


class TooManySegmentsError(UserFacingError):
    def __init__(self, segments: list[bytes]) -> None:
        self.segments = segments
        self.count = len(segments)
        super().__init__(f"切分得到 {self.count} 段，可能过于零碎")


class LookupService:
    def __init__(
        self,
        client: LLMClient,
        *,
        now: Callable[[], datetime] | None = None,
        segmenter: Callable[[bytes], SegmentationResult] = segment_png,
        max_segments: int = 12,
    ) -> None:
        self.client = client
        self.now = now
        self.segmenter = segmenter
        self.max_segments = max_segments

    def lookup_single(self, png: bytes) -> RareCharEntry:
        try:
            return parse_entry(self.client.lookup_image(png), now=self.now() if self.now else None)
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc

    def segment(self, png: bytes) -> SegmentationResult:
        return self.segmenter(png)

    def lookup_segments(self, segments: list[bytes]) -> list[LookupItem]:
        items: list[LookupItem] = []
        for segment in segments:
            try:
                entry = parse_entry(
                    self.client.lookup_image(segment), now=self.now() if self.now else None
                )
                items.append(LookupItem(entry=entry, error=None, source_png=segment))
            except UserFacingError as exc:
                items.append(LookupItem(entry=None, error=exc, source_png=segment))
            except Exception as exc:
                items.append(LookupItem(entry=None, error=map_exception(exc), source_png=segment))
        return items

    def lookup_multi(self, png: bytes) -> list[LookupItem]:
        result = self.segmenter(png)
        if result.excessive or len(result.segments) > self.max_segments:
            raise TooManySegmentsError(result.segments)
        return self.lookup_segments(result.segments)

    def relookup(self, char: str, source_png: bytes | None = None) -> RareCharEntry:
        try:
            entry = parse_entry(self.client.lookup_text(char), now=self.now() if self.now else None)
        except UnsupportedContentError:
            if source_png is None:
                raise
            entry = parse_entry(
                self.client.lookup_with_hint(source_png, char),
                now=self.now() if self.now else None,
            )
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc
        return entry.with_char(char)
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/lookup_service.py tests/services
git commit -m "feat: add lookup service with multi-character and relookup"
```

---

### Task 9: TSV 生词本仓库与保存服务

**Files:**
- Create: `src/mobian/infra/tsv_repository.py`
- Create: `src/mobian/services/notebook_service.py`
- Test: `tests/infra/test_tsv_repository.py`
- Test: `tests/services/test_notebook_service.py`

**Interfaces:**
- Consumes: `RareCharEntry`, `TSV_HEADER`
- Produces:
  - `class NotebookFormatError(Exception)`
  - `class NotebookLockedError(Exception)`
  - `TSVRepository(path: Path)`：`read_all() -> list[dict[str, str]]`、`upsert_rows(rows) -> None`
  - `NotebookService(repo: TSVRepository)`：`save_entries(entries) -> None`、`save_rows(rows) -> None`、`list_rows() -> list[dict[str, str]]`

- [ ] **Step 1: 写失败测试**

`tests/infra/test_tsv_repository.py`：

```python
from pathlib import Path

import pytest

from mobian.core.models import RareCharEntry, Reading
from mobian.infra.tsv_repository import (
    NotebookFormatError,
    NotebookLockedError,
    TSVRepository,
)


def entry(char, meaning="义"):
    return RareCharEntry(char, [Reading("x", [], [meaning])], updated_at="t")


def test_creates_file_with_header(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲").tsv_row()])
    lines = (tmp_path / "nb.tsv").read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].split("\t")[0] == "字"


def test_updates_existing_and_appends_new(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲", "旧").tsv_row(), entry("乙").tsv_row()])
    repo.upsert_rows([entry("甲", "新").tsv_row()])
    rows = repo.read_all()
    assert [row["字"] for row in rows] == ["甲", "乙"]
    assert rows[0]["现代义项"] == "x：新"


def test_last_duplicate_in_batch_wins(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("甲", "一").tsv_row(), entry("甲", "二").tsv_row()])
    assert repo.read_all()[0]["现代义项"] == "x：二"


def test_sanitizes_tabs_and_newlines(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    row = entry("甲", "第一行\n第二行\t尾").tsv_row()
    repo.upsert_rows([row])
    assert len(repo.read_all()) == 1


def test_header_mismatch_rejected(tmp_path: Path):
    path = tmp_path / "nb.tsv"
    path.write_text("错误\t表头\n", encoding="utf-8-sig")
    with pytest.raises(NotebookFormatError):
        TSVRepository(path).read_all()


def test_non_bmp_char_round_trips(tmp_path: Path):
    repo = TSVRepository(tmp_path / "nb.tsv")
    repo.upsert_rows([entry("𠀀").tsv_row()])
    assert repo.read_all()[0]["字"] == "𠀀"


def test_permission_error_becomes_notebook_locked(tmp_path: Path, monkeypatch):
    path = tmp_path / "nb.tsv"
    repo = TSVRepository(path)
    repo.upsert_rows([entry("甲").tsv_row()])
    original = path.read_bytes()

    def fail_replace(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr("os.replace", fail_replace)
    with pytest.raises(NotebookLockedError):
        repo.upsert_rows([entry("乙").tsv_row()])
    assert path.read_bytes() == original
```

`tests/services/test_notebook_service.py`：

```python
from mobian.services.notebook_service import NotebookService


class FakeRepo:
    def __init__(self):
        self.rows = []

    def upsert_rows(self, rows):
        self.rows.extend(rows)

    def read_all(self):
        return list(self.rows)


def test_save_entries_converts_to_rows():
    repo = FakeRepo()
    from mobian.core.models import RareCharEntry, Reading

    NotebookService(repo).save_entries([RareCharEntry("甲", [Reading("x", [], ["义"])])])
    assert repo.rows[0]["字"] == "甲"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_tsv_repository.py tests/services/test_notebook_service.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现仓库与服务**

`src/mobian/infra/tsv_repository.py`：

```python
import csv
import os
import tempfile
from pathlib import Path
from typing import Mapping, Sequence

from mobian.core.models import TSV_HEADER


class NotebookFormatError(Exception):
    pass


class NotebookLockedError(Exception):
    pass


def _sanitize(value: str) -> str:
    return value.replace("\t", " ").replace("\r", " ").replace("\n", " ")


class TSVRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read_all(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, delimiter="\t")
            rows = list(reader)
        if not rows:
            return []
        if tuple(rows[0]) != TSV_HEADER:
            raise NotebookFormatError("生词本表头与固定列不一致")
        return [dict(zip(TSV_HEADER, row, strict=False)) for row in rows[1:]]

    def upsert_rows(self, rows: Sequence[Mapping[str, str]]) -> None:
        existing = self.read_all()
        merged: dict[str, dict[str, str]] = {row["字"]: row for row in existing}
        for row in rows:
            merged[str(row["字"])] = {column: _sanitize(str(row.get(column, ""))) for column in TSV_HEADER}

        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tsv.tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter="\t", quoting=csv.QUOTE_MINIMAL)
                writer.writerow(TSV_HEADER)
                for row in merged.values():
                    writer.writerow([row[column] for column in TSV_HEADER])
            os.replace(temp_name, self.path)
        except PermissionError as exc:
            raise NotebookLockedError("生词本被占用，请关闭 Excel 后重试") from exc
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
```

`src/mobian/services/notebook_service.py`：

```python
from typing import Mapping, Sequence

from mobian.core.models import RareCharEntry
from mobian.infra.tsv_repository import TSVRepository


class NotebookService:
    def __init__(self, repo: TSVRepository) -> None:
        self.repo = repo

    def save_entries(self, entries: Sequence[RareCharEntry]) -> None:
        self.repo.upsert_rows([entry.tsv_row() for entry in entries])

    def save_rows(self, rows: Sequence[Mapping[str, str]]) -> None:
        self.repo.upsert_rows(rows)

    def list_rows(self) -> list[dict[str, str]]:
        return self.repo.read_all()
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_tsv_repository.py tests/services/test_notebook_service.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/infra/tsv_repository.py src/mobian/services/notebook_service.py tests/infra tests/services
git commit -m "feat: add tsv notebook with dedupe and atomic writes"
```

---

### Task 10: 设置服务

**Files:**
- Create: `src/mobian/services/settings_service.py`
- Test: `tests/services/test_settings_service.py`

**Interfaces:**
- Consumes: `ConfigStore`, `AppConfig`, `normalize_base_url`, `SecretStore`, `LLMClient`, `LLMConfig`
- Produces:
  - `Settings(base_url: str, model: str, api_key: str, notebook_path: str)`
  - `SettingsService(config_store, secret_store, *, default_notebook_path: str, client_factory=LLMClient)`
  - `load() -> Settings`
  - `save(settings: Settings) -> None`
  - `is_configured() -> bool`
  - `test_connection(settings: Settings) -> None`

- [ ] **Step 1: 写失败测试**

`tests/services/test_settings_service.py`：

```python
from pathlib import Path

import pytest

from mobian.core.errors import UserFacingError
from mobian.infra.config_store import AppConfig, ConfigStore
from mobian.services.settings_service import Settings, SettingsService


class FakeSecretStore:
    def __init__(self, value=None):
        self.value = value
        self.deleted = False

    def get(self):
        return self.value

    def set(self, secret):
        self.value = secret

    def delete(self):
        self.value = None
        self.deleted = True


class FakeClient:
    def __init__(self, config):
        self.config = config
        self.tested = False

    def test_connection(self):
        self.tested = True


def make_service(tmp_path: Path, secret=None):
    config = ConfigStore(tmp_path / "config.json")
    secrets = FakeSecretStore(secret)
    clients = []

    def factory(llm_config):
        client = FakeClient(llm_config)
        clients.append(client)
        return client

    service = SettingsService(
        config, secrets, default_notebook_path="C:/Documents/mobian/生词本.tsv", client_factory=factory
    )
    return service, config, secrets, clients


def test_load_defaults_notebook_path(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="sk")
    assert service.load().notebook_path == "C:/Documents/mobian/生词本.tsv"


def test_save_normalizes_url_and_stores_secret_separately(tmp_path: Path):
    service, config, secrets, _ = make_service(tmp_path)
    service.save(Settings("https://x/v1/", "m", "sk-test", "C:/nb.tsv"))
    assert config.load().base_url == "https://x/v1/chat/completions"
    assert secrets.value == "sk-test"
    assert "sk-test" not in (tmp_path / "config.json").read_text(encoding="utf-8")


def test_empty_key_deletes_secret(tmp_path: Path):
    service, _, secrets, _ = make_service(tmp_path, secret="old")
    service.save(Settings("https://x/v1", "m", "", ""))
    assert secrets.deleted is True


class RaisingSecretStore(FakeSecretStore):
    def get(self):
        raise RuntimeError("keyring down")

    def set(self, secret):
        raise RuntimeError("keyring down")

    def delete(self):
        raise RuntimeError("keyring down")


def test_keyring_failure_falls_back_to_session_key(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path)
    service.secret_store = RaisingSecretStore()
    service.save(Settings("https://x/v1", "m", "sk-session", ""))
    assert service.load().api_key == "sk-session"


def test_is_configured_requires_all_three(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path, secret="sk")
    assert service.is_configured() is False
    service.save(Settings("https://x/v1", "m", "sk", ""))
    assert service.is_configured() is True


def test_test_connection_uses_client(tmp_path: Path):
    service, _, _, clients = make_service(tmp_path)
    service.test_connection(Settings("https://x/v1", "m", "sk", ""))
    assert clients[0].tested is True


def test_test_connection_maps_user_facing_error(tmp_path: Path):
    service, _, _, _ = make_service(tmp_path)

    def factory(config):
        class Failing:
            def test_connection(self):
                raise UserFacingError("失败")

        return Failing()

    service.client_factory = factory
    with pytest.raises(UserFacingError):
        service.test_connection(Settings("https://x/v1", "m", "sk", ""))
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_settings_service.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现设置服务**

`src/mobian/services/settings_service.py`：

```python
from dataclasses import dataclass
from typing import Any, Callable

from mobian.core.errors import map_exception
from mobian.infra.config_store import AppConfig, ConfigStore, normalize_base_url
from mobian.infra.llm_client import LLMClient, LLMConfig


@dataclass
class Settings:
    base_url: str
    model: str
    api_key: str
    notebook_path: str


class SettingsService:
    def __init__(
        self,
        config_store: ConfigStore,
        secret_store: Any,
        *,
        default_notebook_path: str,
        client_factory: Callable[[LLMConfig], LLMClient] = LLMClient,
    ) -> None:
        self.config_store = config_store
        self.secret_store = secret_store
        self.default_notebook_path = default_notebook_path
        self.client_factory = client_factory
        self._session_key = ""

    def load(self) -> Settings:
        config = self.config_store.load()
        try:
            api_key = self.secret_store.get() or self._session_key
        except Exception:
            api_key = self._session_key
        return Settings(
            base_url=config.base_url,
            model=config.model,
            api_key=api_key,
            notebook_path=config.notebook_path or self.default_notebook_path,
        )

    def save(self, settings: Settings) -> None:
        self.config_store.save(
            AppConfig(
                base_url=normalize_base_url(settings.base_url),
                model=settings.model.strip(),
                notebook_path=settings.notebook_path.strip(),
            )
        )
        key = settings.api_key.strip()
        try:
            if key:
                self.secret_store.set(key)
            else:
                self.secret_store.delete()
            self._session_key = ""
        except Exception:
            self._session_key = key

    def is_configured(self) -> bool:
        settings = self.load()
        return bool(settings.base_url and settings.model and settings.api_key)

    def test_connection(self, settings: Settings) -> None:
        config = LLMConfig(
            base_url=normalize_base_url(settings.base_url),
            model=settings.model.strip(),
            api_key=settings.api_key.strip(),
        )
        try:
            self.client_factory(config).test_connection()
        except Exception as exc:
            raise map_exception(exc, secret=settings.api_key) from exc
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_settings_service.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/settings_service.py tests/services/test_settings_service.py
git commit -m "feat: add settings service with connection test"
```

---

### Task 11: 手写画布控件

**Files:**
- Create: `src/mobian/ui/canvas.py`
- Test: `tests/ui/__init__.py`
- Test: `tests/ui/test_canvas.py`

**Interfaces:**
- Consumes: `Stroke`, `render_strokes`
- Produces:
  - `Canvas(QWidget)`：`strokesChanged = Signal()`、`strokes` 属性、`is_empty()`、`clear()`、`render_png() -> bytes`
  - `begin_stroke(x: float, y: float, pressure: float) -> None`
  - `extend_stroke(x: float, y: float, pressure: float) -> None`
  - `end_stroke() -> None`

- [ ] **Step 1: 写失败测试**

`tests/ui/test_canvas.py`：

```python
from PySide6.QtCore import QPoint, Qt

from mobian.ui.canvas import Canvas


def test_mouse_stroke_is_recorded(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(200, 200)

    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))

    assert not canvas.is_empty()
    assert len(canvas.strokes) == 1
    assert len(canvas.strokes[0]) >= 2


def test_clear_removes_strokes(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(1, 1, 1.0)
    canvas.extend_stroke(2, 2, 1.0)
    canvas.end_stroke()
    canvas.clear()
    assert canvas.is_empty()


def test_render_png_is_decodable(qtbot):
    from PIL import Image
    import io

    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(100, 100)
    canvas.begin_stroke(10, 10, 1.0)
    canvas.extend_stroke(40, 40, 1.0)
    canvas.end_stroke()
    png = canvas.render_png()
    assert Image.open(io.BytesIO(png)).format == "PNG"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_canvas.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现画布**

`src/mobian/ui/canvas.py`：

```python
from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPaintEvent, QPainter, QPen, QTabletEvent
from PySide6.QtWidgets import QWidget

from mobian.core.models import Stroke
from mobian.infra.image_renderer import render_strokes


class Canvas(QWidget):
    strokesChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._strokes: list[Stroke] = []
        self._current: Stroke | None = None
        self._last_point = QPointF()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet("background: white;")

    @property
    def strokes(self) -> list[Stroke]:
        return self._strokes

    def is_empty(self) -> bool:
        return not self._strokes

    def clear(self) -> None:
        self._strokes.clear()
        self._current = None
        self.update()
        self.strokesChanged.emit()

    def begin_stroke(self, x: float, y: float, pressure: float) -> None:
        self._current = [(x, y, pressure)]
        self._last_point = QPointF(x, y)
        self.update()

    def extend_stroke(self, x: float, y: float, pressure: float) -> None:
        if self._current is None:
            self.begin_stroke(x, y, pressure)
            return
        self._current.append((x, y, pressure))
        self._last_point = QPointF(x, y)
        self.update()

    def end_stroke(self) -> None:
        if self._current:
            self._strokes.append(self._current)
            self._current = None
            self.strokesChanged.emit()
            self.update()

    def render_png(self) -> bytes:
        if not self._strokes:
            return b""
        return render_strokes(self._strokes, (self.width(), self.height()))

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.white)
        pen = QPen(Qt.black, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        for stroke in self._strokes + ([self._current] if self._current else []):
            for (x1, y1, _), (x2, y2, _) in zip(stroke, stroke[1:]):
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.begin_stroke(event.position().x(), event.position().y(), 0.5)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._current is not None:
            self.extend_stroke(event.position().x(), event.position().y(), 0.5)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.end_stroke()

    def tabletEvent(self, event: QTabletEvent) -> None:
        pressure = event.pressure()
        position = event.position()
        if event.type() == QEvent.Type.TabletPress:
            self.begin_stroke(position.x(), position.y(), pressure)
        elif event.type() == QEvent.Type.TabletMove:
            self.extend_stroke(position.x(), position.y(), pressure)
        elif event.type() == QEvent.Type.TabletRelease:
            self.end_stroke()
        event.accept()
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_canvas.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/canvas.py tests/ui
git commit -m "feat: add tablet handwriting canvas"
```

---

### Task 12: 结果面板（编辑、改字重查、保存/取消、失败重试）

**Files:**
- Create: `src/mobian/ui/result_panel.py`
- Test: `tests/ui/test_result_panel.py`

**Interfaces:**
- Consumes: `LookupItem`, `RareCharEntry`, `TSV_HEADER`
- Produces:
  - `ResultPanel(QWidget)`
  - `saveRequested = Signal(list)`（`list[dict[str, str]]`）
  - `cancelRequested = Signal()`
  - `relookupRequested = Signal(int, str)`（item 索引、修正字）
  - `retryRequested = Signal(int)`
  - `set_items(items: list[LookupItem]) -> None`
  - `edited_rows() -> list[dict[str, str]]`

- [ ] **Step 1: 写失败测试**

`tests/ui/test_result_panel.py`：

```python
from mobian.core.models import RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem
from mobian.ui.result_panel import ResultPanel


def make_item(char="龘"):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img")


def test_edit_char_and_save_emits_rows(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item()])
    panel.set_edited_char(0, "甲")
    with qtbot.waitSignal(panel.saveRequested, timeout=1000) as blocker:
        panel.save_button.click()
    assert blocker.args[0][0]["字"] == "甲"


def test_relookup_emits_index_and_corrected_char(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item()])
    panel.set_edited_char(0, "乙")
    with qtbot.waitSignal(panel.relookupRequested, timeout=1000) as blocker:
        panel.request_relookup(0)
    assert blocker.args == [0, "乙"]


def test_cancel_emits(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    with qtbot.waitSignal(panel.cancelRequested, timeout=1000):
        panel.cancel_button.click()


def test_failed_item_retry_emits_index(qtbot):
    from mobian.core.errors import UserFacingError

    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"img")])
    with qtbot.waitSignal(panel.retryRequested, timeout=1000) as blocker:
        panel.request_retry(0)
    assert blocker.args == [0]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_result_panel.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现结果面板**

`src/mobian/ui/result_panel.py`：

```python
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import TSV_HEADER
from mobian.services.lookup_service import LookupItem


class ResultCard(QGroupBox):
    def __init__(self, item: LookupItem, index: int, panel: "ResultPanel") -> None:
        super().__init__(f"结果 {index + 1}")
        self.index = index
        self.panel = panel
        self.fields: dict[str, QLineEdit] = {}
        layout = QVBoxLayout(self)
        if item.entry is not None:
            row = item.entry.tsv_row()
            for column in TSV_HEADER:
                field = QLineEdit(row[column])
                field.setReadOnly(column == "更新时间")
                self.fields[column] = field
                layout.addWidget(QLabel(column))
                layout.addWidget(field)
            buttons = QHBoxLayout()
            relookup = QPushButton("按字重查")
            relookup.clicked.connect(lambda: panel.request_relookup(index))
            buttons.addWidget(relookup)
            layout.addLayout(buttons)
        else:
            layout.addWidget(QLabel(f"失败：{item.error.message if item.error else '未知错误'}"))
            retry = QPushButton("重试")
            retry.clicked.connect(lambda: panel.request_retry(index))
            layout.addWidget(retry)


class ResultPanel(QWidget):
    saveRequested = Signal(list)
    cancelRequested = Signal()
    relookupRequested = Signal(int, str)
    retryRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[LookupItem] = []
        self._cards: list[ResultCard] = []
        self._layout = QVBoxLayout(self)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._container = QWidget()
        self._cards_layout = QVBoxLayout(self._container)
        self._scroll.setWidget(self._container)
        self._layout.addWidget(self._scroll)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("保存全部成功项")
        self.cancel_button = QPushButton("取消")
        self.save_button.clicked.connect(lambda: self.saveRequested.emit(self.edited_rows()))
        self.cancel_button.clicked.connect(self.cancelRequested.emit)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.cancel_button)
        self._layout.addLayout(buttons)

    def set_items(self, items: list[LookupItem]) -> None:
        self._items = items
        while self._cards_layout.count():
            widget = self._cards_layout.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        self._cards = []
        for index, item in enumerate(items):
            card = ResultCard(item, index, self)
            self._cards.append(card)
            self._cards_layout.addWidget(card)

    def set_edited_char(self, index: int, char: str) -> None:
        self._cards[index].fields["字"].setText(char)

    def request_relookup(self, index: int) -> None:
        char = self._cards[index].fields["字"].text().strip()
        self.relookupRequested.emit(index, char)

    def request_retry(self, index: int) -> None:
        self.retryRequested.emit(index)

    def edited_rows(self) -> list[dict[str, str]]:
        rows = []
        for item, card in zip(self._items, self._cards):
            if item.ok():
                rows.append({column: field.text() for column, field in card.fields.items()})
        return rows
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_result_panel.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/result_panel.py tests/ui/test_result_panel.py
git commit -m "feat: add editable result panel with relookup and retry"
```

---

### Task 13: 设置对话框与生词本视图

**Files:**
- Create: `src/mobian/ui/settings_dialog.py`
- Create: `src/mobian/ui/notebook_view.py`
- Test: `tests/ui/test_settings_dialog.py`
- Test: `tests/ui/test_notebook_view.py`

**Interfaces:**
- Consumes: `SettingsService`, `Settings`, `NotebookService`
- Produces:
  - `SettingsDialog(settings_service, parent=None)`：`values() -> Settings`、`load() -> None`
  - `NotebookView(notebook_service, parent=None)`：`refresh() -> None`

- [ ] **Step 1: 写失败测试**

`tests/ui/test_settings_dialog.py`：

```python
from PySide6.QtWidgets import QLineEdit

from mobian.services.settings_service import Settings
from mobian.ui.settings_dialog import SettingsDialog


class FakeSettingsService:
    def __init__(self):
        self.saved = None

    def load(self):
        return Settings("https://x/v1", "m", "sk-secret", "C:/nb.tsv")

    def save(self, settings):
        self.saved = settings

    def test_connection(self, settings):
        self.tested = settings


def test_password_is_masked_and_saved(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    assert dialog.api_key.echoMode() == QLineEdit.Password
    assert dialog.api_key.text() == "sk-secret"
    dialog.api_key.setText("sk-new")
    dialog.save()
    assert service.saved.api_key == "sk-new"


def test_show_checkbox_reveals_key(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.show_key.setChecked(True)
    assert dialog.api_key.echoMode() == QLineEdit.Normal


def test_test_button_calls_service(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.test_button.click()
    assert service.tested.model == "m"
```

`tests/ui/test_notebook_view.py`：

```python
from mobian.ui.notebook_view import NotebookView


class FakeNotebookService:
    def list_rows(self):
        return [{"字": "龘", "拼音": "dá", "更新时间": "t"}]


def test_lists_rows(qtbot):
    view = NotebookView(FakeNotebookService())
    qtbot.addWidget(view)
    view.refresh()
    assert view.table.rowCount() == 1
    assert view.table.item(0, 0).text() == "龘"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_settings_dialog.py tests/ui/test_notebook_view.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现设置对话框与生词本视图**

`src/mobian/ui/settings_dialog.py`：

```python
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mobian.services.settings_service import Settings, SettingsService


class SettingsDialog(QDialog):
    def __init__(self, settings_service: SettingsService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self.setWindowTitle("模型设置")
        self.base_url = QLineEdit()
        self.model = QLineEdit()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.show_key = QCheckBox("显示密钥")
        self.show_key.toggled.connect(
            lambda shown: self.api_key.setEchoMode(QLineEdit.Normal if shown else QLineEdit.Password)
        )
        self.notebook_path = QLineEdit()
        self.test_button = QPushButton("测试连接")
        self.status = QLineEdit()
        self.status.setReadOnly(True)
        self.test_button.clicked.connect(self._test)
        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self.save)

        form = QFormLayout()
        form.addRow("Base URL", self.base_url)
        form.addRow("模型名", self.model)
        form.addRow("API Key", self.api_key)
        form.addRow("", self.show_key)
        form.addRow("生词本路径", self.notebook_path)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.test_button)
        layout.addWidget(self.status)
        layout.addWidget(self.save_button)

    def load(self) -> None:
        settings = self.settings_service.load()
        self.base_url.setText(settings.base_url)
        self.model.setText(settings.model)
        self.api_key.setText(settings.api_key)
        self.notebook_path.setText(settings.notebook_path)

    def values(self) -> Settings:
        return Settings(
            base_url=self.base_url.text(),
            model=self.model.text(),
            api_key=self.api_key.text(),
            notebook_path=self.notebook_path.text(),
        )

    def save(self) -> None:
        self.settings_service.save(self.values())
        self.accept()

    def _test(self) -> None:
        try:
            self.settings_service.test_connection(self.values())
            self.status.setText("连接成功")
        except Exception as exc:
            self.status.setText(str(exc))
```

`src/mobian/ui/notebook_view.py`：

```python
from PySide6.QtWidgets import QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from mobian.services.notebook_service import NotebookService


class NotebookView(QWidget):
    def __init__(self, notebook_service: NotebookService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.notebook_service = notebook_service
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["字", "拼音", "更新时间"])
        self.refresh_button = QPushButton("刷新")
        self.refresh_button.clicked.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        rows: list[dict[str, str]] = self.notebook_service.list_rows()
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, key in enumerate(("字", "拼音", "更新时间")):
                self.table.setItem(row_index, column, QTableWidgetItem(row.get(key, "")))
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_settings_dialog.py tests/ui/test_notebook_view.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/settings_dialog.py src/mobian/ui/notebook_view.py tests/ui
git commit -m "feat: add settings dialog and notebook view"
```

---

### Task 14: 查询 worker 与主窗口

**Files:**
- Create: `src/mobian/ui/worker.py`
- Create: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- Consumes: `LookupService`, `LookupItem`, `TooManySegmentsError`, `SettingsService`, `NotebookService`, `Canvas`, `ResultPanel`, `NotebookView`, `SettingsDialog`
- Produces:
  - `LookupWorker(QObject)`：`itemsReady = Signal(list)`、`failed = Signal(object)`、`finished = Signal()`、`start()`、`cancel()`
  - `MainWindow(settings_service, lookup_service, notebook_service, parent=None)`
  - `MainWindow._confirm_excessive(count: int) -> bool`（便于测试 monkeypatch）

- [ ] **Step 1: 写失败测试**

`tests/ui/test_main_window.py`：

```python
from PySide6.QtCore import QPoint, Qt

from mobian.core.models import RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem, TooManySegmentsError
from mobian.ui.main_window import MainWindow
from mobian.ui.worker import LookupWorker


class FakeSettings:
    def is_configured(self):
        return True

    def load(self):
        from mobian.services.settings_service import Settings

        return Settings("https://x/v1", "m", "sk", "C:/nb.tsv")


class FakeLookup:
    def __init__(self):
        self.calls = 0

    def lookup_single(self, png):
        self.calls += 1
        return RareCharEntry("龘", [Reading("dá", [], ["义"])], updated_at="t")

    def lookup_multi(self, png):
        raise TooManySegmentsError([b"a", b"b"])

    def lookup_segments(self, segments):
        return [LookupItem(RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"), None, b"a")]

    def relookup(self, char, source_png=None):
        return RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")


class FakeNotebook:
    def __init__(self):
        self.saved = None

    def save_rows(self, rows):
        self.saved = rows

    def list_rows(self):
        return []


def make_window(qtbot, lookup=None):
    window = MainWindow(FakeSettings(), lookup or FakeLookup(), FakeNotebook())
    qtbot.addWidget(window)
    return window


def draw_stroke(qtbot, canvas):
    canvas.resize(200, 200)
    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))


def test_empty_canvas_shows_message_and_does_not_query(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window.query_button.click()
    assert lookup.calls == 0


def test_single_lookup_shows_result(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    assert window.result_panel._items[0].entry.char == "龘"


def test_worker_cancel_sets_flag(qtbot):
    worker = LookupWorker(FakeLookup(), b"png", "single")
    worker.cancel()
    assert worker._cancelled is True


def test_multi_confirm_then_lookup_segments(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window._confirm_excessive = lambda count: True
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)


def test_relookup_updates_item(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.set_edited_char(0, "甲")
    window.result_panel.request_relookup(0)
    qtbot.waitUntil(
        lambda: window.result_panel._items[0].entry.char == "甲", timeout=2000
    )


def test_rebuild_lookup_uses_saved_settings(qtbot):
    window = make_window(qtbot)
    window._rebuild_lookup()
    assert window.lookup_service.client.config.model == "m"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 worker 与主窗口**

`src/mobian/ui/worker.py`：

```python
import threading

from PySide6.QtCore import QObject, Signal

from mobian.core.errors import UserFacingError
from mobian.services.lookup_service import LookupItem, LookupService, TooManySegmentsError


class LookupWorker(QObject):
    itemsReady = Signal(list)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService,
        png: bytes = b"",
        mode: str = "single",
        *,
        segments: list[bytes] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.png = png
        self.mode = mode
        self.segments = segments
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def _run(self) -> None:
        try:
            if self.segments is not None:
                items = self.service.lookup_segments(self.segments)
            elif self.mode == "multi":
                items = self.service.lookup_multi(self.png)
            else:
                items = [
                    LookupItem(
                        entry=self.service.lookup_single(self.png), error=None, source_png=self.png
                    )
                ]
            if not self._cancelled:
                self.itemsReady.emit(items)
        except TooManySegmentsError as exc:
            if not self._cancelled:
                self.failed.emit(exc)
        except UserFacingError as exc:
            if not self._cancelled:
                self.failed.emit(exc)
        finally:
            self.finished.emit()
```

`src/mobian/ui/main_window.py`：

```python
from typing import Any

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.services.lookup_service import LookupItem, LookupService, TooManySegmentsError
from mobian.ui.canvas import Canvas
from mobian.ui.notebook_view import NotebookView
from mobian.ui.result_panel import ResultPanel
from mobian.ui.settings_dialog import SettingsDialog
from mobian.ui.worker import LookupWorker


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings_service: Any,
        lookup_service: Any,
        notebook_service: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self.lookup_service = lookup_service
        self.notebook_service = notebook_service
        self._items: list[LookupItem] = []
        self._worker: LookupWorker | None = None
        self.setWindowTitle("mobian 生僻字查询")
        self.resize(900, 700)

        self.canvas = Canvas()
        self.mode_single = QRadioButton("单字")
        self.mode_multi = QRadioButton("多字")
        self.mode_single.setChecked(True)
        self.query_button = QPushButton("查询")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.query_button.clicked.connect(self._on_query)
        self.clear_button.clicked.connect(self.canvas.clear)
        self.settings_button.clicked.connect(self._open_settings)

        self.result_panel = ResultPanel()
        self.result_panel.saveRequested.connect(self._on_save)
        self.result_panel.relookupRequested.connect(self._on_relookup)
        self.result_panel.retryRequested.connect(self._on_retry)
        self.notebook_view = NotebookView(notebook_service)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_single)
        mode_row.addWidget(self.mode_multi)
        mode_row.addWidget(self.query_button)
        mode_row.addWidget(self.clear_button)
        mode_row.addWidget(self.settings_button)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.canvas, 3)
        left_layout.addLayout(mode_row)

        tabs = QTabWidget()
        tabs.addTab(self.result_panel, "查询结果")
        tabs.addTab(self.notebook_view, "生词本")

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(left, 1)
        layout.addWidget(tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("准备就绪")

        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings_service, self)
        dialog.load()
        if dialog.exec() == QDialog.Accepted:
            self._rebuild_lookup()

    def _rebuild_lookup(self) -> None:
        settings = self.settings_service.load()
        self.lookup_service = LookupService(
            LLMClient(LLMConfig(settings.base_url, settings.model, settings.api_key))
        )
        self.statusBar().showMessage("设置已保存")

    def _on_query(self) -> None:
        png = self.canvas.render_png()
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")
            self._open_settings()
            return
        if self._worker is not None:
            return
        self.query_button.setEnabled(False)
        mode = "multi" if self.mode_multi.isChecked() else "single"
        worker = LookupWorker(self.lookup_service, png, mode)
        worker.itemsReady.connect(self._on_items)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _on_items(self, items: list[LookupItem]) -> None:
        self._items = items
        self.result_panel.set_items(items)
        self.statusBar().showMessage(f"完成 {len(items)} 个字")

    def _on_failed(self, error: Any) -> None:
        if isinstance(error, TooManySegmentsError) and self._confirm_excessive(error.count):
            worker = LookupWorker(self.lookup_service, segments=error.segments)
            worker.itemsReady.connect(self._on_items)
            worker.finished.connect(self._on_finished)
            self._worker = worker
            worker.start()
            return
        QMessageBox.warning(self, "查询失败", getattr(error, "message", str(error)))

    def _confirm_excessive(self, count: int) -> bool:
        answer = QMessageBox.question(
            self,
            "切分过碎",
            f"检测到 {count} 段，可能是切分过碎。继续逐字查询吗？",
        )
        return answer == QMessageBox.Yes

    def _on_finished(self) -> None:
        if self.sender() is not self._worker:
            return
        self._worker = None
        self.query_button.setEnabled(True)

    def _on_save(self, rows: list[dict[str, str]]) -> None:
        try:
            self.notebook_service.save_rows(rows)
            self.notebook_view.refresh()
            self.statusBar().showMessage("已保存到生词本")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def _on_relookup(self, index: int, char: str) -> None:
        if not char:
            self.statusBar().showMessage("请先填写要重查的字")
            return
        item = self._items[index]
        try:
            entry = self.lookup_service.relookup(char, item.source_png)
            self._items[index] = LookupItem(entry=entry, error=None, source_png=item.source_png)
            self.result_panel.set_items(self._items)
            self.statusBar().showMessage(f"已按“{char}”重查")
        except Exception as exc:
            QMessageBox.warning(self, "重查失败", getattr(exc, "message", str(exc)))

    def _on_retry(self, index: int) -> None:
        item = self._items[index]
        if item.source_png is None:
            return
        try:
            entry = self.lookup_service.lookup_single(item.source_png)
            self._items[index] = LookupItem(entry=entry, error=None, source_png=item.source_png)
            self.result_panel.set_items(self._items)
        except Exception as exc:
            QMessageBox.warning(self, "重试失败", getattr(exc, "message", str(exc)))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._worker is not None:
            self._worker.cancel()
        super().closeEvent(event)
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -v`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/worker.py src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: wire lookup worker and main window"
```

---

### Task 15: 应用入口与配置缺失引导

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `src/mobian/__main__.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `QStandardPaths`, `ConfigStore`, `SecretStore`, `SettingsService`, `LLMClient`, `LookupService`, `TSVRepository`, `NotebookService`, `MainWindow`
- Produces:
  - `def config_dir() -> Path`
  - `def default_notebook_path() -> Path`
  - `def main(argv: Sequence[str] | None = None) -> int`

- [ ] **Step 1: 写失败测试**

`tests/test_app.py`：

```python
from mobian import app


def test_config_dir_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app.config_dir() == tmp_path / "mobian"


def test_default_notebook_path_is_under_documents(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_documents_dir", lambda: tmp_path)
    assert app.default_notebook_path() == tmp_path / "mobian" / "生词本.tsv"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/test_app.py -v`
Expected: FAIL（`config_dir` 不存在）

- [ ] **Step 3: 实现入口**

`src/mobian/app.py`：

```python
import os
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from mobian.infra.config_store import ConfigStore
from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.infra.secret_store import SecretStore
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupService
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import SettingsService
from mobian.ui.main_window import MainWindow


def config_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "mobian"
    return Path.home() / ".config" / "mobian"


def _documents_dir() -> Path:
    location = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return Path(location) if location else Path.home() / "Documents"


def default_notebook_path() -> Path:
    return _documents_dir() / "mobian" / "生词本.tsv"


def main(argv: Sequence[str] | None = None) -> int:
    qt_app = QApplication(list(argv) if argv is not None else [])
    qt_app.setApplicationName("mobian")

    settings_service = SettingsService(
        ConfigStore(config_dir() / "config.json"),
        SecretStore(),
        default_notebook_path=str(default_notebook_path()),
    )
    settings = settings_service.load()
    llm_config = LLMConfig(
        base_url=settings.base_url,
        model=settings.model,
        api_key=settings.api_key,
    )
    lookup_service = LookupService(LLMClient(llm_config))
    notebook_service = NotebookService(TSVRepository(Path(settings.notebook_path)))
    window = MainWindow(settings_service, lookup_service, notebook_service)
    window.show()

    if os.environ.get("MOBIAN_SMOKE_TEST") == "1":
        qt_app.processEvents()
        return 0
    return qt_app.exec()
```

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/test_app.py -v`
Expected: 2 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/app.py tests/test_app.py
git commit -m "feat: add application entry point"
```

---

### Task 16: 端到端集成测试

**Files:**
- Create: `tests/integration/__init__.py`
- Create: `tests/integration/test_end_to_end.py`

**Interfaces:**
- Consumes: `ConfigStore`, `SecretStore`, `SettingsService`, `LLMClient`, `LookupService`, `TSVRepository`, `NotebookService`

- [ ] **Step 1: 写失败测试**

`tests/integration/test_end_to_end.py`：

```python
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupService
from mobian.services.notebook_service import NotebookService

RESPONSE = {
    "choices": [
        {
            "message": {
                "content": json.dumps(
                    {
                        "char": "龘",
                        "readings": [
                            {"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}
                        ],
                        "classical_examples": ["龘龘，龙行貌。"],
                        "variants": [],
                        "proper_name_reading": "",
                    },
                    ensure_ascii=False,
                )
            }
        }
    ]
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps(RESPONSE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def test_lookup_then_save_then_update_dedupes(tmp_path: Path):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
        client = LLMClient(LLMConfig(base_url, "fake", "sk-test"), timeout=5)
        lookup = LookupService(client)
        entry = lookup.lookup_single(b"fake-png")
        notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
        notebook.save_entries([entry])
        notebook.save_entries([entry])
        rows = notebook.list_rows()
        assert len(rows) == 1
        assert rows[0]["字"] == "龘"
        assert rows[0]["现代义项"] == "dá：龙飞之貌"
    finally:
        server.shutdown()
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/integration/test_end_to_end.py -v`
Expected: 取决于实现，应当通过；若失败按错误修正

- [ ] **Step 3: 提交**

```powershell
git add tests/integration
git commit -m "test: add end-to-end lookup and notebook flow"
```

---

### Task 17: 打包脚本、用户文档与最终门禁

**Files:**
- Create: `scripts/build.ps1`
- Modify: `README.md`
- Test: 手工验证

**Interfaces:**
- Produces: `dist/mobian/mobian.exe`

- [ ] **Step 1: 写构建脚本**

`scripts/build.ps1`：

```powershell
$ErrorActionPreference = "Stop"
uv sync --extra dev
uv run pyinstaller --noconfirm --clean --onedir --windowed --name mobian --paths src --collect-all PySide6 src/mobian/__main__.py
Write-Host "Built dist/mobian/mobian.exe"
```

- [ ] **Step 2: 运行构建**

Run: `powershell -ExecutionPolicy Bypass -File scripts/build.ps1`
Expected: 生成 `dist/mobian/mobian.exe`

- [ ] **Step 3: 冒烟启动 exe**

Run: `$env:MOBIAN_SMOKE_TEST="1"; .\dist\mobian\mobian.exe; $LASTEXITCODE`
Expected: 退出码 `0`（主窗口创建成功）

- [ ] **Step 4: 补全 README**

`README.md` 至少包含：

~~~markdown
# mobian

Windows 单机生僻字查询工具：数位板手写 → OpenAI 兼容视觉模型 → TSV 生词本。

## 安装与运行

```powershell
uv sync --extra dev
uv run python -m mobian
```

## 配置

在“设置”中填写：
- Base URL，例如 `https://api.example.com/v1`
- 模型名
- API Key（只保存在 Windows 凭据管理器）
- 生词本路径（默认在系统“文档/mobian/生词本.tsv”）

## 使用

1. 用数位板在画布上写一个字（或切到“多字”）。
2. 点“查询”，等待结果。
3. 可修改识别字后点“按字重查”。
4. 确认后点“保存全部成功项”。

## 生词本列

字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。

## 打包

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```
~~~

- [ ] **Step 5: 最终门禁**

Run: `uv run pytest`
Expected: 全部 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 6: 提交**

```powershell
git add scripts/build.ps1 README.md
git commit -m "docs: add build script and user guide"
```

---

## 自检记录

- 规格覆盖：4 个 OpenSpec 能力（handwriting-input、character-lookup、vocabulary-notebook、model-connection）+ 设计文档的“改字重查”均有对应任务。
- 类型一致性：`RareCharEntry`/`Reading`/`LookupItem`/`SegmentationResult` 在后续任务中沿用同一签名。
- Review Focus 的 5 类输入分别由 Task 2/3/9（非 BMP）、Task 3/6（非标准 JSON）、Task 7/8（切分异常）、Task 9（Excel 占用）、Task 6/14（超时/关闭）覆盖。
- 未覆盖但明确留给实现者：提示词措辞、切分阈值、UI 布局、图标。
