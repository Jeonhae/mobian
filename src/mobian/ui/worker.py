import threading
import time
import uuid
from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal

from mobian.core.errors import map_exception
from mobian.core.models import Stroke
from mobian.infra.timing import log_timing
from mobian.infra.word_dictionary import WordDictionary
from mobian.services.lookup_service import LookupService


class TextRecognitionWorker(QObject):
    textCandidatesReady = Signal(object)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        strokes: Sequence[Stroke] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.strokes = strokes
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run,
            daemon=True,
            name=f"text-recognize-{self.query_id}",
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def wait(self, timeout: float = 2.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        started = time.perf_counter()
        log_timing(
            "worker_start",
            0,
            query=self.query_id,
            mode="text-recognize",
        )
        try:
            if self.service is None:
                raise RuntimeError("TextRecognitionWorker 需要 LookupService")
            result = self.service.recognize_text(self.strokes)
            if not self._cancelled:
                self.textCandidatesReady.emit(result)
        except Exception as exc:
            log_timing(
                "worker_error",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
                error=type(exc).__name__,
            )
            if not self._cancelled:
                self.failed.emit(map_exception(exc))
        finally:
            log_timing(
                "worker_total",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
            )
            self.finished.emit()


class GroupLookupWorker(QObject):
    resultReady = Signal(int, object)
    failed = Signal(int, object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        group_index: int = 0,
        char: str = "",
        source_png: bytes | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.group_index = group_index
        self.char = char
        self.source_png = source_png
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"group-lookup-{self.query_id}"
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def wait(self, timeout: float = 2.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        started = time.perf_counter()
        log_timing(
            "worker_start",
            0,
            query=self.query_id,
            mode="group-lookup",
            group=self.group_index,
        )
        try:
            if self.service is None:
                raise RuntimeError("GroupLookupWorker 需要 LookupService")
            item = self.service.lookup_confirmed(self.char, self.source_png)
            if not self._cancelled:
                self.resultReady.emit(self.group_index, item)
        except Exception as exc:
            log_timing(
                "worker_error",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
                error=type(exc).__name__,
            )
            if not self._cancelled:
                self.failed.emit(self.group_index, map_exception(exc))
        finally:
            log_timing(
                "worker_total",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
            )
            self.finished.emit()


class WordLookupWorker(QObject):
    resultReady = Signal(int, object)
    failed = Signal(int, object)
    finished = Signal()

    def __init__(
        self,
        dictionary: WordDictionary | None,
        generation: int,
        word: str,
    ) -> None:
        super().__init__()
        self.dictionary = dictionary
        self.generation = generation
        self.word = word
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"word-lookup-{self.query_id}"
        )
        self._thread.start()

    def cancel(self) -> None:
        self._cancelled = True

    def wait(self, timeout: float = 2.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        started = time.perf_counter()
        log_timing(
            "worker_start",
            0,
            query=self.query_id,
            mode="word-lookup",
            word_len=len(self.word),
        )
        try:
            if self.dictionary is None:
                raise RuntimeError("WordLookupWorker 需要 WordDictionary")
            entry = self.dictionary.lookup(self.word)
            if not self._cancelled:
                self.resultReady.emit(self.generation, entry)
        except Exception as exc:
            log_timing(
                "worker_error",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
                error=type(exc).__name__,
            )
            if not self._cancelled:
                self.failed.emit(self.generation, map_exception(exc))
        finally:
            log_timing(
                "worker_total",
                (time.perf_counter() - started) * 1000,
                query=self.query_id,
            )
            self.finished.emit()

