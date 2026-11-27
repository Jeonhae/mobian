import threading
import time
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QObject, Signal

from mobian.core.errors import map_exception
from mobian.core.models import RecognitionResult, Stroke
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

