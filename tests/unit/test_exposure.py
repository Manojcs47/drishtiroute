"""T-13: candidates, three-scenario burden, diagnostics and coverage.

TC-016 … TC-019, TC-022, TC-031, TC-077. Full oracle values live in test_oracle_morning_fog.py.
"""

import statistics
import time

import pytest

from core.exposure import (
    MULTIPLIERS,
    analyse,
    candidate_departures,
    evaluate,
    penalty,
    weather_window,
)
from core.models import Bin
from core.route import normalize_route, sample_route
from core.timeseries import HourlySeries
from tests.unit.test_route import morning_fog_route, straight_leg

H = 3600
T0 = 1_768_003_200  # 2026-01-10T00:00:00Z
D0 = T0 + 1800  # 2026-01-10T00:30:00Z (06:00 IST)


def flat_series(value, hours=12, start=T0):
    return HourlySeries.from_samples([start + i * H for i in range(hours)], [value] * hours)


def two_bins():
    # 40 km + 60 km, short offsets so every scenario stays inside one hour.
    return (
        Bin(0, 0.0, 40_000.0, 40_000.0, 77.0, 28.0, 600.0, 1_200.0),
        Bin(1, 40_000.0, 100_000.0, 60_000.0, 77.5, 28.0, 1_800.0, 1_200.0),
    )


# --- TC-016 ---------------------------------------------------------------------


def test_tc016_penalty_values_and_monotone():
    assert penalty(0) == 1.0
    assert penalty(500) == 0.5
    assert penalty(1000) == 0.0
    assert penalty(5000) == 0.0
    grid = [i * 10.0 for i in range(0, 201)]
    values = [penalty(v) for v in grid]
    assert all(a >= b for a, b in zip(values, values[1:], strict=False))
    assert all(0.0 <= p <= 1.0 for p in values)


# --- TC-017 / TC-018 -------------------------------------------------------------


def test_tc017_two_bin_burden():
    res = evaluate(two_bins(), (flat_series(500.0), flat_series(1000.0)), D0, 0)
    c = res[0]
    assert c.rankable
    assert c.nominal == 20.0
    assert c.by_scenario == {0.8: 20.0, 1.0: 20.0, 1.2: 20.0}
    assert c.km_below_500 == 0.0  # 500 is not below 500


def test_tc018_both_bins_at_500():
    c = evaluate(two_bins(), (flat_series(500.0), flat_series(500.0)), D0, 0)[0]
    assert c.nominal == 50.0
    assert c.km_below_500 == 0.0
    assert c.km_below_200 == 0.0
    assert c.minutes_below_500 == 0.0
    assert c.min_visibility_m == 500.0


def test_diagnostics_below_thresholds():
    c = evaluate(two_bins(), (flat_series(150.0), flat_series(400.0)), D0, 0)[0]
    assert c.km_below_500 == 100.0
    assert c.km_below_200 == 40.0
    assert c.minutes_below_500 == 40.0
    assert c.min_visibility_m == 150.0


# --- TC-019 -----------------------------------------------------------------------


def test_tc019_clear_weather_gives_zero_burden_and_baseline():
    route = morning_fog_route()
    bins = sample_route(route)
    series = tuple(flat_series(1500.0) for _ in bins)
    a = analyse(route, bins, series, D0, 6)
    assert all(c.worst == 0.0 and c.nominal == 0.0 and c.minimum == 0.0 for c in a.candidates)
    assert a.selection.status == "no_material_benefit"
    assert a.selection.selected_id == "d+0"
    assert a.selection.reason_code == "BASELINE_NEAR_BEST"
    assert a.selection.improvement_km == 0.0


# --- TC-022 -------------------------------------------------------------------------


