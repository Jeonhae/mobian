from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QScrollArea

from mobian.core.models import TSV_HEADER, RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem
from mobian.ui.result_panel import FieldEditor, ResultCard, ResultPanel


def make_item(char="龘", source=None):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img", source=source)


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
