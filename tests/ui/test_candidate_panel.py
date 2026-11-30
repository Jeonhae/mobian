import pytest
from PySide6.QtWidgets import QApplication

from mobian.core.models import TextCandidate
from mobian.ui.candidate_panel import (
    MAX_HEIGHT,
    MIN_HEIGHT,
    CandidatePanel,
    CandidatePanelState,
)


def test_new_panel_starts_idle_with_placeholder(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert panel.state is CandidatePanelState.IDLE
    assert panel.text_group is None
    assert panel.placeholder.text() == "写一个字或词，显示本地候选"
    assert panel.placeholder_text == "写一个字或词，显示本地候选"
    assert panel.manual_inputs == []


def test_idle_placeholder_mentions_word_or_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert panel.placeholder_text == "写一个字或词，显示本地候选"


def test_text_manual_row_uses_neutral_copy(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    assert panel.manual_input.placeholderText() == "输入一个字或词"
    assert panel.manual_button.text() == "查询"


def test_panel_has_no_group_mode_api(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert not hasattr(panel, "set_groups")
    assert not hasattr(panel, "group_widgets")
    assert not hasattr(panel, "groupSelected")


def test_recognizing_state_has_no_candidates_or_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.state is CandidatePanelState.RECOGNIZING
    assert panel.placeholder.text() == "识别中…"
    assert panel.text_group is None
    assert panel.manual_inputs == []


def test_failed_state_shows_message_without_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    panel.set_state(CandidatePanelState.FAILED, message="识别失败，请重试")
    assert panel.state is CandidatePanelState.FAILED
    assert panel.placeholder.text() == "识别失败，请重试"
    assert panel.text_group is None
    assert panel.manual_inputs == []


def test_failed_state_default_message(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED)
    assert panel.placeholder.text() == "识别失败，请重写"


def test_failed_state_empty_message_is_intentional(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED, message="")
    assert panel.placeholder.text() == ""


def test_text_candidates_enter_ready_state(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert len(panel.manual_inputs) == 1


def test_ready_state_must_come_from_set_text_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    with pytest.raises(ValueError):
        panel.set_state(CandidatePanelState.READY)


def test_invalid_state_does_not_mutate_panel(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    placeholder_text = panel.placeholder.text()
    for invalid_state in (CandidatePanelState.READY, "bogus"):
        with pytest.raises(ValueError):
            panel.set_state(invalid_state)  # type: ignore[arg-type]
        assert panel.state is CandidatePanelState.READY
        assert panel.text_group is not None
        assert len(panel.manual_inputs) == 1
        assert panel.placeholder.text() == placeholder_text


def test_idle_state_visibility(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()


def test_recognizing_state_visibility(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()


def test_failed_state_visibility(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_state(CandidatePanelState.FAILED, message="识别失败，请重试")
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()


def test_ready_state_visibility(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_text_candidates([TextCandidate("甲")])
    assert panel.placeholder.isHidden()
    assert panel._scroll.isVisible()


def test_panel_height_grows_with_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    one_candidate_height = panel.sizeHint().height()
    panel.set_text_candidates(
        [
            TextCandidate("甲"),
            TextCandidate("乙"),
            TextCandidate("丙"),
        ]
    )
    assert panel.sizeHint().height() > one_candidate_height


def test_max_height_is_260():
    assert MAX_HEIGHT == 260


def test_panel_height_caps_and_scrolls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(500, 300)
    panel.set_text_candidates([], warning="很长的提示" * 200)
    QApplication.processEvents()
    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel.height() <= MAX_HEIGHT
    assert panel._scroll.height() <= MAX_HEIGHT
    assert panel._scroll.verticalScrollBar().maximum() > 0


def test_single_text_group_has_no_scrollbar(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(500, 300)
    panel.set_text_candidates([TextCandidate("甲")])
    QApplication.processEvents()

    scroll_bar = panel._scroll.verticalScrollBar()
    assert scroll_bar.maximum() == 0
    assert not scroll_bar.isVisible()


def test_panel_minimum_height_survives_small_resize(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    assert panel.minimumHeight() == MIN_HEIGHT
    panel.resize(400, 10)
    QApplication.processEvents()
    assert panel.height() >= MIN_HEIGHT


def test_long_non_ready_message_is_capped(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(320, 300)
    panel.set_state(
        CandidatePanelState.FAILED,
        message="很长的失败信息" * 200,
    )
    QApplication.processEvents()

    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel.height() <= MAX_HEIGHT
    assert panel.placeholder.height() <= MAX_HEIGHT
    assert panel.placeholder.maximumHeight() <= MAX_HEIGHT


@pytest.mark.parametrize(
    "state",
    [
        CandidatePanelState.IDLE,
        CandidatePanelState.RECOGNIZING,
        CandidatePanelState.FAILED,
    ],
)
def test_non_ready_panel_stays_compact(qtbot, state):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_text_candidates([], warning="很长的提示" * 200)
    QApplication.processEvents()
    ready_height = panel.sizeHint().height()

    panel.set_state(state)
    QApplication.processEvents()

    assert panel.state is state
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()
    assert panel._scroll.height() == 0
    assert MIN_HEIGHT <= panel.sizeHint().height() < MAX_HEIGHT
    assert panel.sizeHint().height() < ready_height


def test_failed_message_clear_restores_idle(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_state(CandidatePanelState.FAILED, message="自定义失败")
    assert panel.placeholder.text() == "自定义失败"
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert panel.placeholder.text() == "写一个字或词，显示本地候选"
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()


def test_clear_resets_busy_for_later_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_busy(True)
    panel.clear()
    panel.set_text_candidates([TextCandidate("甲")])
    assert all(button.isEnabled() for button in panel.candidate_buttons)
    assert panel.manual_input.isEnabled()


def test_panel_has_no_model_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert not hasattr(panel, "model_button")
    assert not hasattr(panel, "modelRequested")
    assert not hasattr(panel, "set_model_available")
    assert not hasattr(panel, "set_model_pending")


def test_text_candidates_show_vertical_buttons_and_emit_selection(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川"), TextCandidate("罒川")])
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert [button.text() for button in panel.text_group.candidate_buttons] == ["四川", "罒川"]
    with qtbot.waitSignal(panel.textCandidateSelected, timeout=1000) as blocker:
        panel.text_group.candidate_buttons[1].click()
    assert blocker.args == ["罒川"]


def test_text_candidates_show_at_most_three(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates(
        [
            TextCandidate("甲"),
            TextCandidate("乙"),
            TextCandidate("丙"),
            TextCandidate("丁"),
        ]
    )
    assert len(panel.text_group.candidate_buttons) == 3


def test_text_manual_input_emits_whole_text(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.text_group.manual_input.setText(" 重庆 ")
    with qtbot.waitSignal(panel.textManualSubmitted, timeout=1000) as blocker:
        panel.text_group.manual_button.click()
    assert blocker.args == ["重庆"]


def test_empty_text_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.text_group.manual_input.setText("   ")
    with qtbot.assertNotEmitted(panel.textManualSubmitted):
        panel.text_group.manual_button.click()


def test_text_candidates_empty_shows_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([])
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert panel.text_group.candidate_buttons == []
    assert panel.text_group.manual_input is not None
    assert panel.text_group.empty_label.text() == "无本地候选，请手动输入"


def test_text_candidates_respect_max_height(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates(
        [
            TextCandidate("一" * 40),
            TextCandidate("二" * 40),
            TextCandidate("三" * 40),
        ]
    )
    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel._scroll.height() <= MAX_HEIGHT


def test_text_candidates_replace_without_accumulation(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.set_text_candidates([TextCandidate("重庆")])
    assert panel.text_group is not None
    assert [b.text() for b in panel.text_group.candidate_buttons] == ["重庆"]
    assert panel._groups_layout.count() == 2


def test_clear_and_state_drop_text_group(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert panel.text_group is None

    panel.set_text_candidates([TextCandidate("四川")])
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.text_group is None


def test_clear_removes_text_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("龘")])
    panel.manual_input.setText("甲")
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert panel.placeholder.text() == "写一个字或词，显示本地候选"
    assert panel.text_group is None
    assert panel.candidate_buttons == []
    assert panel.manual_input is None
    assert panel.manual_button is None


def test_set_busy_disables_text_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.set_busy(True)
    assert all(not b.isEnabled() for b in panel.text_group.candidate_buttons)
    assert not panel.text_group.manual_input.isEnabled()
    assert not panel.text_group.manual_button.isEnabled()
    panel.set_busy(False)
    assert all(b.isEnabled() for b in panel.text_group.candidate_buttons)
    assert panel.text_group.manual_input.isEnabled()
    assert panel.text_group.manual_button.isEnabled()
