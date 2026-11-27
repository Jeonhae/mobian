import base64
import io
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from mobian.core.dictionary import DictionaryEntry, DictionaryRegistry
from mobian.core.errors import (
    LocalDictionaryMiss,
    LocalMultiRecognitionError,
    UserFacingError,
)
from mobian.core.models import TSV_HEADER, Candidate
from mobian.infra.image_renderer import (
    SegmentationResult,
    StrokeSegment,
    StrokeSegmentationResult,
)
from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.unihan import UnihanDictionary
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.services.lookup_service import LookupService
from mobian.services.notebook_service import NotebookService

RESPONSE = {
    "choices": [
        {
            "message": {
                "content": json.dumps(
                    {
                        "char": "龘",
                        "readings": [
                            {"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}
                        ],
                        "classical_examples": ["龘龘，龙行貌。"],
                        "variants": [],
                        "proper_name_reading": "",
                    },
                    ensure_ascii=False,
                )
            }
        }
    ]
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps(RESPONSE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


CANDIDATES = json.dumps(
    {
        "candidates": [
            {"char": "龘", "confidence": 0.92, "evidence": "三龙叠形"},
            {"char": "龖", "confidence": 0.31, "evidence": "双龙并列"},
        ]
    },
    ensure_ascii=False,
)

DEFINITION = json.dumps(
    {
        "char": "龘",
        "readings": [{"pinyin": "dá", "homophones": ["达"], "meanings": ["龙飞之貌"]}],
        "classical_examples": ["龘龘，龙行貌。"],
        "variants": [],
        "proper_name_reading": "",
    },
    ensure_ascii=False,
)


class NoExplanationClient:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def explain_text(self, char: str, facts: str) -> str:
        self.calls.append("explain_text")
        raise AssertionError("dictionary result must not call explain_text")

    def explain_with_hint(self, png: bytes, char: str, facts: str) -> str:
        self.calls.append("explain_with_hint")
        raise AssertionError("dictionary result must not call explain_with_hint")

    def lookup_text(self, char: str) -> str:
        self.calls.append("lookup_text")
        raise AssertionError("dictionary result must not call lookup_text")

    def lookup_with_hint(self, png: bytes, char: str) -> str:
        self.calls.append("lookup_with_hint")
        raise AssertionError("dictionary result must not call lookup_with_hint")


class StaticDictionary:
    def __init__(self, entry: DictionaryEntry | None) -> None:
        self.entry = entry
        self.calls: list[str] = []

    def lookup(self, char: str) -> DictionaryEntry | None:
        self.calls.append(char)
        if self.entry is not None and self.entry.char == char:
            return self.entry
        return None


def _unihan_entry(char: str, definitions: tuple[str, ...] = ("jade",)) -> DictionaryEntry:
    return DictionaryEntry(
        char,
        ("xù",),
        definitions,
        total_strokes=9,
        radical_stroke="96.5",
        source="Unihan",
        source_version="18.0.0",
        source_license="Unicode License V3",
    )


def _chinese_entry(char: str, definitions: tuple[str, ...] = ("yù：犬名",)) -> DictionaryEntry:
    return DictionaryEntry(
        char,
        ("yù",),
        definitions,
        total_strokes=3,
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def _chat_reply(content: str) -> bytes:
    return json.dumps(
        {"choices": [{"message": {"content": content}}]}, ensure_ascii=False
    ).encode()


def _make_handler(bodies: list[str], requests: list[str]):
    class TwoStageHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            requests.append(self.rfile.read(length).decode())
            content = bodies[min(len(requests) - 1, len(bodies) - 1)]
            body = _chat_reply(content)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return TwoStageHandler


@contextmanager
def _running_server(handler):
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _base_url(server: HTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_port}/v1/chat/completions"


def test_local_hit_uses_only_local_recognition(tmp_path: Path):
    requests: list[str] = []
    handler = _make_handler([CANDIDATES, DEFINITION], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
        notebook.save_rows([{"字": "龘", "拼音": "dá", "现代义项": "龙飞之貌"}])
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_lookup=notebook.find_complete_row,
            local_recognizer=FakeLocal([Candidate("龘", 1.0, source="local")]),
        )

        result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])
        assert result.candidates[0].char == "龘"
        assert result.candidates[0].source == "local"
        assert requests == []

        item = lookup.lookup_confirmed(result.candidates[0].char, source_png=b"fake-png")
        assert item.ok()
        assert item.source == "local"
        assert requests == []


def test_local_miss_is_local_without_model_request(tmp_path: Path):
    requests: list[str] = []
    handler = _make_handler([CANDIDATES], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_lookup=notebook.find_complete_row,
            local_recognizer=FakeLocal([Candidate("龘", 1.0, source="local")]),
        )

        result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])
        item = lookup.lookup_confirmed(result.candidates[0].char, source_png=b"fake-png")

        assert isinstance(item.error, LocalDictionaryMiss)
        assert item.source is None
        assert item.explanation is None
        assert requests == []


