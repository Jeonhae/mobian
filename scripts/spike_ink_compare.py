"""Compare whole-canvas Windows Ink recognition with the app's segmentation.

This is a temporary spike script. It does not modify production behavior.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any

from mobian.infra.image_renderer import segment_strokes
from mobian.infra.windows_ink import WindowsInkRecognizer


def _candidates(candidates: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "char": candidate.char,
            "confidence": candidate.confidence,
            "source": candidate.source,
        }
        for candidate in candidates
    ]


def _current_path(
    recognizer: WindowsInkRecognizer,
    sample: dict[str, Any],
) -> dict[str, Any]:
    strokes = sample["strokes"]
    size = tuple(sample["canvas_size"])
    try:
        segmented = segment_strokes(strokes, size)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "groups": []}

    groups = []
    for segment in segmented.segments:
        try:
            candidates = recognizer.recognize(segment.strokes)
            error = None
        except Exception as exc:
            candidates = []
            error = f"{type(exc).__name__}: {exc}"
        groups.append(
            {
                "stroke_count": len(segment.strokes),
                "candidates": _candidates(candidates),
                "source_png_size": len(segment.png),
                "error": error,
            }
        )
    return {
        "group_count": len(segmented.segments),
        "excessive": segmented.excessive,
        "groups": groups,
    }


def _whole_path(
    recognizer: WindowsInkRecognizer,
    sample: dict[str, Any],
) -> dict[str, Any]:
    from winrt.windows.foundation import Point
    from winrt.windows.foundation.numerics import Matrix3x2
    from winrt.windows.ui.input.inking import (
        InkPoint,
        InkRecognitionTarget,
        InkStrokeBuilder,
        InkStrokeContainer,
    )

    container = InkStrokeContainer()
    builder = InkStrokeBuilder()
    transform = Matrix3x2(1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    index_by_id: dict[Any, int] = {}
    skipped: list[int] = []
    for index, stroke in enumerate(sample["strokes"]):
        points = [
            InkPoint(Point(float(x), float(y)), min(1.0, max(0.0, float(pressure))))
            for x, y, pressure in stroke
        ]
        if len(points) < 2:
            skipped.append(index)
            continue
        ink_stroke = builder.create_stroke_from_ink_points(points, transform)
        container.add_stroke(ink_stroke)
        index_by_id[ink_stroke.id] = index

    all_ink_strokes = list(container.get_strokes())
    if not all_ink_strokes:
        return {"error": "no Ink strokes built", "results": [], "skipped": skipped}

    async def _recognize() -> Any:
        return await recognizer._container.recognize_async(
            container, InkRecognitionTarget.ALL
        )

    try:
        raw_results = asyncio.run(_recognize())
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "results": [],
            "skipped": skipped,
        }

    results = []
    covered: list[int] = []
    for result in raw_results:
        result_strokes = list(result.get_strokes())
        indices = []
        for stroke in result_strokes:
            index = index_by_id.get(stroke.id)
            if index is not None:
                indices.append(index)
        covered.extend(indices)
        rect = result.bounding_rect
        results.append(
            {
                "text_candidates": [str(text) for text in result.get_text_candidates()],
                "stroke_count": len(result_strokes),
                "stroke_indices": indices,
                "bounding_rect": {
                    "x": rect.x,
                    "y": rect.y,
                    "width": rect.width,
                    "height": rect.height,
                }
                if rect is not None
                else None,
            }
        )
    duplicates = sorted(
        index for index in set(covered) if covered.count(index) > 1
    )
    return {
        "result_count": len(results),
        "results": results,
        "skipped_strokes": skipped,
        "covered_stroke_indices": sorted(set(covered)),
        "duplicate_stroke_indices": duplicates,
        "all_strokes_covered": (
            len(set(covered)) == len(sample["strokes"]) - len(skipped)
        ),
    }


def _recognizer_names(recognizer: WindowsInkRecognizer) -> list[str]:
    try:
        return [str(r.name) for r in recognizer._container.get_recognizers()]
    except Exception:
        return []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(tempfile.gettempdir()) / "mobian-ink-spike" / "comparison.json",
    )
    args = parser.parse_args()

    samples = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if not isinstance(samples, list):
        raise SystemExit("input must be a list of samples")

    try:
        recognizer = WindowsInkRecognizer()
    except Exception as exc:
        print(f"Windows Ink unavailable: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    report = {
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "recognizers": _recognizer_names(recognizer),
        },
        "samples": [],
    }
    for sample in samples:
        report["samples"].append(
            {
                "sample_id": sample.get("sample_id"),
                "intended_text": sample.get("intended_text"),
                "stroke_count": len(sample.get("strokes", [])),
                "canvas_size": sample.get("canvas_size"),
                "current": _current_path(recognizer, sample),
                "whole_ink": _whole_path(recognizer, sample),
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for sample in report["samples"]:
        current = sample["current"]
        whole = sample["whole_ink"]
        print(
            f"{sample['intended_text']}: "
            f"groups={current.get('group_count', 'ERR')} "
            f"results={whole.get('result_count', 'ERR')} "
            f"text={whole.get('results', [{}])[0].get('text_candidates', []) if whole.get('results') else []}"
        )
    print(f"report: {args.output}")


if __name__ == "__main__":
    main()