def test_tc022_one_null_sample_breaks_one_scenario_of_one_candidate():
    route = morning_fog_route()
    bins = sample_route(route)
    a_vals = [100, 100, 100, 1000, 3000, 6000, 8000, 8000, 8000, 8000]
    b_vals = [100, 100, 100, 100, 1000, 3000, 6000, 8000, 8000, 8000]
    times = [T0 + i * H for i in range(10)]
    bin1_vals = list(a_vals)
    bin1_vals[8] = None  # 08:00Z; only d+6 at 1.2x (07:06Z) interpolates across it
    series = (
        HourlySeries.from_samples(times, a_vals),
        HourlySeries.from_samples(times, bin1_vals),
        HourlySeries.from_samples(times, b_vals),
        HourlySeries.from_samples(times, b_vals),
    )
    a = analyse(route, bins, series, D0, 6)
    broken = a.candidates[6]
    assert broken.rankable is False
    assert broken.coverage == 11 / 12
    assert broken.by_scenario[1.2] is None
    assert broken.by_scenario[1.0] == 0.0 and broken.by_scenario[0.8] == 0.0
    assert broken.nominal is None and broken.worst is None and broken.minimum is None
    # Nominal diagnostics are still returned when the nominal evaluation is complete.
    assert broken.min_visibility_m == 8000.0
    assert all(c.rankable for c in a.candidates[:6])
    assert a.selection.status == "insufficient_data"
    assert a.selection.selected_id is None
    assert a.selection.reason_code == "WEATHER_INCOMPLETE"
    assert a.selection.min_worst_km is None


def test_missing_nominal_value_nulls_diagnostics():
    times = [T0 + i * H for i in range(4)]
    series = (
        HourlySeries.from_samples(times, [None, None, None, None]),
        HourlySeries.from_samples(times, [100.0] * 4),
    )
    c = evaluate(two_bins(), series, D0, 0)[0]
    assert c.coverage == 0.5
    assert c.km_below_500 is None and c.km_below_200 is None
    assert c.minutes_below_500 is None and c.min_visibility_m is None
    assert c.bin_visibility_nominal == (None, 100.0)


# --- TC-031 -------------------------------------------------------------------------


@pytest.mark.parametrize("b", range(0, 7))
def test_tc031_candidate_grid(b):
    deps = candidate_departures(D0, b)
    assert deps == tuple(D0 + k * H for k in range(b + 1))
    assert deps[0] == D0


@pytest.mark.parametrize("b", [-1, 7, 2.0, True, "3"])
def test_delay_budget_must_be_int_0_to_6(b):
    with pytest.raises(ValueError):
        candidate_departures(D0, b)


def test_candidate_ids_and_eta():
    route = morning_fog_route()
    bins = sample_route(route)
    res = evaluate(bins, tuple(flat_series(2000.0) for _ in bins), D0, 2)
    assert [c.id for c in res] == ["d+0", "d+1", "d+2"]
    assert [c.delay_hours for c in res] == [0, 1, 2]
    assert res[1].bin_eta_nominal_s == (D0 + H + 600, D0 + H + 1800, D0 + H + 2850, D0 + H + 3750)


def test_series_count_must_match_bins():
    with pytest.raises(ValueError):
        evaluate(two_bins(), (flat_series(500.0),), D0, 0)


# --- weather window -------------------------------------------------------------------


def test_weather_window_morning_fog():
    # floor(00:30) = 00:00; ceil(00:30 + 6 h + 1.2 * 4200 s = 07:54) = 08:00.
    assert weather_window(D0, 6, 4_200) == (T0, T0 + 8 * H)


def test_weather_window_on_exact_hours():
    assert weather_window(T0, 0, 3_000) == (T0, T0 + H)
    assert weather_window(T0, 1, 3_000) == (T0, T0 + 2 * H)


def test_analysis_records_window_and_inputs():
    route = morning_fog_route()
    bins = sample_route(route)
    a = analyse(route, bins, tuple(flat_series(2000.0) for _ in bins), D0, 4)
    assert (a.window_start_s, a.window_end_s) == weather_window(D0, 4, route.duration_s)
    assert a.max_delay_hours == 4 and a.baseline_s == D0
    assert a.distance_m == 80_000 and a.duration_s == 4_200
    assert len(a.candidates) == 5 and a.bins == bins


def test_multipliers_are_frozen():
    assert MULTIPLIERS == (0.8, 1.0, 1.2)


# --- TC-077 ---------------------------------------------------------------------------


def test_tc077_microbenchmark_7x16x3():
    legs = [straight_leg(76.0, 78.0, 320_000, 18_000, n=200)]
    route = normalize_route(legs, source="synthetic")
    bins = sample_route(route)
    assert len(bins) == 16
    series = tuple(flat_series(600.0, hours=40) for _ in bins)
    samples = []
    for _ in range(100):
        started = time.perf_counter()
        analyse(route, bins, series, D0, 6)
        samples.append(time.perf_counter() - started)
    median_ms = statistics.median(samples) * 1000
    print(f"TC-077 median analyse(7x16x3) = {median_ms:.3f} ms over n=100")
    assert median_ms < 100
