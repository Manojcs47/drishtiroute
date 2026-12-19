"""Load and validate allowlisted replay scenarios (docs/04 §8.1).

Fixtures are authored data. They carry no expected results; the oracle values live in tests.
"""

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any, Literal

from core.exposure import MAX_DELAY_H, weather_window
from core.models import Bin, NormalizedRoute, RawLeg
from core.route import RouteInvalid, normalize_route, sample_route
from core.timeseries import HourlySeries, SeriesInvalid

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
SCENARIO_ALLOWLIST = frozenset({"morning_fog_v1", "archived_fog_2025_12_30"})
SCHEMA_VERSION = 1
SOURCES = frozenset({"synthetic", "archived_model"})
ARCHIVED_MODEL = "ecmwf_ifs"
HOUR_S = 3600

type ScenarioSource = Literal["synthetic", "archived_model"]


class ScenarioInvalid(ValueError):
    """A fixture failed schema validation."""


class UnknownScenario(LookupError):
    """The scenario id is not on the allowlist."""


@dataclass(frozen=True, slots=True)
class Attribution:
    text: str
    url: str


@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: str
    source: ScenarioSource
    label: str
    description: str
    baseline_s: int
    route_label: str
    route: NormalizedRoute
    bins: tuple[Bin, ...]
    series: tuple[HourlySeries, ...]
    weather_model: str | None
    retrieved_utc: str | None
    archive_api: str | None
    notes: tuple[str, ...]
    attribution: tuple[Attribution, ...]


def _require(cond: bool, message: str) -> None:
    if not cond:
        raise ScenarioInvalid(message)


def _nonempty_str(x: object) -> bool:
    return isinstance(x, str) and x.strip() != ""


def _optional_str(x: object) -> bool:
    return x is None or _nonempty_str(x)


def _utc_epoch(text: object, field: str) -> int:
    _require(isinstance(text, str) and text.endswith("Z"), f"{field} must be ISO 8601 with Z")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ScenarioInvalid(f"{field} is not ISO 8601") from exc
    _require(dt.utcoffset() is not None and dt.utcoffset().total_seconds() == 0, f"{field} not UTC")
    seconds = dt.astimezone(UTC).timestamp()
    _require(seconds == math.floor(seconds), f"{field} must be whole seconds")
    return int(seconds)


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _parse_legs(legs: object) -> list[RawLeg]:
    _require(isinstance(legs, list) and len(legs) > 0, "route.legs must be a non-empty list")
    out = []
    for leg in legs:
        _require(isinstance(leg, dict), "each leg must be an object")
        coords = leg.get("coordinates")
        _require(isinstance(coords, list), "leg.coordinates must be a list")
        for p in coords:
            _require(
                isinstance(p, list) and len(p) == 2 and all(_is_number(c) for c in p),
                "coordinates must be [lon, lat] numbers",
            )
        distance_m, duration_s = leg.get("distance_m"), leg.get("duration_s")
        _require(_is_number(distance_m) and _is_number(duration_s), "leg totals must be numbers")
        out.append(
            RawLeg("Vehicle", "Car", tuple((p[0], p[1]) for p in coords), distance_m, duration_s)
        )
    return out


def parse_scenario(data: Any, scenario_id: str) -> Scenario:
    _require(isinstance(data, dict), "fixture must be an object")
    version = data.get("schema_version")
    _require(type(version) is int and version == SCHEMA_VERSION, "unsupported schema_version")
    _require(data.get("scenario_id") == scenario_id, "scenario_id does not match")
    _require(scenario_id in SCENARIO_ALLOWLIST, "scenario_id is not allowlisted")
    source = data.get("source")
    _require(source in SOURCES, "unknown source")
    for key in ("label", "description"):
        _require(_nonempty_str(data.get(key)), f"{key} is required")
    baseline_s = _utc_epoch(data.get("baseline_departure_utc"), "baseline_departure_utc")

    route_obj = data.get("route")
    _require(isinstance(route_obj, dict), "route must be an object")
    _require(_nonempty_str(route_obj.get("label")), "route.label is required")
    try:
        route = normalize_route(_parse_legs(route_obj.get("legs")), source="synthetic")
    except RouteInvalid as exc:
        raise ScenarioInvalid(f"route is invalid: {exc.reason}") from exc
    bins = sample_route(route)

    weather = data.get("weather")
    _require(isinstance(weather, dict), "weather must be an object")
    times_raw = weather.get("times_utc")
    _require(isinstance(times_raw, list) and len(times_raw) >= 2, "weather.times_utc too short")
    times = [_utc_epoch(t, "weather.times_utc") for t in times_raw]
    _require(
        all(b - a == HOUR_S for a, b in zip(times, times[1:], strict=False)),
        "weather.times_utc must be hourly and strictly increasing",
    )
    start_s, end_s = weather_window(baseline_s, MAX_DELAY_H, route.duration_s)
    _require(times[0] <= start_s and times[-1] >= end_s, "weather does not cover the window")

    rows = weather.get("visibility_m")
    _require(isinstance(rows, list), "weather.visibility_m must be a list")
    _require(len(rows) == len(bins), "visibility series count must equal the bin count")
    series = []
    for row in rows:
        _require(isinstance(row, list) and len(row) == len(times), "series length mismatch")
        try:
            series.append(HourlySeries.from_samples(times, row))
        except SeriesInvalid as exc:
            raise ScenarioInvalid(f"invalid visibility series: {exc}") from exc

    model = weather.get("model")
    retrieved = weather.get("retrieved_utc")
    archive_api = weather.get("archive_api")
    for name, value in (
        ("model", model),
        ("retrieved_utc", retrieved),
        ("archive_api", archive_api),
    ):
        _require(_optional_str(value), f"weather.{name} must be a string or null")
    if source == "synthetic":
        _require(model is None, "synthetic fixtures must not name a weather model")
    else:
        _require(model == ARCHIVED_MODEL, "archived fixtures must use ecmwf_ifs")
        _require(retrieved is not None and archive_api is not None, "archived provenance missing")
        _utc_epoch(retrieved, "weather.retrieved_utc")

    notes = data.get("notes")
    _require(isinstance(notes, list) and all(_nonempty_str(n) for n in notes), "notes invalid")
    attribution_raw = data.get("attribution")
    _require(isinstance(attribution_raw, list), "attribution must be a list")
    attribution = []
    for a in attribution_raw:
        _require(
            isinstance(a, dict) and _nonempty_str(a.get("text")) and _nonempty_str(a.get("url")),
            "attribution entries need text and url",
        )
        _require(a["url"].startswith("https://"), "attribution url must be https")
        attribution.append(Attribution(a["text"], a["url"]))
    if source == "archived_model":
        _require(len(attribution) > 0, "archived fixtures require attribution")

    return Scenario(
        scenario_id=scenario_id,
        source=source,
        label=data["label"],
        description=data["description"],
        baseline_s=baseline_s,
        route_label=route_obj["label"],
        route=route,
        bins=bins,
        series=tuple(series),
        weather_model=model,
        retrieved_utc=retrieved,
        archive_api=archive_api,
        notes=tuple(notes),
        attribution=tuple(attribution),
    )


def _reject_constant(name: str) -> None:
    raise ScenarioInvalid(f"non-standard JSON constant {name}")


@cache
def load_scenario(scenario_id: str) -> Scenario:
    if scenario_id not in SCENARIO_ALLOWLIST:
        raise UnknownScenario(scenario_id)
    text = (FIXTURE_DIR / f"{scenario_id}.json").read_text(encoding="utf-8")
    return parse_scenario(json.loads(text, parse_constant=_reject_constant), scenario_id)
