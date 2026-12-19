"""T-20: Amazon Location Routes V2 adapter against authored payloads (TC-032 … TC-035).

No network: the Stubber and the fake clients answer every call. All route data is AUTHORED.
"""

import copy
import json
from pathlib import Path

import boto3
import pytest
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError
from botocore.stub import Stubber

from adapters import location
from adapters.location import CLIENT_CONFIG, calculate_route, parse_response, request_params
from core.models import RawLeg
from errors import AppError
from handler import handle
from runtime import Deadline, RequestStats
from tests.integration.support import (
    LIVE_ENV,
    FakeContext,
    FakeWeather,
    body_of,
    event,
    providers,
)

DATA = Path(__file__).resolve().parents[1] / "data"
TWO_LEGS = json.loads((DATA / "route_two_legs.json").read_text())["response"]
ORIGIN = (77.2090, 28.6139)
DEST = (78.0081, 27.1767)
REGION = "ap-south-1"


def real_client(config=CLIENT_CONFIG):
    # Dummy credentials: nothing is ever sent (Stubber or before-send answers first).
    return boto3.client(
        "geo-routes",
        region_name=REGION,
        config=config,
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )


def stubbed(responses):
    """A real client whose calls are answered in order by ``responses``."""
    client = real_client()
    stub = Stubber(client)
    expected = request_params(ORIGIN, DEST)
    for r in responses:
        if isinstance(r, tuple):
            code, status = r
            stub.add_client_error(
                "calculate_routes",
                service_error_code=code,
                http_status_code=status,
                expected_params=expected,
            )
        else:
            stub.add_response("calculate_routes", r, expected)
    stub.activate()
    return client, stub


def fetch(client, budget_s=20.0, clock=None):
    stats = RequestStats()
    deadline = Deadline(budget_s, clock) if clock else Deadline(budget_s)
    result = calculate_route(
        ORIGIN, DEST, REGION, deadline, stats, client_factory=lambda _region: client
    )
    return result, stats


def leg_details(resp, j):
    return resp["Routes"][0]["Legs"][j]


# --- TC-032: exact request, exactly one call -------------------------------------------------


def test_tc032_exact_parameters_and_one_call():
    client, stub = stubbed([TWO_LEGS])
    _, stats = fetch(client)
    stub.assert_no_pending_responses()
    assert stats.route_calls == 1
    assert stats.retries == 0


def test_tc032_request_shape():
    p = request_params(ORIGIN, DEST)
    assert p == {
        "Origin": [77.2090, 28.6139],
        "Destination": [78.0081, 27.1767],
        "TravelMode": "Car",
        "LegGeometryFormat": "Simple",
        "LegAdditionalFeatures": ["Summary"],
        "MaxAlternatives": 0,
        "Traffic": {"Usage": "IgnoreTrafficData"},
    }
    assert "Tolls" not in json.dumps(p)  # Tolls would move the call to Premium pricing


def test_client_config_matches_docs():
    assert CLIENT_CONFIG.connect_timeout == 3
    assert CLIENT_CONFIG.read_timeout == 6
    assert CLIENT_CONFIG.retries == {"total_max_attempts": 1, "mode": "standard"}


# --- T-20 step 4: botocore counts the first attempt in total_max_attempts --------------------


class _Raw:
    def __init__(self, data):
        self._data = data

    def stream(self, **_kw):
        yield self._data


def _count_sends(total_max_attempts, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)  # skip botocore's retry backoff
    client = real_client(
        Config(retries={"total_max_attempts": total_max_attempts, "mode": "standard"})
    )
    sends = []

    def before_send(request, **_kw):
        sends.append(1)
        return AWSResponse(
            request.url,
            500,
            {"x-amzn-ErrorType": "InternalServerException", "Content-Type": "application/json"},
            _Raw(b'{"message":"authored"}'),
        )

    client.meta.events.register("before-send.geo-routes.CalculateRoutes", before_send)
    with pytest.raises(ClientError):
        client.calculate_routes(**request_params(ORIGIN, DEST))
    return len(sends)


def test_total_max_attempts_one_means_a_single_attempt(monkeypatch):
    assert _count_sends(1, monkeypatch) == 1


def test_total_max_attempts_counts_the_first_attempt(monkeypatch):
    assert _count_sends(2, monkeypatch) == 2


# --- TC-033: authored two-leg response normalizes --------------------------------------------


def test_tc033_two_legs_normalized():
    client, _ = stubbed([TWO_LEGS])
    result, _ = fetch(client)
    assert result.pricing_bucket == "Core"
    assert result.notice_codes == ()
    assert result.legs == (
        RawLeg("Vehicle", "Car", ((77.21, 28.61), (77.40, 28.30), (77.55, 27.95)), 110000, 7200),
        RawLeg("Vehicle", "Car", ((77.55, 27.95), (77.70, 27.60), (78.00, 27.18)), 110000, 7200),
    )


