"""T-50: failure injection through the handler with the REAL adapters (TC-035, 040, 047, 049).

Both adapters run unmodified; only their transports are faked (a fake geo-routes client and
a fake urllib opener). One simulated monotonic clock drives the handler deadline and the
fakes, so each scenario's elapsed time is exact and can be checked against the acceptance
rule: every coded path returns within the deadline plus 1 s (docs/07 T-50).

All route and weather data here is AUTHORED.
"""

import functools
import io
import json
import urllib.error
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError

from adapters import location, weather
from adapters.location import calculate_route
from adapters.weather import fetch_model_run_time, fetch_visibility
from config import DEADLINE_S, LAMBDA_RESERVE_S
from handler import Providers, handle
from tests.integration.support import LIVE_ENV, NOW, FakeContext, body_of, event, summary_lines

DATA = Path(__file__).resolve().parents[1] / "data"
ROUTE_OK = json.loads((DATA / "route_two_legs.json").read_text())["response"]
LIVE = {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}
ROUTE_TIMEOUT_S = location.CONNECT_TIMEOUT_S + location.READ_TIMEOUT_S  # worst single attempt


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


# --- fake transports --------------------------------------------------------------------------


def throttled():
    return ClientError(
        {"Error": {"Code": "ThrottlingException", "Message": "authored"},
         "ResponseMetadata": {"HTTPStatusCode": 429}},
        "CalculateRoutes",
    )


class RouteClient:
    """Each step is (seconds, outcome). An Exception outcome is raised after the time passes."""

    def __init__(self, clock, steps):
        self.clock, self.steps, self.calls = clock, list(steps), 0

    def calculate_routes(self, **_params):
        self.calls += 1
        seconds, outcome = self.steps.pop(0)
        self.clock.advance(seconds)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def om_body(url):
    """An authored Open-Meteo multi-point body matching the request's points and hours."""
    q = parse_qs(urlsplit(url).query)
    lats = [float(x) for x in q["latitude"][0].split(",")]
    lons = [float(x) for x in q["longitude"][0].split(",")]
    start = datetime.fromisoformat(q["start_hour"][0]).replace(tzinfo=UTC).timestamp()
    end = datetime.fromisoformat(q["end_hour"][0]).replace(tzinfo=UTC).timestamp()
    times = [
        datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M")
        for t in range(int(start), int(end) + 1, 3600)
    ]
    out = []
    for i, (lat, lon) in enumerate(zip(lats, lons, strict=True)):
        el = {
            "latitude": lat,
            "longitude": lon,
            "utc_offset_seconds": 0,
            "timezone": "GMT",
            "hourly_units": {"time": "iso8601", "visibility": "m"},
            "hourly": {"time": times, "visibility": [2000.0] * len(times)},
        }
        if i:
            el["location_id"] = i
        out.append(el)
    return json.dumps(out).encode()


class Resp:
    def __init__(self, data, status=200):
        self._buf, self.status = io.BytesIO(data), status

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Opener:
    """Steps: "ok", "timeout" (uses the full per-attempt timeout), an int HTTP status,
    or bytes (a malformed 200 body). Each non-timeout step costs ``latency_s``."""

    def __init__(self, clock, steps, latency_s=0.5):
        self.clock, self.steps, self.latency_s = clock, list(steps), latency_s
        self.timeouts = []

    def __call__(self, request, timeout):
        self.timeouts.append(timeout)
        step = self.steps.pop(0)
        if step == "timeout":
            self.clock.advance(timeout)
            raise TimeoutError("timed out")
        self.clock.advance(self.latency_s)
        if isinstance(step, int):
            raise urllib.error.HTTPError(request.full_url, step, "authored", {}, io.BytesIO(b""))
        if isinstance(step, bytes):
            return Resp(step)
        return Resp(om_body(request.full_url))

    @property
    def calls(self):
        return len(self.timeouts)


class MetaOpener(Opener):
    """Like Opener, but "ok" returns an AUTHORED meta.json body (P1-2)."""

    def __call__(self, request, timeout):
        if self.steps and self.steps[0] == "ok":
            self.steps.pop(0)
            self.timeouts.append(timeout)
            self.clock.advance(self.latency_s)
            return Resp(json.dumps({"last_run_initialisation_time": 1_797_703_200}).encode())
        return super().__call__(request, timeout)


