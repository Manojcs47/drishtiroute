"""Candidate departures, three-scenario burden, diagnostics and selection (docs/04 §5.4–5.6).

Pure and deterministic: no I/O, clock, environment or network access. No rounding happens
here; values are rounded only when serialized.
"""

import math
from collections.abc import Sequence

from core.models import Analysis, Bin, CandidateResult, NormalizedRoute, Selection
from core.timeseries import HourlySeries, interpolate

ALGORITHM_VERSION = "1.0"
CUTOFF_M = 1000.0
MULTIPLIERS = (0.8, 1.0, 1.2)
NOMINAL_MULTIPLIER = 1.0
MAX_DELAY_H = 6
HOUR_S = 3600
LOW_VIS_500_M = 500.0
LOW_VIS_200_M = 200.0
TOLERANCE_MIN_KM = 1.0
TOLERANCE_ROUTE_FRACTION = 0.02


def penalty(visibility_m: float) -> float:
    return min(1.0, max(0.0, (CUTOFF_M - visibility_m) / CUTOFF_M))


def _check_budget(max_delay_h: int) -> None:
    if (
        not isinstance(max_delay_h, int)
        or isinstance(max_delay_h, bool)
        or not 0 <= max_delay_h <= MAX_DELAY_H
    ):
        raise ValueError("max_delay_h must be an integer from 0 to 6")


def candidate_departures(d0_s: float, max_delay_h: int) -> tuple[float, ...]:
    _check_budget(max_delay_h)
    return tuple(d0_s + HOUR_S * k for k in range(max_delay_h + 1))


def weather_window(d0_s: float, max_delay_h: int, duration_s: float) -> tuple[int, int]:
    """Inclusive UTC hour window that every candidate and scenario evaluation falls inside."""
    _check_budget(max_delay_h)
    start = math.floor(d0_s / HOUR_S) * HOUR_S
    latest = d0_s + HOUR_S * max_delay_h + max(MULTIPLIERS) * duration_s
    end = math.ceil(latest / HOUR_S) * HOUR_S
    return int(start), int(end)


def _evaluate_one(
    k: int, departure_s: float, bins: Sequence[Bin], series: Sequence[HourlySeries]
) -> CandidateResult:
    n = len(bins)
    by_scenario: dict[float, float | None] = {}
    valid = 0
    nominal_values: tuple[float | None, ...] = ()
    for s in MULTIPLIERS:
        burden_km = 0.0
        ok = True
        values: list[float | None] = []
        for b, w in zip(bins, series, strict=True):
            v = interpolate(w, departure_s + s * b.midpoint_offset_s)
            values.append(v)
            if v is None:
                ok = False
                continue
            valid += 1
            burden_km += (b.distance_m / 1000) * penalty(v)
        by_scenario[s] = burden_km if ok else None
        if s == NOMINAL_MULTIPLIER:
            nominal_values = tuple(values)

    rankable = valid == n * len(MULTIPLIERS)
    scenario_values = [e for e in by_scenario.values() if e is not None]
    nominal = by_scenario[NOMINAL_MULTIPLIER] if rankable else None
    minimum = min(scenario_values) if rankable else None
    worst = max(scenario_values) if rankable else None

    km_500 = km_200 = minutes_500 = min_vis = None
    if all(v is not None for v in nominal_values):
        below_500 = [b for b, v in zip(bins, nominal_values, strict=True) if v < LOW_VIS_500_M]
        below_200 = [b for b, v in zip(bins, nominal_values, strict=True) if v < LOW_VIS_200_M]
        km_500 = sum(b.distance_m for b in below_500) / 1000
        km_200 = sum(b.distance_m for b in below_200) / 1000
        minutes_500 = sum(b.nominal_duration_s for b in below_500) / 60
        min_vis = min(nominal_values)

    return CandidateResult(
        id=f"d+{k}",
        delay_hours=k,
        departure_s=departure_s,
        rankable=rankable,
        coverage=valid / (n * len(MULTIPLIERS)),
        by_scenario=by_scenario,
        nominal=nominal,
        minimum=minimum,
        worst=worst,
        km_below_500=km_500,
        km_below_200=km_200,
        minutes_below_500=minutes_500,
        min_visibility_m=min_vis,
        bin_visibility_nominal=nominal_values,
        bin_eta_nominal_s=tuple(departure_s + b.midpoint_offset_s for b in bins),
    )


def evaluate(
    bins: Sequence[Bin], series: Sequence[HourlySeries], d0_s: float, max_delay_h: int
) -> tuple[CandidateResult, ...]:
    if not bins or len(series) != len(bins):
        raise ValueError("one series is required per bin")
    return tuple(
        _evaluate_one(k, d, bins, series)
        for k, d in enumerate(candidate_departures(d0_s, max_delay_h))
    )


def tolerance_km(distance_m: float) -> float:
    return max(TOLERANCE_MIN_KM, TOLERANCE_ROUTE_FRACTION * distance_m / 1000)


def select(candidates: Sequence[CandidateResult], distance_m: float, max_delay_h: int) -> Selection:
    if not candidates:
        raise ValueError("at least one candidate is required")
    eps = tolerance_km(distance_m)
    if any(not c.rankable for c in candidates):
        return Selection(
            "insufficient_data", None, "WEATHER_INCOMPLETE", eps, None, None, None, None
        )
    w_min = min(c.worst for c in candidates)
    sel = next(c for c in candidates if c.worst <= w_min + eps)
    base = candidates[0]
    if sel is base:
        reason = "ZERO_DELAY_BUDGET" if max_delay_h == 0 else "BASELINE_NEAR_BEST"
        return Selection("no_material_benefit", base.id, reason, eps, w_min, 0.0, 0.0, None)
    improvement = base.worst - sel.worst
    pct = 100 * improvement / base.worst if base.worst > 0 else None
    return Selection(
        "comparison_available",
        sel.id,
        "LATER_DEPARTURE_REDUCES_WORST_CASE",
        eps,
        w_min,
        improvement,
        base.nominal - sel.nominal,
        pct,
    )


def analyse(
    route: NormalizedRoute,
    bins: Sequence[Bin],
    series: Sequence[HourlySeries],
    d0_s: float,
    max_delay_h: int,
) -> Analysis:
    candidates = evaluate(bins, series, d0_s, max_delay_h)
    start_s, end_s = weather_window(d0_s, max_delay_h, route.duration_s)
    return Analysis(
        distance_m=route.distance_m,
        duration_s=route.duration_s,
        baseline_s=d0_s,
        max_delay_hours=max_delay_h,
        window_start_s=start_s,
        window_end_s=end_s,
        bins=tuple(bins),
        candidates=candidates,
        selection=select(candidates, route.distance_m, max_delay_h),
    )
