"""T-60 / TC-044: every response shape against the docs/05 §5–§6 field reference.

Providers are stubbed (authored data); the opt-in live smoke tests reuse the same validator.
"""

import pytest

from errors import AppError
from handler import handle
from tests.api_schema import ERROR_STATUS, validate_error, validate_success
from tests.integration.support import (
    LIVE_ENV,
    NOW,
    FakeContext,
    FakeRoute,
    FakeWeather,
    body_of,
    event,
    providers,
)

LIVE = {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}
REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1"}


def run(body, prov=None, env=LIVE_ENV, path="/analyse", method="POST"):
    r = handle(event(method, path, body=body), FakeContext(), prov or providers(), environ=env)
    return r["statusCode"], body_of(r)


@pytest.mark.parametrize("delay", range(7))
def test_replay_every_delay_budget(delay):
    status, b = run({**REPLAY, "max_delay_hours": delay})
    assert status == 200
    validate_success(b, "replay")


def test_replay_statuses_seen():
    seen = {run({**REPLAY, "max_delay_hours": d})[1]["status"] for d in range(7)}
    assert {"comparison_available", "no_material_benefit"} <= seen


def _fog_clears(i, t):
    return 150.0 if t <= NOW + 3 * 3600 else 5000.0


def _one_gap(i, t):
    return None if (i == 4 and t == NOW + 2 * 3600) else 800.0


@pytest.mark.parametrize(
    "weather,expected",
    [
        (FakeWeather(), "no_material_benefit"),
        (FakeWeather(_fog_clears), "comparison_available"),
        (FakeWeather(_one_gap), "insufficient_data"),
        (FakeWeather(offset_km=12.5), "no_material_benefit"),
    ],
)
@pytest.mark.parametrize("delay", [0, 4, 6])
def test_live_statuses(weather, expected, delay):
    status, b = run({**LIVE, "max_delay_hours": delay}, providers(weather=weather))
    assert status == 200
    validate_success(b, "live")
    if delay > 0:
        assert b["status"] == expected


def test_live_with_route_notices():
    route = FakeRoute(notices=("ViolatedAvoidFerry",))
    status, b = run(LIVE, providers(route=route))
    validate_success(b, "live")
    assert "ROUTE_NOTICE" in {w["code"] for w in b["warnings"]}


@pytest.mark.parametrize(
    "code", ["UPSTREAM_SCHEMA", "UNSUPPORTED_ROUTE", "ROUTE_UNAVAILABLE", "WEATHER_UNAVAILABLE",
             "TIMEOUT"],
)
def test_provider_error_envelopes(code):
    fail = AppError(code)
    prov = providers(route=FakeRoute(error=fail)) if "WEATHER" not in code else providers(
        weather=FakeWeather(error=fail)
    )
    status, b = run(LIVE, prov)
    validate_error(b, status)
    assert b["error"]["code"] == code and b["mode"] == "live"


def test_bad_input_envelope():
    status, b = run({**LIVE, "max_delay_hours": 9})
    validate_error(b, status)
    assert b["error"]["field"] == "max_delay_hours"


def test_bad_input_before_mode_is_known_has_null_mode():
    status, b = run("[]")
    validate_error(b, status)
    assert b["mode"] is None


def test_not_found_envelope():
    status, b = run(None, path="/nope", method="GET")
    validate_error(b, status)


def test_live_disabled_envelope():
    status, b = run(LIVE, env={**LIVE_ENV, "LIVE_ENABLED": "false"})
    validate_error(b, status)


def test_internal_envelope(monkeypatch):
    import handler

    def boom(*_a, **_k):
        raise ValueError("authored")

    monkeypatch.setattr(handler, "analyse", boom)
    status, b = run(LIVE)
    validate_error(b, status)
    assert b["error"]["code"] == "INTERNAL"


def test_every_documented_error_code_is_exercised():
    assert set(ERROR_STATUS) == {
        "BAD_INPUT", "NOT_FOUND", "INTERNAL", "UPSTREAM_SCHEMA", "UNSUPPORTED_ROUTE",
        "ROUTE_UNAVAILABLE", "WEATHER_UNAVAILABLE", "TIMEOUT", "LIVE_DISABLED",
    }


def _mutations():
    def unrounded(b):
        b["candidates"][0]["burden"]["nominal"] = 1.23456

    def wrong_mode(b):
        b["mode"] = "replay"

    def extra_key(b):
        b["debug"] = True

    def naive_time(b):
        b["generated_utc"] = "2026-12-19T00:00:00"

    def bad_minmax(b):
        b["candidates"][0]["burden"]["max"] = -1

    def unknown_warning(b):
        b["warnings"].append({"code": "FOG_DETECTED", "message": "x"})

    def short_bins(b):
        b["candidates"][1]["bins"].pop()

    def null_offset_live(b):
        b["route"]["bins"][0]["grid_offset_km"] = None

    return [unrounded, wrong_mode, extra_key, naive_time, bad_minmax, unknown_warning,
            short_bins, null_offset_live]


@pytest.mark.parametrize("mutate", _mutations(), ids=lambda f: f.__name__)
def test_validator_rejects_broken_responses(mutate):
    _, b = run(LIVE)
    validate_success(b, "live")
    mutate(b)
    with pytest.raises(AssertionError):
        validate_success(b, "live")
