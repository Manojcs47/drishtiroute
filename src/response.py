"""Build API response bodies (docs/05 §5–6). Rounding to 3 decimals happens only here."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from config import ALGORITHM_VERSION, CUTOFF_M, MULTIPLIERS
from core.models import Analysis, CandidateResult
from errors import AppError

SELECTION_RULE = "earliest_within_tolerance_of_min_worst_case"
LARGE_GRID_OFFSET_KM = 10.0
MAX_NOTICE_CODES = 5
_NOTICE_CODE_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")

WARNING_TEXT = {
    "ADVISORY_ONLY": (
        "Planning aid using model forecasts. Not a safety assessment. Follow official advisories."
    ),
    "APPROXIMATE_TIMING": (
        "Timing assumes constant speed within each route leg, ignores traffic and uses one "
        "fixed route."
    ),
    "COARSE_GRID": (
        "Model visibility comes from grid cells about 9 km across, sampled at segment "
        "midpoints; local patches of low visibility can be missed."
    ),
    "HAZE_NOT_FOG": "Low model visibility may reflect haze or smog as well as fog.",
    "RUN_TIME_UNAVAILABLE": "The forecast model's run time is unavailable.",
    "LARGE_GRID_OFFSET": (
        "At least one segment midpoint is more than 10 km from the model grid point used."
    ),
    "SYNTHETIC_DATA": (
        "Illustrative synthetic data: not real weather, not a real road and not Amazon Location "
        "output."
    ),
    "ARCHIVED_DATA": (
        "Archived model output: stitched short-lead forecasts, not observations. The route is "
        "authored, not Amazon Location output."
    ),
    "PARTIAL_COVERAGE": ("Some forecast values were missing, so no departure was recommended."),
    "ROUTE_NOTICE": "The route service returned notices: {codes}.",
}

OPEN_METEO_ATTRIBUTION = {
    "text": "Weather data by Open-Meteo.com (CC BY 4.0); model: ECMWF IFS",
    "url": "https://open-meteo.com/",
}
AMAZON_LOCATION_ATTRIBUTION = {
    "text": "Routing: Amazon Location Service — data attribution",
    "url": "https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html",
}


def iso_utc(epoch_s: float) -> str:
    return datetime.fromtimestamp(int(epoch_s), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_or_none(epoch_s: float | None) -> str | None:
    return None if epoch_s is None else iso_utc(epoch_s)


def r3(x: float | None) -> float | None:
    return None if x is None else round(x, 3)


def warning(code: str, **fmt: str) -> dict[str, str]:
    return {"code": code, "message": WARNING_TEXT[code].format(**fmt)}


def safe_notice_codes(codes: Sequence[str]) -> list[str]:
    return [c for c in codes if isinstance(c, str) and _NOTICE_CODE_RE.match(c)][:MAX_NOTICE_CODES]


@dataclass(frozen=True, slots=True)
class RouteMeta:
    corridor_id: str | None
    label: str
    source: str
    grid_offset_km: tuple[float, ...] | None


def _candidate(c: CandidateResult) -> dict[str, Any]:
    burden = None
    if c.rankable:
        burden = {
            "nominal": r3(c.nominal),
            "min": r3(c.minimum),
            "max": r3(c.worst),
            "by_scenario": {f"{s:.1f}": r3(c.by_scenario[s]) for s in MULTIPLIERS},
        }
    return {
        "id": c.id,
        "delay_hours": c.delay_hours,
        "departure_utc": iso_utc(c.departure_s),
        "rankable": c.rankable,
        "coverage": r3(c.coverage),
        "burden": burden,
        "km_below_500": r3(c.km_below_500),
        "km_below_200": r3(c.km_below_200),
        "minutes_below_500": r3(c.minutes_below_500),
        "min_visibility_m": r3(c.min_visibility_m),
        "bins": [
            {"index": i, "visibility_m": r3(v), "eta_utc": iso_utc(eta)}
            for i, (v, eta) in enumerate(
                zip(c.bin_visibility_nominal, c.bin_eta_nominal_s, strict=True)
            )
        ],
    }


def analysis_body(
    *,
    request_id: str,
    mode: str,
    generated_s: float,
    analysis: Analysis,
    route: RouteMeta,
    provenance: dict[str, Any],
    warnings: list[dict[str, str]],
) -> dict[str, Any]:
    s = analysis.selection
    offsets = route.grid_offset_km
    return {
        "request_id": request_id,
        "mode": mode,
        "status": s.status,
        "algorithm_version": ALGORITHM_VERSION,
        "generated_utc": iso_utc(generated_s),
        "route": {
            "corridor_id": route.corridor_id,
            "label": route.label,
            "source": route.source,
            "distance_m": r3(analysis.distance_m),
            "nominal_duration_s": r3(analysis.duration_s),
            "bin_count": len(analysis.bins),
            "bins": [
                {
                    "index": b.index,
                    "start_m": r3(b.start_m),
                    "end_m": r3(b.end_m),
                    "distance_m": r3(b.distance_m),
                    "midpoint_offset_s": r3(b.midpoint_offset_s),
                    "nominal_duration_s": r3(b.nominal_duration_s),
                    "grid_offset_km": None if offsets is None else r3(offsets[b.index]),
                }
                for b in analysis.bins
            ],
        },
        "provenance": provenance,
        "baseline_departure_utc": iso_utc(analysis.baseline_s),
        "candidates": [_candidate(c) for c in analysis.candidates],
        "selected_candidate_id": s.selected_id,
        "selection": {
            "rule": SELECTION_RULE,
            "reason_code": s.reason_code,
            "tolerance_equivalent_km": r3(s.tolerance_km),
            "min_worst_case_equivalent_km": r3(s.min_worst_km),
            "improvement_equivalent_km": r3(s.improvement_km),
            "nominal_improvement_equivalent_km": r3(s.nominal_improvement_km),
            "improvement_percent": r3(s.improvement_percent),
            "timing_multipliers": list(MULTIPLIERS),
            "penalty_cutoff_m": CUTOFF_M,
        },
        "warnings": warnings,
    }


def common_warnings(
    *,
    model_forecast: bool,
    synthetic: bool,
    live: bool,
    archived: bool = False,
    model_run_known: bool,
    grid_offset_km: Sequence[float] | None,
    status: str,
    notice_codes: Sequence[str] = (),
) -> list[dict[str, str]]:
    out = [warning("ADVISORY_ONLY"), warning("APPROXIMATE_TIMING")]
    if model_forecast:
        out.append(warning("COARSE_GRID"))
        out.append(warning("HAZE_NOT_FOG"))
    if live and not model_run_known:
        out.append(warning("RUN_TIME_UNAVAILABLE"))
    if grid_offset_km and max(grid_offset_km) > LARGE_GRID_OFFSET_KM:
        out.append(warning("LARGE_GRID_OFFSET"))
    if synthetic:
        out.append(warning("SYNTHETIC_DATA"))
    if archived:
        out.append(warning("ARCHIVED_DATA"))
    if status == "insufficient_data":
        out.append(warning("PARTIAL_COVERAGE"))
    codes = safe_notice_codes(notice_codes)
    if codes:
        out.append(warning("ROUTE_NOTICE", codes=", ".join(codes)))
    return out


def error_body(request_id: str, mode: str | None, err: AppError) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "mode": mode,
        "status": "error",
        "algorithm_version": ALGORITHM_VERSION,
        "error": {
            "code": err.code,
            "message": err.message,
            "retryable": err.retryable,
            "field": err.field,
        },
        "warnings": [],
    }
