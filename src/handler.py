"""Lambda entry point: routing, deadline, envelopes and the request_summary log line."""

import json
import math
import sys
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from adapters.types import RouteFetch
from adapters.weather import WeatherSnapshot, fetch_model_run_time, fetch_visibility
from config import DEADLINE_S, LAMBDA_RESERVE_S, load_settings
from core.exposure import analyse, weather_window
from core.route import RouteInvalid, normalize_route, sample_route
from corridors import Corridor, load_corridors
from errors import AppError
from replay import SCENARIO_ALLOWLIST, load_scenario
from response import (
    AMAZON_LOCATION_ATTRIBUTION,
    OPEN_METEO_ATTRIBUTION,
    RouteMeta,
    analysis_body,
    common_warnings,
    error_body,
    iso_utc,
)
from runtime import Deadline, RequestStats
from validation import AnalyseRequest, parse_request

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/static/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/static/app.css": ("app.css", "text/css; charset=utf-8"),
}
JSON_TYPE = "application/json; charset=utf-8"
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
BASE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
LIVE_DATA_LABEL = "Live model forecast"

_cold_start = True

type RouteProvider = Callable[[Corridor, str, Deadline, RequestStats], RouteFetch]
type WeatherProvider = Callable[..., WeatherSnapshot]
type ModelRunProvider = Callable[..., int | None]


def _default_route(
    corridor: Corridor, region: str, deadline: Deadline, stats: RequestStats
) -> RouteFetch:
    from adapters.location import calculate_route  # lazy: replay never loads boto3

    return calculate_route(corridor.origin, corridor.destination, region, deadline, stats)


@dataclass(frozen=True, slots=True)
class Providers:
    route: RouteProvider = _default_route
    weather: WeatherProvider = fetch_visibility
    model_run: ModelRunProvider = fetch_model_run_time
    wall_clock: Callable[[], float] = time.time
    monotonic: Callable[[], float] = time.monotonic


DEFAULT_PROVIDERS = Providers()


@cache
def _static_body(name: str) -> str:
    return (WEB_DIR / name).read_text(encoding="utf-8")


def _respond(status: int, body: str, content_type: str) -> dict[str, Any]:
    headers = {"Content-Type": content_type, **BASE_HEADERS}
    if content_type.startswith("text/html"):
        headers["Content-Security-Policy"] = CSP
    return {"statusCode": status, "headers": headers, "body": body, "isBase64Encoded": False}


def _json(status: int, obj: Mapping[str, Any]) -> dict[str, Any]:
    return _respond(status, json.dumps(obj, ensure_ascii=False, allow_nan=False), JSON_TYPE)


def _ms(seconds: float) -> int:
    return int(round(seconds * 1000))


def _budget_s(context: Any) -> float:
    getter = getattr(context, "get_remaining_time_in_millis", None)
    if callable(getter):
        return min(DEADLINE_S, getter() / 1000 - LAMBDA_RESERVE_S)
    return DEADLINE_S


def _log_exception(exc: BaseException) -> None:
    # Type and frame locations only: exception messages and source lines can carry provider
    # text or coordinates, which must never reach the logs.
    frames = " <- ".join(
        f"{Path(fs.filename).name}:{fs.lineno} in {fs.name}"
        for fs in reversed(traceback.extract_tb(exc.__traceback__))
    )
    print(f"ERROR internal_exception type={type(exc).__name__} at {frames}", file=sys.stderr)


def _model_run_s(providers: Providers, deadline: Deadline, model: str) -> int | None:
    """P1-2, best-effort: the model run time never blocks or changes an analysis (FR-029)."""
    try:
        value = providers.model_run(deadline, model=model)
    except Exception:  # noqa: BLE001 - the adapter never raises; this guards injected providers
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _run_live(
    req: AnalyseRequest,
    request_id: str,
    now_s: float,
    providers: Providers,
    deadline: Deadline,
    stats: RequestStats,
    environ: Mapping[str, str] | None,
) -> dict[str, Any]:
    settings = load_settings(environ)
    if not settings.live_enabled:
        raise AppError("LIVE_DISABLED", mode="live")
    corridor = load_corridors()[req.corridor_id]
    mono = providers.monotonic

    if deadline.expired():
        raise AppError("TIMEOUT", log_reason="before_route")
    t = mono()
    fetch = providers.route(corridor, settings.routes_region, deadline, stats)
    stats.t_route_ms = _ms(mono() - t)
    stats.pricing_bucket = fetch.pricing_bucket
    route_retrieved_s = providers.wall_clock()
    if deadline.expired():
        raise AppError("TIMEOUT", log_reason="after_route")
    try:
        route = normalize_route(fetch.legs, source="amazon_location")
    except RouteInvalid as exc:
        code = "UNSUPPORTED_ROUTE" if exc.unsupported else "UPSTREAM_SCHEMA"
        raise AppError(code, log_reason="route_invalid") from None
    bins = sample_route(route)
    stats.bin_count = len(bins)

    d0 = req.baseline_s if req.baseline_s is not None else float(math.floor(now_s))
    start_s, end_s = weather_window(d0, req.max_delay_hours, route.duration_s)
    points = tuple((b.mid_lon, b.mid_lat) for b in bins)
    t = mono()
    snap = providers.weather(points, start_s, end_s, deadline, stats, model=settings.weather_model)
    stats.t_weather_ms = _ms(mono() - t)
    weather_retrieved_s = providers.wall_clock()
    if deadline.expired():
        raise AppError("TIMEOUT", log_reason="after_weather")
    model_run_s = _model_run_s(providers, deadline, snap.model)

    t = mono()
    analysis = analyse(route, bins, snap.series, d0, req.max_delay_hours)
    stats.t_compute_ms = _ms(mono() - t)
    provenance = {
        "data_kind": "live_forecast",
        "data_label": LIVE_DATA_LABEL,
        "weather_provider": "open-meteo",
        "weather_model": snap.model,
        "weather_retrieved_utc": iso_utc(weather_retrieved_s),
        "model_run_utc": iso_utc(model_run_s) if model_run_s is not None else None,
        "route_provider": "amazon_location",
        "route_retrieved_utc": iso_utc(route_retrieved_s),
        "scenario": None,
        "attribution": [OPEN_METEO_ATTRIBUTION, AMAZON_LOCATION_ATTRIBUTION],
    }
    warnings = common_warnings(
        model_forecast=True,
        synthetic=False,
        live=True,
        model_run_known=model_run_s is not None,
        grid_offset_km=snap.grid_offset_km,
        status=analysis.selection.status,
        notice_codes=fetch.notice_codes,
    )
    return analysis_body(
        request_id=request_id,
        mode="live",
        generated_s=providers.wall_clock(),
        analysis=analysis,
        route=RouteMeta(req.corridor_id, corridor.label, "amazon_location", snap.grid_offset_km),
        provenance=provenance,
        warnings=warnings,
    )


