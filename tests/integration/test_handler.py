"""T-22: lambda handler end to end with fake providers (TC-042 … TC-050)."""

import re
import time
from pathlib import Path

import pytest

import handler
from errors import AppError
from handler import CSP, handle
from tests.integration.support import (
    LIVE_ENV,
    NOW,
    FakeContext,
    FakeModelRun,
    FakeRoute,
    FakeWeather,
    body_of,
    event,
    providers,
)

LIVE = {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}
REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1", "max_delay_hours": 4}
COMMON_HEADERS = {"Cache-Control", "X-Content-Type-Options", "Referrer-Policy", "Content-Type"}


def run(evt, prov=None, env=LIVE_ENV, **kw):
    return handle(evt, FakeContext(), prov or providers(), environ=env, **kw)


# --- TC-042: static files ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "path,ctype",
    [
        ("/", "text/html; charset=utf-8"),
        ("/static/app.js", "application/javascript; charset=utf-8"),
        ("/static/app.css", "text/css; charset=utf-8"),
    ],
)
def test_tc042_static_files(path, ctype):
    r = run(event("GET", path, body=None))
    assert r["statusCode"] == 200
    h = r["headers"]
    assert COMMON_HEADERS <= set(h)
    assert h["Content-Type"] == ctype
    assert h["Cache-Control"] == "no-store"
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["Referrer-Policy"] == "no-referrer"
    if path == "/":
        assert h["Content-Security-Policy"] == CSP
        assert "<script" in r["body"] and "inline" not in r["body"]
    else:
        assert "Content-Security-Policy" not in h


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/static/../handler.py"),
        ("GET", "/static/%2e%2e/handler.py"),
        ("GET", "/static/APP.JS"),
        ("GET", "/static/index.html"),
        ("GET", "/analyse"),
        ("POST", "/"),
        ("DELETE", "/analyse"),
        ("GET", "/favicon.ico"),
    ],
)
def test_tc042_everything_else_is_404(method, path):
    r = run(event(method, path, body=None))
    assert r["statusCode"] == 404
    b = body_of(r)
    assert b["status"] == "error"
    assert b["error"]["code"] == "NOT_FOUND"
    assert r["headers"]["Content-Type"] == "application/json; charset=utf-8"


def test_malformed_event_is_404_not_crash():
    r = handle({}, None, providers(), environ=LIVE_ENV)
    assert r["statusCode"] == 404


# --- TC-043: bad input never reaches a provider -----------------------------------------------


@pytest.mark.parametrize(
    "body,headers,field",
    [
        ({**LIVE, "max_delay_hours": True}, None, "max_delay_hours"),
        ({**LIVE, "max_delay_hours": 4.0}, None, "max_delay_hours"),
        ({**LIVE, "max_delay_hours": "4"}, None, "max_delay_hours"),
        ({**LIVE, "max_delay_hours": 7}, None, "max_delay_hours"),
        ({**LIVE, "max_delay_hours": -1}, None, "max_delay_hours"),
        ({**LIVE, "extra": 1}, None, "extra"),
        ({**LIVE, "corridor_id": "mumbai_pune"}, None, "corridor_id"),
        ({**LIVE, "planned_start_utc": "2026-12-19T06:00:00"}, None, "planned_start_utc"),
        ({**LIVE, "planned_start_utc": "2026-12-18T17:00:00Z"}, None, "planned_start_utc"),
        ({**LIVE, "planned_start_utc": "2026-12-19T07:00:00Z"}, None, "planned_start_utc"),
        ({**REPLAY, "planned_start_utc": "2026-12-19T06:00:00Z"}, None, "planned_start_utc"),
        ({**LIVE, "pad": "x" * 5000}, None, "body"),
        (LIVE, {"content-type": "text/plain"}, "content-type"),
    ],
)
def test_tc043_bad_input_zero_provider_calls(body, headers, field):
    route, weather = FakeRoute(), FakeWeather()
    r = run(event(body=body, headers=headers), providers(route, weather))
    assert r["statusCode"] == 400
    b = body_of(r)
    assert b["error"]["code"] == "BAD_INPUT"
    assert b["error"]["field"] == field
    assert b["error"]["retryable"] is False
    assert route.calls == 0 and weather.calls == []


