import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from mobian.core.errors import UnsupportedContentError, UserFacingError, map_exception
from mobian.core.models import Candidate, RareCharEntry, RecognitionResult, Stroke
from mobian.core.recognition import merge_candidates
from mobian.core.validation import ModelOutputError, parse_candidates, parse_entry
from mobian.infra.image_renderer import SegmentationResult, prepare_for_model, segment_png
from mobian.infra.llm_client import LLMClient
from mobian.infra.timing import log_timing
from mobian.infra.windows_ink import LocalHandwritingRecognizer
from mobian.services.notebook_service import LocalCacheUnavailable

AUTO_MODEL_TIMEOUT = 15.0
MANUAL_MODEL_TIMEOUT = 60.0


@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None
    source: str | None = None
    row: dict[str, str] | None = None
    confirmed_char: str | None = None
    warning: str | None = None

    def display_row(self) -> dict[str, str]:
        if self.row:
            return self.row
        if self.entry is not None:
            return self.entry.tsv_row()
        return {}

    def ok(self) -> bool:
        return bool(self.display_row())


class TooManySegmentsError(UserFacingError):
    def __init__(self, segments: list[bytes]) -> None:
        self.segments = segments
        self.count = len(segments)
        super().__init__(f"切分得到 {self.count} 段，可能过于零碎")


