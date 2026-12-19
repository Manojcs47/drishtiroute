"""TC-051: exactly one request_summary line per request, with no sensitive content."""

import json
import re

import pytest

from errors import AppError
from handler import handle
from tests.integration.support import (
    LIVE_ENV,
    FakeContext,
    FakeRoute,
    FakeWeather,
    event,
    providers,
    summary_lines,
)

SUMMARY_KEYS = {
    "type",
    "request_id",
    "mode",
    "id",
    "max_delay_hours",
    "status",
    "error_code",
    "http_status",
    "route_calls",
    "weather_calls",
    "retries",
    "t_route_ms",
    "t_weather_ms",
    "t_compute_ms",
    "t_total_ms",
    "cold_start",
    "bin_count",
    "pricing_bucket",
}
COORD_PAIR = re.compile(r"-?\d{1,3}\.\d{2,}\s*,\s*-?\d{1,3}\.\d{2,}")
COORD_VALUE = re.compile(r"\b(?:2[6-9]|7[6-9])\.\d{3,}")

LIVE = {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 2}
REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1", "max_delay_hours": 4}

CASES = {
    "live_ok": (event(body=LIVE), providers()),
    "replay_ok": (event(body=REPLAY), providers()),
    "bad_input": (event(body={**LIVE, "max_delay_hours": True}), providers()),
    "route_error": (
        event(body=LIVE),
        providers(route=FakeRoute(error=AppError("ROUTE_UNAVAILABLE"))),
    ),
    "weather_error": (
        event(body=LIVE),
        providers(weather=FakeWeather(error=AppError("WEATHER_UNAVAILABLE"))),
    ),
    "static": (event("GET", "/", body=None), providers()),
    "not_found": (event("GET", "/nope", body=None), providers()),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_tc051_one_clean_summary_line(case, capsys):
    evt, prov = CASES[case]
    response = handle(evt, FakeContext(), prov, environ=LIVE_ENV)
    out = capsys.readouterr()
    lines = summary_lines(out.out)
    assert len(lines) == 1
    assert len([ln for ln in out.out.splitlines() if ln.strip()]) == 1
    line = lines[0]
    assert set(line) == SUMMARY_KEYS
    assert line["request_id"] == "req-test-1"
    assert line["http_status"] == response["statusCode"]
    for text in (out.out, out.err):
        assert not COORD_PAIR.search(text)
        assert not COORD_VALUE.search(text)
        assert "corridor_id" not in text and "planned_start_utc" not in text
        assert "content-type" not in text.lower()


def test_live_summary_counts_and_timings(capsys):
    handle(event(body=LIVE), FakeContext(), providers(), environ=LIVE_ENV)
    line = summary_lines(capsys.readouterr().out)[0]
    assert line["mode"] == "live" and line["id"] == "delhi_agra"
    assert line["status"] in {"comparison_available", "no_material_benefit"}
    assert (line["route_calls"], line["weather_calls"], line["retries"]) == (1, 1, 0)
    assert line["bin_count"] == 11 and line["pricing_bucket"] == "Core"
    assert line["error_code"] is None and line["http_status"] == 200
    for key in ("t_route_ms", "t_weather_ms", "t_compute_ms", "t_total_ms"):
        assert isinstance(line[key], int) and line[key] >= 0


def test_error_summary_has_code(capsys):
    prov = providers(route=FakeRoute(error=AppError("ROUTE_UNAVAILABLE")))
    handle(event(body=LIVE), FakeContext(), prov, environ=LIVE_ENV)
    line = summary_lines(capsys.readouterr().out)[0]
    assert line["error_code"] == "ROUTE_UNAVAILABLE"
    assert line["status"] == "error" and line["http_status"] == 503
    assert line["route_calls"] == 1 and line["weather_calls"] == 0


def test_bad_input_summary_has_null_mode_when_unknown(capsys):
    handle(event(body="nope"), FakeContext(), providers(), environ=LIVE_ENV)
    line = summary_lines(capsys.readouterr().out)[0]
    assert line["mode"] is None and line["error_code"] == "BAD_INPUT"


def test_summary_is_single_line_json(capsys):
    handle(event(body=REPLAY), FakeContext(), providers(), environ=LIVE_ENV)
    raw = capsys.readouterr().out.strip()
    assert "\n" not in raw
    assert json.loads(raw)["type"] == "request_summary"
