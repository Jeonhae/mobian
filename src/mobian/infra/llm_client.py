import base64
import io
import time
from dataclasses import dataclass, field

import httpx
from PIL import Image

from mobian.core.errors import (
    UnsupportedContentError,
    UserFacingError,
    map_exception,
    map_http_error,
)
from mobian.infra.timing import log_timing

SYSTEM_PROMPT = (
    "你是中文古籍与文字学助手。识别图中的字，只输出 JSON，不要 Markdown。"
    'JSON 结构：{"char":字符串,"readings":[{"pinyin":字符串,'
    '"homophones":字符串数组,"meanings":字符串数组}],'
    '"classical_examples":字符串数组,"variants":字符串数组,'
    '"proper_name_reading":字符串}。'
    "所有字段都必须出现；数组字段即使只有一项也用数组。"
    "char 必须恰好一个字；不要编造；例句尽量注明出处。"
)

RECOGNITION_SYSTEM_PROMPT = (
    "你是中文古籍与文字学助手。只识别图中的字样形状，"
    "给出最可能的候选字，只输出 JSON，不要 Markdown。"
    'JSON 结构：{"candidates":[{"char":字符串,"confidence":数值,'
    '"evidence":字符串}]}。'
    "只回答候选字，不输出读音或义项；char 必须恰好一个字；"
    "confidence 范围 0 到 1；evidence 简要说明字形依据。"
)

TEXT_SYSTEM_PROMPT = (
    "你是中文古籍与文字学助手。解释给出的字，只输出 JSON，不要 Markdown。"
    'JSON 结构：{"char":字符串,"readings":[{"pinyin":字符串,'
    '"homophones":字符串数组,"meanings":字符串数组}],'
    '"classical_examples":字符串数组,"variants":字符串数组,'
    '"proper_name_reading":字符串}。'
    "所有字段都必须出现；数组字段即使只有一项也用数组。"
    "char 必须恰好一个字；不要编造；例句尽量注明出处。"
)

DICTIONARY_SYSTEM_PROMPT = (
    "你是中文古籍与文字学助手。只能依据给定字库事实解释，不得新增或改写读音，"
    "只输出 JSON，不要 Markdown。"
    'JSON 结构：{"char":字符串,"readings":[{"pinyin":字符串,'
    '"homophones":字符串数组,"meanings":字符串数组}],'
    '"classical_examples":字符串数组,"variants":字符串数组,'
    '"proper_name_reading":字符串}。'
    "所有字段都必须出现；数组字段即使只有一项也用数组。"
    "char 必须恰好一个字；readings 的拼音必须来自字库，不得新增或改写；"
    "可以把字库定义翻译整理成中文，但不得编造读音或义项。"
)

def _make_test_png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
    return buffer.getvalue()


TEST_PNG = _make_test_png()


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    api_key: str = field(repr=False)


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

    def _post(
        self,
        messages: list[dict],
        *,
        text_only: bool = False,
        timeout: float | None = None,
        image_bytes: int | None = None,
    ) -> str:
        mode = "text" if text_only else "image"
        started = time.perf_counter()
        log_timing(
            "http_start",
            0,
            mode=mode,
            model=self.config.model,
            image_bytes=image_bytes or 0,
        )
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        body = {"model": self.config.model, "messages": messages, "temperature": 0.2}
        try:
            if timeout is None:
                response = self._client.post(
                    self.config.base_url, headers=headers, json=body
                )
            else:
                response = self._client.post(
                    self.config.base_url, headers=headers, json=body, timeout=timeout
                )
        except Exception as exc:
            log_timing(
                "http_error",
                (time.perf_counter() - started) * 1000,
                mode=mode,
                error=type(exc).__name__,
            )
            raise map_exception(exc, secret=self.config.api_key) from exc
        log_timing(
            "http_response",
            (time.perf_counter() - started) * 1000,
            mode=mode,
            status=response.status_code,
        )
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
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "请识别并解释图中的字。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages, image_bytes=len(png))

    def recognize_image(self, png: bytes, *, timeout: float | None = None) -> str:
        data_url = "data:image/png;base64," + base64.b64encode(png).decode()
        messages: list[dict] = [
            {"role": "system", "content": RECOGNITION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "只识别图中的字，给出候选。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages, timeout=timeout, image_bytes=len(png))

    def lookup_text(self, char: str) -> str:
        messages: list[dict] = [
            {"role": "system", "content": TEXT_SYSTEM_PROMPT},
            {"role": "user", "content": f"请解释这个字：{char}"},
        ]
        return self._post(messages, text_only=True)

    def explain_text(self, char: str, facts: str) -> str:
        messages: list[dict] = [
            {"role": "system", "content": DICTIONARY_SYSTEM_PROMPT},
            {"role": "user", "content": f"字符：{char}\n字库事实：\n{facts}"},
        ]
        return self._post(messages, text_only=True)

    def explain_with_hint(self, png: bytes, char: str, facts: str) -> str:
        data_url = "data:image/png;base64," + base64.b64encode(png).decode()
        messages: list[dict] = [
            {"role": "system", "content": DICTIONARY_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"字符：{char}\n字库事实：\n{facts}",
                    },
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages, image_bytes=len(png))

    def lookup_with_hint(self, png: bytes, char: str) -> str:
        data_url = "data:image/png;base64," + base64.b64encode(png).decode()
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"图中的字应为 {char}，请以该字为准解释。"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            },
        ]
        return self._post(messages, image_bytes=len(png))

    def test_connection(self, *, timeout: float = 10.0) -> None:
        data_url = "data:image/png;base64," + base64.b64encode(TEST_PNG).decode()
        messages: list[dict] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "回复 OK"},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]
        self._post(messages, timeout=timeout, image_bytes=len(TEST_PNG))

