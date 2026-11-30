import asyncio
import logging
import math
from collections.abc import Sequence
from typing import Any, Protocol

from mobian.core.errors import UserFacingError
from mobian.core.models import Candidate, Stroke, TextCandidate
from mobian.core.text import unique_text_candidates

_LOGGER = logging.getLogger("mobian.windows_ink")


class LocalHandwritingRecognizer(Protocol):
    def recognize(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[Candidate]: ...

    def recognize_text(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[TextCandidate]: ...


class LocalRecognizerUnavailable(UserFacingError):
    pass


class LocalRecognitionError(UserFacingError):
    pass


def _candidates_from_texts(
    texts: Sequence[str], max_candidates: int = 3
) -> list[Candidate]:
    chars: list[str] = []
    seen: set[str] = set()
    for text in texts:
        if not isinstance(text, str):
            continue
        char = text.strip()
        if len(char) != 1 or char in seen:
            continue
        seen.add(char)
        chars.append(char)
    if not chars:
        return []
    confidence = 1.0 if len(chars) == 1 else 0.6
    return [
        Candidate(char, confidence, source="local")
        for char in chars[:max_candidates]
    ]


class WindowsInkRecognizer:
    def __init__(self) -> None:
        try:
            from winrt.windows.ui.input.inking import InkRecognizerContainer
        except Exception as exc:
            raise LocalRecognizerUnavailable("Windows Ink 不可用") from exc

        try:
            container = InkRecognizerContainer()
            recognizers = list(container.get_recognizers())
            chinese = next(
                (
                    recognizer
                    for recognizer in recognizers
                    if "中文" in recognizer.name or "Chinese" in recognizer.name
                ),
                None,
            )
            if chinese is None:
                raise LocalRecognizerUnavailable("未安装中文手写识别语言包")
            container.set_default_recognizer(chinese)
        except UserFacingError:
            raise
        except Exception as exc:
            raise LocalRecognizerUnavailable("Windows Ink 初始化失败") from exc

        self._container: Any = container

    def _build_ink_container(self, strokes: Sequence[Stroke]) -> Any | None:
        try:
            from winrt.windows.foundation import Point
            from winrt.windows.foundation.numerics import Matrix3x2
            from winrt.windows.ui.input.inking import (
                InkPoint,
                InkStrokeBuilder,
                InkStrokeContainer,
            )
        except Exception as exc:
            raise LocalRecognizerUnavailable("Windows Ink 不可用") from exc

        container = InkStrokeContainer()
        builder = InkStrokeBuilder()
        transform = Matrix3x2(1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        added = False
        for stroke in strokes:
            points = []
            for x, y, pressure in stroke:
                if not (math.isfinite(x) and math.isfinite(y)):
                    continue
                points.append(
                    InkPoint(
                        Point(float(x), float(y)),
                        min(1.0, max(0.0, float(pressure))),
                    )
                )
            if len(points) < 2:
                continue
            container.add_stroke(
                builder.create_stroke_from_ink_points(points, transform)
            )
            added = True
        return container if added else None

    def recognize(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[Candidate]:
        if not strokes:
            return []
        try:
            from winrt.windows.ui.input.inking import InkRecognitionTarget
        except Exception as exc:
            raise LocalRecognizerUnavailable("Windows Ink 不可用") from exc

        try:
            ink_container = self._build_ink_container(strokes)
            if ink_container is None:
                return []
            results = asyncio.run(
                self._recognize_async(ink_container, InkRecognitionTarget.ALL)
            )
            texts: list[str] = []
            for result in results:
                texts.extend(str(text) for text in result.get_text_candidates())
            return _candidates_from_texts(texts, max_candidates)
        except UserFacingError:
            raise
        except Exception as exc:
            raise LocalRecognitionError("Windows Ink 识别失败") from exc

    def recognize_text(
        self, strokes: Sequence[Stroke], *, max_candidates: int = 3
    ) -> list[TextCandidate]:
        if not strokes:
            return []
        try:
            from winrt.windows.ui.input.inking import InkRecognitionTarget
        except Exception as exc:
            raise LocalRecognizerUnavailable("Windows Ink 不可用") from exc

        try:
            ink_container = self._build_ink_container(strokes)
            if ink_container is None:
                return []
            results = asyncio.run(
                self._recognize_async(ink_container, InkRecognitionTarget.ALL)
            )

            texts: list[str] = []
            if len(results) > 1:
                top_texts: list[str] = []
                for result in results:
                    candidates = [
                        str(text).strip()
                        for text in result.get_text_candidates()
                    ]
                    if candidates:
                        top_texts.append(candidates[0])
                if top_texts:
                    if len(top_texts) != len(results):
                        _LOGGER.debug(
                            "Skipped %d Ink result(s) with no text candidates",
                            len(results) - len(top_texts),
                        )
                    texts = ["".join(top_texts)]
                    _LOGGER.warning(
                        "Joined %d Ink results into one text", len(top_texts)
                    )
            else:
                for result in results:
                    texts.extend(str(text) for text in result.get_text_candidates())

            all_unique = unique_text_candidates(texts, max(len(texts), 1))
            ambiguous = len(results) > 1 or len(all_unique) > 1
            unique = all_unique[:max_candidates] if max_candidates > 0 else []
            confidence = 0.6 if ambiguous else 1.0
            return [
                TextCandidate(text, confidence, source="local")
                for text in unique
            ]
        except UserFacingError:
            raise
        except Exception as exc:
            raise LocalRecognitionError("Windows Ink 识别失败") from exc

    async def _recognize_async(
        self, ink_container: Any, target: Any
    ) -> Any:
        return await self._container.recognize_async(ink_container, target)
