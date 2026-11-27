class ModelOutputError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def normalize_char(raw: str) -> str:
    char = raw.strip()
    if len(char) != 1:
        raise ModelOutputError("识别结果必须恰好是一个字，请修正后重试")
    return char
