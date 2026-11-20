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
    redacted = redact_secret(text, "sk-test-123")
    assert "sk-test-123" not in redacted
    assert redacted.count("***") >= 2


def test_secret_straddling_snippet_boundary_does_not_leak():
    secret = "sk-test-123"
    body = "x" * 190 + secret + " tail"
    message = map_http_error(400, body, secret=secret).message
    for end in range(2, len(secret) + 1):
        assert secret[:end] not in message
    prefix = "请求失败（HTTP 400）："
    assert message.startswith(prefix)
    assert len(message) - len(prefix) <= 200