class FakeLocal:
    def __init__(self, candidates=None, error=None):
        self.candidates = list(candidates or [])
        self.error = error

    def recognize(self, strokes, *, max_candidates=3):
        if self.error is not None:
            raise self.error
        return list(self.candidates)


def test_windows_ink_unique_candidate_skips_vlm():
    class NoVLM:
        def recognize_image(self, png, timeout=None):
            raise AssertionError("unique local candidate must not call VLM")

    lookup = LookupService(
        NoVLM(),
        prepare=lambda p: p,
        local_recognizer=FakeLocal([Candidate("甲", 1.0, source="local")]),
    )
    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲"]
    assert result.candidates[0].source == "local"
    assert result.warning is None


def test_windows_ink_ambiguous_candidates_stay_local():
    requests: list[str] = []
    handler = _make_handler([CANDIDATES], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_recognizer=FakeLocal([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ]),
        )
        result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert requests == []


def test_windows_ink_empty_candidates_stay_local_without_model():
    requests: list[str] = []
    handler = _make_handler([CANDIDATES], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_recognizer=FakeLocal([]),
        )
        result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert result.candidates == []
    assert result.warning is None
    assert requests == []


def test_windows_ink_unavailable_stays_local_without_model():
    requests: list[str] = []
    handler = _make_handler([CANDIDATES], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_recognizer=FakeLocal(
                error=LocalRecognizerUnavailable("未安装中文手写语言包")
            ),
        )
        result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert result.candidates == []
    assert result.warning == "未安装中文手写语言包"
    assert requests == []


def test_multi_prefers_local_ink_top_candidate_without_vlm():
    segments = [
        StrokeSegment(([(10.0, 10.0, 0.5)],), b"png-1"),
        StrokeSegment(([(120.0, 10.0, 0.5)],), b"png-2"),
    ]

    class FakeInk:
        def __init__(self):
            self.calls: list[list] = []

        def recognize(self, strokes, *, max_candidates=3):
            self.calls.append(list(strokes))
            return self.results.pop(0)

    ink = FakeInk()
    ink.results = [
        [Candidate("甲", 1.0, source="local"), Candidate("由", 0.6, source="local")],
        [Candidate("乙", 1.0, source="local")],
    ]

    class NoVLM:
        def __init__(self):
            self.calls: list[str] = []

        def lookup_image(self, png):
            self.calls.append("lookup_image")
            raise AssertionError("multi local hit must not call the model")

        def recognize_image(self, png, *, timeout=None):
            self.calls.append("recognize_image")
            raise AssertionError("multi local hit must not call the model")

        def lookup_text(self, char):
            self.calls.append("lookup_text")
            raise AssertionError("multi local hit must not call the model")

    client = NoVLM()
    rows = {char: {"字": char, "拼音": "x", "现代义项": "义"} for char in ("甲", "乙")}
    lookup = LookupService(
        client,
        prepare=lambda p: p,
        local_lookup=rows.get,
        local_recognizer=ink,
        stroke_segmenter=lambda strokes, size, *, max_segments=12: StrokeSegmentationResult(
            segments, excessive=False
        ),
    )

    items = lookup.lookup_multi(b"full-png", [[(1.0, 1.0, 0.5)]], (200, 100))

    assert client.calls == []
    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert [item.source for item in items] == ["local", "local"]
    assert [item.source_png for item in items] == [b"png-1", b"png-2"]
    assert items[0].warning and "本地识别有多个候选" in items[0].warning
    assert items[1].warning is None
    assert ink.calls == [[[(10.0, 10.0, 0.5)]], [[(120.0, 10.0, 0.5)]]]