def test_tc043_base64_body_works():
    r = run(event(body=REPLAY, b64=True))
    assert r["statusCode"] == 200


# --- TC-044: structural validator -------------------------------------------------------------

TOP_KEYS = {
    "request_id",
    "mode",
    "status",
    "algorithm_version",
    "generated_utc",
    "route",
    "provenance",
    "baseline_departure_utc",
    "candidates",
    "selected_candidate_id",
    "selection",
    "warnings",
}
ROUTE_KEYS = {
    "corridor_id",
    "label",
    "source",
    "distance_m",
    "nominal_duration_s",
    "bin_count",
    "bins",
}
ROUTE_BIN_KEYS = {
    "index",
    "start_m",
    "end_m",
    "distance_m",
    "midpoint_offset_s",
    "nominal_duration_s",
    "grid_offset_km",
}
PROVENANCE_KEYS = {
    "data_kind",
    "data_label",
    "weather_provider",
    "weather_model",
    "weather_retrieved_utc",
    "model_run_utc",
    "route_provider",
    "route_retrieved_utc",
    "scenario",
    "attribution",
}
CANDIDATE_KEYS = {
    "id",
    "delay_hours",
    "departure_utc",
    "rankable",
    "coverage",
    "burden",
    "km_below_500",
    "km_below_200",
    "minutes_below_500",
    "min_visibility_m",
    "bins",
}
SELECTION_KEYS = {
    "rule",
    "reason_code",
    "tolerance_equivalent_km",
    "min_worst_case_equivalent_km",
    "improvement_equivalent_km",
    "nominal_improvement_equivalent_km",
    "improvement_percent",
    "timing_multipliers",
    "penalty_cutoff_m",
}
ERROR_KEYS = {"request_id", "mode", "status", "algorithm_version", "error", "warnings"}
ISO_Z = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"


def validate_success(b, mode):
    import re

    assert set(b) == TOP_KEYS
    assert b["mode"] == mode
    assert b["algorithm_version"] == "1.0"
    assert b["status"] in {"comparison_available", "no_material_benefit", "insufficient_data"}
    assert re.match(ISO_Z, b["generated_utc"]) and re.match(ISO_Z, b["baseline_departure_utc"])
    assert set(b["route"]) == ROUTE_KEYS
    assert b["route"]["bin_count"] == len(b["route"]["bins"])
    assert all(set(x) == ROUTE_BIN_KEYS for x in b["route"]["bins"])
    assert set(b["provenance"]) == PROVENANCE_KEYS
    assert all(set(a) == {"text", "url"} for a in b["provenance"]["attribution"])
    n = b["route"]["bin_count"]
    ks = [c["delay_hours"] for c in b["candidates"]]
    assert ks == sorted(ks) and ks[0] == 0
    for c in b["candidates"]:
        assert set(c) == CANDIDATE_KEYS
        assert c["id"] == f"d+{c['delay_hours']}"
        assert re.match(ISO_Z, c["departure_utc"])
        assert 0 <= c["coverage"] <= 1
        assert len(c["bins"]) == n
        if c["rankable"]:
            assert set(c["burden"]) == {"nominal", "min", "max", "by_scenario"}
            assert set(c["burden"]["by_scenario"]) == {"0.8", "1.0", "1.2"}
        else:
            assert c["burden"] is None
    assert set(b["selection"]) == SELECTION_KEYS
    assert b["selection"]["timing_multipliers"] == [0.8, 1.0, 1.2]
    assert b["selection"]["penalty_cutoff_m"] == 1000
    if b["status"] == "insufficient_data":
        assert b["selected_candidate_id"] is None
        assert b["selection"]["reason_code"] == "WEATHER_INCOMPLETE"
        assert b["selection"]["improvement_equivalent_km"] is None
    else:
        assert b["selected_candidate_id"] in {c["id"] for c in b["candidates"]}
    codes = [w["code"] for w in b["warnings"]]
    assert "ADVISORY_ONLY" in codes and "APPROXIMATE_TIMING" in codes
    assert all(set(w) == {"code", "message"} for w in b["warnings"])


