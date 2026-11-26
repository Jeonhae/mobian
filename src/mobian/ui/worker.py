import queue
import threading
import time
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QObject, Signal

from mobian.core.errors import map_exception
from mobian.core.models import Candidate, RecognitionResult, Stroke
from mobian.core.recognition import RecognitionMode
from mobian.infra.timing import log_timing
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
        segments: list[bytes] | None = None,
        job: Callable[[], list[LookupItem]] | None = None,
        strokes: Sequence[Stroke] | None = None,
        canvas_size: tuple[int, int] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.png = png
        self.mode = mode
        self.segments = segments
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
            segments=len(self.segments) if self.segments is not None else 0,
        )
        try:
            if self.job is not None:
                items = self.job()
            else:
                if self.service is None:
                    raise RuntimeError("LookupWorker 需要 LookupService")
                if self.segments is not None:
                    items = self.service.lookup_segments(self.segments)
                elif self.mode == "multi":
                    items = self.service.lookup_multi(
                        self.png, self.strokes, self.canvas_size
                    )
                else:
                    items = [
                        LookupItem(
                            entry=self.service.lookup_single(self.png),
                            error=None,
                            source_png=self.png,
                        )
                    ]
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


MODEL_TIMEOUT_WARNING = "模型补充超时"


class RecognitionWorker(QObject):
    localCandidatesReady = Signal(object)
    modelStarted = Signal()
    candidatesReady = Signal(object)
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        service: LookupService | None = None,
        png: bytes = b"",
        strokes: Sequence[Stroke] | None = None,
        existing_candidates: list[Candidate] | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.png = png
        self.strokes = strokes
        self.existing_candidates = existing_candidates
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

    @staticmethod
    def _timeout_warning(warning: str | None) -> str:
        if warning and MODEL_TIMEOUT_WARNING not in warning:
            return f"{warning}；{MODEL_TIMEOUT_WARNING}"
        return warning or MODEL_TIMEOUT_WARNING

    def _model_with_deadline(
        self,
        png: bytes,
        existing: list[Candidate],
        *,
        timeout: float,
        warning: str | None = None,
    ) -> RecognitionResult | None:
        service = self.service
        if service is None:
            raise RuntimeError("RecognitionWorker 需要 LookupService")
        outcomes: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

        def run() -> None:
            try:
                result = service.recognize_with_model(
                    png,
                    existing,
                    timeout=timeout,
                    warning=warning,
                )
            except Exception as exc:
                outcomes.put((False, exc))
            else:
                outcomes.put((True, result))

        threading.Thread(
            target=run, daemon=True, name=f"model-{self.query_id}"
        ).start()
        deadline = time.monotonic() + timeout
        while True:
            if self._cancelled:
                return None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return RecognitionResult(
                    list(existing), warning=self._timeout_warning(warning)
                )
            try:
                ok, payload = outcomes.get(timeout=min(remaining, 0.1))
            except queue.Empty:
                continue
            if ok:
                return payload
            raise payload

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
            if self.existing_candidates is not None:
                self.modelStarted.emit()
                result = self._model_with_deadline(
                    self.png,
                    self.existing_candidates,
                    timeout=self.service.manual_model_timeout,
                )
                if result is not None and not self._cancelled:
                    self.candidatesReady.emit(result)
            else:
                plan = self.service.build_recognition_plan(
                    RecognitionMode.SINGLE, self.png, self.strokes, None
                )
                groups = (
                    self.service.recognize_plan(plan) if plan is not None else []
                )
                if plan is not None:
                    assert len(groups) == 1
                local = (
                    RecognitionResult(
                        list(groups[0].candidates), warning=groups[0].warning
                    )
                    if groups
                    else RecognitionResult([])
                )
                if not self._cancelled:
                    self.localCandidatesReady.emit(local)
                if self._cancelled:
                    return
                if len(local.candidates) == 1:
                    self.candidatesReady.emit(local)
                    return
                if not self._cancelled:
                    self.modelStarted.emit()
                result = self._model_with_deadline(
                    self.png,
                    local.candidates,
                    timeout=self.service.auto_model_timeout,
                    warning=local.warning,
                )
                if result is not None and not self._cancelled:
                    self.candidatesReady.emit(result)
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


class ConnectionTestWorker(QObject):
    succeeded = Signal(str)
    failed = Signal(object)
    finished = Signal()

    def __init__(self, service: Any, settings: Any) -> None:
        super().__init__()
        self.service = service
        self.settings = settings
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def wait(self, timeout: float = 2.0) -> None:
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        try:
            self.service.test_connection(self.settings)
        except Exception as exc:
            self.failed.emit(map_exception(exc))
        else:
            self.succeeded.emit(self.settings.model.strip())
        finally:
            self.finished.emit()

