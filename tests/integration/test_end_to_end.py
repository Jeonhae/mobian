import gzip
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt

from mobian.core.dictionary import DictionaryEntry, DictionaryRegistry
from mobian.core.errors import LocalDictionaryMiss, LocalMultiRecognitionError
from mobian.core.models import TSV_HEADER, Candidate
from mobian.infra.image_renderer import (
    StrokeSegment,
    StrokeSegmentationResult,
)
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.unihan import UnihanDictionary
from mobian.infra.windows_ink import LocalRecognizerUnavailable
from mobian.infra.word_dictionary import WordDictionary
from mobian.services.lookup_service import LookupService
from mobian.services.notebook_service import NotebookService


def _show_ready(panel, items, mode=None):
    from mobian.core.recognition import RecognitionMode
    from mobian.ui.result_panel import GroupResultView, GroupStatus

    panel.set_group_states(
        [
            GroupResultView(index, GroupStatus.READY, item)
            for index, item in enumerate(items)
        ],
        RecognitionMode.SINGLE if mode is None else mode,
    )


def _show_ready_window(window, items, *, mode=None, chars=None):
    from mobian.core.recognition import RecognitionMode

    window._favorite_chars, _ = window._load_favorite_chars()
    window._group_generations = [0] * len(items)
    window._group_candidate_warnings = [None] * len(items)
    window._group_recognition_warnings = [None] * len(items)
    window._group_empty = [False] * len(items)
    if mode is not None:
        window._query_mode = mode
        window.mode_multi.setChecked(mode == RecognitionMode.MULTI)
    window._current_chars = list(chars or [])
    _show_ready(window.result_panel, items, mode)
    window.result_panel.set_favorite_chars(window._favorite_chars)
    window._refresh_status()


def _show_multi_ready_window(window, chars):
    from mobian.core.models import RareCharEntry, Reading
    from mobian.core.recognition import RecognitionMode
    from mobian.services.lookup_service import LookupItem

    items = [
        LookupItem(
            entry=RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t"),
            error=None,
            source_png=b"png",
            source="local-dictionary",
            confirmed_char=char,
        )
        for char in chars
    ]
    _show_ready_window(window, items, mode=RecognitionMode.MULTI, chars=chars)
    window._refresh_word()


def _write_word_data(path: Path, entries: dict[str, dict[str, object]]) -> None:
    payload = {
        "meta": {
            "source": "汉语拼音辞典",
            "source_version": "2021",
            "license": "MIT",
        },
        "entries": entries,
    }
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)


def _word_entry(word: str, pinyin: str, definition: str) -> dict[str, object]:
    return {
        "word": word,
        "pinyin": pinyin,
        "definitions": [definition],
    }


class FakeLocal:
    def __init__(self, candidates=None, error=None):
        self.candidates = list(candidates or [])
        self.error = error

    def recognize(self, strokes, *, max_candidates=3):
        if self.error is not None:
            raise self.error
        return list(self.candidates)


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


def test_local_hit_uses_only_local_sources(tmp_path: Path):
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    notebook.save_rows([{"字": "龘", "拼音": "dá", "现代义项": "龙飞之貌"}])
    lookup = LookupService(
        local_lookup=notebook.find_complete_row,
        local_recognizer=FakeLocal([Candidate("龘", 1.0, source="local")]),
    )

    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])
    assert result.candidates[0].char == "龘"
    assert result.candidates[0].source == "local"

    item = lookup.lookup_confirmed(result.candidates[0].char, source_png=b"fake-png")
    assert item.ok()
    assert item.source == "local"
    assert not hasattr(lookup, "client")


def test_local_miss_is_local_only(tmp_path: Path):
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    lookup = LookupService(
        local_lookup=notebook.find_complete_row,
        local_recognizer=FakeLocal([Candidate("龘", 1.0, source="local")]),
    )

    item = lookup.lookup_confirmed("龘", source_png=b"fake-png")

    assert isinstance(item.error, LocalDictionaryMiss)
    assert item.source is None
    assert item.explanation is None