def test_tc033_summary_cross_check_within_one_percent_passes():
    resp = copy.deepcopy(TWO_LEGS)
    resp["Routes"][0]["Summary"]["Distance"] = 222_000  # legs sum to 220 km: 0.9 % off
    assert len(parse_response(resp).legs) == 2


def test_tc033_summary_cross_check_beyond_one_percent_fails():
    resp = copy.deepcopy(TWO_LEGS)
    resp["Routes"][0]["Summary"]["Distance"] = 224_000  # 1.8 % off
    with pytest.raises(AppError) as e:
        parse_response(resp)
    assert e.value.code == "UPSTREAM_SCHEMA"


def test_notice_codes_collected_from_route_and_legs():
    resp = copy.deepcopy(TWO_LEGS)
    resp["Notices"] = [{"Code": "OtherNotice", "Impact": "Low"}]
    leg_details(resp, 1)["VehicleLegDetails"]["Notices"] = [
        {"Code": "ViolatedAvoidTollRoad", "Details": [], "Impact": "High"},
        {"Code": "OtherNotice", "Details": []},
    ]
    assert parse_response(resp).notice_codes == ("OtherNotice", "ViolatedAvoidTollRoad")


# --- TC-034: unsupported routes and schema faults --------------------------------------------


def _mutated(mutate):
    resp = copy.deepcopy(TWO_LEGS)
    mutate(resp)
    return resp


def _ferry(resp):
    leg = leg_details(resp, 1)
    leg["Type"] = "Ferry"
    leg["TravelMode"] = "Ferry"
    leg["FerryLegDetails"] = leg.pop("VehicleLegDetails")


def _no_linestring(resp):
    del leg_details(resp, 0)["Geometry"]["LineString"]


def _zero_distance(resp):
    leg_details(resp, 0)["VehicleLegDetails"]["Summary"]["Overview"]["Distance"] = 0
    leg_details(resp, 1)["VehicleLegDetails"]["Summary"]["Overview"]["Distance"] = 220_000


def _long(resp):  # 450 km
    for j in (0, 1):
        leg_details(resp, j)["VehicleLegDetails"]["Summary"]["Overview"]["Distance"] = 225_000
    resp["Routes"][0]["Summary"]["Distance"] = 450_000


def _nine_hours(resp):
    for j in (0, 1):
        leg_details(resp, j)["VehicleLegDetails"]["Summary"]["Overview"]["Duration"] = 16_200


def _two_routes(resp):
    resp["Routes"].append(copy.deepcopy(resp["Routes"][0]))


def _no_overview(resp):
    del leg_details(resp, 0)["VehicleLegDetails"]["Summary"]["Overview"]


def _string_distance(resp):
    leg_details(resp, 0)["VehicleLegDetails"]["Summary"]["Overview"]["Distance"] = "110000"


def _bad_point(resp):
    leg_details(resp, 0)["Geometry"]["LineString"][1] = [77.4]


