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


def test_test_connection_sends_decodable_png():
    import io

    from PIL import Image

    seen = {}

    def handler(request):
        body = json.loads(request.content)
        content = body["messages"][-1]["content"]
        image_part = next(part for part in content if part["type"] == "image_url")
        raw = base64.b64decode(image_part["image_url"]["url"].split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            seen["size"] = image.size
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    make_client(handler).test_connection()
    assert seen["size"][0] > 0 and seen["size"][1] > 0


def test_test_connection_uses_short_timeout():
    seen = {}

    def handler(request):
        seen["timeout"] = request.extensions["timeout"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    make_client(handler).test_connection()
    assert seen["timeout"]["read"] == 10.0


def test_config_repr_hides_api_key():
    assert "sk-test" not in repr(CONFIG)


def test_recognize_image_sends_image_and_recognition_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert make_client(handler).recognize_image(PNG) == "{}"
    body = seen["body"]
    assert "候选" in body["messages"][0]["content"]
    content = body["messages"][-1]["content"]
    assert any(part["type"] == "image_url" for part in content)


def test_recognize_image_uses_given_timeout():
    seen = {}

    def handler(request):
        seen["timeout"] = request.extensions["timeout"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    make_client(handler).recognize_image(PNG, timeout=15.0)
    assert seen["timeout"]["read"] == 15.0


def test_lookup_text_uses_text_prompt_not_vision_prompt():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    make_client(handler).lookup_text("龘")
    system = seen["body"]["messages"][0]["content"]
    assert "解释" in system
    assert "识别图中的字" not in system


def test_explain_text_sends_dictionary_facts_and_constraints():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert make_client(handler).explain_text("㺷", "读音：xù\n定义：jade") == "{}"
    text = json.dumps(seen["body"], ensure_ascii=False)
    assert "㺷" in text
    assert "xù" in text
    assert "不得新增" in text or "不能新增" in text


def test_explain_with_hint_sends_dictionary_facts_and_image():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    assert (
        make_client(handler).explain_with_hint(PNG, "㺷", "读音：xù\n定义：jade")
        == "{}"
    )
    body = seen["body"]
    system = body["messages"][0]["content"]
    assert "不得新增" in system or "不能新增" in system
    content = body["messages"][-1]["content"]
    text_part = next(part for part in content if part["type"] == "text")
    assert "㺷" in text_part["text"]
    assert "xù" in text_part["text"]
    assert "jade" in text_part["text"]
    image_part = next(part for part in content if part["type"] == "image_url")
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")
    assert base64.b64encode(PNG).decode() in image_part["image_url"]["url"]
