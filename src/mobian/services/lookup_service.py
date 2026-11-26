import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from mobian.core.dictionary import (
    AuthoritativeDictionary,
    DictionaryEntry,
    merge_dictionary_explanation,
)
from mobian.core.errors import UnsupportedContentError, UserFacingError, map_exception
from mobian.core.models import Candidate, RareCharEntry, RecognitionResult, Stroke
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
    merge_candidates,
)
from mobian.core.validation import ModelOutputError, parse_candidates, parse_entry
from mobian.infra.image_renderer import (
    SegmentationResult,
    StrokeSegmentationResult,
    prepare_for_model,
    segment_png,
    segment_strokes,
)
from mobian.infra.llm_client import LLMClient
from mobian.infra.timing import log_timing
from mobian.infra.windows_ink import LocalHandwritingRecognizer
from mobian.services.notebook_service import LocalCacheUnavailable

AUTO_MODEL_TIMEOUT = 15.0
MANUAL_MODEL_TIMEOUT = 60.0
DICTIONARY_UNAVAILABLE_WARNING = "权威字库不可用，模型解释未校验"
READING_ONLY_WARNING = "字库未提供释义；模型解释未校验"
MULTI_FALLBACK_WARNING = "多字本地识别不可用或失败，已改用模型识别"
MULTI_CANDIDATE_WARNING = "本地识别有多个候选，已采用第一个，可按字重查"

_LOGGER = logging.getLogger("mobian.lookup")


@dataclass
class LookupItem:
    entry: RareCharEntry | None
    error: UserFacingError | None
    source_png: bytes | None
    source: str | None = None
    row: dict[str, str] | None = None
    confirmed_char: str | None = None
    warning: str | None = None
    authoritative: DictionaryEntry | None = None
    explanation: RareCharEntry | None = None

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


