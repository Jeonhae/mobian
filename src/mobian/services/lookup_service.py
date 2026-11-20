from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from mobian.core.errors import UnsupportedContentError, UserFacingError, map_exception
from mobian.core.models import RareCharEntry
from mobian.core.validation import ModelOutputError, parse_entry
from mobian.infra.image_renderer import SegmentationResult, prepare_for_model, segment_png
from mobian.infra.llm_client import LLMClient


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

    def _parse(self, reply: str) -> RareCharEntry:
        try:
            return parse_entry(reply, now=self.now() if self.now else None)
        except ModelOutputError as exc:
            raise UserFacingError(exc.message) from exc

    def lookup_single(self, png: bytes) -> RareCharEntry:
        try:
            return self._parse(self.client.lookup_image(self.prepare(png)))
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc

    def segment(self, png: bytes) -> SegmentationResult:
        return self.segmenter(png)

    def lookup_segments(self, segments: list[bytes]) -> list[LookupItem]:
        items: list[LookupItem] = []
        for segment in segments:
            try:
                prepared = self.prepare(segment)
                entry = self._parse(self.client.lookup_image(prepared))
                items.append(LookupItem(entry=entry, error=None, source_png=segment))
            except UserFacingError as exc:
                items.append(LookupItem(entry=None, error=exc, source_png=segment))
            except Exception as exc:
                items.append(LookupItem(entry=None, error=map_exception(exc), source_png=segment))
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
            entry = self._parse(self.client.lookup_with_hint(self.prepare(source_png), char))
        except UserFacingError:
            raise
        except Exception as exc:
            raise map_exception(exc) from exc
        return entry.with_char(char)