def validate_error(b):
    assert set(b) == ERROR_KEYS
    assert b["status"] == "error"
    assert set(b["error"]) == {"code", "message", "retryable", "field"}


def test_tc044_replay_comparison_available():
    b = body_of(run(event(body=REPLAY)))
    validate_success(b, "replay")
    assert b["status"] == "comparison_available"


def test_tc044_replay_no_material_benefit():
    b = body_of(run(event(body={**REPLAY, "max_delay_hours": 1})))
    validate_success(b, "replay")
    assert b["status"] == "no_material_benefit"
    assert b["selected_candidate_id"] == "d+0"


def test_tc044_and_tc045_live_success():
    route, weather = FakeRoute(), FakeWeather()
    r = run(event(body=LIVE), providers(route, weather))
    assert r["statusCode"] == 200
    b = body_of(r)
    validate_success(b, "live")
    assert route.calls == 1 and len(weather.calls) == 1
    n_points, start_s, end_s, model = weather.calls[0]
    assert model == "ecmwf_ifs"
    assert n_points == b["route"]["bin_count"] == 11  # 220 km -> 11 bins
    assert b["route"]["source"] == "amazon_location"
    assert b["route"]["corridor_id"] == "delhi_agra"
    assert b["route"]["label"] == "Delhi → Agra"
    assert all(x["grid_offset_km"] == 3.0 for x in b["route"]["bins"])
    p = b["provenance"]
    assert p["data_kind"] == "live_forecast" and p["weather_model"] == "ecmwf_ifs"
    assert p["route_provider"] == "amazon_location" and p["weather_provider"] == "open-meteo"
    assert p["scenario"] is None and p["model_run_utc"] is None
    assert len(p["attribution"]) == 2
    assert b["baseline_departure_utc"] == "2026-12-18T18:00:00Z"
    codes = {w["code"] for w in b["warnings"]}
    assert {"COARSE_GRID", "HAZE_NOT_FOG", "RUN_TIME_UNAVAILABLE"} <= codes
    assert "SYNTHETIC_DATA" not in codes
    # Clear weather: nothing to gain.
    assert b["status"] == "no_material_benefit"


def test_live_planned_start_sets_baseline():
    body = {**LIVE, "planned_start_utc": "2026-12-19T00:15:00+05:30"}
    b = body_of(run(event(body=body)))
    assert b["baseline_departure_utc"] == "2026-12-18T18:45:00Z"
    assert b["candidates"][1]["departure_utc"] == "2026-12-18T19:45:00Z"


def test_live_fog_clearing_selects_later_departure():
    clear_at = NOW + 3 * 3600

    def value(i, t):
        return 150.0 if t <= clear_at else 5000.0

    b = body_of(run(event(body=LIVE), providers(weather=FakeWeather(value))))
    assert b["status"] == "comparison_available"
    assert b["selected_candidate_id"] == "d+3"
    assert b["selection"]["improvement_equivalent_km"] > 0


def test_tc046_live_one_null_gives_insufficient_data():
    def value(i, t):
        return None if (i == 4 and t == NOW + 2 * 3600) else 800.0

    r = run(event(body=LIVE), providers(weather=FakeWeather(value)))
    assert r["statusCode"] == 200
    b = body_of(r)
    validate_success(b, "live")
    assert b["status"] == "insufficient_data"
    assert b["selected_candidate_id"] is None
    assert any(not c["rankable"] for c in b["candidates"])
    assert "PARTIAL_COVERAGE" in {w["code"] for w in b["warnings"]}


def test_large_grid_offset_and_route_notice_warnings():
    route = FakeRoute(notices=("ViolatedAvoidFerry", "bad code; <x>"))
    b = body_of(run(event(body=LIVE), providers(route, FakeWeather(offset_km=12.5))))
    by_code = {w["code"]: w["message"] for w in b["warnings"]}
    assert "LARGE_GRID_OFFSET" in by_code
    assert "ViolatedAvoidFerry" in by_code["ROUTE_NOTICE"]
    assert "<x>" not in by_code["ROUTE_NOTICE"]


# --- TC-047: provider failures keep the mode and show no replay data --------------------------