def _run_replay(
    req: AnalyseRequest, request_id: str, providers: Providers, stats: RequestStats
) -> dict[str, Any]:
    sc = load_scenario(req.scenario_id)
    stats.bin_count = len(sc.bins)
    t = providers.monotonic()
    analysis = analyse(sc.route, sc.bins, sc.series, sc.baseline_s, req.max_delay_hours)
    stats.t_compute_ms = _ms(providers.monotonic() - t)
    synthetic = sc.source == "synthetic"
    provenance = {
        "data_kind": sc.source,
        "data_label": sc.label,
        "weather_provider": "fixture",
        "weather_model": sc.weather_model,
        "weather_retrieved_utc": sc.retrieved_utc,
        "model_run_utc": None,
        "route_provider": "fixture",
        "route_retrieved_utc": None,
        "scenario": {
            "id": sc.scenario_id,
            "label": sc.label,
            "description": sc.description,
            "notes": list(sc.notes),
        },
        "attribution": [{"text": a.text, "url": a.url} for a in sc.attribution],
    }
    warnings = common_warnings(
        model_forecast=not synthetic,
        synthetic=synthetic,
        live=False,
        archived=sc.source == "archived_model",
        model_run_known=False,
        grid_offset_km=None,
        status=analysis.selection.status,
    )
    return analysis_body(
        request_id=request_id,
        mode="replay",
        generated_s=providers.wall_clock(),
        analysis=analysis,
        route=RouteMeta(None, sc.route_label, "synthetic", None),
        provenance=provenance,
        warnings=warnings,
    )


def handle(
    event: Mapping[str, Any],
    context: Any,
    providers: Providers = DEFAULT_PROVIDERS,
    *,
    budget_s: float | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    global _cold_start
    cold, _cold_start = _cold_start, False
    started = providers.monotonic()
    request_id = str(getattr(context, "aws_request_id", None) or "local")
    stats = RequestStats()
    summary: dict[str, Any] = {"mode": None, "id": None, "max_delay_hours": None}
    status_text = "error"
    error_code = None

    try:
        http = (event.get("requestContext") or {}).get("http") or {}
        method, path = http.get("method"), event.get("rawPath")
        if method == "GET" and path in STATIC_FILES:
            name, content_type = STATIC_FILES[path]
            response = _respond(200, _static_body(name), content_type)
            status_text = "static"
        elif method == "POST" and path == "/analyse":
            deadline = Deadline(
                budget_s if budget_s is not None else _budget_s(context),
                clock=providers.monotonic,
            )
            now_s = providers.wall_clock()
            req = parse_request(event, now_s, load_corridors().keys(), SCENARIO_ALLOWLIST)
            summary.update(
                mode=req.mode,
                id=req.corridor_id or req.scenario_id,
                max_delay_hours=req.max_delay_hours,
            )
            if req.mode == "live":
                body = _run_live(req, request_id, now_s, providers, deadline, stats, environ)
            else:
                body = _run_replay(req, request_id, providers, stats)
            response = _json(200, body)
            status_text = body["status"]
        else:
            raise AppError("NOT_FOUND")
    except AppError as err:
        mode = summary["mode"] or err.mode
        summary["mode"] = mode
        error_code = err.code
        response = _json(err.http_status, error_body(request_id, mode, err))
    except Exception as exc:  # noqa: BLE001 - last-resort boundary, incl. ConfigError
        _log_exception(exc)
        error_code = "INTERNAL"
        err = AppError("INTERNAL")
        response = _json(500, error_body(request_id, summary["mode"], err))

    log_line = {
        "type": "request_summary",
        "request_id": request_id,
        **summary,
        "status": status_text,
        "error_code": error_code,
        "http_status": response["statusCode"],
        "route_calls": stats.route_calls,
        "weather_calls": stats.weather_calls,
        "retries": stats.retries,
        "t_route_ms": stats.t_route_ms,
        "t_weather_ms": stats.t_weather_ms,
        "t_compute_ms": stats.t_compute_ms,
        "t_total_ms": _ms(providers.monotonic() - started),
        "cold_start": cold,
        "bin_count": stats.bin_count,
        "pricing_bucket": stats.pricing_bucket,
    }
    print(json.dumps(log_line, separators=(",", ":")), flush=True)
    return response


def lambda_handler(event: Mapping[str, Any], context: Any) -> dict[str, Any]:
    return handle(event, context)
