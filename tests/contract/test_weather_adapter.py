"""T-21: Open-Meteo adapter against authored payloads (TC-036 … TC-041). No network."""

import copy
import io
import json
import urllib.error
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from adapters.weather import (
    FORECAST_URL,
    MAX_RESPONSE_BYTES,
    META_TIMEOUT_S,
    USER_AGENT,
    build_url,
    fetch_model_run_time,
    fetch_visibility,
    meta_url,
    parse_response,
)
from errors import AppError
from runtime import Deadline, RequestStats

DATA = Path(__file__).resolve().parents[1] / "data"
THREE = json.loads((DATA / "openmeteo_three_points.json").read_text())["response"]
SINGLE = json.loads((DATA / "openmeteo_single_point.json").read_text())["response"]
POINTS3 = ((77.2090, 28.6139), (77.5, 28.1), (77.75, 27.6))
T0 = 1_768_003_200  # 2026-01-10T00:00Z
H = 3600


def body(obj):
    return json.dumps(obj).encode()


class FakeResponse:
    def __init__(self, data: bytes, status: int = 200):
        self._buf = io.BytesIO(data)
        self.status = status

    def read(self, n=-1):
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, payload=b'{"error":true,"reason":"bad"}'):
    return urllib.error.HTTPError(FORECAST_URL, code, "err", {}, io.BytesIO(payload))


