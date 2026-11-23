import json
import re
from datetime import datetime
from typing import Any

from mobian.core.models import Candidate, RareCharEntry, Reading, RecognitionResult


class ModelOutputError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def extract_json_object(text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ModelOutputError("模型没有返回 JSON")
        candidate = text[start : end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ModelOutputError("模型返回的 JSON 无法解析") from exc
    if not isinstance(data, dict):
        raise ModelOutputError("模型返回的 JSON 不是对象")
    return data


def normalize_char(raw: str) -> str:
    char = raw.strip()
    if len(char) != 1:
        raise ModelOutputError("识别结果必须恰好是一个字，请修正后重试")
    return char


def _string_list(value: object, field_name: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        items = value
    else:
        raise ModelOutputError(f"字段 {field_name} 必须是字符串或字符串数组")
    return [item for item in items if item.strip()]


def parse_entry(text: str, *, now: datetime | None = None) -> RareCharEntry:
    return parse_entry_dict(extract_json_object(text), now=now)


def parse_entry_dict(data: dict[str, Any], *, now: datetime | None = None) -> RareCharEntry:
    if "char" not in data:
        raise ModelOutputError("模型返回缺少 char 字段")
    char = normalize_char(str(data["char"]))

    raw_readings = data.get("readings")
    if not isinstance(raw_readings, list) or not raw_readings:
        raise ModelOutputError("模型返回缺少 readings 字段")
    readings: list[Reading] = []
    for item in raw_readings:
        if not isinstance(item, dict):
            raise ModelOutputError("readings 中的项必须是对象")
        raw_pinyin = item.get("pinyin")
        if not isinstance(raw_pinyin, str) or not raw_pinyin.strip():
            raise ModelOutputError("readings 中存在空拼音")
        pinyin = raw_pinyin.strip()
        readings.append(
            Reading(
                pinyin=pinyin,
                homophones=_string_list(item.get("homophones"), "homophones"),
                meanings=_string_list(item.get("meanings"), "meanings"),
            )
        )
    if not any(reading.meanings for reading in readings):
        raise ModelOutputError("模型返回缺少现代义项")

    timestamp = now or datetime.now().astimezone()
    return RareCharEntry(
        char=char,
        readings=readings,
        examples=_string_list(data.get("classical_examples"), "classical_examples"),
        variants=_string_list(data.get("variants"), "variants"),
        proper_name_reading=str(data.get("proper_name_reading", "") or ""),
        updated_at=timestamp.isoformat(timespec="seconds"),
    )


def _clamp_confidence(value: object) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        confidence = float(value)
    elif isinstance(value, str):
        try:
            confidence = float(value)
        except ValueError:
            return 0.0
    else:
        return 0.0
    return min(1.0, max(0.0, confidence))


def parse_candidates(text: str) -> RecognitionResult:
    data = extract_json_object(text)
    raw = data.get("candidates")
    if not isinstance(raw, list):
        raise ModelOutputError("模型返回缺少 candidates 字段")

    seen: set[str] = set()
    candidates: list[Candidate] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            char = normalize_char(str(item.get("char", "")))
        except ModelOutputError:
            continue
        if char in seen:
            continue
        seen.add(char)
        evidence = item.get("evidence")
        candidates.append(
            Candidate(
                char=char,
                confidence=_clamp_confidence(item.get("confidence")),
                evidence=evidence.strip() if isinstance(evidence, str) else "",
            )
        )

    if not candidates:
        raise ModelOutputError("模型没有返回有效的候选字")

    candidates.sort(key=lambda candidate: candidate.confidence, reverse=True)
    return RecognitionResult(candidates=candidates[:3])