def scenario(route_steps, weather_steps=(), remaining_ms=25_000, meta_steps=None):
    clock = Clock()
    client = RouteClient(clock, route_steps)
    opener = Opener(clock, weather_steps)
    meta = MetaOpener(clock, meta_steps or ())

    def route(corridor, region, deadline, stats):
        return calculate_route(
            corridor.origin, corridor.destination, region, deadline, stats,
            client_factory=lambda _r: client,
        )

    prov = Providers(
        route=route,
        weather=functools.partial(fetch_visibility, opener=opener),
        model_run=(
            functools.partial(fetch_model_run_time, opener=meta)
            if meta_steps is not None
            else lambda _deadline, *, model: None
        ),
        wall_clock=lambda: NOW,
        monotonic=clock,
    )
    r = handle(event(body=LIVE), FakeContext(remaining_ms=remaining_ms), prov, environ=LIVE_ENV)
    budget = min(DEADLINE_S, remaining_ms / 1000 - LAMBDA_RESERVE_S)
    scenario.meta = meta
    return r, client, opener, clock.t, budget


def assert_coded_live_error(r, code, status):
    assert r["statusCode"] == status
    b = body_of(r)
    assert b["status"] == "error" and b["mode"] == "live"
    assert b["error"]["code"] == code
    assert "candidates" not in b and "morning_fog" not in r["body"]


# --- the deadline arithmetic behind "deadline + 1 s" ------------------------------------------


def test_route_retry_can_overrun_the_deadline_by_at_most_one_second():
    # A retry starts only with >= 8 s left; one attempt lasts at most connect + read = 9 s.
    assert ROUTE_TIMEOUT_S - location.RETRY_MIN_REMAINING_S <= 1.0


def test_weather_attempt_never_outlasts_the_remaining_time():
    # Each attempt's timeout is min(5, remaining - 1), so it ends before the deadline.
    assert weather.TIMEOUT_MARGIN_S >= 0
    assert weather.RETRY_MIN_REMAINING_S >= weather.ATTEMPT_TIMEOUT_S + weather.TIMEOUT_MARGIN_S


# --- route failures ---------------------------------------------------------------------------


def test_two_route_timeouts_end_at_the_deadline_as_timeout(capsys):
    timeout = ReadTimeoutError(endpoint_url="https://authored.invalid")
    r, client, opener, elapsed, budget = scenario(
        [(ROUTE_TIMEOUT_S, timeout), (ROUTE_TIMEOUT_S, timeout)]
    )
    assert_coded_live_error(r, "TIMEOUT", 503)
    assert client.calls == 2 and opener.calls == 0
    assert elapsed <= budget + 1.0
    (line,) = summary_lines(capsys.readouterr().out)
    assert line["error_code"] == "TIMEOUT" and line["route_calls"] == 2 and line["retries"] == 1


def test_connect_failure_then_success_completes():
    r, client, opener, elapsed, budget = scenario(
        [(location.CONNECT_TIMEOUT_S, EndpointConnectionError(endpoint_url="x")), (1.0, ROUTE_OK)],
        ["ok"],
    )
    assert r["statusCode"] == 200
    assert body_of(r)["mode"] == "live"
    assert client.calls == 2 and opener.calls == 1
    assert elapsed <= budget


def test_throttled_twice_is_route_unavailable_quickly():
    r, client, opener, elapsed, _ = scenario([(0.2, throttled()), (0.2, throttled())])
    assert_coded_live_error(r, "ROUTE_UNAVAILABLE", 503)
    assert client.calls == 2 and opener.calls == 0
    assert elapsed == pytest.approx(0.4)


def test_no_route_retry_when_lambda_time_is_short():
    # 9 s of Lambda time minus the 2 s reserve gives a 7 s budget: below the 8 s retry floor.
    r, client, _, elapsed, budget = scenario([(0.5, throttled())], remaining_ms=9_000)
    assert_coded_live_error(r, "ROUTE_UNAVAILABLE", 503)
    assert client.calls == 1
    assert elapsed <= budget + 1.0


def test_malformed_route_payload_is_upstream_schema():
    r, client, opener, _, _ = scenario([(0.5, {"Routes": [], "PricingBucket": "Core"})])
    assert_coded_live_error(r, "UPSTREAM_SCHEMA", 502)
    assert client.calls == 1 and opener.calls == 0


def test_slow_route_success_leaves_no_time_for_weather():
    r, _, opener, elapsed, budget = scenario([(budget_minus(0.5), ROUTE_OK)])
    assert_coded_live_error(r, "TIMEOUT", 503)
    assert opener.calls == 0
    assert elapsed <= budget + 1.0


def budget_minus(s):
    return DEADLINE_S - s


