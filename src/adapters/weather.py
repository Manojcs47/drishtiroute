"""Open-Meteo forecast adapter (docs/04 §6.2). Strict parsing, one batched request.

Provider responses are held in memory only: never logged, stored or written to disk.
"""

import http.client
import json
import math
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

from core.models import LonLat
from core.route import haversine_m
from core.timeseries import HourlySeries, SeriesInvalid
from errors import AppError
from runtime import Deadline, RequestStats

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
META_URL_TEMPLATE = "https://api.open-meteo.com/data/{model}/static/meta.json"
META_TIMEOUT_S = 2.0
META_MIN_REMAINING_S = 3.0  # docs/04 §6.4: skipped if < 3 s remain
# Plausible model-run bounds (2000-01-01 .. 2100-01-01 UTC); anything else is treated as missing.
META_MIN_RUN_S = 946_684_800
META_MAX_RUN_S = 4_102_444_800
USER_AGENT = "DrishtiRoute/1.0 (hackathon prototype)"
MAX_RESPONSE_BYTES = 1_000_000
ATTEMPT_TIMEOUT_S = 5.0
TIMEOUT_MARGIN_S = 1.0
RETRY_MIN_REMAINING_S = 6.0
MAX_ATTEMPTS = 2
_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
_MODEL_RE = re.compile(r"^[a-z0-9_]{1,40}$")
_NON_FINITE = object()  # sentinel for NaN / Infinity literals

type Opener = Callable[[urllib.request.Request, float], Any]


@dataclass(frozen=True, slots=True)
class WeatherSnapshot:
    series: tuple[HourlySeries, ...]
    grid_offset_km: tuple[float, ...]
    model: str


def _hour(epoch_s: int) -> str:
    return datetime.fromtimestamp(epoch_s, UTC).strftime("%Y-%m-%dT%H:%M")


def build_url(points: Sequence[LonLat], start_s: int, end_s: int, model: str) -> str:
    params = [
        ("latitude", ",".join(f"{lat:.4f}" for _, lat in points)),
        ("longitude", ",".join(f"{lon:.4f}" for lon, _ in points)),
        ("hourly", "visibility"),
        ("models", model),
        ("timezone", "GMT"),
        ("start_hour", _hour(start_s)),
        ("end_hour", _hour(end_s)),
    ]
    return f"{FORECAST_URL}?{urlencode(params, safe=',:')}"


def _schema(reason: str) -> AppError:
    return AppError("UPSTREAM_SCHEMA", log_reason=f"weather_schema:{reason}")


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _value(v: object) -> float | None:
    if v is None or v is _NON_FINITE:
        return None
    if not _is_number(v):
        raise _schema("value_type")
    if not math.isfinite(v) or v < 0:
        return None
    return float(v)


def _time_s(text: object) -> int:
    if not isinstance(text, str) or not _TIME_RE.match(text):
        raise _schema("time_format")
    try:
        dt = datetime.strptime(text, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)
    except ValueError as exc:
        raise _schema("time_format") from exc
    return int(dt.timestamp())


def _parse_element(el: object, index: int, point: LonLat) -> tuple[HourlySeries, float]:
    if not isinstance(el, dict):
        raise _schema("element_type")
    if "location_id" in el:
        lid = el["location_id"]
        if not isinstance(lid, int) or isinstance(lid, bool) or lid != index:
            raise _schema("location_id")
    offset = el.get("utc_offset_seconds")
    if not isinstance(offset, int) or isinstance(offset, bool) or offset != 0:
        raise _schema("utc_offset")
    units = el.get("hourly_units")
    if not isinstance(units, dict) or units.get("visibility") != "m":
        raise _schema("units")
    hourly = el.get("hourly")
    if not isinstance(hourly, dict):
        raise _schema("hourly")
    times, values = hourly.get("time"), hourly.get("visibility")
    if not isinstance(times, list) or not isinstance(values, list) or len(times) != len(values):
        raise _schema("hourly_lists")
    try:
        series = HourlySeries.from_samples([_time_s(t) for t in times], [_value(v) for v in values])
    except SeriesInvalid as exc:
        raise _schema("series") from exc
    lat, lon = el.get("latitude"), el.get("longitude")
    if not (_is_number(lat) and _is_number(lon) and math.isfinite(lat) and math.isfinite(lon)):
        raise _schema("grid_point")
    return series, haversine_m(point, (float(lon), float(lat))) / 1000