def test_multi_raises_local_error_when_ink_unavailable_without_model():
    requests: list[str] = []
    handler = _make_handler([DEFINITION], requests)
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        lookup = LookupService(
            client,
            prepare=lambda p: p,
            local_lookup=lambda char: (_ for _ in ()).throw(
                AssertionError("local lookup must not run when Ink is unavailable")
            ),
            local_recognizer=FakeLocal(
                error=LocalRecognizerUnavailable("未安装中文手写语言包")
            ),
            stroke_segmenter=lambda strokes, size, *, max_segments=12: StrokeSegmentationResult(
                [
                    StrokeSegment(([(10.0, 10.0, 0.5)],), b"png-1"),
                    StrokeSegment(([(120.0, 10.0, 0.5)],), b"png-2"),
                ],
                excessive=False,
            ),
            segmenter=lambda png: SegmentationResult([b"vlm-batch"], excessive=False),
        )

        with pytest.raises(LocalMultiRecognitionError):
            lookup.lookup_multi(b"full-png", [[(1.0, 1.0, 0.5)]], (200, 100))

    assert requests == []


def test_local_stage_returns_before_model_is_called():
    calls: list[float | None] = []

    class BlockingClient:
        def recognize_image(self, png, *, timeout=None):
            calls.append(timeout)
            raise AssertionError("local stage must not call the model")

        def lookup_text(self, char):
            raise AssertionError("not used")

    local = FakeLocal(
        [
            Candidate("甲", 1.0, source="local"),
            Candidate("乙", 0.6, source="local"),
        ]
    )
    service = LookupService(
        BlockingClient(), prepare=lambda p: p, local_recognizer=local
    )

    result = service.recognize_local([[(1.0, 1.0, 0.5)]])

    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert calls == []


def test_model_timeout_keeps_existing_local_candidates():
    class TimeoutClient:
        def recognize_image(self, png, *, timeout=None):
            raise UserFacingError("请求超时")

        def lookup_text(self, char):
            raise AssertionError("not used")

    existing = [
        Candidate("甲", 1.0, source="local"),
        Candidate("乙", 0.6, source="local"),
    ]
    service = LookupService(TimeoutClient(), prepare=lambda p: p)

    result = service.recognize_with_model(b"fake-png", existing, timeout=15.0)

    assert result.candidates == existing
    assert result.warning is not None
    assert "请求超时" in result.warning


def test_lookup_then_save_then_update_dedupes(tmp_path: Path):
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base_url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
        client = LLMClient(LLMConfig(base_url, "fake", "sk-test"), timeout=5)
        lookup = LookupService(client, prepare=lambda p: p)
        items = lookup.lookup_segments([b"fake-png"])
        entry = items[0].entry
        assert entry is not None
        notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
        notebook.save_entries([entry])
        notebook.save_entries([entry])
        rows = notebook.list_rows()
        assert len(rows) == 1
        assert rows[0]["字"] == "龘"
        assert rows[0]["现代义项"] == "dá：龙飞之貌"
    finally:
        server.shutdown()


def test_local_dictionary_hit_uses_chinese_definition_without_model():
    char = "㺷"
    client = NoExplanationClient()
    registry = DictionaryRegistry(
        StaticDictionary(_unihan_entry(char)),
        [StaticDictionary(_chinese_entry(char))],
    )
    service = LookupService(client, prepare=lambda p: p, dictionary=registry)

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.readings == ("xù",)
    assert authoritative.definitions == ("yù：犬名",)
    assert authoritative.total_strokes == 9
    assert authoritative.definition_source == "汉语拼音辞典"
    assert authoritative.definition_source_version == "2021"
    assert authoritative.definition_source_license == "MIT"
    assert authoritative.definition_language == "zh"
    assert item.entry is not None
    assert item.entry.readings[0].pinyin == "xù"
    assert item.entry.readings[0].meanings == ["yù：犬名"]
    assert client.calls == []


