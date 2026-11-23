import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from mobian.core.errors import UnsupportedContentError, UserFacingError, map_exception
from mobian.core.models import RareCharEntry, RecognitionResult
from mobian.core.validation import ModelOutputError, parse_candidates, parse_entry
from mobian.infra.image_renderer import SegmentationResult, prepare_for_model, segment_png
from mobian.infra.llm_client import LLMClient
from mobian.infra.timing import log_timing


@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None

    def ok(self) -> bool:
        return self.entry is not None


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
    ) -> None:
        self.client = client
        self.now = now
        self.segmenter = segmenter
        self.prepare = prepare
        self.max_segments = max_segments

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

    def recognize_single(self, png: bytes) -> RecognitionResult:
        try:
            prepared = self._prepare(png, mode="recognize")
            return self._parse_candidates(self.client.recognize_image(prepared))
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc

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