def test_local_unique_candidate_stays_local():
    lookup = LookupService(
        local_recognizer=FakeLocal([Candidate("甲", 1.0, source="local")]),
    )
    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲"]
    assert result.candidates[0].source == "local"
    assert result.warning is None


def test_local_ambiguous_candidates_stay_local():
    lookup = LookupService(
        local_recognizer=FakeLocal(
            [
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ]
        ),
    )
    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert [c.char for c in result.candidates] == ["甲", "乙"]


def test_local_empty_candidates_stay_local():
    lookup = LookupService(local_recognizer=FakeLocal([]))
    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert result.candidates == []
    assert result.warning is None


def test_windows_ink_unavailable_stays_local():
    lookup = LookupService(
        local_recognizer=FakeLocal(
            error=LocalRecognizerUnavailable("未安装中文手写语言包")
        ),
    )
    result = lookup.recognize_single(b"fake-png", [[(1.0, 1.0, 0.5)]])

    assert result.candidates == []
    assert result.warning == "未安装中文手写语言包"


def test_multi_prefers_local_ink_top_candidate():
    segments = [
        StrokeSegment(([(10.0, 10.0, 0.5)],), b"png-1"),
        StrokeSegment(([(120.0, 10.0, 0.5)],), b"png-2"),
    ]

    class FakeInk:
        def __init__(self):
            self.calls: list[list] = []
            self.results = [
                [
                    Candidate("甲", 1.0, source="local"),
                    Candidate("由", 0.6, source="local"),
                ],
                [Candidate("乙", 1.0, source="local")],
            ]

        def recognize(self, strokes, *, max_candidates=3):
            self.calls.append(list(strokes))
            return self.results.pop(0)

    ink = FakeInk()
    rows = {char: {"字": char, "拼音": "x", "现代义项": "义"} for char in ("甲", "乙")}
    lookup = LookupService(
        local_lookup=rows.get,
        local_recognizer=ink,
        stroke_segmenter=lambda strokes, size, *, max_segments=12: StrokeSegmentationResult(
            segments, excessive=False
        ),
    )

    items = lookup.lookup_multi(b"full-png", [[(1.0, 1.0, 0.5)]], (200, 100))

    assert [item.confirmed_char for item in items] == ["甲", "乙"]
    assert [item.source for item in items] == ["local", "local"]
    assert [item.source_png for item in items] == [b"png-1", b"png-2"]
    assert items[0].warning and "本地识别有多个候选" in items[0].warning
    assert items[1].warning is None
    assert ink.calls == [[[(10.0, 10.0, 0.5)]], [[(120.0, 10.0, 0.5)]]]


def test_multi_raises_local_error_when_ink_unavailable():
    lookup = LookupService(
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
    )

    with pytest.raises(LocalMultiRecognitionError):
        lookup.lookup_multi(b"full-png", [[(1.0, 1.0, 0.5)]], (200, 100))


def test_lookup_then_save_then_update_dedupes(tmp_path: Path):
    lookup = LookupService(
        dictionary=DictionaryRegistry(StaticDictionary(_unihan_entry("龘")))
    )
    item = lookup.lookup_confirmed("龘")
    entry = item.entry
    assert entry is not None

    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    notebook.save_entries([entry])
    notebook.save_entries([entry])
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == "龘"
    assert "jade" in rows[0]["现代义项"]


def test_local_dictionary_hit_uses_chinese_definition():
    char = "㺷"
    registry = DictionaryRegistry(
        StaticDictionary(_unihan_entry(char)),
        [StaticDictionary(_chinese_entry(char))],
    )
    service = LookupService(dictionary=registry)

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


def test_local_dictionary_english_fallback():
    char = "㺷"
    registry = DictionaryRegistry(
        StaticDictionary(_unihan_entry(char)),
        [StaticDictionary(None)],
    )
    service = LookupService(dictionary=registry)

    item = service.lookup_confirmed(char)

    assert item.ok()
    assert item.source == "local-dictionary"
    assert item.explanation is None
    authoritative = item.authoritative
    assert authoritative is not None
    assert authoritative.definitions == ("jade",)
    assert authoritative.definition_source == "Unihan"
    assert authoritative.definition_language == "en"


