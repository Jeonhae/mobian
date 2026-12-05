import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication

from mobian.core.models import TextCandidate
from mobian.ui.candidate_panel import (
    EMPTY_SLOT_TEXT,
    EMPTY_SLOT_TOOLTIP,
    MAX_HEIGHT,
    MIN_HEIGHT,
    CandidatePanel,
    CandidatePanelState,
    TextCandidateGroupWidget,
)


def _slot_texts(panel):
    return [slot.text() for slot in panel.candidate_slots]


def test_startup_has_three_empty_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    assert panel.state is CandidatePanelState.IDLE
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert all(slot.toolTip() == EMPTY_SLOT_TOOLTIP for slot in panel.candidate_slots)
    assert panel.manual_input is not None
    assert panel.manual_input.isEnabled()
    assert panel.manual_button is not None
    assert panel.manual_button.isEnabled()
    assert panel.text_group is None


def test_clear_restores_three_empty_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    panel.manual_input.setText("乙")
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert panel.manual_input.text() == ""
    assert panel.manual_input.isEnabled()


def test_recognizing_disables_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.state is CandidatePanelState.RECOGNIZING
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert not panel.manual_input.isEnabled()
    assert not panel.manual_button.isEnabled()


def test_ready_fills_slots_and_keeps_empty_slots(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川"), TextCandidate("罒川")])
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert _slot_texts(panel) == ["四川", "罒川", EMPTY_SLOT_TEXT]
    assert panel.candidate_buttons == panel.candidate_slots[:2]
    assert panel.manual_input.isEnabled()


def test_partial_fill_keeps_remaining_slots_empty(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    assert _slot_texts(panel) == ["甲", EMPTY_SLOT_TEXT, EMPTY_SLOT_TEXT]
    assert panel.candidate_slots[0].toolTip() == "甲"
    for slot in panel.candidate_slots[1:]:
        assert not slot.isEnabled()
        assert slot.toolTip() == EMPTY_SLOT_TOOLTIP


def test_set_text_candidates_clears_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText("乙")
    panel.set_text_candidates([TextCandidate("甲")])
    assert panel.manual_input.text() == ""
    assert panel.manual_input.isEnabled()


def test_more_than_three_candidates_uses_three_slots(qtbot):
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
    assert _slot_texts(panel) == ["甲", "乙", "丙"]
    assert len(panel.candidate_buttons) == 3


def test_empty_candidates_keep_three_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([])
    assert panel.state is CandidatePanelState.READY
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert panel.manual_input.isEnabled()


def test_failed_keeps_three_slots_and_enables_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED)
    assert panel.state is CandidatePanelState.FAILED
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert panel.manual_input.isEnabled()
    assert panel.manual_button.isEnabled()


def test_group_busy_disables_and_restores_real_slots(qtbot):
    group = TextCandidateGroupWidget()
    qtbot.addWidget(group)
    group.set_candidates((TextCandidate("甲"), TextCandidate("乙")))
    group.set_busy(True)
    assert all(not slot.isEnabled() for slot in group.candidate_slots)
    assert not group.manual_input.isEnabled()
    assert not group.manual_button.isEnabled()
    group.set_busy(False)
    assert [slot.isEnabled() for slot in group.candidate_slots] == [True, True, False]
    assert group.manual_input.isEnabled()
    assert group.manual_button.isEnabled()


def test_empty_slot_click_does_not_emit_candidate(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    with qtbot.assertNotEmitted(panel.textCandidateSelected):
        panel.candidate_slots[0].clicked.emit()
    assert not panel.candidate_slots[0].isEnabled()


def test_real_slot_click_emits_candidate(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川"), TextCandidate("罒川")])
    with qtbot.waitSignal(panel.textCandidateSelected, timeout=1000) as blocker:
        panel.candidate_slots[1].click()
    assert blocker.args == ["罒川"]


def test_manual_input_emits_whole_text(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText(" 重庆 ")
    with qtbot.waitSignal(panel.textManualSubmitted, timeout=1000) as blocker:
        panel.manual_button.click()
    assert blocker.args == ["重庆"]


def test_empty_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText("   ")
    with qtbot.assertNotEmitted(panel.textManualSubmitted):
        panel.manual_button.click()


def _widget_vertical_gap(panel, upper, lower):
    upper_bottom = upper.mapTo(panel, QPoint(0, upper.height())).y()
    lower_top = lower.mapTo(panel, QPoint(0, 0)).y()
    return lower_top - upper_bottom


def test_candidate_slots_stay_tight_and_manual_section_has_paragraph_gap(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    QApplication.processEvents()
    QApplication.processEvents()

    slot_gap = _widget_vertical_gap(
        panel,
        panel.candidate_slots[0],
        panel.candidate_slots[1],
    )
    manual_gap = _widget_vertical_gap(
        panel,
        panel.candidate_slots[2],
        panel.manual_input,
    )

    assert slot_gap == 6
    assert 16 <= manual_gap <= 20


def test_panel_height_is_stable_across_states(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    heights = []
    for state in (
        CandidatePanelState.IDLE,
        CandidatePanelState.RECOGNIZING,
        CandidatePanelState.FAILED,
    ):
        panel.set_state(state)
        QApplication.processEvents()
        heights.append(panel.sizeHint().height())
    panel.set_text_candidates([TextCandidate("甲")])
    QApplication.processEvents()
    heights.append(panel.sizeHint().height())
    panel.set_text_candidates([TextCandidate("甲"), TextCandidate("乙"), TextCandidate("丙")])
    QApplication.processEvents()
    heights.append(panel.sizeHint().height())
    panel.set_text_candidates([TextCandidate("这是一个非常长的候选词" * 10)])
    QApplication.processEvents()
    heights.append(panel.sizeHint().height())
    assert len(set(heights)) == 1
    assert MIN_HEIGHT <= heights[0] <= MAX_HEIGHT

    panel.resize(400, heights[0])
    QApplication.processEvents()
    assert panel.height() == heights[0]


def test_panel_has_no_placeholder_or_model_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert not hasattr(panel, "placeholder")
    assert not hasattr(panel, "placeholder_text")
    assert not hasattr(panel, "model_button")
    assert not hasattr(panel, "modelRequested")


@pytest.mark.parametrize(
    "invalid_state",
    [CandidatePanelState.READY, "bogus", None],
)
def test_invalid_state_does_not_mutate_panel(qtbot, invalid_state):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲"), TextCandidate("乙")])
    panel.manual_input.setText("丙")

    state = panel.state
    slot_texts = _slot_texts(panel)
    slot_enabled = [slot.isEnabled() for slot in panel.candidate_slots]
    manual_text = panel.manual_input.text()
    manual_enabled = panel.manual_input.isEnabled()
    candidate_count = len(panel.candidate_buttons)

    with pytest.raises(ValueError):
        panel.set_state(invalid_state)

    assert panel.state is state
    assert _slot_texts(panel) == slot_texts
    assert [slot.isEnabled() for slot in panel.candidate_slots] == slot_enabled
    assert panel.manual_input.text() == manual_text
    assert panel.manual_input.isEnabled() == manual_enabled
    assert len(panel.candidate_buttons) == candidate_count
