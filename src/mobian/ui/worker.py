import threading
import time
import uuid
from collections.abc import Callable, Sequence

from PySide6.QtCore import QObject, Signal

from mobian.core.errors import LocalMultiRecognitionError, map_exception
from mobian.core.models import RecognitionResult, Stroke
from mobian.core.recognition import GroupCandidates, RecognitionGroup, RecognitionMode
from mobian.infra.timing import log_timing
from mobian.infra.word_dictionary import WordDictionary
from mobian.services.lookup_service import LookupItem, LookupService


class LookupWorker(QObject):
    itemsReady = Signal(list)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        png: bytes = b"",
        mode: str = "single",
        *,
        job: Callable[[], list[LookupItem]] | None = None,
        strokes: Sequence[Stroke] | None = None,
        canvas_size: tuple[int, int] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.png = png
        self.mode = mode
        self.job = job
        self.strokes = strokes
        self.canvas_size = canvas_size
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"query-{self.query_id}"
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
            mode=self.mode,
            job=bool(self.job),
        )
        try:
            if self.job is not None:
                items = self.job()
            else:
                if self.service is None:
                    raise RuntimeError("LookupWorker 需要 LookupService")
                if self.mode == "multi":
                    items = self.service.lookup_multi(
                        self.png, self.strokes, self.canvas_size
                    )
                else:
                    raise RuntimeError(
                        "LookupWorker 单字查询需要显式 job，"
                        "识别请使用 RecognitionWorker"
                    )
            if not self._cancelled:
                self.itemsReady.emit(items)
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


class GroupRecognitionWorker(QObject):
    groupsReady = Signal(object)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        mode: RecognitionMode = RecognitionMode.SINGLE,
        png: bytes = b"",
        strokes: Sequence[Stroke] | None = None,
        canvas_size: tuple[int, int] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.mode = mode
        self.png = png
        self.strokes = strokes
        self.canvas_size = canvas_size
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"group-recognize-{self.query_id}"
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
            mode=getattr(self.mode, "value", self.mode),
        )
        try:
            if self.service is None:
                raise RuntimeError("GroupRecognitionWorker 需要 LookupService")
            plan = self.service.build_recognition_plan(
                self.mode, self.png, self.strokes, self.canvas_size
            )
            groups: list[GroupCandidates]
            if plan is None:
                if self.mode == RecognitionMode.MULTI:
                    raise LocalMultiRecognitionError()
                groups = [
                    GroupCandidates(
                        RecognitionGroup(tuple(self.strokes or ()), self.png),
                        (),
                    )
                ]
            else:
                groups = self.service.recognize_plan(plan)
            if not self._cancelled:
                self.groupsReady.emit(groups)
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


class RecognitionWorker(QObject):
    localCandidatesReady = Signal(object)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        png: bytes = b"",
        strokes: Sequence[Stroke] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.png = png
        self.strokes = strokes
        self.query_id = uuid.uuid4().hex[:8]
        self._cancelled = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, daemon=True, name=f"recognize-{self.query_id}"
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
            mode="recognize",
        )
        try:
            if self.service is None:
                raise RuntimeError("RecognitionWorker 需要 LookupService")
            plan = self.service.build_recognition_plan(
                RecognitionMode.SINGLE, self.png, self.strokes, None
            )
            groups = self.service.recognize_plan(plan) if plan is not None else []
            if plan is not None and len(groups) != 1:
                raise RuntimeError("单字识别计划必须恰好包含一个分组")
            local = (
                RecognitionResult(
                    list(groups[0].candidates), warning=groups[0].warning
                )
                if groups
                else RecognitionResult([])
            )
            if not self._cancelled:
                self.localCandidatesReady.emit(local)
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

