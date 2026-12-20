"""Shared helpers for handler tests: payload-2.0 events, fake context and fake providers.

All route and weather data here is AUTHORED for tests. None of it is captured provider output.
"""

import base64
import json
from datetime import UTC, datetime

from adapters.types import RouteFetch
from adapters.weather import WeatherSnapshot
from core.models import RawLeg
from core.timeseries import HourlySeries
from handler import Providers

NOW = datetime(2026, 12, 18, 18, 0, tzinfo=UTC).timestamp()  # 23:30 IST
H = 3600
LIVE_ENV = {"LIVE_ENABLED": "true", "WEATHER_MODEL": "ecmwf_ifs", "AWS_REGION": "ap-south-1"}


def event(method="POST", path="/analyse", body=None, headers=None, b64=False):
    if body is not None and not isinstance(body, str):
        body = json.dumps(body)
    if b64 and body is not None:
        body = base64.b64encode(body.encode()).decode()
    return {
        "version": "2.0",
        "rawPath": path,
        "headers": {"content-type": "application/json"} if headers is None else headers,
        "requestContext": {"http": {"method": method}},
        "body": body,
        "isBase64Encoded": b64,
    }


class FakeContext:
    def __init__(self, request_id="req-test-1", remaining_ms=25_000):
        self.aws_request_id = request_id
        self._remaining = remaining_ms

    def get_remaining_time_in_millis(self):
        return self._remaining


def authored_legs():
    # Made-up two-leg route roughly between Delhi and Agra: 220 km, 4 h.
    return (
        RawLeg("Vehicle", "Car", ((77.21, 28.61), (77.40, 28.30), (77.55, 27.95)), 110_000, 7_200),
        RawLeg("Vehicle", "Car", ((77.55, 27.95), (77.70, 27.60), (78.00, 27.18)), 110_000, 7_200),
    )


class FakeRoute:
    def __init__(self, legs=None, error=None, sleep_s=0.0, notices=()):
        self.legs = authored_legs() if legs is None else legs
        self.error = error
        self.sleep_s = sleep_s
        self.notices = notices
        self.calls = 0

    def __call__(self, corridor, region, deadline, stats):
        import time

        self.calls += 1
        stats.route_calls += 1
        if self.sleep_s:
            time.sleep(self.sleep_s)
        if self.error is not None:
            raise self.error
        return RouteFetch(self.legs, "Core", tuple(self.notices))


class FakeWeather:
    """Builds hourly series over the requested window. ``value(i, t)`` gives bin i at time t."""

    def __init__(self, value=lambda i, t: 2000.0, offset_km=3.0, error=None):
        self.value = value
        self.offset_km = offset_km
        self.error = error
        self.calls = []

    def __call__(self, points, start_s, end_s, deadline, stats, *, model):
        self.calls.append((len(points), start_s, end_s, model))
        stats.weather_calls += 1
        if self.error is not None:
            raise self.error
        times = list(range(start_s, end_s + H, H))
        series = tuple(
            HourlySeries.from_samples(times, [self.value(i, t) for t in times])
            for i in range(len(points))
        )
        return WeatherSnapshot(series, tuple(self.offset_km for _ in points), model)


class FakeModelRun:
    """P1-2 stand-in: returns ``value`` (epoch seconds or None) or raises ``error``."""

    def __init__(self, value=None, error=None):
        self.value = value
        self.error = error
        self.calls = []

    def __call__(self, deadline, *, model):
        self.calls.append((deadline.remaining_s(), model))
        if self.error is not None:
            raise self.error
        return self.value


def providers(route=None, weather=None, now=NOW, model_run=None):
    return Providers(
        route=route or FakeRoute(),
        weather=weather or FakeWeather(),
        model_run=model_run or FakeModelRun(),
        wall_clock=lambda: now,
    )


def body_of(response):
    return json.loads(response["body"])


def summary_lines(captured_out):
    return [
        json.loads(line)
        for line in captured_out.splitlines()
        if line.startswith("{") and '"request_summary"' in line
    ]