def parse_response(
    raw: bytes, points: Sequence[LonLat]
) -> tuple[tuple[HourlySeries, ...], tuple[float, ...]]:
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=lambda _name: _NON_FINITE)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise _schema("json") from exc
    if isinstance(data, dict) and len(points) == 1:
        elements = [data]
    elif isinstance(data, list):
        elements = data
    else:
        raise _schema("shape")
    if len(elements) != len(points) or not elements:
        raise _schema("count")
    parsed = [
        _parse_element(el, i, p) for i, (el, p) in enumerate(zip(elements, points, strict=True))
    ]
    return tuple(s for s, _ in parsed), tuple(o for _, o in parsed)


def _default_opener(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 (fixed https URL)


def _get(opener: Opener, url: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    with opener(request, timeout_s) as resp:
        status = getattr(resp, "status", 200)
        data = resp.read(MAX_RESPONSE_BYTES + 1)
    if status != 200:
        raise _schema("status")
    if len(data) > MAX_RESPONSE_BYTES:
        raise _schema("too_large")
    return data


def fetch_visibility(
    points: Sequence[LonLat],
    start_s: int,
    end_s: int,
    deadline: Deadline,
    stats: RequestStats,
    *,
    model: str = "ecmwf_ifs",
    opener: Opener | None = None,
) -> WeatherSnapshot:
    """One batched forecast request, with at most one retry on 5xx, timeout or network error."""
    opener = opener or _default_opener
    url = build_url(points, start_s, end_s, model)
    for attempt in range(MAX_ATTEMPTS):
        timeout_s = min(ATTEMPT_TIMEOUT_S, deadline.remaining_s() - TIMEOUT_MARGIN_S)
        if timeout_s <= 0:
            raise AppError("TIMEOUT", log_reason="weather_deadline")
        stats.weather_calls += 1
        try:
            raw = _get(opener, url, timeout_s)
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                # The 4xx reason text is not logged: it can echo request coordinates.
                raise AppError(
                    "WEATHER_UNAVAILABLE", log_reason=f"weather_http_{exc.code}"
                ) from None
            reason = f"weather_http_{exc.code}"
        except (OSError, http.client.HTTPException) as exc:
            reason = f"weather_network_{type(exc).__name__}"
        else:
            series, offsets = parse_response(raw, points)
            return WeatherSnapshot(series, offsets, model)

        last = attempt == MAX_ATTEMPTS - 1
        if not last and deadline.remaining_s() >= RETRY_MIN_REMAINING_S:
            stats.retries += 1
            continue
        if deadline.expired():
            raise AppError("TIMEOUT", log_reason=reason)
        raise AppError("WEATHER_UNAVAILABLE", log_reason=reason)
    raise AssertionError("unreachable")  # pragma: no cover


def meta_url(model: str) -> str:
    return META_URL_TEMPLATE.format(model=model)


def fetch_model_run_time(
    deadline: Deadline, *, model: str = "ecmwf_ifs", opener: Opener | None = None
) -> int | None:
    """P1-2 (docs/04 §6.3): the latest model run at fetch time, as UTC epoch seconds, or None.

    Best-effort: one request with a 2 s timeout and no retry, skipped if < 3 s remain, so it
    always ends at least 1 s before the deadline. It never raises, so it can never change an
    analysis result. The endpoint is undocumented; any surprise -> None.
    """
    if not _MODEL_RE.match(model) or deadline.remaining_s() < META_MIN_REMAINING_S:
        return None
    try:
        raw = _get(opener or _default_opener, meta_url(model), META_TIMEOUT_S)
        data = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001 - best-effort by contract (FR-029)
        return None
    value = data.get("last_run_initialisation_time") if isinstance(data, dict) else None
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if not META_MIN_RUN_S <= value <= META_MAX_RUN_S:
        return None
    return value
