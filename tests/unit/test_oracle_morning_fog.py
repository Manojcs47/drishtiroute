"""The morning_fog_v1 oracle (docs/04 §5.10). TC-006 (via fixture), TC-020, TC-021, TC-023 … TC-026.

The expected values below were computed by hand in docs/04 §5.10, independently of this code.
They must always pass.
"""

import pytest

from core.exposure import analyse
from replay import load_scenario

BASELINE_S = 1_768_005_000  # 2026-01-10T00:30:00Z (06:00 IST)

# k: (E(0.8), E(1.0), E(1.2))
E_TABLE = {
    0: (72.0, 72.0, 72.0),
    1: (72.0, 72.0, 70.2),
    2: (36.0, 27.0, 19.8),
    3: (0.0, 0.0, 0.0),
    4: (0.0, 0.0, 0.0),
    5: (0.0, 0.0, 0.0),
    6: (0.0, 0.0, 0.0),
}
W_TABLE = {0: 72.0, 1: 72.0, 2: 36.0, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.0}

# k: (km < 500, km < 200, minutes < 500, minimum visibility m)
DIAG_TABLE = {
    0: (80.0, 80.0, 70.0, 100.0),
    1: (80.0, 80.0, 70.0, 100.0),
    2: (20.0, 0.0, 15.0, 362.5),
    3: (0.0, 0.0, 0.0, 1583.33),
    4: (0.0, 0.0, 0.0, 3875.0),
    5: (0.0, 0.0, 0.0, 6583.33),
    6: (0.0, 0.0, 0.0, 8000.0),
}

# B: (status, selected, improvement, nominal improvement, reason)
SELECTION_TABLE = {
    6: ("comparison_available", "d+3", 72.0, 72.0, "LATER_DEPARTURE_REDUCES_WORST_CASE"),
    4: ("comparison_available", "d+3", 72.0, 72.0, "LATER_DEPARTURE_REDUCES_WORST_CASE"),
    2: ("comparison_available", "d+2", 36.0, 45.0, "LATER_DEPARTURE_REDUCES_WORST_CASE"),
    1: ("no_material_benefit", "d+0", 0.0, 0.0, "BASELINE_NEAR_BEST"),
    0: ("no_material_benefit", "d+0", 0.0, 0.0, "ZERO_DELAY_BUDGET"),
}


def run(b):
    sc = load_scenario("morning_fog_v1")
    return analyse(sc.route, sc.bins, sc.series, sc.baseline_s, b)


def test_fixture_route_and_bins():
    sc = load_scenario("morning_fog_v1")
    assert sc.baseline_s == BASELINE_S
    assert sc.route.distance_m == 80_000 and sc.route.duration_s == 4_200
    assert len(sc.bins) == 4
    assert [b.midpoint_offset_s for b in sc.bins] == pytest.approx(
        [600, 1800, 2850, 3750], abs=1e-6
    )
    assert [b.nominal_duration_s for b in sc.bins] == pytest.approx(
        [1200, 1200, 900, 900], abs=1e-6
    )
    assert [b.distance_m for b in sc.bins] == pytest.approx([20_000] * 4, abs=1e-6)
    # One duplicated vertex was removed from leg 0.
    assert len(sc.route.legs[0].coords) == 5


def test_tc020_burden_table():
    a = run(6)
    assert len(a.candidates) == 7
    for c in a.candidates:
        k = c.delay_hours
        assert c.departure_s == BASELINE_S + 3600 * k
        e08, e10, e12 = E_TABLE[k]
        assert c.by_scenario[0.8] == pytest.approx(e08, abs=1e-9)
        assert c.by_scenario[1.0] == pytest.approx(e10, abs=1e-9)
        assert c.by_scenario[1.2] == pytest.approx(e12, abs=1e-9)
        assert c.worst == pytest.approx(W_TABLE[k], abs=1e-9)
        assert c.nominal == pytest.approx(e10, abs=1e-9)
        assert c.minimum == pytest.approx(min(E_TABLE[k]), abs=1e-9)
        assert c.rankable and c.coverage == 1.0


def test_k2_bin_values_match_derivation():
    a = run(6)
    assert a.candidates[2].bin_visibility_nominal == pytest.approx(
        (700.0, 1000.0, 362.5, 587.5), abs=1e-9
    )


def test_tc021_diagnostics():
    a = run(6)
    for c in a.candidates:
        km500, km200, min500, minvis = DIAG_TABLE[c.delay_hours]
        assert c.km_below_500 == pytest.approx(km500, abs=0.01)
        assert c.km_below_200 == pytest.approx(km200, abs=0.01)
        assert c.minutes_below_500 == pytest.approx(min500, abs=0.01)
        assert c.min_visibility_m == pytest.approx(minvis, abs=0.01)


@pytest.mark.parametrize("b", sorted(SELECTION_TABLE))
def test_tc023_to_tc026_selection_by_budget(b):
    status, selected, imp, nominal_imp, reason = SELECTION_TABLE[b]
    s = run(b).selection
    assert s.status == status
    assert s.selected_id == selected
    assert s.reason_code == reason
    assert s.tolerance_km == pytest.approx(1.6, abs=1e-12)
    assert s.improvement_km == pytest.approx(imp, abs=1e-9)
    assert s.nominal_improvement_km == pytest.approx(nominal_imp, abs=1e-9)


def test_b2_improvement_percent_and_min_worst():
    s = run(2).selection
    assert s.min_worst_km == pytest.approx(36.0, abs=1e-9)
    assert s.improvement_percent == pytest.approx(50.0, abs=1e-9)


def test_replay_is_deterministic():
    assert run(4) == run(4)