def test_only_chinese_primary_keeps_chinese_definition_language_and_label(qtbot):
    from mobian.ui.result_panel import ResultPanel

    chinese = UnihanDictionary(
        resource_name="data/chinese_dictionary.json.gz",
        definition_language="zh",
    )
    service = LookupService(dictionary=DictionaryRegistry(chinese))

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
    _show_ready(panel, [item])
    definition_text = panel._cards[0].fact_labels["字库释义"].text()
    assert definition_text.startswith("字库释义（汉语拼音辞典）：")
    assert "英文" not in definition_text


def test_dictionary_cards_label_chinese_and_english_definition_sources(qtbot):
    from mobian.ui.result_panel import ResultPanel

    char = "㺷"
    chinese_item = LookupService(
        dictionary=DictionaryRegistry(
            StaticDictionary(_unihan_entry(char)),
            [StaticDictionary(_chinese_entry(char))],
        )
    ).lookup_confirmed(char)
    english_item = LookupService(
        dictionary=DictionaryRegistry(StaticDictionary(_unihan_entry(char)))
    ).lookup_confirmed(char)

    panel = ResultPanel()
    qtbot.addWidget(panel)
    _show_ready(panel, [chinese_item, english_item])

    assert "字库释义（汉语拼音辞典）" in panel._cards[0].fact_labels["字库释义"].text()
    assert "字库释义（Unihan，英文）" in panel._cards[1].fact_labels["字库释义"].text()


def test_local_dictionary_miss_does_not_call_any_model():
    service = LookupService(dictionary=DictionaryRegistry(StaticDictionary(None)))

    item = service.lookup_confirmed("龘")

    assert isinstance(item.error, LocalDictionaryMiss)
    assert not item.ok()
    assert item.source is None
    assert item.explanation is None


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
    service = LookupService(dictionary=_real_dictionary_registry())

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
    service = LookupService(dictionary=_real_dictionary_registry())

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

    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    assert item.entry is not None
    notebook.save_entries([item.entry])
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == char
    assert "jade" in rows[0]["现代义项"]


def test_reading_only_entry_is_local():
    char = "\U00020003"
    service = LookupService(dictionary=UnihanDictionary())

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


class _FavoriteWindowSettings:
    def load(self):
        from mobian.services.settings_service import Settings

        return Settings("nb.tsv")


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

    _show_ready_window(window, [item])
    card = window.result_panel._cards[0]
    assert card.favorite_button.text() == "☆"

    card.favorite_button.click()

    assert card.favorite_button.text() == "★"
    rows = notebook.list_rows()
    assert len(rows) == 1
    assert rows[0]["字"] == "龘"

    _show_ready_window(window, [item])

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert [row["字"] for row in notebook.list_rows()] == ["龘"]


