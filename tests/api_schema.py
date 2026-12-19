"""Type-level validator for POST /analyse responses (docs/05 §5 and §6).

Shared by the default contract tests (stubbed providers) and the opt-in live smoke tests
(real Amazon Location and Open-Meteo, locally and against the deployed URL). Each check
raises AssertionError with the JSON path that failed.
"""

import math
import re
from typing import Any

ISO_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SUCCESS_STATUSES = {"comparison_available", "no_material_benefit", "insufficient_data"}
REASON_CODES = {
    "LATER_DEPARTURE_REDUCES_WORST_CASE",
    "BASELINE_NEAR_BEST",
    "ZERO_DELAY_BUDGET",
    "WEATHER_INCOMPLETE",
}
WARNING_CODES = {
    "ADVISORY_ONLY",
    "APPROXIMATE_TIMING",
    "COARSE_GRID",
    "HAZE_NOT_FOG",
    "RUN_TIME_UNAVAILABLE",
    "LARGE_GRID_OFFSET",
    "SYNTHETIC_DATA",
    "ARCHIVED_DATA",
    "PARTIAL_COVERAGE",
    "ROUTE_NOTICE",
}
ERROR_STATUS = {
    "BAD_INPUT": (400, False),
    "NOT_FOUND": (404, False),
    "INTERNAL": (500, False),
    "UPSTREAM_SCHEMA": (502, False),
    "UNSUPPORTED_ROUTE": (502, False),
    "ROUTE_UNAVAILABLE": (503, True),
    "WEATHER_UNAVAILABLE": (503, True),
    "TIMEOUT": (503, True),
    "LIVE_DISABLED": (503, False),
}
TOP_KEYS = {
    "request_id", "mode", "status", "algorithm_version", "generated_utc", "route", "provenance",
    "baseline_departure_utc", "candidates", "selected_candidate_id", "selection", "warnings",
}
ERROR_KEYS = {"request_id", "mode", "status", "algorithm_version", "error", "warnings"}


def _num(x: Any, path: str, *, nullable: bool = False) -> None:
    if x is None and nullable:
        return
    assert isinstance(x, (int, float)) and not isinstance(x, bool), f"{path}: not a number: {x!r}"
    assert math.isfinite(x), f"{path}: not finite"
    assert abs(x * 1000 - round(x * 1000)) < 1e-6, f"{path}: more than 3 decimals: {x!r}"


def _int(x: Any, path: str) -> None:
    assert isinstance(x, int) and not isinstance(x, bool), f"{path}: not an int: {x!r}"


def _str(x: Any, path: str, *, nullable: bool = False) -> None:
    if x is None and nullable:
        return
    assert isinstance(x, str) and x, f"{path}: not a non-empty string: {x!r}"


def _iso(x: Any, path: str, *, nullable: bool = False) -> None:
    if x is None and nullable:
        return
    assert isinstance(x, str) and ISO_Z.match(x), f"{path}: not ISO 8601 Z: {x!r}"


def _keys(obj: Any, keys: set[str], path: str) -> None:
    assert isinstance(obj, dict), f"{path}: not an object"
    assert set(obj) == keys, f"{path}: keys {sorted(set(obj) ^ keys)} differ"


