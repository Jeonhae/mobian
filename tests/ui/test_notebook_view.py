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
