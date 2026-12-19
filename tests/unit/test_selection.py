"""T-14: the exact selection rule (TC-019, TC-027 … TC-029 and edge cases)."""

import pytest

from core.exposure import select, tolerance_km
from core.models import CandidateResult


def cand(k, worst, nominal=None, rankable=True):
    nominal = worst if nominal is None else nominal
    return CandidateResult(
        id=f"d+{k}",
        delay_hours=k,
        departure_s=1_768_005_000 + 3600 * k,
        rankable=rankable,
        coverage=1.0 if rankable else 0.5,
        by_scenario={0.8: worst, 1.0: nominal, 1.2: worst} if rankable else {},
        nominal=nominal if rankable else None,
        minimum=min(worst, nominal) if rankable else None,
        worst=worst if rankable else None,
        km_below_500=None,
        km_below_200=None,
        minutes_below_500=None,
        min_visibility_m=None,
        bin_visibility_nominal=(),
        bin_eta_nominal_s=(),
    )


D_EPS_1 = 40_000.0  # 0.02 * 40 km = 0.8, so ε = 1


def cands(ws, nominals=None):
    nominals = nominals or ws
    return [cand(k, w, n) for k, (w, n) in enumerate(zip(ws, nominals, strict=True))]


@pytest.mark.parametrize("d_m,eps", [(40_000, 1.0), (50_000, 1.0), (80_000, 1.6), (230_000, 4.6)])
def test_tolerance(d_m, eps):
    assert tolerance_km(d_m) == pytest.approx(eps, abs=1e-12)


def test_tc027_worst_case_rule_beats_best_nominal():
    s = select(cands([10, 8, 3], [10, 1, 3]), D_EPS_1, 2)
    assert s.selected_id == "d+2"
    assert s.status == "comparison_available"
    assert s.reason_code == "LATER_DEPARTURE_REDUCES_WORST_CASE"
    assert s.improvement_km == 7
    assert s.nominal_improvement_km == 7
    assert s.improvement_percent == pytest.approx(70.0)
    assert s.min_worst_km == 3


def test_tc028_within_tolerance_keeps_baseline():
    s = select(cands([5.0, 4.5]), D_EPS_1, 1)
    assert s.selected_id == "d+0"
    assert s.status == "no_material_benefit"
    assert s.reason_code == "BASELINE_NEAR_BEST"
    assert (s.improvement_km, s.nominal_improvement_km, s.improvement_percent) == (0.0, 0.0, None)
    assert s.tolerance_km == 1.0 and s.min_worst_km == 4.5


def test_tc029_earliest_of_a_tie():
    s = select(cands([5, 3, 3]), D_EPS_1, 2)
    assert s.selected_id == "d+1"


def test_earliest_within_tolerance_not_strict_minimum():
    s = select(cands([9, 3.5, 3.0]), D_EPS_1, 2)
    assert s.selected_id == "d+1"
    assert s.min_worst_km == 3.0
    assert s.improvement_km == 5.5


def test_zero_delay_budget():
    s = select(cands([9]), D_EPS_1, 0)
    assert s.status == "no_material_benefit"
    assert s.reason_code == "ZERO_DELAY_BUDGET"
    assert s.selected_id == "d+0"


def test_tc019_all_zero_burden():
    s = select(cands([0, 0, 0, 0]), D_EPS_1, 3)
    assert s.status == "no_material_benefit"
    assert s.reason_code == "BASELINE_NEAR_BEST"
    assert s.selected_id == "d+0"


def test_any_unrankable_candidate_abstains():
    cs = cands([10, 0, 0])
    cs[2] = cand(2, 0, rankable=False)
    s = select(cs, D_EPS_1, 2)
    assert s.status == "insufficient_data"
    assert s.selected_id is None
    assert s.reason_code == "WEATHER_INCOMPLETE"
    assert s.tolerance_km == 1.0
    assert (s.min_worst_km, s.improvement_km) == (None, None)
    assert (s.nominal_improvement_km, s.improvement_percent) == (None, None)


def test_nominal_improvement_can_be_negative():
    # Worst-case rule picks d+1 even though its nominal is higher than the baseline's.
    s = select(cands([10, 4], [2, 3]), D_EPS_1, 1)
    assert s.selected_id == "d+1"
    assert s.nominal_improvement_km == -1


def test_empty_candidates_rejected():
    with pytest.raises(ValueError):
        select([], D_EPS_1, 0)
