from datetime import datetime, timezone

import pytest

from mobian.core.errors import UnsupportedContentError, UserFacingError
from mobian.infra.image_renderer import SegmentationResult
from mobian.services.lookup_service import LookupService, TooManySegmentsError

JSON = (
    '{"char":"龘","readings":[{"pinyin":"dá","homophones":["达"],"meanings":["龙飞之貌"]}],'
    '"classical_examples":[],"variants":[],"proper_name_reading":""}'
)


class FakeClient:
    def __init__(self, replies=None):
        self.replies = list(replies or [JSON])
        self.hint_calls = []

    def lookup_image(self, png):
        return self.replies.pop(0)

    def lookup_text(self, char):
        return JSON

    def lookup_with_hint(self, png, char):
        self.hint_calls.append((png, char))
        return JSON


def fixed_now():
    return datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)


def test_lookup_single_parses_entry():
    service = LookupService(FakeClient(), now=fixed_now)
    entry = service.lookup_single(b"png")
    assert entry.char == "龘"
    assert entry.updated_at == "2026-11-20T10:00:00+00:00"


def test_lookup_single_reports_validation_message_without_request_prefix():
    bad = (
        '{"char":"龘","readings":[{"pinyin":"dá","meanings":["龙飞之貌"]}],'
        '"classical_examples":123}'
    )
    service = LookupService(FakeClient([bad]), now=fixed_now)
    with pytest.raises(UserFacingError) as exc:
        service.lookup_single(b"png")
    assert "classical_examples" in exc.value.message
    assert not exc.value.message.startswith("请求出错")


def test_lookup_multi_preserves_order_and_partial_failure():
    client = FakeClient([JSON, "bad json"])
    service = LookupService(
        client,
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a", b"b"], excessive=False),
    )
    items = service.lookup_multi(b"png")
    assert items[0].ok() and items[0].entry.char == "龘"
    assert not items[1].ok() and items[1].error is not None
    assert items[1].source_png == b"b"


def test_lookup_multi_raises_when_too_many_segments():
    service = LookupService(
        FakeClient(),
        now=fixed_now,
        segmenter=lambda png: SegmentationResult([b"a"] * 13, excessive=True),
    )
    with pytest.raises(TooManySegmentsError) as exc:
        service.lookup_multi(b"png")
    assert exc.value.count == 13
    assert len(exc.value.segments) == 13


def test_relookup_uses_text_and_overrides_char():
    service = LookupService(FakeClient(), now=fixed_now)
    entry = service.relookup("甲")
    assert entry.char == "甲"


def test_relookup_falls_back_to_image_hint():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    client = TextUnsupported()
    service = LookupService(client, now=fixed_now)
    entry = service.relookup("乙", source_png=b"img")
    assert entry.char == "乙"
    assert client.hint_calls == [(b"img", "乙")]


def test_relookup_without_image_reraises_unsupported():
    class TextUnsupported(FakeClient):
        def lookup_text(self, char):
            raise UnsupportedContentError("no text")

    service = LookupService(TextUnsupported(), now=fixed_now)
    with pytest.raises(UnsupportedContentError):
        service.relookup("乙")
