import pytest
from PySide6.QtWidgets import QApplication

from mobian.core.models import Candidate, TextCandidate
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
)
from mobian.ui.candidate_panel import (
    MAX_HEIGHT,
    MIN_HEIGHT,
    CandidatePanel,
    CandidatePanelState,
)


def group(_source, chars, png=b""):
    recognition_group = RecognitionGroup((), png)
    candidates = tuple(Candidate(char, 1.0) for char in chars)
    return GroupCandidates(recognition_group, candidates)


def test_new_panel_starts_idle_with_placeholder(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert panel.state is CandidatePanelState.IDLE
    assert panel.group_count == 0
    assert panel.placeholder.text() == "书写后显示本地候选"
    assert panel.placeholder_text == "书写后显示本地候选"
    assert panel.manual_inputs == []


def test_recognizing_state_has_no_groups_or_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.state is CandidatePanelState.RECOGNIZING
    assert panel.placeholder.text() == "识别中…"
    assert panel.group_count == 0
    assert panel.manual_inputs == []


def test_failed_state_shows_message_without_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    panel.set_state(CandidatePanelState.FAILED, message="识别失败，请重试")
    assert panel.state is CandidatePanelState.FAILED
    assert panel.placeholder.text() == "识别失败，请重试"
    assert panel.group_count == 0
    assert panel.manual_inputs == []


def test_failed_state_default_message(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED)
    assert panel.placeholder.text() == "识别失败，请重写或改用其他模式"


def test_failed_state_empty_message_is_intentional(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED, message="")
    assert panel.placeholder.text() == ""


def test_set_groups_enters_ready_state(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    assert panel.state is CandidatePanelState.READY
    assert panel.group_count == 1
    assert len(panel.manual_inputs) == 1


def test_ready_state_must_come_from_set_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    with pytest.raises(ValueError):
        panel.set_state(CandidatePanelState.READY)


def test_invalid_state_does_not_mutate_panel(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    placeholder_text = panel.placeholder.text()
    for invalid_state in (CandidatePanelState.READY, "bogus"):
        with pytest.raises(ValueError):
            panel.set_state(invalid_state)  # type: ignore[arg-type]
        assert panel.state is CandidatePanelState.READY
        assert panel.group_count == 1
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
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    assert panel.placeholder.isHidden()
    assert panel._scroll.isVisible()


def test_panel_height_grows_with_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.MULTI)
    one_group_height = panel.sizeHint().height()
    panel.set_groups(
        [
            group("甲", ["甲"]),
            group("乙", ["乙"]),
            group("丙", ["丙"]),
        ],
        RecognitionMode.MULTI,
    )
    assert panel.sizeHint().height() > one_group_height


def test_max_height_is_260():
    assert MAX_HEIGHT == 260


def test_panel_height_caps_and_scrolls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(500, 300)
    groups = [
        group(chr(0x4E00 + index), [chr(0x4E00 + index)]) for index in range(10)
    ]
    panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()
    assert panel.sizeHint().height() <= 260
    assert panel.height() <= 260
    assert panel._scroll.height() <= 260
    assert panel._scroll.verticalScrollBar().maximum() > 0


def test_single_group_has_no_scrollbar(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(500, 300)
    groups = [group("甲", ["甲"])]
    panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()

    scroll_bar = panel._scroll.verticalScrollBar()
    assert scroll_bar.maximum() == 0
    assert not scroll_bar.isVisible()


def test_two_groups_exceed_260_cap_and_scroll(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.resize(500, 300)
    groups = [
        group(chr(0x4E00 + index), [chr(0x4E00 + index)]) for index in range(2)
    ]
    panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()

    assert panel.sizeHint().height() == MAX_HEIGHT
    assert panel._scroll.verticalScrollBar().maximum() > 0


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
    groups = [
        group(chr(0x4E00 + index), [chr(0x4E00 + index)]) for index in range(10)
    ]
    panel.set_groups(groups, RecognitionMode.MULTI)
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
    assert panel.placeholder.text() == "书写后显示本地候选"
    assert panel.placeholder.isVisible()
    assert not panel._scroll.isVisible()


def test_clear_resets_busy_for_later_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_busy(True)
    panel.clear()
    panel.set_candidates([Candidate("甲", 1.0)])
    assert all(button.isEnabled() for button in panel.candidate_buttons)
    assert panel.manual_input.isEnabled()


def test_candidate_button_emits_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82, "三个龙"), Candidate("龖", 0.1)])
    with qtbot.waitSignal(panel.candidateSelected, timeout=1000) as blocker:
        panel.candidate_buttons[0].click()
    assert blocker.args == ["龘"]


def test_manual_input_emits_normalized_char(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    panel.manual_input.setText(" 甲 ")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000) as blocker:
        panel.manual_button.click()
    assert blocker.args == [0, "甲"]


def test_empty_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    with qtbot.assertNotEmitted(panel.manualSubmitted):
        panel.manual_button.click()
    assert panel.error_label.text() != ""


def test_busy_disables_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.8)])
    panel.set_busy(True)
    assert all(not button.isEnabled() for button in panel.candidate_buttons)
    assert not panel.manual_button.isEnabled()


def test_candidate_button_text_shows_local_source(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82), Candidate("龖", 0.1)])
    assert [button.text() for button in panel.candidate_buttons] == [
        "龘 · 本地识别",
        "龖 · 本地识别",
    ]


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
    panel.set_text_candidates(
        [TextCandidate("四川"), TextCandidate("罒川")]
    )
    assert panel.state is CandidatePanelState.READY
    assert panel.text_group is not None
    assert [
        button.text() for button in panel.text_group.candidate_buttons
    ] == ["四川", "罒川"]
    with qtbot.waitSignal(panel.textCandidateSelected, timeout=1000) as blocker:
        panel.text_group.candidate_buttons[1].click()
    assert blocker.args == ["罒川"]


