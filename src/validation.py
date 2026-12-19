"""Hand-written request validation for POST /analyse (docs/05 §4, rules V1–V9)."""

import base64
import binascii
import json
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from config import DEFAULT_DELAY_H, FUTURE_LIMIT_S, MAX_BODY_BYTES, MAX_DELAY_H, PAST_TOLERANCE_S
from errors import AppError, bad_input

ALLOWED_KEYS = ("mode", "corridor_id", "scenario_id", "max_delay_hours", "planned_start_utc")
MODES = ("live", "replay")
MAX_TIMESTAMP_CHARS = 64
_EXPLICIT_OFFSET_RE = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")

type Mode = Literal["live", "replay"]


@dataclass(frozen=True, slots=True)
class AnalyseRequest:
    mode: Mode
    corridor_id: str | None
    scenario_id: str | None
    max_delay_hours: int
    baseline_s: float | None


class _DuplicateKey(ValueError):
    pass


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey(key)
        out[key] = value
    return out


def _reject_constant(_name: str) -> None:
    raise ValueError("non-finite number")


def _header(headers: object, name: str) -> str | None:
    if not isinstance(headers, Mapping):
        return None
    for key, value in headers.items():
        if isinstance(key, str) and key.lower() == name and isinstance(value, str):
            return value
    return None


def _body_bytes(event: Mapping[str, Any]) -> bytes:
    raw = event.get("body")
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise bad_input("body", "must be text")
    if event.get("isBase64Encoded") is True:
        if len(raw) > (MAX_BODY_BYTES * 4) // 3 + 4:
            raise bad_input("body", "is too large")
        try:
            data = base64.b64decode(raw, validate=True)
        except binascii.Error, ValueError:
            raise bad_input("body", "is not valid base64") from None
    else:
        if len(raw) > MAX_BODY_BYTES:
            raise bad_input("body", "is too large")
        try:
            data = raw.encode("utf-8")
        except UnicodeEncodeError:
            raise bad_input("body", "is not UTF-8") from None
    if len(data) > MAX_BODY_BYTES:
        raise bad_input("body", "is too large")
    return data


def _parse_json(data: bytes) -> dict[str, Any]:
    try:
        text = data.decode("utf-8")
        obj = json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant)
    except _DuplicateKey:
        raise bad_input("body", "has a duplicate key") from None
    except UnicodeDecodeError, ValueError, RecursionError:
        raise bad_input("body", "is not valid JSON") from None
    if not isinstance(obj, dict):
        raise bad_input("body", "must be a JSON object")
    return obj


def _parse_start(value: object, now_s: float, mode: str) -> float:
    field = "planned_start_utc"
    if not isinstance(value, str) or len(value) > MAX_TIMESTAMP_CHARS:
        raise bad_input(field, "must be an ISO 8601 string", mode)
    if not _EXPLICIT_OFFSET_RE.search(value):
        raise bad_input(field, "needs an explicit offset (Z or +HH:MM)", mode)
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise bad_input(field, "is not ISO 8601", mode) from None
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise bad_input(field, "needs an explicit offset (Z or +HH:MM)", mode)
    t_s = dt.timestamp()
    if t_s < now_s - PAST_TOLERANCE_S:
        raise bad_input(field, "is in the past", mode)
    if t_s > now_s + FUTURE_LIMIT_S:
        raise bad_input(field, "is more than 12 hours ahead", mode)
    # The baseline is kept to whole seconds so every displayed time is exact.
    return float(int(t_s))


def parse_request(
    event: Mapping[str, Any],
    now_s: float,
    corridor_ids: Collection[str],
    scenario_ids: Collection[str],
) -> AnalyseRequest:
    """Validate a payload-2.0 event. Raises AppError(BAD_INPUT) naming the offending field."""
    data = _body_bytes(event)
    content_type = _header(event.get("headers"), "content-type")
    if content_type is None or not content_type.lower().startswith("application/json"):
        raise bad_input("content-type", "must be application/json")
    obj = _parse_json(data)

    for key in obj:
        if key not in ALLOWED_KEYS:
            raise bad_input(key, "is not a known field")

    mode = obj.get("mode")
    if not isinstance(mode, str) or mode not in MODES:
        raise bad_input("mode", "must be 'live' or 'replay'")

    if mode == "live":
        if "corridor_id" not in obj:
            raise bad_input("corridor_id", "is required for live mode", mode)
        if "scenario_id" in obj:
            raise bad_input("scenario_id", "is not allowed in live mode", mode)
    else:
        if "scenario_id" not in obj:
            raise bad_input("scenario_id", "is required for replay mode", mode)
        for key in ("corridor_id", "planned_start_utc"):
            if key in obj:
                raise bad_input(key, "is not allowed in replay mode", mode)

    corridor_id = obj.get("corridor_id")
    scenario_id = obj.get("scenario_id")
    if mode == "live" and not (isinstance(corridor_id, str) and corridor_id in corridor_ids):
        raise bad_input("corridor_id", "is not an available corridor", mode)
    if mode == "replay" and not (isinstance(scenario_id, str) and scenario_id in scenario_ids):
        raise bad_input("scenario_id", "is not an available scenario", mode)

    delay = obj.get("max_delay_hours", DEFAULT_DELAY_H)
    if type(delay) is not int or not 0 <= delay <= MAX_DELAY_H:
        raise bad_input("max_delay_hours", "must be a whole number from 0 to 6", mode)

    baseline_s = None
    if "planned_start_utc" in obj:
        baseline_s = _parse_start(obj["planned_start_utc"], now_s, mode)

    return AnalyseRequest(
        mode=mode,
        corridor_id=corridor_id if mode == "live" else None,
        scenario_id=scenario_id if mode == "replay" else None,
        max_delay_hours=delay,
        baseline_s=baseline_s,
    )


__all__ = ["AnalyseRequest", "AppError", "parse_request"]
