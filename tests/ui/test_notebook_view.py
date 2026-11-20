from mobian.infra.tsv_repository import NotebookFormatError
from mobian.ui.notebook_view import NotebookView


class FakeNotebookService:
    def list_rows(self):
        return [{"字": "龘", "拼音": "dá", "更新时间": "t"}]


def test_lists_rows(qtbot):
    view = NotebookView(FakeNotebookService())
    qtbot.addWidget(view)
    view.refresh()
    assert view.table.rowCount() == 1
    assert view.table.item(0, 0).text() == "龘"


def test_format_error_is_shown_readably(qtbot):
    class BrokenService:
        def list_rows(self):
            raise NotebookFormatError("生词本表头与固定列不一致")

    view = NotebookView(BrokenService())
    qtbot.addWidget(view)

    view.refresh()

    assert view.message.isVisibleTo(view)
    assert "表头" in view.message.text()
    assert view.table.rowCount() == 0


def test_decode_error_is_shown_readably(qtbot):
    class BrokenService:
        def list_rows(self):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    view = NotebookView(BrokenService())
    qtbot.addWidget(view)

    view.refresh()

    assert view.message.isVisibleTo(view)
    assert "编码" in view.message.text()
    assert view.table.rowCount() == 0