@pytest.mark.parametrize(
    "code,status", [("ROUTE_UNAVAILABLE", 503), ("TIMEOUT", 503), ("UPSTREAM_SCHEMA", 502)]
)
def test_tc047_route_failure(code, status):
    route, weather = FakeRoute(error=AppError(code)), FakeWeather()
    r = run(event(body=LIVE), providers(route, weather))
    assert r["statusCode"] == status
    b = body_of(r)
    validate_error(b)
    assert b["mode"] == "live"
    assert b["error"]["code"] == code
    assert "candidates" not in b and "morning_fog" not in r["body"]
    assert weather.calls == []


def test_weather_failure_is_coded():
    weather = FakeWeather(error=AppError("WEATHER_UNAVAILABLE"))
    r = run(event(body=LIVE), providers(weather=weather))
    assert r["statusCode"] == 503
    b = body_of(r)
    assert b["error"]["code"] == "WEATHER_UNAVAILABLE" and b["error"]["retryable"] is True
    assert b["mode"] == "live"


@pytest.mark.parametrize(
    "legs_kw,code",
    [
        ({"type": "Ferry"}, "UNSUPPORTED_ROUTE"),
        ({"distance_m": 450_000}, "UNSUPPORTED_ROUTE"),
        ({"coords": ((77.2, 28.6),)}, "UPSTREAM_SCHEMA"),
        ({"distance_m": 0}, "UPSTREAM_SCHEMA"),
    ],
)
def test_route_invalid_maps_to_codes(legs_kw, code):
    from core.models import RawLeg

    base = {
        "type": "Vehicle",
        "travel_mode": "Car",
        "coords": ((77.21, 28.61), (78.0, 27.18)),
        "distance_m": 220_000,
        "duration_s": 14_400,
    }
    leg = RawLeg(**{**base, **legs_kw})
    r = run(event(body=LIVE), providers(route=FakeRoute(legs=(leg,))))
    assert body_of(r)["error"]["code"] == code


# --- TC-048: kill switch ----------------------------------------------------------------------


@pytest.mark.parametrize("value", ["false", "", "TRUE", "1"])
def test_tc048_live_disabled(value):
    route, weather = FakeRoute(), FakeWeather()
    env = {**LIVE_ENV, "LIVE_ENABLED": value}
    r = run(event(body=LIVE), providers(route, weather), env=env)
    assert r["statusCode"] == 503
    b = body_of(r)
    assert b["error"]["code"] == "LIVE_DISABLED" and b["mode"] == "live"
    assert route.calls == 0 and weather.calls == []
    assert run(event(body=REPLAY), env=env)["statusCode"] == 200


def test_misconfigured_weather_model_is_internal_error():
    env = {**LIVE_ENV, "WEATHER_MODEL": "gfs_seamless"}
    route = FakeRoute()
    r = run(event(body=LIVE), providers(route), env=env)
    assert r["statusCode"] == 500 and route.calls == 0


# --- TC-049: deadline -------------------------------------------------------------------------


def test_tc049_slow_route_times_out_without_weather_call():
    route, weather = FakeRoute(sleep_s=0.3), FakeWeather()
    started = time.monotonic()
    r = run(event(body=LIVE), providers(route, weather), budget_s=0.2)
    elapsed = time.monotonic() - started
    assert body_of(r)["error"]["code"] == "TIMEOUT"
    assert r["statusCode"] == 503
    assert weather.calls == []
    assert elapsed < 0.2 + 1.0


def test_budget_comes_from_lambda_remaining_time():
    route, weather = FakeRoute(), FakeWeather()
    # 1.5 s remaining minus the 2 s reserve leaves no budget at all.
    r = handle(
        event(body=LIVE),
        FakeContext(remaining_ms=1_500),
        providers(route, weather),
        environ=LIVE_ENV,
    )
    assert body_of(r)["error"]["code"] == "TIMEOUT"


# --- TC-050: unexpected exceptions ------------------------------------------------------------


