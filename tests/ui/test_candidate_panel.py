from mobian.core.models import Candidate
from mobian.ui.candidate_panel import CandidatePanel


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
    assert not panel.model_button.isEnabled()


def test_candidate_button_text_shows_source(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.82), Candidate("龖", 0.1)])
    assert [button.text() for button in panel.candidate_buttons] == [
        "龘 82% · 模型识别",
        "龖 10% · 模型识别",
    ]


def test_candidate_shows_local_source_and_model_button(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([
        Candidate("龘", 1.0, source="local"),
        Candidate("龖", 0.6, source="model"),
    ])
    assert "本地识别" in panel.candidate_buttons[0].text()
    assert "模型识别" in panel.candidate_buttons[1].text()
    panel.set_model_available(True)
    with qtbot.waitSignal(panel.modelRequested, timeout=1000):
        panel.model_button.click()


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


def test_model_pending_changes_button_and_keeps_candidates_enabled(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 1.0, source="local")])
    panel.set_model_available(True)
    panel.set_model_pending(True)
    assert panel.model_button.text() == "取消模型补充"
    assert panel.candidate_buttons[0].isEnabled()
    with qtbot.waitSignal(panel.modelRequested, timeout=1000):
        panel.model_button.click()


def test_model_pending_false_restores_button(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_model_pending(True)
    panel.set_model_pending(False)
    assert panel.model_button.text() == "模型再找找"


def test_model_pending_does_not_reenable_busy_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 0.8)])
    panel.set_busy(True)
    panel.set_model_pending(True)
    assert not panel.model_button.isEnabled()
    assert not panel.candidate_buttons[0].isEnabled()
