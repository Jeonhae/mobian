from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QScrollArea

from mobian.core.dictionary import DictionaryEntry
from mobian.core.models import TSV_HEADER, RareCharEntry, Reading
from mobian.services.lookup_service import (
    MULTI_CANDIDATE_WARNING,
    MULTI_FALLBACK_WARNING,
    LookupItem,
)
from mobian.ui.result_panel import FieldEditor, ResultCard, ResultPanel


def make_item(char="龘", source=None):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img", source=source)


def make_facts_item(
    char="㺷",
    pinyin="xù",
    definitions=("jade",),
    meanings=("玉名",),
    explanation=True,
):
    entry = RareCharEntry(char, [Reading(pinyin, meanings=list(meanings))], updated_at="t")
    return LookupItem(
        entry=entry,
        error=None,
        source_png=None,
        source="authoritative+model",
        authoritative=DictionaryEntry(char, (pinyin,), definitions, total_strokes=3),
        explanation=(
            RareCharEntry(char, [Reading(pinyin, meanings=list(meanings))])
            if explanation
            else None
        ),
    )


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
    panel.set_items([item])
    assert panel.edited_rows()[0]["字"] == "甲"


def test_unknown_source_falls_back_to_source_name(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source="legacy-model"), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is not None
    assert card.source_label.text() == "来源：legacy-model"


def test_result_panel_labels_authoritative_sources(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative+model",
    )
    panel.set_items([item])
    assert "权威字库 + 模型解释" in panel._cards[0].source_label.text()


def test_result_panel_labels_authoritative_without_model(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative",
    )
    panel.set_items([item])
    assert "权威字库（未采用模型解释）" in panel._cards[0].source_label.text()


def test_result_panel_labels_unverified_model(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="model-unverified",
    )
    panel.set_items([item])
    assert "模型解释（未校验）" in panel._cards[0].source_label.text()


def test_multi_item_without_source_has_no_label(qtbot):
    from mobian.ui.result_panel import ResultCard

    card = ResultCard(make_item(source=None), 0, None)
    qtbot.addWidget(card)
    assert card.source_label is None


def test_edit_char_and_save_emits_rows(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item()])
    panel.set_edited_char(0, "甲")
    with qtbot.waitSignal(panel.saveRequested, timeout=1000) as blocker:
        panel.save_button.click()
    assert blocker.args[0][0]["字"] == "甲"


def test_relookup_emits_index_and_corrected_char(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item()])
    panel.set_edited_char(0, "乙")
    with qtbot.waitSignal(panel.relookupRequested, timeout=1000) as blocker:
        panel.request_relookup(0)
    assert blocker.args == [0, "乙"]


def test_cancel_emits(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    with qtbot.waitSignal(panel.cancelRequested, timeout=1000):
        panel.cancel_button.click()


def test_failed_item_retry_emits_index(qtbot):
    from mobian.core.errors import UserFacingError

    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"img")])
    with qtbot.waitSignal(panel.retryRequested, timeout=1000) as blocker:
        panel.request_retry(0)
    assert blocker.args == [0]


def test_replace_item_preserves_other_card_edits(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item("甲"), make_item("乙")])
    panel.set_edited_char(0, "改")
    panel.set_edited_char(1, "留")

    panel.replace_item(0, make_item("新"))

    assert panel._cards[0].fields["字"].text() == "新"
    assert panel._cards[1].fields["字"].text() == "留"
    assert [row["字"] for row in panel.edited_rows()] == ["新", "留"]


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


def test_edited_rows_keeps_full_multiline_text(qtbot):
    long_text = "第一行\n第二行\t尾"
    entry = RareCharEntry("龘", [Reading("dá", [], [long_text])], updated_at="t")
    item = LookupItem(entry=entry, error=None, source_png=b"img")
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    panel._cards[0].fields["现代义项"].setText("改后\n完整")
    assert panel.edited_rows()[0]["现代义项"] == "改后\n完整"


def test_result_scroll_area_has_no_horizontal_scroll(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    scroll = panel.findChild(QScrollArea)
    assert scroll is not None
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff


def test_multiple_cards_each_keep_long_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item("甲"), make_item("乙")])
    for card in panel._cards:
        assert isinstance(card.fields["现代义项"], FieldEditor)
        assert card.fields["现代义项"].toPlainText() == "dá：龙飞之貌"