def test_text_manual_input_emits_whole_text(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.text_group.manual_input.setText("重庆")
    with qtbot.waitSignal(panel.textManualSubmitted, timeout=1000) as blocker:
        panel.text_group.manual_button.click()
    assert blocker.args == ["重庆"]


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


def test_text_and_group_modes_replace_each_other(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    assert panel.text_group is None
    assert panel.group_count == 1
    panel.set_text_candidates([TextCandidate("重庆")])
    assert panel.group_widgets == []
    assert panel.text_group is not None


def test_clear_and_state_drop_text_group(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川")])
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert panel.text_group is None
    assert panel.group_count == 0

    panel.set_text_candidates([TextCandidate("四川")])
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.text_group is None
    assert panel.group_count == 0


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


def test_multi_code_point_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    panel.manual_input.setText("甲乙")
    with qtbot.assertNotEmitted(panel.manualSubmitted):
        panel.manual_button.click()
    assert panel.error_label.text() != ""


def test_successful_manual_input_clears_error(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("甲", 1.0)])
    panel.manual_button.click()
    assert panel.error_label.text() != ""
    panel.manual_input.setText("甲")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000):
        panel.manual_button.click()
    assert panel.error_label.text() == ""


def test_clear_removes_all_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82)])
    panel.manual_input.setText("甲")
    panel.manual_button.click()
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert panel.placeholder.text() == "书写后显示本地候选"
    assert panel.group_count == 0
    assert panel.group_widgets == []
    assert panel.candidate_buttons == []
    assert panel.manual_input is None
    assert panel.error_label is None


def test_single_group_panel_has_no_number(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲", "甲2"])], RecognitionMode.SINGLE)
    assert panel.group_count == 1
    assert "第 1 字" not in panel.group_widgets[0].label.text()


def test_multi_groups_are_numbered_with_one_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups(
        [
            group("甲", ["甲", "由"]),
            group("乙", ["乙"]),
        ],
        RecognitionMode.MULTI,
    )
    assert panel.group_widgets[0].label.text().startswith("第 1 字")
    assert panel.group_widgets[1].label.text().startswith("第 2 字")
    assert len(panel.group_widgets[0].manual_inputs) == 1
    assert len(panel.group_widgets[0].candidate_buttons) == 2


def test_group_signal_carries_index(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    with qtbot.waitSignal(panel.groupSelected, timeout=1000) as blocker:
        panel.group_widgets[0].candidate_buttons[0].click()
    assert blocker.args == [0, "甲"]


def test_group_manual_submission_carries_index(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups(
        [group("甲", ["甲"]), group("乙", ["乙"])],
        RecognitionMode.MULTI,
    )
    widget = panel.group_widgets[1]
    widget.manual_inputs[0].setText("乙")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000) as blocker:
        widget.manual_button.click()
    assert blocker.args == [1, "乙"]


def test_empty_group_shows_notice_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", [])], RecognitionMode.SINGLE)
    widget = panel.group_widgets[0]
    assert widget.candidate_buttons == []
    assert "无本地候选" in widget.empty_label.text()
    assert len(panel.manual_inputs) == 1
    assert panel.manual_input.isEnabled()


def test_group_shows_at_most_three_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲", "乙", "丙", "丁"])], RecognitionMode.SINGLE)
    assert len(panel.group_widgets[0].candidate_buttons) == 3


def test_empty_group_list_resets_to_idle(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    panel.set_groups([], RecognitionMode.SINGLE)
    assert panel.state is CandidatePanelState.IDLE
    assert panel.placeholder.text() == "书写后显示本地候选"
    assert panel.group_count == 0
    assert panel.group_widgets == []
    assert panel.manual_input is None


def test_group_preserves_source_png(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups(
        [
            group("甲", ["甲"], png=b"png-0"),
            group("乙", ["乙"], png=b"png-1"),
        ],
        RecognitionMode.MULTI,
    )
    assert panel.group_widgets[0].source_png == b"png-0"
    assert panel.group_widgets[1].source_png == b"png-1"
    assert panel.group_widgets[1].group is not None
    assert panel.group_widgets[1].group.source_png == b"png-1"


def test_second_group_candidate_signal_carries_index(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups(
        [group("甲", ["甲"]), group("乙", ["乙", "由"])],
        RecognitionMode.MULTI,
    )
    with qtbot.waitSignal(panel.groupSelected, timeout=1000) as blocker:
        panel.group_widgets[1].candidate_buttons[0].click()
    assert blocker.args == [1, "乙"]


def test_group_editing_does_not_affect_other_group(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups(
        [group("甲", ["甲", "由"]), group("乙", ["乙"])],
        RecognitionMode.MULTI,
    )
    first, second = panel.group_widgets
    second.manual_inputs[0].setText("")
    second.manual_button.click()
    assert second.error_label.text() != ""
    assert first.manual_inputs[0].text() == ""
    assert first.error_label.text() == ""
    assert [button.text() for button in first.candidate_buttons] == [
        "甲 · 本地识别",
        "由 · 本地识别",
    ]
    first.manual_inputs[0].setText("甲")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000) as blocker:
        first.manual_button.click()
    assert blocker.args == [0, "甲"]
    assert second.manual_inputs[0].text() == ""
    assert second.error_label.text() != ""
    assert [button.text() for button in second.candidate_buttons] == ["乙 · 本地识别"]
