from mobian.core.models import TextCandidate
from mobian.services.lookup_service import TextRecognitionResult
from mobian.ui.worker import TextRecognitionWorker


class FakeService:
    def recognize_text(self, strokes):
        return TextRecognitionResult((TextCandidate("四川", 1.0),))


def test_text_recognition_worker_emits_candidates(qtbot):
    worker = TextRecognitionWorker(FakeService(), [[(1.0, 1.0, 0.5)]])
    with qtbot.waitSignal(worker.textCandidatesReady, timeout=2000) as blocker:
        worker.start()
    result = blocker.args[0]
    assert [candidate.text for candidate in result.candidates] == ["四川"]
    worker.wait(2.0)
