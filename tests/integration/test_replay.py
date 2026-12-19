"""T-23: replay through the handler with the network blocked (TC-052, TC-053)."""

import socket

import pytest

from handler import handle
from tests.integration.support import FakeContext, body_of, event, providers

REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1", "max_delay_hours": 4}
NO_ENV = {}  # replay must not need any live configuration


def test_tc052_replay_oracle_values_without_network(monkeypatch):
    attempts = []

    def guard(*args, **kwargs):
        attempts.append(args)
        raise AssertionError("network used during replay")

    monkeypatch.setattr(socket.socket, "connect", guard)
    r = handle(event(body=REPLAY), FakeContext(), providers(), environ=NO_ENV)
    assert attempts == []
    assert r["statusCode"] == 200
    b = body_of(r)
    assert b["mode"] == "replay"
    assert b["status"] == "comparison_available"
    assert b["selected_candidate_id"] == "d+3"
    p = b["provenance"]
    assert p["data_kind"] == "synthetic"
    assert p["data_label"].startswith("Illustrative synthetic corridor")
    assert p["weather_provider"] == "fixture" and p["route_provider"] == "fixture"
    assert p["weather_model"] is None and p["scenario"]["id"] == "morning_fog_v1"
    assert b["route"]["source"] == "synthetic" and b["route"]["corridor_id"] is None
    assert b["route"]["distance_m"] == 80_000 and b["route"]["nominal_duration_s"] == 4_200
    assert [x["grid_offset_km"] for x in b["route"]["bins"]] == [None] * 4
    assert b["baseline_departure_utc"] == "2026-01-10T00:30:00Z"

    expected_max = [72.0, 72.0, 36.0, 0.0, 0.0]
    expected_nominal = [72.0, 72.0, 27.0, 0.0, 0.0]
    assert [c["burden"]["max"] for c in b["candidates"]] == expected_max
    assert [c["burden"]["nominal"] for c in b["candidates"]] == expected_nominal
    d2 = b["candidates"][2]
    assert d2["burden"] == {
        "nominal": 27.0,
        "min": 19.8,
        "max": 36.0,
        "by_scenario": {"0.8": 36.0, "1.0": 27.0, "1.2": 19.8},
    }
    assert (d2["km_below_500"], d2["km_below_200"], d2["minutes_below_500"]) == (20.0, 0.0, 15.0)
    assert d2["min_visibility_m"] == 362.5
    assert [x["eta_utc"] for x in d2["bins"]] == [
        "2026-01-10T02:40:00Z",
        "2026-01-10T03:00:00Z",
        "2026-01-10T03:17:30Z",
        "2026-01-10T03:32:30Z",
    ]
    assert b["candidates"][3]["min_visibility_m"] == 1583.333

    s = b["selection"]
    assert s["reason_code"] == "LATER_DEPARTURE_REDUCES_WORST_CASE"
    assert s["tolerance_equivalent_km"] == 1.6
    assert s["min_worst_case_equivalent_km"] == 0.0
    assert s["improvement_equivalent_km"] == 72.0
    assert s["nominal_improvement_equivalent_km"] == 72.0
    assert s["improvement_percent"] == 100.0
    codes = [w["code"] for w in b["warnings"]]
    assert codes == ["ADVISORY_ONLY", "APPROXIMATE_TIMING", "SYNTHETIC_DATA"]


def test_tc053_replay_is_deterministic():
    a = body_of(handle(event(body=REPLAY), FakeContext("a"), providers(now=1.0), environ=NO_ENV))
    b = body_of(handle(event(body=REPLAY), FakeContext("b"), providers(now=9e8), environ=NO_ENV))
    for body in (a, b):
        body.pop("request_id")
        body.pop("generated_utc")
    assert a == b


@pytest.mark.parametrize(
    "budget,status,selected",
    [
        (6, "comparison_available", "d+3"),
        (2, "comparison_available", "d+2"),
        (1, "no_material_benefit", "d+0"),
        (0, "no_material_benefit", "d+0"),
    ],
)
def test_replay_budget_outcomes_through_api(budget, status, selected):
    body = {**REPLAY, "max_delay_hours": budget}
    b = body_of(handle(event(body=body), FakeContext(), providers(), environ=NO_ENV))
    assert (b["status"], b["selected_candidate_id"]) == (status, selected)
    assert len(b["candidates"]) == budget + 1