def test_local_dictionary_english_fallback_without_model():
    char = "㺷"
    client = NoExplanationClient()
    registry = DictionaryRegistry(
        StaticDictionary(_unihan_entry(char)),
        [StaticDictionary(None)],
    )
    service = LookupService(client, prepare=lambda p: p, dictionary=registry)

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.definitions == ("jade",)
    assert authoritative.definition_source == "Unihan"
    assert authoritative.definition_language == "en"
    assert client.calls == []


def test_only_chinese_primary_keeps_chinese_definition_language_and_label(qtbot):
    from mobian.ui.result_panel import ResultPanel

    chinese = UnihanDictionary(
        resource_name="data/chinese_dictionary.json.gz",
        definition_language="zh",
    )
    client = NoExplanationClient()
    service = LookupService(
        client,
        prepare=lambda p: p,
        dictionary=DictionaryRegistry(chinese),
    )

    item = service.lookup_confirmed("车")

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.source == "汉语拼音辞典"
    assert authoritative.source_version == "2021"
    assert authoritative.source_license == "MIT"
    assert authoritative.definition_source == "汉语拼音辞典"
    assert authoritative.definition_source_version == "2021"
    assert authoritative.definition_source_license == "MIT"
    assert authoritative.definition_language == "zh"

    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    definition_text = panel._cards[0].fact_labels["字库释义"].text()
    assert definition_text.startswith("字库释义（汉语拼音辞典）：")
    assert "英文" not in definition_text
    assert client.calls == []


def test_dictionary_cards_label_chinese_and_english_definition_sources(qtbot):
    from mobian.ui.result_panel import ResultPanel

    char = "㺷"
    client = NoExplanationClient()
    chinese_item = LookupService(
        client,
        prepare=lambda p: p,
        dictionary=DictionaryRegistry(
            StaticDictionary(_unihan_entry(char)),
            [StaticDictionary(_chinese_entry(char))],
        ),
    ).lookup_confirmed(char)
    english_item = LookupService(
        client,
        prepare=lambda p: p,
        dictionary=DictionaryRegistry(StaticDictionary(_unihan_entry(char))),
    ).lookup_confirmed(char)

    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([chinese_item, english_item])

    assert "字库释义（汉语拼音辞典）" in panel._cards[0].fact_labels["字库释义"].text()
    assert "字库释义（Unihan，英文）" in panel._cards[1].fact_labels["字库释义"].text()
    assert client.calls == []


def test_local_dictionary_miss_does_not_call_text_or_explain():
    client = NoExplanationClient()
    service = LookupService(
        client,
        prepare=lambda p: p,
        dictionary=DictionaryRegistry(StaticDictionary(None)),
    )

    item = service.lookup_confirmed("龘")

    assert isinstance(item.error, LocalDictionaryMiss)
    assert not item.ok()
    assert item.source is None
    assert item.explanation is None
    assert client.calls == []


def _real_dictionary_registry() -> DictionaryRegistry:
    return DictionaryRegistry(
        UnihanDictionary(),
        [
            UnihanDictionary(
                resource_name="data/chinese_dictionary.json.gz",
                definition_language="zh",
                source_name="汉语拼音辞典",
            )
        ],
    )


def test_real_sources_prefer_chinese_definitions_and_save(tmp_path: Path):
    char = "车"
    client = NoExplanationClient()
    service = LookupService(
        client, prepare=lambda p: p, dictionary=_real_dictionary_registry()
    )

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.source == "Unihan"
    assert authoritative.definition_source == "汉语拼音辞典"
    assert authoritative.definition_language == "zh"
    assert any("chē" in definition for definition in authoritative.definitions)
    assert all("cart" not in definition for definition in authoritative.definitions)
    assert client.calls == []

    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    assert item.entry is not None
    notebook.save_entries([item.entry])
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == char
    assert "chē" in rows[0]["现代义项"]
    assert "cart" not in rows[0]["现代义项"]


def test_real_unihan_english_fallback_save_keeps_english_text(tmp_path: Path):
    char = "㺷"
    client = NoExplanationClient()
    service = LookupService(
        client, prepare=lambda p: p, dictionary=_real_dictionary_registry()
    )

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.source == "Unihan"
    assert authoritative.definition_source == "Unihan"
    assert authoritative.definition_language == "en"
    assert any("jade" in definition for definition in authoritative.definitions)
    assert client.calls == []

    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    assert item.entry is not None
    notebook.save_entries([item.entry])
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == char
    assert "jade" in rows[0]["现代义项"]


