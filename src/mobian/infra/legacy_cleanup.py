import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

LEGACY_CONFIG_KEYS = ("base_url", "model", "api_key", "api-key")
LEGACY_CREDENTIAL_TARGETS = ("mobian", "api-key@mobian")
LEGACY_CREDENTIAL_USERNAME = "api-key"


class CredentialBackend(Protocol):
    def username(self, target: str) -> str | None: ...

    def delete(self, target: str) -> None: ...


@dataclass(frozen=True)
class LegacyModelData:
    config: bool = False
    credential: bool = False

    @property
    def found(self) -> bool:
        return self.config or self.credential


@dataclass(frozen=True)
class LegacyCleanupResult:
    config_removed: bool = False
    credentials_removed: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass
class _WindowsCredentialApi:
    ctypes_module: Any
    credential_type: Any
    cred_read: Any
    cred_free: Any
    cred_delete: Any


def _read_config(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def legacy_config_has_model(path: Path) -> bool:
    data = _read_config(path)
    if data is None:
        return False
    return any(key in data for key in LEGACY_CONFIG_KEYS)


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def clean_legacy_config(path: Path) -> bool:
    data = _read_config(path)
    if data is None:
        return False
    if not any(key in data for key in LEGACY_CONFIG_KEYS):
        return False
    for key in LEGACY_CONFIG_KEYS:
        data.pop(key, None)
    _atomic_write_json(path, data)
    return True


class LegacyCredentialCleaner:
    def __init__(self, backend: CredentialBackend) -> None:
        self.backend = backend

    def _matching_targets(self) -> tuple[str, ...]:
        matches = []
        for target in LEGACY_CREDENTIAL_TARGETS:
            if self.backend.username(target) == LEGACY_CREDENTIAL_USERNAME:
                matches.append(target)
        return tuple(matches)

    def has_legacy_api_key(self) -> bool:
        return bool(self._matching_targets())

    def delete_legacy_api_key(self) -> tuple[str, ...]:
        removed = []
        for target in self._matching_targets():
            self.backend.delete(target)
            removed.append(target)
        return tuple(removed)


class WindowsCredentialBackend:
    _CRED_TYPE_GENERIC = 1
    _ERROR_NOT_FOUND = 1168

    def __init__(self) -> None:
        self._api: _WindowsCredentialApi | None = None

    def _load_api(self) -> _WindowsCredentialApi:
        if self._api is not None:
            return self._api
        import ctypes
        from ctypes import wintypes

        class CredentialW(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD),
                ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR),
                ("LastWritten", wintypes.FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        cred_read = advapi32.CredReadW
        cred_read.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(CredentialW)),
        ]
        cred_read.restype = wintypes.BOOL
        cred_free = advapi32.CredFree
        cred_free.argtypes = [ctypes.c_void_p]
        cred_free.restype = None
        cred_delete = advapi32.CredDeleteW
        cred_delete.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        cred_delete.restype = wintypes.BOOL
        self._api = _WindowsCredentialApi(
            ctypes_module=ctypes,
            credential_type=CredentialW,
            cred_read=cred_read,
            cred_free=cred_free,
            cred_delete=cred_delete,
        )
        return self._api

    def username(self, target: str) -> str | None:
        api = self._load_api()
        pointer = api.ctypes_module.POINTER(api.credential_type)()
        if not api.cred_read(
            target,
            self._CRED_TYPE_GENERIC,
            0,
            api.ctypes_module.byref(pointer),
        ):
            return None
        try:
            name = pointer.contents.UserName
            return str(name) if name is not None else None
        finally:
            api.cred_free(api.ctypes_module.cast(pointer, api.ctypes_module.c_void_p))

    def delete(self, target: str) -> None:
        api = self._load_api()
        if api.cred_delete(target, self._CRED_TYPE_GENERIC, 0):
            return
        error = api.ctypes_module.get_last_error()
        if error == self._ERROR_NOT_FOUND:
            return
        raise OSError(error, "CredDeleteW failed")


def detect_legacy_model_data(
    config_path: Path, cleaner: LegacyCredentialCleaner
) -> LegacyModelData:
    config_has_model = legacy_config_has_model(config_path)
    try:
        credential_has_key = cleaner.has_legacy_api_key()
    except Exception:
        credential_has_key = False
    return LegacyModelData(config=config_has_model, credential=credential_has_key)


def clean_legacy_model_data(
    config_path: Path,
    cleaner: LegacyCredentialCleaner,
    data: LegacyModelData,
) -> LegacyCleanupResult:
    warnings: list[str] = []
    config_removed = False
    credentials_removed: tuple[str, ...] = ()
    if data.config:
        try:
            config_removed = clean_legacy_config(config_path)
        except Exception:
            warnings.append("旧模型配置清理失败")
    if data.credential:
        try:
            credentials_removed = cleaner.delete_legacy_api_key()
        except Exception:
            warnings.append("旧模型密钥清理失败")
    return LegacyCleanupResult(
        config_removed=config_removed,
        credentials_removed=credentials_removed,
        warnings=tuple(warnings),
    )