class StrokeSegmenter(Protocol):
    def __call__(
        self,
        strokes: Sequence[Stroke],
        size: tuple[int, int],
        *,
        max_segments: int,
    ) -> StrokeSegmentationResult: ...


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
        stroke_segmenter: StrokeSegmenter = segment_strokes,
        auto_model_timeout: float = AUTO_MODEL_TIMEOUT,
        manual_model_timeout: float = MANUAL_MODEL_TIMEOUT,
        dictionary: AuthoritativeDictionary | None = None,
    ) -> None:
        self.client = client
        self.now = now
        self.segmenter = segmenter
        self.prepare = prepare
        self.max_segments = max_segments
        self.local_lookup = local_lookup
        self.local_recognizer = local_recognizer
        self.stroke_segmenter = stroke_segmenter
        self.auto_model_timeout = auto_model_timeout
        self.manual_model_timeout = manual_model_timeout
        self.dictionary = dictionary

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
        return self._parse_candidates(
            self.client.recognize_image(prepared, timeout=timeout)
        )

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
                items.append(
                    LookupItem(
                        entry=entry,
                        error=None,
                        source_png=segment,
                        source="model-unverified",
                    )
                )
                ok = True
            except UserFacingError as exc:
                items.append(
                    LookupItem(
                        entry=None,
                        error=exc,
                        source_png=segment,
                        source="model-unverified",
                    )
                )
            except Exception as exc:
                items.append(
                    LookupItem(
                        entry=None,
                        error=map_exception(exc),
                        source_png=segment,
                        source="model-unverified",
                    )
                )
            finally:
                log_timing(
                    "segment_total",
                    (time.perf_counter() - started) * 1000,
                    index=index,
                    ok=ok,
                )
        return items

    def _lookup_multi_vlm(
        self, png: bytes, warning: str | None = MULTI_FALLBACK_WARNING
    ) -> list[LookupItem]:
        result = self.segmenter(png)
        if result.excessive or len(result.segments) > self.max_segments:
            raise TooManySegmentsError(result.segments)
        items = self.lookup_segments(result.segments)
        for item in items:
            item.source = "model-unverified"
            item.warning = self._combine_warnings(item.warning, warning)
        return items

    def _local_multi(
        self,
        strokes: Sequence[Stroke],
        canvas_size: tuple[int, int],
    ) -> list[LookupItem] | None:
        assert self.local_recognizer is not None
        try:
            result = self.stroke_segmenter(
                strokes, canvas_size, max_segments=self.max_segments
            )
        except Exception as exc:
            _LOGGER.warning("多字本地切分失败，回退模型识别：%s", exc)
            return None
        if result.excessive or len(result.segments) > self.max_segments:
            raise TooManySegmentsError([segment.png for segment in result.segments])
        if not result.segments:
            return None
        picks: list[tuple[str, str | None, bytes]] = []
        for segment in result.segments:
            try:
                candidates = self.local_recognizer.recognize(
                    segment.strokes, max_candidates=3
                )
            except Exception as exc:
                _LOGGER.warning("多字本地识别失败，回退模型识别：%s", exc)
                return None
            if not candidates:
                return None
            candidate_warning = (
                MULTI_CANDIDATE_WARNING if len(candidates) > 1 else None
            )
            picks.append((candidates[0].char, candidate_warning, segment.png))
        items: list[LookupItem] = []
        for char, candidate_warning, source_png in picks:
            item = self.lookup_confirmed(char, source_png)
            item.warning = self._combine_warnings(item.warning, candidate_warning)
            items.append(item)
        return items

    def build_recognition_plan(
        self,
        mode: RecognitionMode,
        png: bytes,
        strokes: Sequence[Stroke] | None,
        canvas_size: tuple[int, int] | None,
    ) -> RecognitionPlan | None:
        if mode == RecognitionMode.SINGLE:
            if self.local_recognizer is None or not strokes:
                return None
            group = RecognitionGroup(tuple(strokes), png)
            return RecognitionPlan(mode, (group,), auto_select=False)
        if self.local_recognizer is None or not strokes or canvas_size is None:
            return None
        try:
            result = self.stroke_segmenter(
                strokes, canvas_size, max_segments=self.max_segments
            )
        except Exception as exc:
            _LOGGER.warning("多字本地切分失败，回退模型识别：%s", exc)
            return None
        if result.excessive or len(result.segments) > self.max_segments:
            raise TooManySegmentsError([segment.png for segment in result.segments])
        if not result.segments:
            return None
        groups = tuple(
            RecognitionGroup(segment.strokes, segment.png)
            for segment in result.segments
        )
        return RecognitionPlan(mode, groups, auto_select=True)

    def recognize_plan(self, plan: RecognitionPlan) -> list[GroupCandidates]:
        results: list[GroupCandidates] = []
        for group in plan.groups:
            result = self.recognize_local(group.strokes)
            results.append(
                GroupCandidates(
                    group=group,
                    candidates=tuple(result.candidates),
                    warning=result.warning,
                )
            )
        return results

    def lookup_multi(
        self,
        png: bytes,
        strokes: Sequence[Stroke] | None = None,
        canvas_size: tuple[int, int] | None = None,
    ) -> list[LookupItem]:
        if self.local_recognizer is None or not strokes or canvas_size is None:
            return self._lookup_multi_vlm(png)
        items = self._local_multi(strokes, canvas_size)
        if items is None:
            return self._lookup_multi_vlm(png)
        return items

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

    def _lookup_authoritative(self, char: str) -> DictionaryEntry | None:
        if self.dictionary is None:
            return None
        entry = self.dictionary.lookup(char)
        if entry is not None:
            log_timing(
                "dictionary_lookup",
                0,
                source=entry.source,
                source_version=entry.source_version,
            )
        return entry

    def _authoritative_lookup(
        self, char: str
    ) -> tuple[DictionaryEntry | None, str | None]:
        try:
            return self._lookup_authoritative(char), None
        except Exception:
            return None, DICTIONARY_UNAVAILABLE_WARNING

    @staticmethod
    def _dictionary_facts(entry: DictionaryEntry) -> str:
        definitions = "；".join(entry.definitions) if entry.has_definitions else "未提供"
        lines = [
            f"读音：{'、'.join(entry.readings)}",
            f"定义：{definitions}",
        ]
        if entry.total_strokes is not None:
            lines.append(f"总笔画：{entry.total_strokes}")
        if entry.radical_stroke:
            lines.append(f"部首笔画：{entry.radical_stroke}")
        return "\n".join(lines)

    def _dictionary_only_entry(self, entry: DictionaryEntry) -> RareCharEntry:
        timestamp = self.now() if self.now else datetime.now().astimezone()
        empty = RareCharEntry(
            char=entry.char,
            readings=[],
            updated_at=timestamp.isoformat(timespec="seconds"),
        )
        merged, _, _ = merge_dictionary_explanation(entry, empty)
        return merged

    def _explain_authoritative(
        self, char: str, entry: DictionaryEntry, source_png: bytes | None = None
    ) -> tuple[RareCharEntry, str | None, bool, RareCharEntry | None]:
        facts = self._dictionary_facts(entry)
        try:
            try:
                reply = self.client.explain_text(char, facts)
            except UnsupportedContentError:
                if source_png is None:
                    raise
                reply = self.client.explain_with_hint(
                    self._prepare_hint(source_png), char, facts
                )
            explanation = self._parse(reply)
            merged, warning, used_model = merge_dictionary_explanation(
                entry, explanation
            )
            return merged, warning, used_model, explanation
        except UserFacingError as exc:
            return self._dictionary_only_entry(entry), exc.message, False, None
        except Exception as exc:
            mapped = map_exception(exc)
            return self._dictionary_only_entry(entry), mapped.message, False, None

    @staticmethod
    def _reading_only_warning(entry: DictionaryEntry) -> str | None:
        if entry.has_definitions:
            return None
        return READING_ONLY_WARNING

    def _dictionary_char_warning(self, entry: DictionaryEntry, char: str) -> str | None:
        if entry.char == char:
            return None
        return f"权威字库字符为 {entry.char}，已保留 {char}"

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
        dictionary_entry, dictionary_warning = self._authoritative_lookup(char)
        warning = self._combine_warnings(warning, dictionary_warning)
        if dictionary_entry is not None:
            entry, merge_warning, used_model, explanation = self._explain_authoritative(
                dictionary_entry.char, dictionary_entry, source_png
            )
            return LookupItem(
                entry=entry.with_char(char),
                error=None,
                source_png=source_png,
                source="authoritative+model" if used_model else "authoritative",
                confirmed_char=char,
                warning=self._combine_warnings(
                    warning,
                    merge_warning,
                    self._dictionary_char_warning(dictionary_entry, char),
                    self._reading_only_warning(dictionary_entry),
                ),
                authoritative=dictionary_entry,
                explanation=explanation,
            )
        try:
            entry = self._lookup_model(char, source_png)
        except UserFacingError as exc:
            return LookupItem(
                entry=None,
                error=exc,
                source_png=source_png,
                source="model-unverified",
                confirmed_char=char,
                warning=warning,
            )
        return LookupItem(
            entry=entry.with_char(char),
            error=None,
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
            warning=warning,
            explanation=entry.with_char(char),
        )

    def relookup_item(
        self, char: str, source_png: bytes | None = None
    ) -> LookupItem:
        dictionary_entry, dictionary_warning = self._authoritative_lookup(char)
        warning = dictionary_warning
        if dictionary_warning:
            _LOGGER.warning("权威字库查询失败，使用未校验模型解释：%s", dictionary_warning)
        if dictionary_entry is not None:
            entry, merge_warning, used_model, explanation = self._explain_authoritative(
                dictionary_entry.char, dictionary_entry, source_png
            )
            if merge_warning:
                _LOGGER.warning("权威字库模型解释失败：%s", merge_warning)
            char_warning = self._dictionary_char_warning(dictionary_entry, char)
            if char_warning:
                _LOGGER.warning("%s", char_warning)
            return LookupItem(
                entry=entry.with_char(char),
                error=None,
                source_png=source_png,
                source="authoritative+model" if used_model else "authoritative",
                confirmed_char=char,
                warning=self._combine_warnings(
                    warning,
                    merge_warning,
                    char_warning,
                    self._reading_only_warning(dictionary_entry),
                ),
                authoritative=dictionary_entry,
                explanation=explanation,
            )
        try:
            entry = self._lookup_model(char, source_png)
        except UserFacingError as exc:
            return LookupItem(
                entry=None,
                error=exc,
                source_png=source_png,
                source="model-unverified",
                confirmed_char=char,
                warning=warning,
            )
        return LookupItem(
            entry=entry.with_char(char),
            error=None,
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
            warning=warning,
            explanation=entry.with_char(char),
        )

    def relookup(self, char: str, source_png: bytes | None = None) -> RareCharEntry:
        dictionary_entry, dictionary_warning = self._authoritative_lookup(char)
        if dictionary_warning:
            _LOGGER.warning("权威字库查询失败，使用未校验模型解释：%s", dictionary_warning)
        if dictionary_entry is not None:
            entry, model_warning, _, _ = self._explain_authoritative(
                dictionary_entry.char, dictionary_entry, source_png
            )
            if model_warning:
                _LOGGER.warning("权威字库模型解释失败：%s", model_warning)
            char_warning = self._dictionary_char_warning(dictionary_entry, char)
            if char_warning:
                _LOGGER.warning("%s", char_warning)
            return entry.with_char(char)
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



