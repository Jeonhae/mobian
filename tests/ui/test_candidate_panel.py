from mobian.core.models import Candidate
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
)
from mobian.ui.candidate_panel import CandidatePanel


def group(_source, chars):
    recognition_group = RecognitionGroup((), b"")
    candidates = tuple(Candidate(char, 1.0) for char in chars)
    return GroupCandidates(recognition_group, candidates)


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
    panel.manual_input.setText(" 甲 ")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000) as blocker:
        panel.manual_button.click()
    assert blocker.args == ["甲"]


def test_empty_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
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


def test_multi_code_point_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText("甲乙")
    with qtbot.assertNotEmitted(panel.manualSubmitted):
        panel.manual_button.click()
    assert panel.error_label.text() != ""


def test_successful_manual_input_clears_error(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_button.click()
    assert panel.error_label.text() != ""
    panel.manual_input.setText("甲")
    with qtbot.waitSignal(panel.manualSubmitted, timeout=1000):
        panel.manual_button.click()
    assert panel.error_label.text() == ""


def test_clear_resets_candidates_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82)])
    panel.manual_input.setText("甲")
    panel.manual_button.click()
    panel.clear()
    assert panel.candidate_buttons == []
    assert panel.manual_input.text() == ""
    assert panel.error_label.text() == ""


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
    with qtbot.waitSignal(panel.groupManualSubmitted, timeout=1000) as blocker:
        widget.manual_button.click()
    assert blocker.args == [1, "乙"]


def test_empty_group_shows_notice(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", [])], RecognitionMode.SINGLE)
    widget = panel.group_widgets[0]
    assert widget.candidate_buttons == []
    assert widget.empty_label.text() != ""


def test_group_shows_at_most_three_candidates(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲", "乙", "丙", "丁"])], RecognitionMode.SINGLE)
    assert len(panel.group_widgets[0].candidate_buttons) == 3
