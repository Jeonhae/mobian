import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
)

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import LocalDictionaryMiss, UserFacingError
from mobian.core.models import TSV_HEADER, RareCharEntry, Reading
from mobian.core.recognition import RecognitionMode
from mobian.infra.word_dictionary import WordEntry
from mobian.services.lookup_service import (
    MULTI_CANDIDATE_WARNING,
    LookupItem,
)
from mobian.ui.result_panel import (
    FieldEditor,
    GroupResultView,
    GroupStatus,
    PlaceholderCard,
    ResultCard,
    ResultPanel,
    WordStatus,
)


def make_item(char="龘", source=None):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img", source=source)


def make_word_entry(word, pinyin="p", meaning="释义"):
    return WordEntry(
        word=word,
        pinyin=pinyin,
        definitions=(meaning,),
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def set_ready(panel, items, favorite_chars=None):
    panel.set_group_states(
        [
            GroupResultView(index, GroupStatus.READY, item)
            for index, item in enumerate(items)
        ],
        RecognitionMode.SINGLE,
    )
    panel.set_favorite_chars(favorite_chars or set())


def test_pending_and_empty_cards(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.EMPTY),
        ],
        RecognitionMode.MULTI,
    )
    assert panel._cards[0].placeholder_text() == "第 1 字更新中"
    assert panel._cards[1].placeholder_text().startswith("第 2 字")
    assert panel._cards[1].favorite_button is None


def test_multi_updating_groups_have_distinct_numbered_text(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.UPDATING),
            GroupResultView(1, GroupStatus.UPDATING),
        ],
        RecognitionMode.MULTI,
    )
    texts = [card.placeholder_text() for card in panel._cards]
    assert texts == ["第 1 字更新中", "第 2 字更新中"]
    assert texts[0] != texts[1]


def test_multi_pending_and_updating_texts_are_numbered(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.UPDATING),
        ],
        RecognitionMode.MULTI,
    )
    assert panel._cards[0].placeholder_text() == "第 1 字更新中"
    assert panel._cards[1].placeholder_text() == "第 2 字更新中"


def test_single_group_pending_is_unnumbered(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.PENDING)],
        RecognitionMode.SINGLE,
    )
    assert panel._cards[0].placeholder_text() == "更新中"