# --- weather failures -------------------------------------------------------------------------


def test_weather_503_then_ok_succeeds_after_one_retry(capsys):
    r, _, opener, _, _ = scenario([(1.0, ROUTE_OK)], [503, "ok"])
    assert r["statusCode"] == 200
    assert opener.calls == 2
    (line,) = summary_lines(capsys.readouterr().out)
    assert line["weather_calls"] == 2 and line["retries"] == 1


def test_weather_timeouts_twice_is_weather_unavailable_within_budget():
    r, _, opener, elapsed, budget = scenario([(1.0, ROUTE_OK)], ["timeout", "timeout"])
    assert_coded_live_error(r, "WEATHER_UNAVAILABLE", 503)
    assert opener.calls == 2 and opener.timeouts == [5.0, 5.0]
    assert elapsed <= budget


def test_weather_timeout_shrinks_to_fit_and_does_not_retry_late():
    # Route returns with 4 s left: the attempt timeout is 3 s, and no retry follows.
    r, _, opener, elapsed, budget = scenario([(budget_minus(4.0), ROUTE_OK)], ["timeout", "ok"])
    assert_coded_live_error(r, "WEATHER_UNAVAILABLE", 503)
    assert opener.timeouts == [pytest.approx(3.0)]
    assert elapsed <= budget


@pytest.mark.parametrize("status", [400, 429])
def test_weather_4xx_is_not_retried(status):
    r, _, opener, _, _ = scenario([(1.0, ROUTE_OK)], [status, "ok"])
    assert_coded_live_error(r, "WEATHER_UNAVAILABLE", 503)
    assert opener.calls == 1


@pytest.mark.parametrize(
    "payload",
    [b"{not json", b"[]", b'{"error": false}', b"NaN", json.dumps([{"hourly": {}}]).encode()],
)
def test_malformed_weather_payload_is_upstream_schema(payload):
    r, _, opener, _, _ = scenario([(1.0, ROUTE_OK)], [payload, "ok"])
    assert_coded_live_error(r, "UPSTREAM_SCHEMA", 502)
    assert opener.calls == 1


def test_weather_body_over_one_megabyte_is_upstream_schema():
    r, _, _, _, _ = scenario([(1.0, ROUTE_OK)], [b" " * (weather.MAX_RESPONSE_BYTES + 1)])
    assert_coded_live_error(r, "UPSTREAM_SCHEMA", 502)


# --- TC-071: the model-run lookup (P1-2) with the real adapter --------------------------------


def test_tc071_run_time_fetched_after_weather_within_budget():
    r, _, opener, elapsed, budget = scenario([(1.0, ROUTE_OK)], ["ok"], meta_steps=["ok"])
    assert r["statusCode"] == 200
    assert body_of(r)["provenance"]["model_run_utc"] == "2026-12-19T18:00:00Z"
    assert opener.calls == 1 and scenario.meta.timeouts == [2.0]
    assert elapsed <= budget


def test_tc071_meta_timeout_keeps_the_result_and_ends_before_the_deadline():
    # Route and weather leave 3.5 s: the lookup times out after 2 s, leaving 1.5 s.
    r, _, _, elapsed, budget = scenario(
        [(budget_minus(4.0), ROUTE_OK)], ["ok"], meta_steps=["timeout"]
    )
    assert r["statusCode"] == 200
    b = body_of(r)
    assert b["provenance"]["model_run_utc"] is None
    assert "RUN_TIME_UNAVAILABLE" in {w["code"] for w in b["warnings"]}
    assert scenario.meta.timeouts == [2.0]
    assert elapsed == pytest.approx(budget - 1.5)


@pytest.mark.parametrize("status", [404, 500])
def test_tc071_meta_http_error_is_not_retried(status):
    r, _, _, elapsed, budget = scenario([(1.0, ROUTE_OK)], ["ok"], meta_steps=[status])
    assert r["statusCode"] == 200
    assert body_of(r)["provenance"]["model_run_utc"] is None
    assert scenario.meta.calls == 1 and elapsed <= budget


def test_tc071_no_lookup_when_under_three_seconds_remain():
    # Route and weather leave 2.5 s.
    r, _, _, elapsed, budget = scenario(
        [(budget_minus(3.0), ROUTE_OK)], ["ok"], meta_steps=["ok"]
    )
    assert r["statusCode"] == 200
    assert scenario.meta.calls == 0
    assert body_of(r)["provenance"]["model_run_utc"] is None
    assert elapsed < budget

