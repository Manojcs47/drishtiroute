"""T-70 / TC-070: replay of the archived fog-night fixture `archived_fog_2025_12_30` (P1-1).

There is no hand oracle for this fixture (docs/04 §8.3). The API output is instead checked
against a brute-force reference evaluator written here from the docs/04 §5 pseudocode. It reads
the fixture JSON directly and shares no code with `src/core` or `src/replay.py`.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest

from handler import handle
from tests.api_schema import validate_success
from tests.integration.support import FakeContext, body_of, event, providers

SCENARIO_ID = "archived_fog_2025_12_30"
FIXTURE = Path(__file__).resolve().parents[2] / "src" / "fixtures" / f"{SCENARIO_ID}.json"
NO_ENV = {}
TOL = 1.5e-3  # the API rounds to 3 decimals


def _run(budget: int, now: float = 1.0) -> dict:
    body = {"mode": "replay", "scenario_id": SCENARIO_ID, "max_delay_hours": budget}
    return body_of(handle(event(body=body), FakeContext(), providers(now=now), environ=NO_ENV))


def _epoch(text: str) -> int:
    return int(datetime.fromisoformat(text).astimezone(UTC).timestamp())


# ---- reference evaluator (independent of src/) -------------------------------------------


def _ref_interp(times: list[int], values: list[float | None], t: float) -> float | None:
    for i, ti in enumerate(times):
        if ti == t:
            return values[i]
    later = [i for i, ti in enumerate(times) if ti > t]
    if not later or later[0] == 0:
        return None
    b = later[0]
    a = b - 1
    if values[a] is None or values[b] is None or times[b] - times[a] > 3600:
        return None
    return values[a] + (values[b] - values[a]) * (t - times[a]) / (times[b] - times[a])


def _ref_penalty(v: float) -> float:
    return min(1.0, max(0.0, (1000.0 - v) / 1000.0))


def reference(budget: int) -> dict:
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    (leg,) = fx["route"]["legs"]  # the archived route is one authored leg
    d_m, t_s = leg["distance_m"], leg["duration_s"]
    n = min(16, max(4, math.ceil(d_m / 20_000)))
    bins = []
    for i in range(n):
        s = d_m * i / n
        e = d_m if i == n - 1 else d_m * (i + 1) / n
        bins.append(
            {"km": (e - s) / 1000, "t_mid": t_s * (s + e) / 2 / d_m, "dur": t_s * (e - s) / d_m}
        )
    times = [_epoch(x) for x in fx["weather"]["times_utc"]]
    rows = fx["weather"]["visibility_m"]
    d0 = _epoch(fx["baseline_departure_utc"])

    cands = []
    for k in range(budget + 1):
        dep = d0 + 3600 * k
        by = {}
        for mult in (0.8, 1.0, 1.2):
            vals = [
                _ref_interp(times, rows[i], dep + mult * b["t_mid"]) for i, b in enumerate(bins)
            ]
            assert all(v is not None for v in vals), "fixture must cover the whole window"
            by[mult] = sum(b["km"] * _ref_penalty(v) for b, v in zip(bins, vals, strict=True))
        nominal_v = [_ref_interp(times, rows[i], dep + b["t_mid"]) for i, b in enumerate(bins)]
        cands.append(
            {
                "id": f"d+{k}",
                "nominal": by[1.0],
                "min": min(by.values()),
                "max": max(by.values()),
                "by": by,
                "vis": nominal_v,
                "km500": sum(b["km"] for b, v in zip(bins, nominal_v, strict=True) if v < 500),
                "km200": sum(b["km"] for b, v in zip(bins, nominal_v, strict=True) if v < 200),
                "min500": sum(b["dur"] for b, v in zip(bins, nominal_v, strict=True) if v < 500)
                / 60,
                "min_vis": min(nominal_v),
            }
        )
    eps = max(1.0, 0.02 * d_m / 1000)
    w_min = min(c["max"] for c in cands)
    sel = next(c for c in cands if c["max"] <= w_min + eps)
    status = "no_material_benefit" if sel is cands[0] else "comparison_available"
    return {
        "n": n,
        "cands": cands,
        "eps": eps,
        "w_min": w_min,
        "selected": sel["id"],
        "status": status,
        "improvement": cands[0]["max"] - sel["max"],
    }


# ---- TC-070 --------------------------------------------------------------------------------


@pytest.mark.parametrize("budget", range(7))
def test_tc070_matches_reference_evaluator(budget):
    b, ref = _run(budget), reference(budget)
    validate_success(b, "replay")
    assert b["route"]["bin_count"] == ref["n"] == 10
    assert b["status"] == ref["status"]
    assert b["selected_candidate_id"] == ref["selected"]
    sel = b["selection"]
    assert sel["tolerance_equivalent_km"] == pytest.approx(ref["eps"], abs=TOL)
    assert sel["min_worst_case_equivalent_km"] == pytest.approx(ref["w_min"], abs=TOL)
    if ref["status"] == "comparison_available":
        assert sel["improvement_equivalent_km"] == pytest.approx(ref["improvement"], abs=TOL)
    assert len(b["candidates"]) == len(ref["cands"]) == budget + 1
    for got, want in zip(b["candidates"], ref["cands"], strict=True):
        assert got["id"] == want["id"] and got["rankable"] and got["coverage"] == 1
        burden = got["burden"]
        assert burden["nominal"] == pytest.approx(want["nominal"], abs=TOL)
        assert burden["min"] == pytest.approx(want["min"], abs=TOL)
        assert burden["max"] == pytest.approx(want["max"], abs=TOL)
        for mult in (0.8, 1.0, 1.2):
            assert burden["by_scenario"][f"{mult:.1f}"] == pytest.approx(want["by"][mult], abs=TOL)
        assert got["km_below_500"] == pytest.approx(want["km500"], abs=TOL)
        assert got["km_below_200"] == pytest.approx(want["km200"], abs=TOL)
        assert got["minutes_below_500"] == pytest.approx(want["min500"], abs=TOL)
        assert got["min_visibility_m"] == pytest.approx(want["min_vis"], abs=TOL)
        for bin_out, v in zip(got["bins"], want["vis"], strict=True):
            assert bin_out["visibility_m"] == pytest.approx(v, abs=TOL)


def test_tc070_labels_provenance_and_attribution():
    b = _run(4)
    pv = b["provenance"]
    assert pv["data_kind"] == "archived_model"
    assert pv["weather_provider"] == "fixture" and pv["route_provider"] == "fixture"
    assert pv["weather_model"] == "ecmwf_ifs"
    assert pv["weather_retrieved_utc"].endswith("Z")
    assert pv["model_run_utc"] is None and pv["route_retrieved_utc"] is None
    assert pv["scenario"]["id"] == SCENARIO_ID
    assert "not observations" in pv["data_label"]
    assert b["route"]["source"] == "synthetic"  # authored route, never Amazon Location output
    assert b["route"]["corridor_id"] is None
    texts = " ".join(a["text"] for a in pv["attribution"])
    urls = {a["url"] for a in pv["attribution"]}
    assert "Open-Meteo" in texts and "CC BY 4.0" in texts
    assert "https://open-meteo.com/" in urls

    codes = [w["code"] for w in b["warnings"]]
    assert "ARCHIVED_DATA" in codes
    assert "SYNTHETIC_DATA" not in codes
    assert {"ADVISORY_ONLY", "APPROXIMATE_TIMING", "COARSE_GRID", "HAZE_NOT_FOG"} <= set(codes)
    assert "RUN_TIME_UNAVAILABLE" not in codes  # that warning is for live runs only


def test_tc070_deterministic():
    a, c = _run(4, now=1.0), _run(4, now=9e8)
    for body in (a, c):
        body.pop("request_id")
        body.pop("generated_utc")
    assert a == c


def test_tc070_wording_rules():
    fx = FIXTURE.read_text(encoding="utf-8").lower()
    for banned in ("safe", "fog detected", "risk"):
        assert banned not in fx, banned
    assert "not observations" in fx
    assert "not amazon location output" in fx