def test_grouped_multi_query_streams_results_by_group(qtbot, tmp_path: Path):
    from mobian.ui.main_window import MainWindow

    segments = [
        StrokeSegment(([(10.0, 10.0, 0.5)],), b"png-1"),
        StrokeSegment(([(120.0, 10.0, 0.5)],), b"png-2"),
    ]

    class FakeInk:
        def __init__(self):
            self.calls: list[list] = []
            self.results = [
                [
                    Candidate("甲", 1.0, source="local"),
                    Candidate("由", 0.6, source="local"),
                ],
                [Candidate("乙", 1.0, source="local")],
            ]

        def recognize(self, strokes, *, max_candidates=3):
            self.calls.append(list(strokes))
            return self.results.pop(0)

    ink = FakeInk()
    rows = {
        char: {"字": char, "拼音": "x", "现代义项": "义"}
        for char in ("甲", "乙")
    }
    lookup = LookupService(
        local_lookup=rows.get,
        local_recognizer=ink,
        stroke_segmenter=lambda strokes, size, *, max_segments=12: StrokeSegmentationResult(
            segments, excessive=False
        ),
    )
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(_FavoriteWindowSettings(), lookup, notebook)
    qtbot.addWidget(window)
    window.show()
    window.canvas.resize(200, 200)
    qtbot.mousePress(window.canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(window.canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(window.canvas, Qt.LeftButton, pos=QPoint(30, 30))

    window.mode_multi.setChecked(True)
    window.query_button.click()

    qtbot.waitUntil(lambda: window.candidate_panel.group_count == 2, timeout=3000)
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(1) is not None,
        timeout=3000,
    )
    assert [
        window.result_panel.item_at(index).confirmed_char for index in (0, 1)
    ] == ["甲", "乙"]
    assert [
        window.result_panel.item_at(index).source_png for index in (0, 1)
    ] == [b"png-1", b"png-2"]
    assert [
        widget.label.text() for widget in window.candidate_panel.group_widgets
    ] == ["第 1 字", "第 2 字"]


def test_word_card_ready_from_two_groups_with_real_word_data(qtbot, tmp_path: Path):
    from mobian.ui.main_window import MainWindow

    word_data = tmp_path / "word.json.gz"
    _write_word_data(
        word_data,
        {
            "动脉": _word_entry("动脉", "dòng mài", "血管。"),
            "静脉": _word_entry("静脉", "jìng mài", "把血液送回心脏的血管。"),
        },
    )
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(
        _FavoriteWindowSettings(),
        _FavoriteWindowLookup(),
        notebook,
        word_dictionary=WordDictionary(data_path=word_data),
    )
    qtbot.addWidget(window)
    window.show()

    _show_multi_ready_window(window, ["动", "脉"])

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.word_label.text() == "动脉",
        timeout=3000,
    )
    card = window.result_panel.word_card
    assert card.pinyin_label.text() == "dòng mài"
    assert "血管" in card.definition_label.text()
    assert "汉语拼音辞典" in card.source_label.text()
    assert not card.isHidden()
    assert [window.result_panel.item_at(index).confirmed_char for index in (0, 1)] == [
        "动",
        "脉",
    ]


def test_word_card_not_found_keeps_both_group_cards(qtbot, tmp_path: Path):
    from mobian.ui.main_window import MainWindow

    word_data = tmp_path / "word.json.gz"
    _write_word_data(
        word_data,
        {"动脉": _word_entry("动脉", "dòng mài", "血管。")},
    )
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(
        _FavoriteWindowSettings(),
        _FavoriteWindowLookup(),
        notebook,
        word_dictionary=WordDictionary(data_path=word_data),
    )
    qtbot.addWidget(window)
    window.show()

    _show_multi_ready_window(window, ["动", "物"])

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.text() == "词语未收录",
        timeout=3000,
    )
    assert len(window.result_panel._cards) == 2
    assert [window.result_panel.item_at(index).confirmed_char for index in (0, 1)] == [
        "动",
        "物",
    ]
    assert not window.result_panel.word_card.isHidden()


def test_changing_group_recomposes_word_and_ignores_stale_result(qtbot, tmp_path: Path):
    from mobian.ui.main_window import MainWindow

    word_data = tmp_path / "word.json.gz"
    _write_word_data(
        word_data,
        {
            "动脉": _word_entry("动脉", "dòng mài", "血管。"),
            "静脉": _word_entry("静脉", "jìng mài", "把血液送回心脏的血管。"),
        },
    )
    dictionary = WordDictionary(data_path=word_data)
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(
        _FavoriteWindowSettings(),
        _FavoriteWindowLookup(),
        notebook,
        word_dictionary=dictionary,
    )
    qtbot.addWidget(window)
    window.show()

    _show_multi_ready_window(window, ["动", "脉"])
    qtbot.waitUntil(
        lambda: window.result_panel.word_card.word_label.text() == "动脉",
        timeout=3000,
    )
    stale_generation = window._word_generation
    stale_entry = dictionary.lookup("动脉")
    assert stale_entry is not None

    window._current_chars[0] = "静"
    window._refresh_word()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.word_label.text() == "静脉",
        timeout=3000,
    )
    window._on_word_result(stale_generation, stale_entry)

    assert window.result_panel.word_card.word_label.text() == "静脉"
    assert window.result_panel.word_card.pinyin_label.text() == "jìng mài"

