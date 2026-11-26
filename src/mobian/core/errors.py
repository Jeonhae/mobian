import httpx


class UserFacingError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnsupportedContentError(UserFacingError):
    pass


class LocalDictionaryMiss(UserFacingError):
    def __init__(self) -> None:
        super().__init__("本地字库未收录")


class LocalMultiRecognitionError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("多字本地识别失败，可手动使用模型识别")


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
    snippet = redact_secret(body.strip(), secret)[:200]
    return UserFacingError(f"请求失败（HTTP {status_code}）：{snippet}")


def map_exception(exc: Exception, *, secret: str | None = None) -> UserFacingError:
    if isinstance(exc, UserFacingError):
        return exc
    if isinstance(exc, httpx.TimeoutException):
        return UserFacingError("请求超时，请检查网络或稍后重试")
    if isinstance(exc, httpx.ConnectError):
        return UserFacingError("无法连接到模型端点，请检查网络与 base URL")
    return UserFacingError(redact_secret(f"请求出错：{exc}", secret))
