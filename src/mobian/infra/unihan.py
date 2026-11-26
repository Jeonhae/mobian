import gzip
import json
import logging
import zlib
from importlib import resources
from pathlib import Path

from mobian.core.dictionary import DictionaryEntry

_LOGGER = logging.getLogger("mobian.unihan")
_DEFAULT_DATA_RESOURCE = "data/unihan.json.gz"


class UnihanDataError(RuntimeError):
    pass


class UnihanDictionary:
    def __init__(
        self,
        data_path: Path | None = None,
        resource_name: str | None = None,
        definition_language: str = "en",
        source_name: str = "Unihan",
    ) -> None:
        self._data_path = data_path
        self._resource_name = (
            _DEFAULT_DATA_RESOURCE if resource_name is None else resource_name
        )
        self._definition_language = definition_language
        self._source_name = source_name
        self._entries: dict[str, DictionaryEntry] | None = None

    def ensure_loaded(self) -> None:
        self._ensure_loaded()

    def lookup(self, char: str) -> DictionaryEntry | None:
        if not isinstance(char, str) or len(char) != 1 or not char.strip():
            return None
        return self._ensure_loaded().get(char)

    def _ensure_loaded(self) -> dict[str, DictionaryEntry]:
        if self._entries is None:
            self._entries = self._load()
        return self._entries

    def _read_bytes(self) -> bytes:
        if self._data_path is None:
            try:
                resource = resources.files("mobian").joinpath(self._resource_name)
                return resource.read_bytes()
            except (OSError, ModuleNotFoundError) as exc:
                raise UnihanDataError(
                    f"无法读取内置 {self._source_name} 数据文件"
                ) from exc
        try:
            return self._data_path.read_bytes()
        except OSError as exc:
            raise UnihanDataError(
                f"无法读取 {self._source_name} 数据文件：{self._data_path}"
            ) from exc

    def _load(self) -> dict[str, DictionaryEntry]:
        raw = self._read_bytes()
        try:
            payload = json.loads(gzip.decompress(raw).decode("utf-8"))
        except (
            OSError,
            EOFError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            zlib.error,
        ) as exc:
            raise UnihanDataError(f"{self._source_name} 数据文件无法解析") from exc
        if not isinstance(payload, dict):
            raise UnihanDataError(f"{self._source_name} 数据顶层必须是对象")
        meta = payload.get("meta")
        entries_data = payload.get("entries")
        if not isinstance(meta, dict) or not isinstance(entries_data, dict):
            raise UnihanDataError(
                f"{self._source_name} 数据缺少有效的 meta 或 entries"
            )
        source = meta.get("source", "Unihan")
        source_version = meta.get("source_version", "")
        source_license = meta.get("license", "")
        if (
            not isinstance(source, str)
            or not isinstance(source_version, str)
            or not isinstance(source_license, str)
        ):
            raise UnihanDataError(f"{self._source_name} meta 字段类型无效")

        entries: dict[str, DictionaryEntry] = {}
        for key, record in entries_data.items():
            entry = self._parse_entry(
                key,
                record,
                source=source,
                source_version=source_version,
                source_license=source_license,
                definition_language=self._definition_language,
            )
            if entry is not None:
                entries[entry.char] = entry
        return entries

    def _parse_entry(
        self,
        key: object,
        record: object,
        *,
        source: str,
        source_version: str,
        source_license: str,
        definition_language: str,
    ) -> DictionaryEntry | None:
        if not isinstance(key, str) or len(key) != 1:
            _LOGGER.warning("跳过无效的 %s 记录键：%r", self._source_name, key)
            return None
        if not isinstance(record, dict):
            _LOGGER.warning("跳过无效的 %s 记录：%r", self._source_name, key)
            return None
        char = record.get("char", key)
        if not isinstance(char, str) or len(char) != 1 or char != key:
            _LOGGER.warning("跳过字符不一致的 %s 记录：%r", self._source_name, key)
            return None
        readings = _string_tuple(record.get("readings"))
        definitions = _string_tuple(record.get("definitions"))
        if readings is None or definitions is None:
            _LOGGER.warning(
                "跳过读音或释义类型无效的 %s 记录：%r", self._source_name, char
            )
            return None
        total_strokes = record.get("total_strokes")
        if total_strokes is not None and (
            isinstance(total_strokes, bool) or not isinstance(total_strokes, int)
        ):
            _LOGGER.warning("跳过笔画类型无效的 %s 记录：%r", self._source_name, char)
            return None
        radical_stroke = record.get("radical_stroke")
        if radical_stroke is not None and not isinstance(radical_stroke, str):
            _LOGGER.warning(
                "跳过部首笔画类型无效的 %s 记录：%r", self._source_name, char
            )
            return None
        try:
            return DictionaryEntry(
                char=char,
                readings=readings,
                definitions=definitions,
                total_strokes=total_strokes,
                radical_stroke=radical_stroke,
                source=source,
                source_version=source_version,
                source_license=source_license,
                definition_language=definition_language,
            )
        except ValueError as exc:
            _LOGGER.warning(
                "跳过无效的 %s 记录 %r：%s", self._source_name, char, exc
            )
            return None


def _string_tuple(value: object) -> tuple[str, ...] | None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return None
    if any(not item.strip() for item in value):
        return None
    return tuple(value)