class LookupService:
    def __init__(
        self,
        client: LLMClient,
        *,
        now: Callable[[], datetime] | None = None,
        segmenter: Callable[[bytes], SegmentationResult] = segment_png,
        prepare: Callable[[bytes], bytes] = prepare_for_model,
        max_segments: int = 12,
        local_lookup: Callable[[str], dict[str, str] | None] = lambda _: None,
        local_recognizer: LocalHandwritingRecognizer | None = None,
        auto_model_timeout: float = AUTO_MODEL_TIMEOUT,
        manual_model_timeout: float = MANUAL_MODEL_TIMEOUT,
    ) -> None:
        self.client = client
        self.now = now
        self.segmenter = segmenter
        self.prepare = prepare
        self.max_segments = max_segments
        self.local_lookup = local_lookup
        self.local_recognizer = local_recognizer
        self.auto_model_timeout = auto_model_timeout
        self.manual_model_timeout = manual_model_timeout

    def _prepare(self, png: bytes, *, mode: str, index: int | None = None) -> bytes:
        started = time.perf_counter()
        prepared = self.prepare(png)
        log_timing(
            "prepare",
            (time.perf_counter() - started) * 1000,
            mode=mode,
            index=index if index is not None else 0,
            input_bytes=len(png),
            output_bytes=len(prepared),
        )
        return prepared

    def _parse(self, reply: str) -> RareCharEntry:
        started = time.perf_counter()
        try:
            entry = parse_entry(reply, now=self.now() if self.now else None)
        except ModelOutputError as exc:
            log_timing(
                "parse_error",
                (time.perf_counter() - started) * 1000,
                error=type(exc).__name__,
            )
            raise UserFacingError(exc.message) from exc
        log_timing(
            "parse",
            (time.perf_counter() - started) * 1000,
            readings=len(entry.readings),
        )
        return entry

    def _parse_candidates(self, reply: str) -> RecognitionResult:
        started = time.perf_counter()
        try:
            result = parse_candidates(reply)
        except ModelOutputError as exc:
            log_timing(
                "parse_error",
                (time.perf_counter() - started) * 1000,
                error=type(exc).__name__,
            )
            raise UserFacingError(exc.message) from exc
        log_timing(
            "recognize_parse",
            (time.perf_counter() - started) * 1000,
            candidates=len(result.candidates),
        )
        return result

    def lookup_single(self, png: bytes) -> RareCharEntry:
        try:
            prepared = self._prepare(png, mode="single")
            return self._parse(self.client.lookup_image(prepared))
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc

    def _local_recognize(
        self, strokes: Sequence[Stroke] | None
    ) -> tuple[list[Candidate], str | None]:
        if self.local_recognizer is None or not strokes:
            return [], None
        try:
            return self.local_recognizer.recognize(strokes, max_candidates=3), None
        except UserFacingError as exc:
            return [], exc.message
        except Exception:
            return [], "本地手写识别失败"

    def _model_recognize(
        self, png: bytes, *, timeout: float | None = None
    ) -> RecognitionResult:
        prepared = self._prepare(png, mode="recognize")
        if timeout is None:
            return self._parse_candidates(self.client.recognize_image(prepared))
        timed_recognize = cast(Callable[..., str], self.client.recognize_image)
        return self._parse_candidates(timed_recognize(prepared, timeout=timeout))

    @staticmethod
    def _combine_warnings(*warnings: str | None) -> str | None:
        combined: list[str] = []
        for warning in warnings:
            if warning and warning not in combined:
                combined.append(warning)
        return "；".join(combined) if combined else None

    def recognize_local(
        self, strokes: Sequence[Stroke] | None
    ) -> RecognitionResult:
        started = time.perf_counter()
        candidates, warning = self._local_recognize(strokes)
        log_timing(
            "local_recognize",
            (time.perf_counter() - started) * 1000,
            candidates=len(candidates),
            warned=bool(warning),
        )
        return RecognitionResult(candidates, warning=warning)

    def recognize_single(
        self,
        png: bytes,
        strokes: Sequence[Stroke] | None = None,
    ) -> RecognitionResult:
        local_result = self.recognize_local(strokes)
        local = local_result.candidates
        warning = local_result.warning
        if len(local) == 1:
            return RecognitionResult(local, warning=warning)
        try:
            model = self._model_recognize(png)
        except Exception as exc:
            mapped = exc if isinstance(exc, UserFacingError) else map_exception(exc)
            if local:
                return RecognitionResult(
                    local, warning=self._combine_warnings(warning, mapped.message)
                )
            if mapped is exc:
                raise
            raise mapped from exc
        return RecognitionResult(
            merge_candidates(local, model.candidates),
            warning=warning,
        )

    def recognize_with_model(
        self,
        png: bytes,
        existing_candidates: list[Candidate],
        *,
        timeout: float | None = None,
        warning: str | None = None,
    ) -> RecognitionResult:
        try:
            model = self._model_recognize(png, timeout=timeout)
        except Exception as exc:
            mapped = exc if isinstance(exc, UserFacingError) else map_exception(exc)
            return RecognitionResult(
                list(existing_candidates),
                warning=self._combine_warnings(warning, mapped.message),
            )
        return RecognitionResult(
            merge_candidates(existing_candidates, model.candidates),
            warning=self._combine_warnings(warning, model.warning),
        )

    def segment(self, png: bytes) -> SegmentationResult:
        return self.segmenter(png)

    def lookup_segments(self, segments: list[bytes]) -> list[LookupItem]:
        items: list[LookupItem] = []
        for index, segment in enumerate(segments):
            started = time.perf_counter()
            ok = False
            try:
                prepared = self._prepare(segment, mode="segment", index=index)
                entry = self._parse(self.client.lookup_image(prepared))
                items.append(LookupItem(entry=entry, error=None, source_png=segment))
                ok = True
            except UserFacingError as exc:
                items.append(LookupItem(entry=None, error=exc, source_png=segment))
            except Exception as exc:
                items.append(LookupItem(entry=None, error=map_exception(exc), source_png=segment))
            finally:
                log_timing(
                    "segment_total",
                    (time.perf_counter() - started) * 1000,
                    index=index,
                    ok=ok,
                )
        return items

    def lookup_multi(self, png: bytes) -> list[LookupItem]:
        result = self.segmenter(png)
        if result.excessive or len(result.segments) > self.max_segments:
            raise TooManySegmentsError(result.segments)
        return self.lookup_segments(result.segments)

    def _prepare_hint(self, source_png: bytes) -> bytes:
        try:
            return self._prepare(source_png, mode="hint")
        except Exception:
            return source_png

    def _lookup_model(self, char: str, source_png: bytes | None) -> RareCharEntry:
        try:
            try:
                reply = self.client.lookup_text(char)
            except UnsupportedContentError:
                if source_png is None:
                    raise
                reply = self.client.lookup_with_hint(self._prepare_hint(source_png), char)
            return self._parse(reply)
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc

    def lookup_confirmed(self, char: str, source_png: bytes | None = None) -> LookupItem:
        warning: str | None = None
        try:
            row = self.local_lookup(char)
        except LocalCacheUnavailable as exc:
            warning = str(exc) or "本地生词本不可用"
            row = None
        if row:
            return LookupItem(
                entry=None,
                error=None,
                source_png=source_png,
                source="local",
                row=row,
                confirmed_char=char,
                warning=warning,
            )
        try:
            entry = self._lookup_model(char, source_png)
        except UserFacingError as exc:
            return LookupItem(
                entry=None,
                error=exc,
                source_png=source_png,
                source="model",
                confirmed_char=char,
                warning=warning,
            )
        return LookupItem(
            entry=entry.with_char(char),
            error=None,
            source_png=source_png,
            source="model",
            confirmed_char=char,
            warning=warning,
        )

    def relookup(self, char: str, source_png: bytes | None = None) -> RareCharEntry:
        try:
            entry = self._parse(self.client.lookup_text(char))
        except UnsupportedContentError:
            if source_png is None:
                raise
            entry = self._parse(
                self.client.lookup_with_hint(
                    self._prepare(source_png, mode="hint"), char
                )
            )
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc
        return entry.with_char(char)