def test_reading_only_entry_is_local_without_model_explanation():
    char = "\U00020003"
    client = NoExplanationClient()
    service = LookupService(
        client, prepare=lambda p: p, dictionary=UnihanDictionary()
    )

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    assert item.warning == "字库未提供释义"
    assert item.authoritative is not None
    assert item.authoritative.char == char
    assert item.authoritative.readings == ("qiě",)
    assert item.authoritative.definitions == ()
    assert item.authoritative.has_definitions is False
    assert item.entry is not None
    assert item.entry.readings[0].pinyin == "qiě"
    assert item.entry.readings[0].meanings == []

    row = item.display_row()
    assert set(row) == set(TSV_HEADER)
    assert row["拼音"] == "qiě"
    assert row["现代义项"] == ""
    assert client.calls == []


def _definition(char: str, pinyin: str, meaning: str) -> str:
    return json.dumps(
        {
            "char": char,
            "readings": [
                {"pinyin": pinyin, "homophones": [], "meanings": [meaning]}
            ],
            "classical_examples": [],
            "variants": [],
            "proper_name_reading": "",
        },
        ensure_ascii=False,
    )


def _request_image(request: str) -> Image.Image:
    payload = json.loads(request)
    url = payload["messages"][1]["content"][1]["image_url"]["url"]
    raw = base64.b64decode(url.split(",", 1)[1])
    return Image.open(io.BytesIO(raw)).convert("L")


def test_multi_with_model_uses_content_cropped_segments_in_order():
    image = Image.new("RGB", (2000, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([800, 100, 829, 199], fill="black")
    draw.rectangle([870, 100, 949, 199], fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    full = buffer.getvalue()

    requests: list[str] = []
    handler = _make_handler(
        [_definition("甲", "jiǎ", "铠甲"), _definition("乙", "yǐ", "天干")],
        requests,
    )
    with _running_server(handler) as server:
        client = LLMClient(LLMConfig(_base_url(server), "fake", "sk-test"), timeout=5)
        lookup = LookupService(client, local_lookup=lambda char: None)
        items = lookup.lookup_multi_with_model(full)

    assert [item.display_row()["字"] for item in items] == ["甲", "乙"]
    assert [item.source for item in items] == ["model-unverified"] * 2
    assert all(item.warning and "已使用模型识别" in item.warning for item in items)
    assert len(requests) == 2
    assert all("image_url" in request for request in requests)

    source_sizes = [Image.open(io.BytesIO(item.source_png)).size for item in items]
    assert all(width < 300 for width, _ in source_sizes)
    assert source_sizes[0][0] < source_sizes[1][0]
    for item in items:
        source = Image.open(io.BytesIO(item.source_png)).convert("L")
        assert source.getextrema()[0] < 200

    prepared = [_request_image(request) for request in requests]
    assert all(image.getextrema()[0] < 200 for image in prepared)
    assert prepared[0].height > prepared[1].height


class _FavoriteWindowSettings:
    def is_configured(self) -> bool:
        return False


class _FavoriteWindowLookup:
    pass


def test_favorite_star_persists_across_requery_with_real_notebook(qtbot, tmp_path: Path):
    from mobian.core.models import RareCharEntry, Reading
    from mobian.services.lookup_service import LookupItem
    from mobian.ui.main_window import MainWindow

    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(
        _FavoriteWindowSettings(), _FavoriteWindowLookup(), notebook
    )
    qtbot.addWidget(window)
    window.show()

    item = LookupItem(
        entry=RareCharEntry(
            "龘", [Reading("dá", [], ["龙飞之貌"])], updated_at="t"
        ),
        error=None,
        source_png=b"png",
    )

    window._on_items([item])
    card = window.result_panel._cards[0]
    assert card.favorite_button.text() == "☆"

    card.favorite_button.click()

    assert card.favorite_button.text() == "★"
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == "龘"

    window._on_items([item])

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert [row["字"] for row in notebook.list_rows()] == ["龘"]