def test_tc050_unexpected_error_is_generic(monkeypatch, capsys):
    def boom(*_a, **_k):
        raise ValueError("secret detail at 28.6139,77.2090")

    monkeypatch.setattr(handler, "analyse", boom)
    r = run(event(body=REPLAY))
    assert r["statusCode"] == 500
    b = body_of(r)
    validate_error(b)
    assert b["error"]["code"] == "INTERNAL"
    assert b["request_id"] == "req-test-1"
    assert b["mode"] == "replay"
    assert "Traceback" not in r["body"] and "secret" not in r["body"] and "28.6139" not in r["body"]
    captured = capsys.readouterr()
    assert "ValueError" in captured.err
    assert "secret" not in captured.err and "28.6139" not in captured.err


def test_lambda_handler_entry_point_serves_static():
    r = handler.lambda_handler(event("GET", "/", body=None), FakeContext())
    assert r["statusCode"] == 200


# --- TC-071: model run time in live provenance (P1-2) -----------------------------------------

RUN_S = 1_797_703_200  # AUTHORED: 2026-12-19T18:00Z


def test_tc071_known_run_time_is_reported_and_drops_the_warning():
    model_run = FakeModelRun(RUN_S)
    b = body_of(run(event(body=LIVE), providers(model_run=model_run)))
    validate_success(b, "live")
    assert b["provenance"]["model_run_utc"] == "2026-12-19T18:00:00Z"
    assert "RUN_TIME_UNAVAILABLE" not in {w["code"] for w in b["warnings"]}
    ((remaining_s, model),) = model_run.calls
    assert model == "ecmwf_ifs" and remaining_s > 0


@pytest.mark.parametrize(
    "model_run",
    [FakeModelRun(None), FakeModelRun(error=RuntimeError("authored")), FakeModelRun("1797703200"),
     FakeModelRun(True)],
    ids=["none", "raises", "string", "bool"],
)
def test_tc071_unknown_run_time_is_null_with_warning_and_same_result(model_run):
    known = body_of(run(event(body=LIVE), providers(model_run=FakeModelRun(RUN_S))))
    r = run(event(body=LIVE), providers(model_run=model_run))
    assert r["statusCode"] == 200
    b = body_of(r)
    validate_success(b, "live")
    assert b["provenance"]["model_run_utc"] is None
    assert "RUN_TIME_UNAVAILABLE" in {w["code"] for w in b["warnings"]}
    for key in ("status", "selected_candidate_id", "candidates", "selection"):
        assert b[key] == known[key]


def test_tc071_replay_never_asks_for_the_run_time():
    model_run = FakeModelRun(RUN_S)
    b = body_of(run(event(body=REPLAY), providers(model_run=model_run)))
    assert model_run.calls == [] and b["provenance"]["model_run_utc"] is None


def test_tc071_weather_failure_skips_the_run_time():
    model_run = FakeModelRun(RUN_S)
    weather = FakeWeather(error=AppError("WEATHER_UNAVAILABLE"))
    r = run(event(body=LIVE), providers(weather=weather, model_run=model_run))
    assert r["statusCode"] == 503 and model_run.calls == []


# --- TC-072 / FR-030: second corridor (P1-3), enabled after its live smoke pass ----------------


class RecordingRoute(FakeRoute):
    def __call__(self, corridor, region, deadline, stats):
        self.corridor = corridor
        return super().__call__(corridor, region, deadline, stats)


def test_tc072_delhi_karnal_is_allowlisted_with_fixed_endpoints():
    route = RecordingRoute()
    b = body_of(run(event(body={**LIVE, "corridor_id": "delhi_karnal"}), providers(route)))
    validate_success(b, "live")
    assert b["route"]["corridor_id"] == "delhi_karnal"
    assert b["route"]["label"] == "Delhi → Karnal"
    assert route.corridor.origin == (77.2090, 28.6139)
    assert route.corridor.destination == (76.9905, 29.6857)


def test_ui_route_options_match_the_corridor_allowlist():
    from corridors import load_corridors

    html = (Path(__file__).resolve().parents[2] / "src" / "web" / "index.html").read_text()
    select = re.search(r'<select id="corridor"[^>]*>(.*?)</select>', html, re.S).group(1)
    options = dict(re.findall(r'<option value="([a-z_]+)">([^<]+)</option>', select))
    assert options == {cid: c.label for cid, c in load_corridors().items()}
    assert list(options) == ["delhi_agra", "delhi_karnal"]

