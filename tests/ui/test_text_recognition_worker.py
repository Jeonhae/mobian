from mobian.core.errors import UserFacingError
from mobian.core.models import TextCandidate
from mobian.services.lookup_service import TextRecognitionResult
from mobian.ui.worker import TextRecognitionWorker


class FakeService:
    def recognize_text(self, strokes):
        return TextRecognitionResult((TextCandidate("四川", 1.0),))


class FailingService:
    def recognize_text(self, strokes):
        raise UserFacingError("ink broke")


def test_text_recognition_worker_emits_candidates(qtbot):
    worker = TextRecognitionWorker(FakeService(), [[(1.0, 1.0, 0.5)]])
    finished = []
    worker.finished.connect(lambda: finished.append(True))
    with qtbot.waitSignal(worker.textCandidatesReady, timeout=2000) as blocker:
        worker.start()
    result = blocker.args[0]
    assert [candidate.text for candidate in result.candidates] == ["四川"]
    worker.wait(2.0)
    qtbot.waitUntil(lambda: bool(finished), timeout=2000)


def test_text_recognition_worker_maps_failure(qtbot):
    worker = TextRecognitionWorker(FailingService(), [[(1.0, 1.0, 0.5)]])
    finished = []
    worker.finished.connect(lambda: finished.append(True))
    with qtbot.waitSignal(worker.failed, timeout=2000) as blocker:
        worker.start()
    error = blocker.args[0]
    assert isinstance(error, UserFacingError)
    assert error.message == "ink broke"
    worker.wait(2.0)
    qtbot.waitUntil(lambda: bool(finished), timeout=2000)


def test_text_recognition_worker_cancel_suppresses_result(qtbot):
    worker = TextRecognitionWorker(FakeService(), [[(1.0, 1.0, 0.5)]])
    emitted = []
    worker.textCandidatesReady.connect(emitted.append)
    worker.cancel()
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    worker.wait(2.0)
    assert emitted == []