def test_multi_single_group_pending_and_updating_are_numbered(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    for status in (GroupStatus.PENDING, GroupStatus.UPDATING):
        panel.set_group_states(
            [GroupResultView(0, status)],
            RecognitionMode.MULTI,
        )
        assert panel._cards[0].placeholder_text() == "第 1 字更新中"


def test_non_contiguous_or_out_of_order_indices_are_rejected(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    with pytest.raises(ValueError):
        panel.set_group_states(
            [
                GroupResultView(1, GroupStatus.PENDING),
                GroupResultView(0, GroupStatus.PENDING),
            ],
            RecognitionMode.MULTI,
        )
    with pytest.raises(ValueError):
        panel.set_group_states(
            [
                GroupResultView(0, GroupStatus.PENDING),
                GroupResultView(2, GroupStatus.PENDING),
            ],
            RecognitionMode.MULTI,
        )


def test_result_card_has_no_char_correction(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_result(0, make_item())
    card = panel._cards[0]
    assert card.char_input is None
    assert not hasattr(panel, "request_relookup")
    assert "按字重查" not in [
        button.text() for button in card.findChildren(QPushButton)
    ]


def test_updating_placeholder_has_no_favorite_or_controls(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states([GroupResultView(0, GroupStatus.UPDATING)])
    card = panel._cards[0]
    assert card.placeholder_text() == "更新中"
    assert card.favorite_button is None
    assert card.char_input is None
    assert card.findChildren(QPushButton) == []


def test_single_empty_placeholder_is_not_numbered(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states([GroupResultView(0, GroupStatus.EMPTY)])
    assert panel._cards[0].placeholder_text() == "等待手动输入"


def test_ready_group_state_shows_normal_card(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.READY, make_item("甲")),
            GroupResultView(1, GroupStatus.EMPTY),
        ],
        RecognitionMode.MULTI,
    )
    card = panel._cards[0]
    assert card.fields["字"].text() == "甲"
    assert card.favorite_button is not None
    assert panel._cards[1].placeholder_text().startswith("第 2 字")


def test_set_group_result_replaces_placeholder(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    panel.set_group_result(0, make_item("甲"))
    card = panel._cards[0]
    assert card.fields["字"].text() == "甲"
    assert card.favorite_button is not None
    assert panel._cards[1].placeholder_text() == "第 2 字更新中"


def test_set_group_result_at_nonzero_index_replaces_only_that_group(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
            GroupResultView(2, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    panel.set_group_result(1, make_item("甲"))
    assert panel._cards[0].placeholder_text() == "第 1 字更新中"
    assert panel._cards[1].fields["字"].text() == "甲"
    assert panel._cards[2].placeholder_text() == "第 3 字更新中"


def test_duplicate_chars_are_bound_by_group_index(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.EMPTY),
            GroupResultView(1, GroupStatus.EMPTY),
        ],
        RecognitionMode.MULTI,
    )
    panel.set_group_result(0, make_item("甲"))
    panel.set_group_result(1, make_item("甲"))
    panel.set_group_status(0, GroupStatus.UPDATING)
    assert panel._cards[0].placeholder_text() == "第 1 字更新中"
    assert panel._cards[1].fields["字"].text() == "甲"


def test_group_result_updates_states_and_items_together(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    item = make_item("甲")
    panel.set_group_result(1, item)
    assert panel.item_at(1) is item
    assert panel._items == [None, item]


def test_retry_after_streamed_result_targets_group_item(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    item = make_item("甲")
    panel.set_group_result(1, item)
    with qtbot.waitSignal(panel.retryRequested, timeout=1000) as blocker:
        panel.request_retry(1)
    assert blocker.args == [1]
    assert panel.item_at(1) is item


def test_set_group_result_resyncs_items_when_desynchronized(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    panel._items.clear()
    item = make_item("甲")
    panel.set_group_result(1, item)
    assert panel.item_at(1) is item
    assert panel._items == [None, item]


def test_set_group_status_replaces_result_with_placeholder(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_result(0, make_item("甲"))
    panel.set_group_status(0, GroupStatus.UPDATING)
    card = panel._cards[0]
    assert card.placeholder_text() == "更新中"
    assert card.favorite_button is None
    assert card.fields == {}


def test_set_group_failure_stores_error_state_and_item(qtbot):
    item = LookupItem(
        entry=None,
        error=UserFacingError("查询坏了"),
        source_png=b"img",
        confirmed_char="甲",
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states([GroupResultView(0, GroupStatus.PENDING)])
    panel.set_group_failure(0, item)
    assert panel._states[0].status is GroupStatus.ERROR
    assert panel.item_at(0) is item
    retry = next(
        button
        for button in panel._cards[0].findChildren(QPushButton)
        if button.text() == "重试"
    )
    assert retry is not None


def test_error_state_renders_failure_with_retry(qtbot):
    item = LookupItem(
        entry=None,
        error=UserFacingError("查询坏了"),
        source_png=b"img",
        confirmed_char="甲",
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states([GroupResultView(0, GroupStatus.ERROR, item)])
    card = panel._cards[0]
    texts = [label.text() for label in card.findChildren(QLabel)]
    assert any("查询坏了" in text for text in texts)
    retry = next(
        button for button in card.findChildren(QPushButton) if button.text() == "重试"
    )
    with qtbot.waitSignal(panel.retryRequested, timeout=1000) as blocker:
        retry.click()
    assert blocker.args == [0]


def make_facts_item(
    char="㺷",
    pinyin="xù",
    definitions=("jade",),
    meanings=("玉名",),
):
    entry = RareCharEntry(char, [Reading(pinyin, meanings=list(meanings))], updated_at="t")
    return LookupItem(
        entry=entry,
        error=None,
        source_png=None,
        source="local-dictionary",
        authoritative=DictionaryEntry(char, (pinyin,), definitions, total_strokes=3),
    )


def make_local_dictionary_item(
    *,
    definitions=("chē：车子。",),
    definition_source="汉语拼音辞典",
    definition_source_version="2021",
    definition_source_license="MIT",
    definition_language="zh",
    source="Unihan",
    source_version="18.0.0",
    source_license="Unicode License V3",
):
    return LookupItem(
        entry=None,
        error=None,
        source_png=None,
        source="local-dictionary",
        confirmed_char="车",
        authoritative=DictionaryEntry(
            "车",
            ("chē",),
            definitions,
            source=source,
            source_version=source_version,
            source_license=source_license,
            definition_source=definition_source,
            definition_source_version=definition_source_version,
            definition_source_license=definition_source_license,
            definition_language=definition_language,
        ),
    )


def test_local_dictionary_card_marks_chinese_definition_source(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_local_dictionary_item()])
    card = panel._cards[0]
    assert card.source_label is not None
    assert "本地字库" in card.source_label.text()
    assert "汉语拼音辞典" in card.fact_labels["字库释义"].text()
    texts = [label.text() for label in card.findChildren(QLabel)]
    assert not any("模型解释" in text for text in texts)


def test_local_dictionary_card_marks_english_fallback(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [
            make_local_dictionary_item(
                definitions=("carriage; vehicle",),
                definition_source="Unihan",
                definition_source_version="18.0.0",
                definition_source_license="Unicode License V3",
                definition_language="en",
            )
        ]
    )
    card = panel._cards[0]
    definition_text = card.fact_labels["字库释义"].text()
    assert "Unihan" in definition_text
    assert "英文" in definition_text
    source_text = card.fact_labels["来源/版本"].text()
    assert "18.0.0" in source_text
    assert "Unicode License V3" in source_text


def test_local_dictionary_card_shows_missing_definition(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_local_dictionary_item(definitions=())])
    card = panel._cards[0]
    assert card.fact_labels["字库释义"].text() == "字库未提供释义"


def test_local_dictionary_row_keeps_definitions_when_saved(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_local_dictionary_item()])
    assert panel._cards[0].edited_row()["现代义项"] == "chē：车子。"


def test_local_dictionary_miss_shows_local_message(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [
            LookupItem(
                entry=None,
                error=LocalDictionaryMiss(),
                source_png=b"",
                confirmed_char="车",
            )
        ]
    )
    card = panel._cards[0]
    texts = [label.text() for label in card.findChildren(QLabel)]
    assert any("本地字库未收录" in text for text in texts)
    assert not any(text.startswith("失败：") for text in texts)
    assert card.findChild(QPushButton) is not None


def test_dictionary_miss_has_no_char_correction_and_keeps_retry(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [
            LookupItem(
                entry=None,
                error=LocalDictionaryMiss(),
                source_png=b"",
                confirmed_char="车",
            )
        ]
    )
    card = panel._cards[0]
    texts = [label.text() for label in card.findChildren(QLabel)]
    assert any("本地字库未收录" in text for text in texts)
    assert card.char_input is None
    button_texts = [button.text() for button in card.findChildren(QPushButton)]
    assert "按字重查" not in button_texts
    assert "重试" in button_texts


def test_multi_dictionary_miss_cards_have_no_char_correction(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [
            LookupItem(
                entry=None,
                error=LocalDictionaryMiss(),
                source_png=b"first",
                confirmed_char="甲",
            ),
            LookupItem(
                entry=None,
                error=LocalDictionaryMiss(),
                source_png=b"second",
                confirmed_char="乙",
            ),
        ]
    )
    assert len(panel._cards) == 2
    for card in panel._cards:
        assert card.char_input is None
        button_texts = [button.text() for button in card.findChildren(QPushButton)]
        assert "按字重查" not in button_texts
        assert "重试" in button_texts


LOCAL_ROW = {column: "" for column in TSV_HEADER}
LOCAL_ROW.update({"字": "甲", "拼音": "jiǎ", "现代义项": "义", "更新时间": "t"})


def test_local_row_is_displayed_with_source_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    item = LookupItem(entry=None, error=None, source_png=b"", source="local", row=LOCAL_ROW)
    card = ResultCard(item, 0, None)
    qtbot.addWidget(card)
    assert card.fields["字"].text() == "甲"
    assert card.source_label is not None
    assert "本地生词本" in card.source_label.text()

    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    assert panel._cards[0].edited_row()["字"] == "甲"


def test_unknown_source_falls_back_to_source_name(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source="legacy-source"), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is not None
    assert card.source_label.text() == "来源：legacy-source"


def test_multi_item_without_source_has_no_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source=None), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is None


def test_edit_char_and_favorite_emits_current_row(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")])
    panel.set_edited_char(0, "乙")
    card = panel._cards[0]
    assert card.favorite_button.text() == "☆"
    with qtbot.waitSignal(panel.favoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args[0] == 0
    assert blocker.args[1]["字"] == "乙"


def test_panel_has_no_request_relookup(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item()])
    assert not hasattr(panel, "request_relookup")
    assert not hasattr(panel, "relookupRequested")


def test_result_panel_has_no_global_save_or_cancel_controls(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")])
    assert not hasattr(panel, "save_button")
    assert not hasattr(panel, "cancel_button")
    assert not hasattr(panel, "saveRequested")
    assert not hasattr(panel, "cancelRequested")
    assert not hasattr(panel, "edited_rows")


def test_star_is_hollow_for_unfavorited_and_filled_for_favorited(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")], favorite_chars={"甲"})
    card = panel._cards[0]
    assert isinstance(card.favorite_button, QToolButton)
    assert card.favorite_button.text() == "★"
    assert card.favorite_button.toolTip() == "取消收藏"

    panel.set_favorite_chars(set())

    assert card.favorite_button.text() == "☆"
    assert card.favorite_button.toolTip() == "收藏"


def test_star_follows_edited_char_live(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")], favorite_chars={"甲"})
    card = panel._cards[0]
    card.fields["字"].setText("乙")
    assert card.favorite_button.text() == "☆"


def test_whitespace_padded_favorite_char_shows_filled_star_and_unfavorites(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")], favorite_chars={"甲"})
    card = panel._cards[0]
    card.fields["字"].setText(" 甲 ")
    assert card.current_char() == "甲"
    assert card.favorite_button.text() == "★"
    with qtbot.waitSignal(panel.unfavoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args == [0, "甲"]


def test_whitespace_padded_unfavorited_char_shows_hollow_star_and_favorites(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("乙")], favorite_chars={"甲"})
    card = panel._cards[0]
    card.fields["字"].setText(" 乙 ")
    assert card.favorite_button.text() == "☆"
    with qtbot.waitSignal(panel.favoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args[0] == 0
    assert blocker.args[1]["字"] == " 乙 "


def test_clicking_hollow_star_emits_favorite_request(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")])
    card = panel._cards[0]
    card.fields["字"].setText("乙")
    with qtbot.waitSignal(panel.favoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args[0] == 0
    assert blocker.args[1]["字"] == "乙"


def test_clicking_filled_star_emits_unfavorite_request(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")], favorite_chars={"甲"})
    card = panel._cards[0]
    with qtbot.waitSignal(panel.unfavoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args == [0, "甲"]


def test_authoritative_card_has_no_char_correction_and_star_uses_facts(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item("㺷")], favorite_chars={"㺷"})
    card = panel._cards[0]
    assert card.char_input is None
    assert card.fields == {}
    assert card.current_char() == "㺷"
    assert card.favorite_button.text() == "★"
    with qtbot.waitSignal(panel.unfavoriteRequested, timeout=1000) as blocker:
        card.favorite_button.click()
    assert blocker.args == [0, "㺷"]


def test_duplicate_chars_sync_star_state(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [make_item("甲"), make_item("甲")],
        favorite_chars={"甲"},
    )
    assert [card.favorite_button.text() for card in panel._cards] == ["★", "★"]

    panel.set_favorite_chars(set())

    assert [card.favorite_button.text() for card in panel._cards] == ["☆", "☆"]


def test_set_group_result_refreshes_all_stars(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲"), make_item("乙")], favorite_chars={"新"})

    panel.set_group_result(0, make_item("新"))

    assert [card.favorite_button.text() for card in panel._cards] == ["★", "☆"]


def test_failed_card_has_no_favorite_button(qtbot):
    from mobian.core.errors import UserFacingError

    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"img")]
    )
    assert panel._cards[0].favorite_button is None


def test_invalid_char_does_not_emit_favorite(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")])
    card = panel._cards[0]
    emitted: list[tuple[int, object]] = []
    panel.favoriteRequested.connect(lambda index, row: emitted.append((index, row)))

    card.fields["字"].setText("甲乙")
    card.favorite_button.click()

    assert emitted == []
    assert card.favorite_button.text() == "☆"
    assert card.favorite_error_label is not None
    assert "一个字" in card.favorite_error_label.text()

    card.fields["字"].setText("")
    card.favorite_button.click()

    assert emitted == []
    assert card.favorite_button.text() == "☆"
    assert "一个字" in card.favorite_error_label.text()


def test_failed_item_retry_emits_index(qtbot):
    from mobian.core.errors import UserFacingError

    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"img")])
    with qtbot.waitSignal(panel.retryRequested, timeout=1000) as blocker:
        panel.request_retry(0)
    assert blocker.args == [0]


def test_set_group_result_preserves_other_card_edits(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲"), make_item("乙")])
    panel.set_edited_char(0, "改")
    panel.set_edited_char(1, "留")

    panel.set_group_result(0, make_item("新"))

    assert panel._cards[0].fields["字"].text() == "新"
    assert panel._cards[1].fields["字"].text() == "留"
    assert [card.edited_row()["字"] for card in panel._cards] == ["新", "留"]


LONG = "第一段很长的义项；" * 20


def test_long_fields_use_wrapped_multiline_editor(qtbot):
    entry = RareCharEntry("龘", [Reading("dá", [], [LONG])], updated_at="t")
    item = LookupItem(entry=entry, error=None, source_png=b"img")
    card = ResultCard(item, 0, None)
    qtbot.addWidget(card)
    editor = card.fields["现代义项"]
    assert isinstance(editor, FieldEditor)
    assert editor.lineWrapMode() == QPlainTextEdit.LineWrapMode.WidgetWidth
    assert editor.toPlainText() == f"dá：{LONG}"


def test_short_fields_remain_line_edits(qtbot):
    card = ResultCard(make_item(), 0, None)
    qtbot.addWidget(card)
    for column in ("字", "拼音", "专名读音", "更新时间"):
        assert isinstance(card.fields[column], QLineEdit)


def test_all_long_fields_are_multiline(qtbot):
    row = {column: "" for column in TSV_HEADER}
    row.update(
        {
            "字": "甲",
            "拼音": "jiǎ",
            "同音字": "x",
            "现代义项": "y",
            "文言语境例句": "z",
            "异体通假": "v",
        }
    )
    card = ResultCard(
        LookupItem(entry=None, error=None, source_png=b"", row=row), 0, None
    )
    qtbot.addWidget(card)
    for column in ("同音字", "现代义项", "文言语境例句", "异体通假"):
        assert isinstance(card.fields[column], FieldEditor)


def test_field_editor_height_grows_after_layout(qtbot):
    one = FieldEditor("甲")
    many = FieldEditor("\n".join(["甲"] * 12))
    qtbot.addWidget(one)
    qtbot.addWidget(many)
    one.show()
    many.show()
    qtbot.wait(50)
    assert many.height() > one.height()
    assert many.height() <= many.fontMetrics().lineSpacing() * 9


def test_card_edited_row_keeps_full_multiline_text(qtbot):
    long_text = "第一行\n第二行\t尾"
    entry = RareCharEntry("龘", [Reading("dá", [], [long_text])], updated_at="t")
    item = LookupItem(entry=entry, error=None, source_png=b"img")
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    panel._cards[0].fields["现代义项"].setText("改后\n完整")
    assert panel._cards[0].edited_row()["现代义项"] == "改后\n完整"


def test_result_scroll_area_has_no_horizontal_scroll(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    scroll = panel.findChild(QScrollArea)
    assert scroll is not None
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff


def test_multiple_cards_each_keep_long_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲"), make_item("乙")])
    for card in panel._cards:
        assert isinstance(card.fields["现代义项"], FieldEditor)
        assert card.fields["现代义项"].toPlainText() == "dá：龙飞之貌"


def test_local_row_uses_same_multiline_fields(qtbot):
    row = {column: "" for column in TSV_HEADER}
    row.update({"字": "甲", "拼音": "jiǎ", "现代义项": LONG})
    item = LookupItem(entry=None, error=None, source_png=b"", source="local", row=row)
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    assert isinstance(panel._cards[0].fields["现代义项"], FieldEditor)
    assert panel._cards[0].fields["现代义项"].toPlainText() == LONG


def test_facts_block_is_read_only_and_has_no_explanation_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    assert "xù" in card.fact_labels["拼音"].text()
    assert card.explanation_fields == {}
    assert "字" not in card.fields
    assert "拼音" not in card.fields


def test_facts_block_shows_char_structure_and_source(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    assert card.fact_labels["字"].text() == "㺷"
    assert "笔画" in card.fact_labels["结构/笔画"].text()
    assert "Unihan" in card.fact_labels["来源/版本"].text()


def test_reading_only_fact_shows_missing_definition(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㐃", [Reading("qí")], updated_at="t"),
        error=None,
        source_png=None,
        source="local-dictionary",
        authoritative=DictionaryEntry("㐃", ("qí",), ()),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    assert "字库未提供释义" in panel._cards[0].fact_labels["字库释义"].text()


def test_dictionary_only_has_no_model_explanation(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    assert card.explanation_fields == {}
    texts = [label.text() for label in card.findChildren(QLabel)]
    assert not any("模型解释" in text for text in texts)
    row = card.edited_row()
    assert row["现代义项"] == "jade"


def test_facts_edited_row_uses_facts_char_and_pinyin(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    row = card.edited_row()
    assert row["字"] == "㺷"
    assert row["拼音"] == "xù"
    assert row["现代义项"] == "jade"
    assert set(row) == set(TSV_HEADER)


def test_facts_card_has_no_char_input(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    assert card.char_input is None
    assert "字" not in card.fields
    panel.set_edited_char(0, "龘")
    assert card.current_char() == "㺷"


def test_entry_only_edited_row_uses_existing_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item()])
    panel._cards[0].fields["现代义项"].setText("改后")
    panel.set_edited_char(0, "甲")
    row = panel._cards[0].edited_row()
    assert row["字"] == "甲"
    assert row["现代义项"] == "改后"


def test_facts_edited_row_uses_confirmed_char_when_dictionary_differs(qtbot):
    item = LookupItem(
        entry=RareCharEntry("甲", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="local-dictionary",
        confirmed_char="甲",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    row = panel._cards[0].edited_row()
    assert row["字"] == "甲"
    assert row["拼音"] == "xù"


def test_facts_structure_and_source_show_missing_sentinel(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù")], updated_at="t"),
        error=None,
        source_png=None,
        source="local-dictionary",
        authoritative=DictionaryEntry("㺷", ("xù",), source="", source_version=""),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [item])
    card = panel._cards[0]
    assert card.fact_labels["结构/笔画"].text() == "字库未提供"
    assert card.fact_labels["来源/版本"].text() == "字库未提供"


def test_facts_card_shows_source_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_facts_item()])
    card = panel._cards[0]
    assert card.source_label is not None
    assert "本地字库" in card.source_label.text()


def make_multi_facts_item(char, pinyin, source_png=b"img", warning=None):
    entry = RareCharEntry(char, [Reading(pinyin, meanings=["玉名"])], updated_at="t")
    return LookupItem(
        entry=entry,
        error=None,
        source_png=source_png,
        source="local-dictionary",
        confirmed_char=char,
        warning=warning,
        authoritative=DictionaryEntry(char, (pinyin,), ("jade",), total_strokes=3),
    )


def test_multi_local_items_render_facts_and_source_cards(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [
            make_multi_facts_item("㺷", "xù", b"first"),
            make_multi_facts_item("玊", "sù", b"second"),
        ]
    )
    assert len(panel._cards) == 2
    for card, char in zip(panel._cards, ["㺷", "玊"], strict=True):
        assert card.fact_labels["字"].text() == char
        assert "jade" in card.fact_labels["字库释义"].text()
        assert card.explanation_fields == {}
        assert card.source_label is not None
        assert "本地字库" in card.source_label.text()


def test_multi_candidate_warning_is_shown_on_card(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, 
        [make_multi_facts_item("㺷", "xù", warning=MULTI_CANDIDATE_WARNING)]
    )
    card = panel._cards[0]
    assert card.warning_label is not None
    assert MULTI_CANDIDATE_WARNING in card.warning_label.text()


def test_card_without_warning_has_no_warning_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_multi_facts_item("㺷", "xù")])
    assert panel._cards[0].warning_label is None


def test_word_card_is_above_group_cards_and_read_only(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。", "比喻重要的交通干线。"), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )
    assert panel.word_card.title() == "词语结果"
    assert panel.word_card.word_label.text() == "动脉"
    assert panel.word_card.pinyin_label.text() == "dòng mài"
    assert "比喻重要的交通干线。" in panel.word_card.definition_label.text()
    assert panel.word_card.favorite_button is None
    assert panel._layout.indexOf(panel._scroll) == 0
    assert panel._content_layout.indexOf(panel.word_card) == 0
    assert panel._content_layout.indexOf(panel._cards_layout) == 1


def test_word_card_states(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_status(WordStatus.WAITING)
    assert panel.word_card.text() == "等待文本"
    panel.set_word_status(WordStatus.PENDING)
    assert panel.word_card.text() == "更新中"
    panel.set_word_status(WordStatus.NOT_FOUND)
    assert panel.word_card.text() == "词语未收录"
    panel.set_word_status(WordStatus.ERROR)
    assert panel.word_card.text() == "词语查询失败"


def test_word_card_is_initially_hidden(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    assert panel.word_card.isHidden()
    assert panel.word_card.title() == "词语结果"
    assert panel.word_card.text() == "等待文本"


def test_word_card_not_found_shows_recognized_word(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_status(WordStatus.NOT_FOUND, "四川")
    assert panel.word_card.word_label.text() == "四川"
    assert panel.word_card.status_label.text() == "词语未收录"


def test_word_card_has_char_view_button(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(make_word_entry("四川"))
    assert panel.word_card.char_view_button.text() == "逐字查看"
    with qtbot.waitSignal(
        panel.word_card.charViewRequested, timeout=1000
    ):
        panel.word_card.char_view_button.click()


def test_word_card_char_view_button_toggles_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(make_word_entry("四川"))
    panel.word_card.set_char_view_expanded(True)
    assert panel.word_card.char_view_button.text() == "收起逐字"
    panel.word_card.set_char_view_expanded(False)
    assert panel.word_card.char_view_button.text() == "逐字查看"


def test_set_cards_visible_survives_rebuild(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    set_ready(panel, [make_item("甲")])
    panel.set_cards_visible(False)
    assert panel._cards[0].isHidden()

    panel.set_group_result(0, make_item("乙"))
    assert panel._cards[0].isHidden()

    panel.set_cards_visible(True)
    assert not panel._cards[0].isHidden()


def test_word_card_clear_resets_char_view_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(make_word_entry("四川"))
    panel.word_card.set_char_view_expanded(True)
    assert panel.word_card.char_view_button.text() == "收起逐字"
    panel.word_card.clear()
    assert panel.word_card.char_view_button.text() == "逐字查看"


def test_word_card_is_inside_scroll_container_above_group_cards(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.PENDING)],
        RecognitionMode.SINGLE,
    )

    assert panel._scroll.widget() is panel._container
    assert panel._container.layout() is panel._content_layout
    assert panel.word_card.parentWidget() is panel._container
    assert panel._content_layout.itemAt(0).widget() is panel.word_card
    assert panel._content_layout.itemAt(1).layout() is panel._cards_layout
    assert panel._content_layout.itemAt(2).spacerItem() is not None
    assert panel._layout.itemAt(0).widget() is panel._scroll
    assert panel._layout.count() == 1
    assert panel.word_card not in panel._cards
    assert panel._cards_layout.count() == 1
    assert panel._cards_layout.itemAt(0).widget() is panel._cards[0]


def test_hidden_word_card_leaves_no_gap_above_group_cards(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("甲"))],
        RecognitionMode.SINGLE,
    )

    panel.resize(600, 500)
    panel.show()
    qtbot.wait(50)

    assert panel.word_card.isHidden()
    assert (
        panel._cards[0].geometry().top()
        == panel._content_layout.contentsMargins().top()
    )


def test_scroll_container_has_no_nested_scroll_area(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.SINGLE,
    )

    assert panel._container.findChild(QScrollArea) is None
    assert panel._container.findChildren(QScrollArea) == []


def test_clear_word_hides_card_and_resets_content(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    assert not panel.word_card.isHidden()

    panel.clear_word()

    card = panel.word_card
    assert card.isHidden()
    assert card.text() == "等待文本"
    assert card.word_label.text() == "等待文本"
    assert card.pinyin_label.text() == ""
    assert card.definition_label.text() == ""
    assert card.source_label.text() == ""
    for name in ("拼音", "释义", "来源"):
        assert card.field_labels[name].isHidden()
    assert card.pinyin_label.isHidden()
    assert card.definition_label.isHidden()
    assert card.source_label.isHidden()


def test_ready_to_pending_clears_and_hides_word_details(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )

    panel.set_word_status(WordStatus.PENDING)

    card = panel.word_card
    assert card.text() == "更新中"
    assert card.word_label.text() == "动脉"
    assert card.status_label.text() == "更新中"
    assert card.pinyin_label.text() == ""
    assert card.definition_label.text() == ""
    assert card.source_label.text() == ""
    assert card.pinyin_label.isHidden()
    assert card.definition_label.isHidden()
    assert card.source_label.isHidden()


def test_set_word_status_rejects_ready(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    with pytest.raises(ValueError, match="READY"):
        panel.set_word_status(WordStatus.READY)


def test_word_card_shows_all_definitions_and_source(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry(
            "动脉",
            "dòng mài",
            ("血管。", "比喻重要的交通干线。"),
            "汉语拼音辞典",
            "2021",
            "MIT",
        )
    )
    card = panel.word_card
    definitions = card.definition_label.text()
    assert "血管。" in definitions
    assert "比喻重要的交通干线。" in definitions
    source = card.source_label.text()
    assert source == "汉语拼音辞典 2021（MIT）"


def test_word_card_field_labels_keep_insertion_order(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    card = panel.word_card
    assert list(card.field_labels) == ["词语", "状态", "拼音", "释义", "来源"]
    assert [label.text() for label in card.field_labels.values()] == [
        "词语",
        "状态",
        "拼音",
        "释义",
        "来源",
    ]


def test_word_card_ready_shows_labeled_values(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    card = panel.word_card
    assert card.word_label.text() == "动脉"
    assert card.status_label.text() == ""
    assert card.pinyin_label.text() == "dòng mài"
    assert card.definition_label.text() == "血管。"
    assert card.source_label.text() == "汉语拼音辞典 2021（MIT）"
    assert not card.field_labels["词语"].isHidden()
    assert card.field_labels["状态"].isHidden()
    assert card.status_label.isHidden()
    for name in ("拼音", "释义", "来源"):
        assert not card.field_labels[name].isHidden()
    assert not card.pinyin_label.isHidden()
    assert not card.definition_label.isHidden()
    assert not card.source_label.isHidden()


def test_word_card_rows_place_label_before_value(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    card = panel.word_card
    layout = card.layout()
    assert layout is not None
    rows = (
        ("词语", card.word_label),
        ("状态", card.status_label),
        ("拼音", card.pinyin_label),
        ("释义", card.definition_label),
        ("来源", card.source_label),
    )
    positions = []
    for name, value in rows:
        label = card.field_labels[name]
        label_index = layout.indexOf(label)
        value_index = layout.indexOf(value)
        assert label_index >= 0
        assert value_index == label_index + 1
        positions.extend((label_index, value_index))
    assert positions == sorted(positions)


def test_word_card_ready_without_source_hides_whole_source_row(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(WordEntry("动脉", "dòng mài", ("血管。",), "", "", ""))
    card = panel.word_card
    assert card.source_label.text() == ""
    assert card.source_label.isHidden()
    assert card.field_labels["来源"].isHidden()
    assert not card.field_labels["词语"].isHidden()
    assert not card.field_labels["拼音"].isHidden()
    assert not card.field_labels["释义"].isHidden()
    assert not card.pinyin_label.isHidden()
    assert not card.definition_label.isHidden()


def test_word_card_source_value_has_no_duplicate_label_prefix(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    card = panel.word_card
    assert card.field_labels["来源"].text() == "来源"
    assert not card.source_label.text().startswith("来源")
    assert card.source_label.text().count("来源") == 0


@pytest.mark.parametrize(
    ("status", "text"),
    [
        (WordStatus.WAITING, "等待文本"),
        (WordStatus.PENDING, "更新中"),
        (WordStatus.NOT_FOUND, "词语未收录"),
        (WordStatus.ERROR, "词语查询失败"),
    ],
)
def test_word_card_non_ready_shows_word_and_status_row(qtbot, status, text):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )

    panel.set_word_status(status)

    card = panel.word_card
    assert card.text() == text
    assert card.word_label.text() == "动脉"
    assert card.status_label.text() == text
    assert not card.field_labels["词语"].isHidden()
    assert not card.word_label.isHidden()
    assert not card.field_labels["状态"].isHidden()
    assert not card.status_label.isHidden()
    for name in ("拼音", "释义", "来源"):
        assert card.field_labels[name].isHidden()
    assert card.pinyin_label.isHidden()
    assert card.definition_label.isHidden()
    assert card.source_label.isHidden()
    assert card.pinyin_label.text() == ""
    assert card.definition_label.text() == ""
    assert card.source_label.text() == ""


def test_word_definition_is_wrapped_selectable_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry(
            "动脉",
            "dòng mài",
            ("血管。", "比喻重要的交通干线。"),
            "汉语拼音辞典",
            "2021",
            "MIT",
        )
    )

    label = panel.word_card.definition_label
    assert isinstance(label, QLabel)
    assert label.wordWrap() is True
    flags = label.textInteractionFlags()
    assert flags & Qt.TextInteractionFlag.TextSelectableByMouse
    assert flags & Qt.TextInteractionFlag.TextSelectableByKeyboard
    assert label.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert label.text() == "血管。；比喻重要的交通干线。"
    assert not hasattr(label, "verticalScrollBar")
    assert label.findChildren(QScrollArea) == []


def test_word_definition_label_uses_plain_text_format(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    definition = "<b>粗体</b> &amp; <未闭合"
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", (definition,), "汉语拼音辞典", "2021", "MIT")
    )

    label = panel.word_card.definition_label
    assert label.textFormat() == Qt.TextFormat.PlainText
    assert label.text() == definition


def test_short_word_definition_does_not_show_outer_scrollbar(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", ("血管。",), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )

    panel.resize(1000, 1000)
    panel.show()
    qtbot.wait(100)

    scroll_bar = panel._scroll.verticalScrollBar()
    assert scroll_bar.maximum() == 0
    assert not scroll_bar.isVisible()
    assert panel._container.findChildren(QScrollArea) == []


def test_updating_word_card_keeps_outer_scroll_position(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    first = "甲" * 1200
    second = "乙" * 1200
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", (first,), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )

    panel.resize(700, 500)
    panel.show()
    qtbot.wait(100)

    scroll_bar = panel._scroll.verticalScrollBar()
    assert scroll_bar.maximum() > 0
    scrolled_to = scroll_bar.maximum() // 2
    scroll_bar.setValue(scrolled_to)
    qtbot.wait(20)
    assert scroll_bar.value() == scrolled_to

    panel.set_word_result(
        WordEntry("静脉", "jìng mài", (second,), "汉语拼音辞典", "2021", "MIT")
    )
    qtbot.wait(100)

    assert panel.word_card.word_label.text() == "静脉"
    assert scroll_bar.value() == scrolled_to


def test_long_word_definition_expands_card_and_uses_outer_scroll(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    long_definition = "很长的词语释义；" * 400
    assert len(long_definition) >= 850
    panel.set_word_result(
        WordEntry("动脉", "dòng mài", (long_definition,), "汉语拼音辞典", "2021", "MIT")
    )
    panel.set_group_states(
        [GroupResultView(0, GroupStatus.READY, make_item("动"))],
        RecognitionMode.MULTI,
    )

    panel.resize(700, 600)
    panel.show()
    qtbot.wait(100)

    card = panel.word_card
    label = card.definition_label
    assert isinstance(label, QLabel)
    assert label.height() > 200
    assert card.height() >= label.height()
    assert panel._scroll.verticalScrollBar().maximum() > 0
    assert panel._container.findChildren(QScrollArea) == []
    assert label.findChildren(QScrollArea) == []


def test_word_and_result_cards_share_layout_metrics_and_palette(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_result(0, make_item("甲"))

    word_card = panel.word_card
    result_card = panel._cards[0]

    for card in (word_card, result_card):
        layout = card.layout()
        assert layout is not None
        margins = layout.contentsMargins()
        assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (
            12,
            12,
            12,
            12,
        )
        assert layout.spacing() == 8
        assert card.styleSheet() == ""
        assert card.autoFillBackground() is False
        assert card.backgroundRole() == QPalette.ColorRole.Window

    assert word_card.palette() == result_card.palette()


def test_placeholder_card_shares_layout_metrics_with_result_card(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_group_states(
        [
            GroupResultView(0, GroupStatus.PENDING),
            GroupResultView(1, GroupStatus.PENDING),
        ],
        RecognitionMode.MULTI,
    )
    panel.set_group_result(1, make_item("甲"))

    placeholder = panel._cards[0]
    result = panel._cards[1]
    assert isinstance(placeholder, PlaceholderCard)
    assert placeholder.layout().contentsMargins() == result.layout().contentsMargins()
    assert placeholder.layout().spacing() == result.layout().spacing() == 8