class FakeOpener:
    """Plays a script of outcomes: bytes -> 200 response, Exception -> raised."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.timeouts = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        self.timeouts.append(timeout)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return FakeResponse(outcome)


def fetch(opener, points=POINTS3, budget_s=18.0, clock=None):
    stats = RequestStats()
    deadline = Deadline(budget_s) if clock is None else Deadline(budget_s, clock=clock)
    snap = fetch_visibility(points, T0, T0 + 5 * H, deadline, stats, opener=opener)
    return snap, stats


# --- TC-036: request URL ------------------------------------------------------------


def test_tc036_url_parameters():
    points = tuple((77.0 + i * 0.05, 28.0 + i * 0.012345) for i in range(12))
    url = build_url(points, T0, T0 + 30 * H, "ecmwf_ifs")
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == FORECAST_URL
    q = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert q["models"] == "ecmwf_ifs"
    assert q["hourly"] == "visibility"
    assert q["timezone"] == "GMT"
    assert q["start_hour"] == "2026-01-10T00:00"
    assert q["end_hour"] == "2026-01-11T06:00"
    assert q["latitude"].split(",") == [f"{lat:.4f}" for _, lat in points]
    assert q["longitude"].split(",") == [f"{lon:.4f}" for lon, _ in points]
    assert q["latitude"].split(",")[1] == "28.0123"
    assert "gfs" not in url


def test_request_headers_and_single_call():
    opener = FakeOpener(body(THREE))
    _, stats = fetch(opener)
    assert len(opener.requests) == 1 and stats.weather_calls == 1 and stats.retries == 0
    req = opener.requests[0]
    assert req.get_header("User-agent") == USER_AGENT
    assert req.get_method() == "GET"
    assert opener.timeouts[0] == pytest.approx(5.0, abs=0.05)


# --- TC-037 / TC-038: parsing ----------------------------------------------------------


def test_tc037_three_point_list():
    snap, _ = fetch(FakeOpener(body(THREE)))
    assert len(snap.series) == 3
    assert snap.series[0].times_s == tuple(T0 + i * H for i in range(6))
    assert snap.series[1].values_m[0] == 200.0
    assert snap.series[2].values_m[-1] == 24140.0
    assert snap.model == "ecmwf_ifs"
    assert len(snap.grid_offset_km) == 3
    # Requested (77.2090, 28.6139) vs returned (77.25, 28.625): about 4.2 km.
    assert snap.grid_offset_km[0] == pytest.approx(4.2, abs=0.2)
    assert all(o >= 0 for o in snap.grid_offset_km)


def test_tc038_single_object_for_one_point():
    series, offsets = parse_response(body(SINGLE), ((77.2090, 28.6139),))
    assert len(series) == 1 and len(offsets) == 1
    assert series[0].values_m[2] == 400.0


def test_location_id_on_element_zero_equal_to_index_is_accepted():
    data = copy.deepcopy(THREE)
    data[0]["location_id"] = 0
    series, _ = parse_response(body(data), POINTS3)
    assert len(series) == 3


# --- TC-039: schema violations ------------------------------------------------------------


def _units_km(d):
    d[0]["hourly_units"]["visibility"] = "km"


def _two_for_three(d):
    d.pop()


def _bad_location_id(d):
    d[1]["location_id"] = 5


def _non_monotonic(d):
    d[0]["hourly"]["time"][2], d[0]["hourly"]["time"][3] = (
        d[0]["hourly"]["time"][3],
        d[0]["hourly"]["time"][2],
    )


def _offset_not_zero(d):
    d[2]["utc_offset_seconds"] = 19800


def _length_mismatch(d):
    d[1]["hourly"]["visibility"].pop()


def _time_with_zone(d):
    d[0]["hourly"]["time"][0] = "2026-01-10T00:00Z"


def _string_value(d):
    d[0]["hourly"]["visibility"][1] = "150"


def _bool_value(d):
    d[0]["hourly"]["visibility"][1] = True


def _missing_hourly(d):
    del d[1]["hourly"]


def _missing_latitude(d):
    del d[2]["latitude"]


def _empty_times(d):
    d[0]["hourly"]["time"] = []
    d[0]["hourly"]["visibility"] = []


@pytest.mark.parametrize(
    "mutate",
    [
        _units_km,
        _two_for_three,
        _bad_location_id,
        _non_monotonic,
        _offset_not_zero,
        _length_mismatch,
        _time_with_zone,
        _string_value,
        _bool_value,
        _missing_hourly,
        _missing_latitude,
        _empty_times,
    ],
)
def test_tc039_schema_violations(mutate):
    data = copy.deepcopy(THREE)
    mutate(data)
    with pytest.raises(AppError) as exc:
        parse_response(body(data), POINTS3)
    assert exc.value.code == "UPSTREAM_SCHEMA"


@pytest.mark.parametrize(
    "raw",
    [b"not json", b"\xff\xfe", json.dumps({"a": 1}).encode(), b"[]", b"null"],
)
def test_unparseable_or_wrong_shape(raw):
    with pytest.raises(AppError) as exc:
        parse_response(raw, POINTS3)
    assert exc.value.code == "UPSTREAM_SCHEMA"


def test_single_object_rejected_for_many_points():
    with pytest.raises(AppError) as exc:
        parse_response(body(SINGLE), POINTS3)
    assert exc.value.code == "UPSTREAM_SCHEMA"


def test_oversized_response_rejected():
    big = b" " * (MAX_RESPONSE_BYTES + 1)
    with pytest.raises(AppError) as exc:
        fetch(FakeOpener(big))
    assert exc.value.code == "UPSTREAM_SCHEMA"


# --- TC-040: HTTP errors and retries ------------------------------------------------------


def test_tc040_http_400_no_retry():
    opener = FakeOpener(http_error(400))
    with pytest.raises(AppError) as exc:
        fetch(opener)
    assert exc.value.code == "WEATHER_UNAVAILABLE"
    assert len(opener.requests) == 1
    assert exc.value.log_reason == "weather_http_400"


def test_tc040_http_429_no_retry():
    opener = FakeOpener(http_error(429, b"Too Many Requests"))
    with pytest.raises(AppError) as exc:
        fetch(opener)
    assert exc.value.code == "WEATHER_UNAVAILABLE"
    assert len(opener.requests) == 1


def test_tc040_503_then_200_succeeds_after_one_retry():
    opener = FakeOpener(http_error(503), body(THREE))
    snap, stats = fetch(opener)
    assert len(snap.series) == 3
    assert len(opener.requests) == 2 and stats.weather_calls == 2 and stats.retries == 1


def test_two_5xx_give_weather_unavailable_after_one_retry():
    opener = FakeOpener(http_error(502), http_error(503))
    with pytest.raises(AppError) as exc:
        fetch(opener)
    assert exc.value.code == "WEATHER_UNAVAILABLE"
    assert len(opener.requests) == 2


def test_tc040_timeout_is_retried():
    opener = FakeOpener(TimeoutError("timed out"), body(THREE))
    snap, stats = fetch(opener)
    assert stats.retries == 1 and len(snap.series) == 3


def test_urlerror_is_retried():
    opener = FakeOpener(urllib.error.URLError("dns"), body(THREE))
    _, stats = fetch(opener)
    assert stats.retries == 1


def test_no_retry_when_less_than_6_s_remain():
    opener = FakeOpener(http_error(503), body(THREE))
    with pytest.raises(AppError) as exc:
        fetch(opener, budget_s=5.5)
    assert exc.value.code == "WEATHER_UNAVAILABLE"
    assert len(opener.requests) == 1


def test_attempt_timeout_capped_by_remaining_time():
    opener = FakeOpener(body(THREE))
    fetch(opener, budget_s=3.0)
    assert opener.timeouts[0] == pytest.approx(2.0, abs=0.05)


def test_timeout_when_deadline_exhausted():
    opener = FakeOpener(body(THREE))
    with pytest.raises(AppError) as exc:
        fetch(opener, budget_s=0.5)
    assert exc.value.code == "TIMEOUT"
    assert opener.requests == []


def test_timeout_code_when_deadline_passes_during_call():
    now = [0.0]

    def clock():
        return now[0]

    class SlowOpener(FakeOpener):
        def __call__(self, request, timeout):
            now[0] += 20.0
            raise TimeoutError("slow")

    with pytest.raises(AppError) as exc:
        fetch(SlowOpener(), clock=clock)
    assert exc.value.code == "TIMEOUT"


# --- TC-041: missing values -------------------------------------------------------------


def test_tc041_null_negative_and_nan_become_missing():
    data = copy.deepcopy(THREE)
    data[0]["hourly"]["visibility"][1] = None
    data[1]["hourly"]["visibility"][2] = -5
    raw = json.dumps(data).replace("2400.0", "NaN", 1)
    series, _ = parse_response(raw.encode(), POINTS3)
    assert series[0].values_m[1] is None
    assert series[1].values_m[2] is None
    assert series[0].values_m[4] is None  # was 2400.0, replaced by literal NaN
    assert series[0].values_m[0] == 120.0


def test_infinity_literal_becomes_missing():
    raw = json.dumps(THREE).replace("8000.0", "Infinity", 1)
    series, _ = parse_response(raw.encode(), POINTS3)
    assert series[0].values_m[5] is None


def test_zero_visibility_is_kept():
    data = copy.deepcopy(THREE)
    data[0]["hourly"]["visibility"][0] = 0
    series, _ = parse_response(body(data), POINTS3)
    assert series[0].values_m[0] == 0.0


# --- TC-071: model run time (P1-2), best-effort, never raises ---------------------------

RUN_S = 1_797_703_200  # 2026-12-19T18:00Z; AUTHORED value in the documented field
META_OK = {"last_run_initialisation_time": RUN_S, "update_interval_seconds": 21600}


def run_time(opener, budget_s=18.0, clock=None, model="ecmwf_ifs"):
    deadline = Deadline(budget_s) if clock is None else Deadline(budget_s, clock=clock)
    return fetch_model_run_time(deadline, model=model, opener=opener)


def test_tc071_meta_url_is_fixed_per_model():
    assert meta_url("ecmwf_ifs") == (
        "https://api.open-meteo.com/data/ecmwf_ifs/static/meta.json"
    )


def test_tc071_ok_returns_epoch_seconds_with_one_request_and_2s_timeout():
    opener = FakeOpener(body(META_OK))
    assert run_time(opener) == RUN_S
    assert len(opener.requests) == 1
    assert opener.requests[0].full_url == meta_url("ecmwf_ifs")
    assert opener.requests[0].get_header("User-agent") == USER_AGENT
    assert opener.timeouts == [META_TIMEOUT_S] and META_TIMEOUT_S == 2.0


@pytest.mark.parametrize(
    "outcome",
    [
        http_error(404),
        http_error(503),
        TimeoutError("timed out"),
        urllib.error.URLError("unreachable"),
        ConnectionResetError(),
    ],
    ids=["404", "503", "timeout", "urlerror", "reset"],
)
def test_tc071_failures_give_none_without_retry(outcome):
    opener = FakeOpener(outcome)
    assert run_time(opener) is None
    assert len(opener.requests) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"last_run_initialisation_time": "1797703200"},
        {"last_run_initialisation_time": 1797703200.0},
        {"last_run_initialisation_time": True},
        {"last_run_initialisation_time": None},
        {"last_run_initialisation_time": 0},
        {"last_run_initialisation_time": -3600},
        {"last_run_initialisation_time": 10**13},
        {"other": 1},
        [RUN_S],
    ],
    ids=["string", "float", "bool", "null", "zero", "negative", "huge", "missing", "list"],
)
def test_tc071_non_integer_or_implausible_gives_none(payload):
    assert run_time(FakeOpener(body(payload))) is None


@pytest.mark.parametrize("raw", [b"", b"not json", b"\xff\xfe", b"{" * 5000])
def test_tc071_unparseable_gives_none(raw):
    assert run_time(FakeOpener(raw)) is None


def test_tc071_non_200_and_oversized_give_none():
    class Status204(FakeOpener):
        def __call__(self, request, timeout):
            super().__call__(request, timeout)
            return FakeResponse(body(META_OK), status=204)

    assert run_time(Status204(b"")) is None
    assert run_time(FakeOpener(b" " * (MAX_RESPONSE_BYTES + 1))) is None


def test_tc071_request_needs_three_seconds_left():
    opener = FakeOpener(body(META_OK))
    assert run_time(opener, budget_s=3.2) == RUN_S
    assert opener.timeouts == [2.0]


def test_tc071_no_request_when_under_three_seconds_remain():
    opener = FakeOpener()
    for budget_s in (2.9, 1.0, 0.0, -1.0):
        assert run_time(opener, budget_s=budget_s) is None
    assert opener.requests == []


@pytest.mark.parametrize("model", ["", "../x", "ecmwf_ifs/../../v1", "ECMWF IFS"])
def test_tc071_bad_model_name_makes_no_request(model):
    opener = FakeOpener()
    assert run_time(opener, model=model) is None
    assert opener.requests == []

