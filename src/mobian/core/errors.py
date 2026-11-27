class UserFacingError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class LocalDictionaryMiss(UserFacingError):
    def __init__(self) -> None:
        super().__init__("本地字库未收录")


class LocalMultiRecognitionError(UserFacingError):
    def __init__(self) -> None:
        super().__init__("多字本地识别失败，请重写或逐字查询")


def map_exception(exc: Exception) -> UserFacingError:
    if isinstance(exc, UserFacingError):
        return exc
    return UserFacingError(f"查询出错：{exc}")