def validate_success(b: dict[str, Any], mode: str) -> None:
    _keys(b, TOP_KEYS, "$")
    _str(b["request_id"], "request_id")
    assert b["mode"] == mode, "mode: not echoed"
    assert b["status"] in SUCCESS_STATUSES, f"status: {b['status']!r}"
    assert b["algorithm_version"] == "1.0"
    _iso(b["generated_utc"], "generated_utc")
    _iso(b["baseline_departure_utc"], "baseline_departure_utc")

    # route
    r = b["route"]
    _keys(r, {"corridor_id", "label", "source", "distance_m", "nominal_duration_s",
              "bin_count", "bins"}, "route")
    _str(r["label"], "route.label")
    _num(r["distance_m"], "route.distance_m")
    _num(r["nominal_duration_s"], "route.nominal_duration_s")
    _int(r["bin_count"], "route.bin_count")
    n = r["bin_count"]
    assert 4 <= n <= 16, "route.bin_count: outside 4–16"
    assert isinstance(r["bins"], list) and len(r["bins"]) == n, "route.bins: length != bin_count"
    if mode == "live":
        _str(r["corridor_id"], "route.corridor_id")
        assert r["source"] == "amazon_location"
    else:
        assert r["corridor_id"] is None and r["source"] == "synthetic"
    end_prev = 0.0
    for i, x in enumerate(r["bins"]):
        p = f"route.bins[{i}]"
        _keys(x, {"index", "start_m", "end_m", "distance_m", "midpoint_offset_s",
                  "nominal_duration_s", "grid_offset_km"}, p)
        assert x["index"] == i, f"{p}.index"
        for k in ("start_m", "end_m", "distance_m", "midpoint_offset_s", "nominal_duration_s"):
            _num(x[k], f"{p}.{k}")
        _num(x["grid_offset_km"], f"{p}.grid_offset_km", nullable=(mode == "replay"))
        if mode == "live":
            assert x["grid_offset_km"] is not None, f"{p}.grid_offset_km: null in live"
        assert abs(x["start_m"] - end_prev) < 0.01, f"{p}: not contiguous"
        end_prev = x["end_m"]
    assert abs(end_prev - r["distance_m"]) < 0.01, "route.bins: do not reach distance_m"

    # provenance
    pv = b["provenance"]
    _keys(pv, {"data_kind", "data_label", "weather_provider", "weather_model",
               "weather_retrieved_utc", "model_run_utc", "route_provider",
               "route_retrieved_utc", "scenario", "attribution"}, "provenance")
    _str(pv["data_label"], "provenance.data_label")
    _iso(pv["model_run_utc"], "provenance.model_run_utc", nullable=True)
    assert isinstance(pv["attribution"], list)
    for i, a in enumerate(pv["attribution"]):
        _keys(a, {"text", "url"}, f"provenance.attribution[{i}]")
        assert a["url"].startswith("https://"), f"provenance.attribution[{i}].url"
    if mode == "live":
        assert pv["data_kind"] == "live_forecast"
        assert pv["weather_provider"] == "open-meteo" and pv["weather_model"] == "ecmwf_ifs"
        assert pv["route_provider"] == "amazon_location" and pv["scenario"] is None
        _iso(pv["weather_retrieved_utc"], "provenance.weather_retrieved_utc")
        _iso(pv["route_retrieved_utc"], "provenance.route_retrieved_utc")
        assert len(pv["attribution"]) >= 2, "provenance.attribution: missing in live"
    else:
        assert pv["data_kind"] in {"synthetic", "archived_model"}
        assert pv["weather_provider"] == "fixture" and pv["route_provider"] == "fixture"
        assert pv["route_retrieved_utc"] is None
        sc = pv["scenario"]
        _keys(sc, {"id", "label", "description", "notes"}, "provenance.scenario")
        assert isinstance(sc["notes"], list) and all(isinstance(t, str) for t in sc["notes"])

    # candidates
    cands = b["candidates"]
    assert isinstance(cands, list) and cands, "candidates: empty"
    assert [c["delay_hours"] for c in cands] == list(range(len(cands))), "candidates: not 0..B"
    assert len(cands) <= 7
    for c in cands:
        p = f"candidates[{c['id']}]"
        _keys(c, {"id", "delay_hours", "departure_utc", "rankable", "coverage", "burden",
                  "km_below_500", "km_below_200", "minutes_below_500", "min_visibility_m",
                  "bins"}, p)
        _int(c["delay_hours"], f"{p}.delay_hours")
        assert c["id"] == f"d+{c['delay_hours']}", f"{p}.id"
        _iso(c["departure_utc"], f"{p}.departure_utc")
        assert isinstance(c["rankable"], bool)
        _num(c["coverage"], f"{p}.coverage")
        assert 0 <= c["coverage"] <= 1, f"{p}.coverage: outside 0–1"
        assert c["rankable"] == (c["coverage"] == 1), f"{p}: rankable != full coverage"
        if c["rankable"]:
            bd = c["burden"]
            _keys(bd, {"nominal", "min", "max", "by_scenario"}, f"{p}.burden")
            _keys(bd["by_scenario"], {"0.8", "1.0", "1.2"}, f"{p}.burden.by_scenario")
            vals = list(bd["by_scenario"].values())
            for k, v in [*bd.items(), *bd["by_scenario"].items()]:
                if k != "by_scenario":
                    _num(v, f"{p}.burden.{k}")
                    assert v >= 0, f"{p}.burden.{k}: negative"
            assert bd["nominal"] == bd["by_scenario"]["1.0"], f"{p}.burden.nominal"
            assert bd["min"] == min(vals) and bd["max"] == max(vals), f"{p}.burden: min/max"
        else:
            assert c["burden"] is None, f"{p}.burden: not null when unrankable"
        for k in ("km_below_500", "km_below_200", "minutes_below_500", "min_visibility_m"):
            _num(c[k], f"{p}.{k}", nullable=True)
        assert isinstance(c["bins"], list) and len(c["bins"]) == n, f"{p}.bins: length"
        for i, x in enumerate(c["bins"]):
            _keys(x, {"index", "visibility_m", "eta_utc"}, f"{p}.bins[{i}]")
            assert x["index"] == i
            _num(x["visibility_m"], f"{p}.bins[{i}].visibility_m", nullable=True)
            _iso(x["eta_utc"], f"{p}.bins[{i}].eta_utc")
    assert cands[0]["departure_utc"] == b["baseline_departure_utc"], "d+0 != baseline"

    # selection
    s = b["selection"]
    _keys(s, {"rule", "reason_code", "tolerance_equivalent_km", "min_worst_case_equivalent_km",
              "improvement_equivalent_km", "nominal_improvement_equivalent_km",
              "improvement_percent", "timing_multipliers", "penalty_cutoff_m"}, "selection")
    assert s["rule"] == "earliest_within_tolerance_of_min_worst_case"
    assert s["reason_code"] in REASON_CODES, f"selection.reason_code: {s['reason_code']!r}"
    _num(s["tolerance_equivalent_km"], "selection.tolerance_equivalent_km")
    for k in ("min_worst_case_equivalent_km", "improvement_equivalent_km",
              "nominal_improvement_equivalent_km", "improvement_percent"):
        _num(s[k], f"selection.{k}", nullable=True)
    assert s["timing_multipliers"] == [0.8, 1.0, 1.2]
    assert s["penalty_cutoff_m"] == 1000

    ids = {c["id"] for c in cands}
    if b["status"] == "insufficient_data":
        assert b["selected_candidate_id"] is None
        assert s["reason_code"] == "WEATHER_INCOMPLETE" and s["improvement_equivalent_km"] is None
    else:
        assert b["selected_candidate_id"] in ids
        assert s["reason_code"] != "WEATHER_INCOMPLETE"
        if b["status"] == "comparison_available":
            assert b["selected_candidate_id"] != "d+0"
            assert s["reason_code"] == "LATER_DEPARTURE_REDUCES_WORST_CASE"
        else:
            assert b["selected_candidate_id"] == "d+0"
            assert s["improvement_equivalent_km"] == 0

    # warnings
    assert isinstance(b["warnings"], list)
    codes = []
    for i, w in enumerate(b["warnings"]):
        _keys(w, {"code", "message"}, f"warnings[{i}]")
        assert w["code"] in WARNING_CODES, f"warnings[{i}].code: {w['code']!r}"
        _str(w["message"], f"warnings[{i}].message")
        codes.append(w["code"])
    assert {"ADVISORY_ONLY", "APPROXIMATE_TIMING"} <= set(codes)
    if mode == "live":
        assert {"COARSE_GRID", "HAZE_NOT_FOG"} <= set(codes)
        assert ("RUN_TIME_UNAVAILABLE" in codes) == (pv["model_run_utc"] is None)
        assert "SYNTHETIC_DATA" not in codes
    elif pv["data_kind"] == "synthetic":
        assert "SYNTHETIC_DATA" in codes
    assert ("PARTIAL_COVERAGE" in codes) == (b["status"] == "insufficient_data")
    if any((x["grid_offset_km"] or 0) > 10 for x in r["bins"]):
        assert "LARGE_GRID_OFFSET" in codes


def validate_error(b: dict[str, Any], http_status: int) -> None:
    _keys(b, ERROR_KEYS, "$")
    _str(b["request_id"], "request_id")
    assert b["mode"] in {"live", "replay", None}
    assert b["status"] == "error" and b["algorithm_version"] == "1.0"
    e = b["error"]
    _keys(e, {"code", "message", "retryable", "field"}, "error")
    assert e["code"] in ERROR_STATUS, f"error.code: {e['code']!r}"
    status, retryable = ERROR_STATUS[e["code"]]
    assert http_status == status, f"HTTP {http_status} for {e['code']} (expected {status})"
    assert e["retryable"] is retryable, "error.retryable"
    _str(e["message"], "error.message")
    if e["code"] == "BAD_INPUT":
        _str(e["field"], "error.field")
    else:
        assert e["field"] is None
    assert isinstance(b["warnings"], list)
