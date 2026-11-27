from mobian.core.errors import (
    LocalDictionaryMiss,
    LocalMultiRecognitionError,
    UserFacingError,
    map_exception,
)


def test_map_exception_returns_user_facing_error_unchanged():
    error = UserFacingError("本地字库未收录")
    assert map_exception(error) is error


def test_map_exception_wraps_unexpected_error():
    message = map_exception(ValueError("boom")).message
    assert "查询出错" in message
    assert "boom" in message


def test_local_dictionary_miss_message():
    assert LocalDictionaryMiss().message == "本地字库未收录"


def test_local_multi_recognition_error_is_local_only():
    message = LocalMultiRecognitionError().message
    assert "多字本地识别失败" in message
    assert "模型" not in message
