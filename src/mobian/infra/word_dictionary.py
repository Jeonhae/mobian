import gzip
import io
import json
import logging
import threading
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import TextIO

from mobian.core.word_keys import normalize_word_key

_LOGGER = logging.getLogger("mobian.word_dictionary")
_DEFAULT_DATA_RESOURCE = "data/word_dictionary.json.gz"


class WordDataError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class WordEntry:
    word: str
    pinyin: str
    definitions: tuple[str, ...]
    source: str
    source_version: str
    source_license: str

    def __post_init__(self) -> None:
        if not isinstance(self.word, str) or not self.word.strip():
            raise ValueError("word 不能为空且必须是字符串")
        if not isinstance(self.pinyin, str) or not self.pinyin.strip():
            raise ValueError("pinyin 不能为空且必须是字符串")
        if not _is_string_tuple(self.definitions):
            raise ValueError("definitions 必须是非空字符串元组")


class WordDictionary:
    def __init__(
        self,
        data_path: Path | None = None,
        resource_name: str | None = None,
    ) -> None:
        self._data_path = data_path
        self._resource_name = _DEFAULT_DATA_RESOURCE if resource_name is None else resource_name
        self._entries: dict[str, WordEntry] | None = None
        self._load_lock = threading.Lock()

    def ensure_loaded(self) -> None:
        self._ensure_loaded()

    def lookup(self, word: str) -> WordEntry | None:
        if not isinstance(word, str):
            return None
        key = normalize_word_key(word)
        if len(key) < 2:
            return None
        return self._ensure_loaded().get(key)

    def _ensure_loaded(self) -> dict[str, WordEntry]:
        entries = self._entries
        if entries is not None:
            return entries
        with self._load_lock:
            if self._entries is None:
                self._entries = self._load()
            return self._entries

    @contextmanager
    def _open_text(self) -> Iterator[TextIO]:
        if self._data_path is None:
            try:
                resource = resources.files("mobian").joinpath(self._resource_name)
                raw_stream = resource.open("rb")
            except (OSError, ModuleNotFoundError) as exc:
                raise WordDataError("无法读取内置词语数据文件") from exc
            with raw_stream:
                with gzip.GzipFile(fileobj=raw_stream, mode="rb") as compressed:
                    with io.TextIOWrapper(compressed, encoding="utf-8") as text_stream:
                        yield text_stream
            return
        try:
            file_stream = gzip.open(self._data_path, "rt", encoding="utf-8")
        except OSError as exc:
            raise WordDataError(f"无法读取词语数据文件：{self._data_path}") from exc
        with file_stream:
            yield file_stream

    def _load(self) -> dict[str, WordEntry]:
        try:
            with self._open_text() as stream:
                payload = json.load(stream)
        except (
            OSError,
            EOFError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            zlib.error,
        ) as exc:
            raise WordDataError("词语数据文件无法解析") from exc
        if not isinstance(payload, dict):
            raise WordDataError("词语数据顶层必须是对象")
        meta = payload.get("meta")
        entries_data = payload.get("entries")
        if not isinstance(meta, dict) or not isinstance(entries_data, dict):
            raise WordDataError("词语数据缺少有效的 meta 或 entries")
        source = meta.get("source", "汉语拼音辞典")
        source_version = meta.get("source_version", "")
        source_license = meta.get("license", "")
        if (
            not isinstance(source, str)
            or not isinstance(source_version, str)
            or not isinstance(source_license, str)
        ):
            raise WordDataError("词语数据 meta 字段类型无效")

        entries: dict[str, WordEntry] = {}
        for key, record in entries_data.items():
            entry = self._parse_entry(
                key,
                record,
                source=source,
                source_version=source_version,
                source_license=source_license,
            )
            if entry is not None:
                entries[key] = entry
        return entries

    def _parse_entry(
        self,
        key: object,
        record: object,
        *,
        source: str,
        source_version: str,
        source_license: str,
    ) -> WordEntry | None:
        if not isinstance(key, str) or len(key) < 2:
            _LOGGER.warning("跳过无效的词语记录键：%r", key)
            return None
        if not isinstance(record, dict):
            _LOGGER.warning("跳过无效的词语记录：%r", key)
            return None
        word = record.get("word", key)
        if not isinstance(word, str) or not word.strip():
            _LOGGER.warning("跳过词形为空的词语记录：%r", key)
            return None
        if normalize_word_key(word) != key:
            _LOGGER.warning("跳过词形与键不一致的词语记录：%r", key)
            return None
        if word == key:
            # 无标点的词与键相同，复用条目键字符串，避免多存一份相同词形。
            word = key
        pinyin = record.get("pinyin")
        if not isinstance(pinyin, str) or not pinyin.strip():
            _LOGGER.warning("跳过拼音无效的词语记录：%r", key)
            return None
        definitions = _string_tuple(record.get("definitions"))
        if definitions is None:
            _LOGGER.warning("跳过释义无效的词语记录：%r", key)
            return None
        try:
            return WordEntry(
                word=word,
                pinyin=pinyin.strip(),
                definitions=definitions,
                source=source,
                source_version=source_version,
                source_license=source_license,
            )
        except ValueError as exc:
            _LOGGER.warning("跳过无效的词语记录 %r：%s", key, exc)
            return None


def _is_string_tuple(values: object) -> bool:
    if not isinstance(values, tuple) or not values:
        return False
    return all(isinstance(value, str) and bool(value.strip()) for value in values)


def _string_tuple(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not value:
        return None
    if not all(isinstance(item, str) and bool(item.strip()) for item in value):
        return None
    return tuple(value)
