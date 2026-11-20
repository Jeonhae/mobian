from mobian.core.models import RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem
from mobian.ui.result_panel import ResultPanel


def make_item(char="龘"):
    entry = RareCharEntry(char, [Reading("dá", ["达"], ["龙飞之貌"])], updated_at="t")
    return LookupItem(entry=entry, error=None, source_png=b"img")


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