@pytest.mark.parametrize(
    "mutate,code",
    [
        (_ferry, "UNSUPPORTED_ROUTE"),
        (_no_linestring, "UPSTREAM_SCHEMA"),
        (_zero_distance, "UPSTREAM_SCHEMA"),
        (_long, "UNSUPPORTED_ROUTE"),
        (_nine_hours, "UNSUPPORTED_ROUTE"),
        (_two_routes, "UPSTREAM_SCHEMA"),
        (_no_overview, "UPSTREAM_SCHEMA"),
        (_string_distance, "UPSTREAM_SCHEMA"),
        (_bad_point, "UPSTREAM_SCHEMA"),
    ],
)
def test_tc034_codes_through_the_handler(mutate, code):
    """Adapter plus core plus handler mapping: the public code is what the user sees."""
    resp = _mutated(mutate)
    weather = FakeWeather()

    def route(corridor, region, deadline, stats):
        return calculate_route(
            corridor.origin,
            corridor.destination,
            region,
            deadline,
            stats,
            client_factory=lambda _r: _FakeClient([resp]),
        )

    out = handle(
        event(body={"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}),
        FakeContext(),
        providers(route=route, weather=weather),
        environ=LIVE_ENV,
    )
    b = body_of(out)
    assert b["status"] == "error"
    assert b["error"]["code"] == code
    assert weather.calls == []  # no weather call after a route failure
    assert "77.2" not in out["body"]  # coordinates never reach the response


# --- TC-035: retries, access errors and the deadline -----------------------------------------


class _FakeClient:
    """Answers calls in order; an Exception item is raised. Optionally advances a clock."""

    def __init__(self, items, clock=None, advance_s=0.0):
        self.items = list(items)
        self.clock = clock
        self.advance_s = advance_s
        self.calls = 0

    def calculate_routes(self, **_params):
        self.calls += 1
        if self.clock is not None:
            self.clock[0] += self.advance_s
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client_error(code, status):
    return ClientError(
        {"Error": {"Code": code, "Message": "authored"},
         "ResponseMetadata": {"HTTPStatusCode": status}},
        "CalculateRoutes",
    )


def test_tc035_throttling_then_success_retries_once():
    client, stub = stubbed([("ThrottlingException", 429), TWO_LEGS])
    result, stats = fetch(client)
    stub.assert_no_pending_responses()
    assert len(result.legs) == 2
    assert stats.route_calls == 2
    assert stats.retries == 1


def test_tc035_server_error_then_success_retries_once():
    client, _ = stubbed([("InternalServerException", 500), TWO_LEGS])
    _, stats = fetch(client)
    assert stats.route_calls == 2


def test_tc035_two_transient_errors_give_route_unavailable():
    client, _ = stubbed([("ThrottlingException", 429), ("ThrottlingException", 429)])
    with pytest.raises(AppError) as e:
        fetch(client)
    assert e.value.code == "ROUTE_UNAVAILABLE"


@pytest.mark.parametrize(
    "code,status,reason",
    [
        ("AccessDeniedException", 403, "config_error"),
        ("ValidationException", 400, "route_validation"),
    ],
)
def test_tc035_access_denied_and_validation_do_not_retry(code, status, reason):
    client, stub = stubbed([(code, status)])
    stats = RequestStats()
    with pytest.raises(AppError) as e:
        calculate_route(ORIGIN, DEST, REGION, Deadline(20.0), stats,
                        client_factory=lambda _r: client)
    stub.assert_no_pending_responses()
    assert e.value.code == "ROUTE_UNAVAILABLE"
    assert e.value.log_reason == reason
    assert stats.route_calls == 1
    assert stats.retries == 0


def test_tc035_read_timeout_retries_when_eight_seconds_remain():
    clock = [0.0]
    client = _FakeClient(
        [ReadTimeoutError(endpoint_url="https://authored.invalid"), TWO_LEGS],
        clock=clock,
        advance_s=6.0,
    )
    result, stats = fetch(client, budget_s=20.0, clock=lambda: clock[0])
    assert len(result.legs) == 2
    assert stats.route_calls == 2  # 14 s remained after the timeout


def test_tc035_no_retry_below_eight_seconds():
    clock = [0.0]
    client = _FakeClient(
        [EndpointConnectionError(endpoint_url="https://authored.invalid"), TWO_LEGS],
        clock=clock,
        advance_s=6.0,
    )
    with pytest.raises(AppError) as e:
        fetch(client, budget_s=13.0, clock=lambda: clock[0])  # 7 s left after the failure
    assert e.value.code == "ROUTE_UNAVAILABLE"
    assert client.calls == 1


def test_tc035_deadline_exhausted_becomes_timeout():
    clock = [0.0]
    client = _FakeClient(
        [ReadTimeoutError(endpoint_url="https://authored.invalid")], clock=clock, advance_s=6.0
    )
    with pytest.raises(AppError) as e:
        fetch(client, budget_s=5.0, clock=lambda: clock[0])
    assert e.value.code == "TIMEOUT"
    assert client.calls == 1


def test_expired_deadline_makes_no_call():
    clock = [10.0]
    client = _FakeClient([TWO_LEGS])
    deadline = Deadline(1.0, lambda: clock[0])
    clock[0] = 20.0
    with pytest.raises(AppError) as e:
        calculate_route(ORIGIN, DEST, REGION, deadline, RequestStats(),
                        client_factory=lambda _r: client)
    assert e.value.code == "TIMEOUT"
    assert client.calls == 0


def test_error_reasons_never_carry_provider_text():
    client = _FakeClient([client_error("AccessDeniedException", 403)])
    with pytest.raises(AppError) as e:
        fetch(client)
    assert "authored" not in (e.value.log_reason or "")
    assert e.value.__cause__ is None and e.value.__suppress_context__


def test_default_client_is_cached_per_region(monkeypatch):
    made = []
    monkeypatch.setattr(location, "_clients", {})
    monkeypatch.setattr(
        location.boto3, "client", lambda *a, **kw: made.append((a, kw)) or object()
    )
    first = location._default_client(REGION)
    assert location._default_client(REGION) is first
    assert len(made) == 1
    assert made[0][0] == ("geo-routes",)
    assert made[0][1]["config"] is CLIENT_CONFIG
