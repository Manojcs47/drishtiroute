"""T-12: strict hourly interpolation (TC-010 … TC-015)."""

import pytest

from core.exposure import penalty
from core.timeseries import HourlySeries, SeriesInvalid, interpolate

H = 3600
T0 = 1_768_003_200  # 2026-01-10T00:00:00Z


def series(values, start=T0, step=H):
    return HourlySeries.from_samples([start + i * step for i in range(len(values))], values)


def test_tc010_exact_sample_time_returns_exact_value():
    s = series([200.0, 800.0, 950.0])
    assert interpolate(s, T0 + H) == 800.0
    assert interpolate(s, T0) == 200.0
    assert interpolate(s, T0 + 2 * H) == 950.0


def test_tc011_linear_midpoint():
    s = series([200.0, 800.0])
    assert interpolate(s, T0 + 1800) == 500.0


def test_tc011_float_time():
    s = series([200.0, 800.0])
    assert interpolate(s, T0 + 900.0) == pytest.approx(350.0, abs=1e-12)


def test_tc012_no_extrapolation():
    s = series([200.0, 800.0])
    assert interpolate(s, T0 - 1) is None
    assert interpolate(s, T0 + H + 1) is None


def test_tc013_gap_over_one_hour_returns_none():
    s = HourlySeries.from_samples([T0, T0 + 2 * H], [200.0, 800.0])
    assert interpolate(s, T0 + H) is None
    # Exact sample times are still returned.
    assert interpolate(s, T0 + 2 * H) == 800.0


def test_tc013_null_neighbour_returns_none():
    s = series([200.0, None, 800.0])
    assert interpolate(s, T0 + 1800) is None
    assert interpolate(s, T0 + H + 1800) is None
    assert interpolate(s, T0 + H) is None  # exact missing value


@pytest.mark.parametrize(
    "times",
    [
        [T0 + H, T0],  # unsorted
        [T0, T0, T0 + H],  # duplicate
    ],
)
def test_tc014_unsorted_or_duplicate_times_raise(times):
    with pytest.raises(SeriesInvalid):
        HourlySeries.from_samples(times, [100.0] * len(times))


@pytest.mark.parametrize(
    "times,values",
    [
        ([T0, T0 + H], [100.0]),  # length mismatch
        ([], []),  # empty
        ([T0, T0 + H], [100.0, float("nan")]),
        ([T0, T0 + H], [100.0, float("inf")]),
        ([T0, T0 + H], [100.0, -5.0]),
        ([T0, T0 + H], [100.0, True]),
        ([T0, T0 + H], [100.0, "800"]),
        ([float(T0), T0 + H], [100.0, 800.0]),
        ([True, T0 + H], [100.0, 800.0]),
    ],
)
def test_series_rejects_malformed_samples(times, values):
    with pytest.raises(SeriesInvalid):
        HourlySeries.from_samples(times, values)


def test_integer_values_become_floats():
    s = series([200, 800])
    assert s.values_m == (200.0, 800.0)
    assert all(isinstance(v, float) for v in s.values_m)


def test_tc015_zero_visibility_is_valid_and_full_penalty():
    s = series([0.0, 0.0])
    v = interpolate(s, T0 + 1200)
    assert v == 0.0
    assert penalty(v) == 1.0