def test_local_row_uses_same_multiline_fields(qtbot):
    row = {column: "" for column in TSV_HEADER}
    row.update({"字": "甲", "拼音": "jiǎ", "现代义项": LONG})
    item = LookupItem(entry=None, error=None, source_png=b"", source="local", row=row)
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    assert isinstance(panel._cards[0].fields["现代义项"], FieldEditor)
    assert panel._cards[0].fields["现代义项"].toPlainText() == LONG


def test_facts_block_is_read_only_and_model_block_is_editable(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    card = panel._cards[0]
    assert "xù" in card.fact_labels["拼音"].text()
    assert card.explanation_fields["现代义项"].toPlainText() == "玉名"
    assert "字" not in card.fields
    assert "拼音" not in card.fields


def test_facts_block_shows_char_structure_and_source(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    card = panel._cards[0]
    assert card.fact_labels["字"].text() == "㺷"
    assert "笔画" in card.fact_labels["结构/笔画"].text()
    assert "Unihan" in card.fact_labels["来源/版本"].text()


def test_reading_only_fact_shows_missing_definition(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㐃", [Reading("qí")], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative+model",
        authoritative=DictionaryEntry("㐃", ("qí",), ()),
        explanation=RareCharEntry("㐃", [Reading("qí", meanings=["模型释义"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    assert "字库未提供释义" in panel._cards[0].fact_labels["字库释义"].text()


def test_dictionary_only_shows_no_model_explanation(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item(explanation=False)])
    card = panel._cards[0]
    assert card.explanation_fields == {}
    assert "未采用模型解释" in card.explanation_label.text()
    row = panel.edited_rows()[0]
    assert row["现代义项"] == ""


def test_facts_edited_row_uses_facts_char_and_pinyin(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    panel.set_edited_char(0, "龘")
    with qtbot.waitSignal(panel.relookupRequested, timeout=1000) as blocker:
        panel.request_relookup(0)
    assert blocker.args == [0, "龘"]
    row = panel.edited_rows()[0]
    assert row["字"] == "㺷"
    assert row["拼音"] == "xù"
    assert row["现代义项"] == "玉名"
    assert set(row) == set(TSV_HEADER)


def test_facts_correction_uses_char_input_not_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    card = panel._cards[0]
    assert card.char_input is not None
    assert card.char_input.text() == "㺷"
    panel.set_edited_char(0, "龘")
    assert card.char_input.text() == "龘"


def test_explanation_fields_exclude_fact_columns(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    card = panel._cards[0]
    assert set(card.explanation_fields) == {
        "同音字",
        "现代义项",
        "文言语境例句",
        "异体通假",
        "专名读音",
    }
    assert isinstance(card.explanation_fields["现代义项"], FieldEditor)
    assert isinstance(card.explanation_fields["专名读音"], QLineEdit)


def test_model_only_edited_row_uses_existing_fields(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_item()])
    panel._cards[0].fields["现代义项"].setText("改后")
    panel.set_edited_char(0, "甲")
    row = panel.edited_rows()[0]
    assert row["字"] == "甲"
    assert row["现代义项"] == "改后"


def test_facts_edited_row_uses_confirmed_char_when_dictionary_differs(qtbot):
    item = LookupItem(
        entry=RareCharEntry("甲", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative+model",
        confirmed_char="甲",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    row = panel.edited_rows()[0]
    assert row["字"] == "甲"
    assert row["拼音"] == "xù"


def test_unadopted_model_explanation_is_not_editable_or_saved(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["jade"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry("㺷", [Reading("qí", meanings=["犬名"])]),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert card.explanation_fields == {}
    assert "未采用模型解释" in card.explanation_label.text()
    row = panel.edited_rows()[0]
    assert row["现代义项"] == ""
    assert "犬名" not in row["现代义项"]


def test_adopted_explanation_filters_rejected_readings(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative+model",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry(
            "㺷",
            [
                Reading("xù", meanings=["玉名"]),
                Reading("qí", meanings=["犬名"]),
            ],
        ),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert card.explanation_fields["现代义项"].toPlainText() == "玉名"
    assert "犬名" not in card.explanation_fields["现代义项"].toPlainText()
    assert panel.edited_rows()[0]["现代义项"] == "玉名"


def test_adopted_explanation_drops_rejected_proper_name_reading(qtbot):
    item = LookupItem(
        entry=RareCharEntry(
            "㺷",
            [Reading("xù", meanings=["玉名"])],
            proper_name_reading="",
            updated_at="t",
        ),
        error=None,
        source_png=None,
        source="authoritative+model",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry(
            "㺷",
            [Reading("xù", meanings=["玉名"])],
            proper_name_reading="yù",
        ),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert card.explanation_fields["专名读音"].text() == ""
    assert panel.edited_rows()[0]["专名读音"] == ""


def test_adopted_explanation_keeps_allowed_proper_name_reading(qtbot):
    item = LookupItem(
        entry=RareCharEntry(
            "㺷",
            [Reading("xù", meanings=["玉名"])],
            proper_name_reading="xù",
            updated_at="t",
        ),
        error=None,
        source_png=None,
        source="authoritative+model",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry(
            "㺷",
            [Reading("xù", meanings=["玉名"])],
            proper_name_reading="xù",
        ),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert card.explanation_fields["专名读音"].text() == "xù"
    assert panel.edited_rows()[0]["专名读音"] == "xù"


def test_facts_structure_and_source_show_missing_sentinel(qtbot):
    item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù")], updated_at="t"),
        error=None,
        source_png=None,
        source="authoritative",
        authoritative=DictionaryEntry("㺷", ("xù",), source="", source_version=""),
    )
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([item])
    card = panel._cards[0]
    assert card.fact_labels["结构/笔画"].text() == "字库未提供"
    assert card.fact_labels["来源/版本"].text() == "字库未提供"


def test_facts_edit_explanation_field_is_saved(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    panel._cards[0].explanation_fields["现代义项"].setText("改后义项")
    with qtbot.waitSignal(panel.saveRequested, timeout=1000) as blocker:
        panel.save_button.click()
    row = blocker.args[0][0]
    assert row["字"] == "㺷"
    assert row["现代义项"] == "改后义项"


def test_facts_card_shows_source_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_facts_item()])
    card = panel._cards[0]
    assert card.source_label is not None
    assert "权威字库 + 模型解释" in card.source_label.text()


def make_multi_facts_item(char, pinyin, source_png=b"img", warning=None):
    entry = RareCharEntry(char, [Reading(pinyin, meanings=["玉名"])], updated_at="t")
    return LookupItem(
        entry=entry,
        error=None,
        source_png=source_png,
        source="authoritative+model",
        confirmed_char=char,
        warning=warning,
        authoritative=DictionaryEntry(char, (pinyin,), ("jade",), total_strokes=3),
        explanation=RareCharEntry(char, [Reading(pinyin, meanings=["玉名"])]),
    )


def test_multi_local_items_render_facts_and_source_cards(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items(
        [
            make_multi_facts_item("㺷", "xù", b"first"),
            make_multi_facts_item("玊", "sù", b"second"),
        ]
    )
    assert len(panel._cards) == 2
    for card, char in zip(panel._cards, ["㺷", "玊"], strict=True):
        assert card.fact_labels["字"].text() == char
        assert card.explanation_fields["现代义项"].toPlainText() == "玉名"
        assert card.source_label is not None
        assert "权威字库 + 模型解释" in card.source_label.text()


def test_multi_candidate_warning_is_shown_on_card(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items(
        [make_multi_facts_item("㺷", "xù", warning=MULTI_CANDIDATE_WARNING)]
    )
    card = panel._cards[0]
    assert card.warning_label is not None
    assert MULTI_CANDIDATE_WARNING in card.warning_label.text()


def test_card_without_warning_has_no_warning_label(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    panel.set_items([make_multi_facts_item("㺷", "xù")])
    assert panel._cards[0].warning_label is None


def test_vlm_fallback_card_marks_model_unverified_and_warns(qtbot):
    panel = ResultPanel()
    qtbot.addWidget(panel)
    item = LookupItem(
        entry=RareCharEntry("甲", [Reading("x", meanings=["义"])], updated_at="t"),
        error=None,
        source_png=b"first",
        source="model-unverified",
        warning=MULTI_FALLBACK_WARNING,
    )
    panel.set_items([item])
    card = panel._cards[0]
    assert card.source_label is not None
    assert "模型解释（未校验）" in card.source_label.text()
    assert "本地生词本" not in card.source_label.text()
    assert card.fact_labels == {}
    assert card.warning_label is not None
    assert MULTI_FALLBACK_WARNING in card.warning_label.text()
