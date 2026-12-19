"""Amazon Location Routes V2 adapter (docs/04 §6.1).

One `calculate_routes` call per live analysis, with one manual retry that respects the
request deadline. The response is held in memory only: it is never stored, logged or
returned whole (AWS Service Terms §82). Only the fields the core needs leave this module.

Paths used (confirmed at Gate A, 19 Dec 2026):
    Routes[0].Summary.Distance / .Duration                     (metres / seconds)
    Routes[0].Legs[j].Type, .TravelMode                        (Vehicle / Car)
    Routes[0].Legs[j].Geometry.LineString                      ([lon, lat] pairs)
    Routes[0].Legs[j].VehicleLegDetails.Summary.Overview.Distance / .Duration
    PricingBucket, Notices[].Code, Legs[j].VehicleLegDetails.Notices[].Code
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)

from adapters.types import RouteFetch
from core.models import LonLat, RawLeg
from errors import AppError
from runtime import Deadline, RequestStats

CONNECT_TIMEOUT_S = 3
READ_TIMEOUT_S = 6
# botocore counts the first attempt: 1 means no automatic retries (checked in the contract
# tests). Retries happen here instead, so they can respect the request deadline.
CLIENT_CONFIG = Config(
    connect_timeout=CONNECT_TIMEOUT_S,
    read_timeout=READ_TIMEOUT_S,
    retries={"total_max_attempts": 1, "mode": "standard"},
)
MAX_ATTEMPTS = 2
RETRY_MIN_REMAINING_S = 8.0
SUMMARY_REL_TOL = 0.01

_TRANSIENT_CODES = frozenset({"ThrottlingException", "InternalServerException"})
_NETWORK_ERRORS = (EndpointConnectionError, ConnectTimeoutError, ReadTimeoutError)

type ClientFactory = Callable[[str], Any]

_clients: dict[str, Any] = {}


def _default_client(region: str) -> Any:
    """One client per region per execution environment, reused across warm invocations."""
    client = _clients.get(region)
    if client is None:
        client = boto3.client("geo-routes", region_name=region, config=CLIENT_CONFIG)
        _clients[region] = client
    return client


def request_params(origin: LonLat, destination: LonLat) -> dict[str, Any]:
    # Tolls are deliberately not requested: that would move the call to Premium pricing.
    return {
        "Origin": [origin[0], origin[1]],
        "Destination": [destination[0], destination[1]],
        "TravelMode": "Car",
        "LegGeometryFormat": "Simple",
        "LegAdditionalFeatures": ["Summary"],
        "MaxAlternatives": 0,
        "Traffic": {"Usage": "IgnoreTrafficData"},
    }


# --- response parsing ------------------------------------------------------------------------


def _schema(reason: str) -> AppError:
    return AppError("UPSTREAM_SCHEMA", log_reason=f"route_schema_{reason}")


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _get(obj: object, key: str, reason: str) -> Any:
    if not isinstance(obj, dict) or key not in obj:
        raise _schema(reason)
    return obj[key]


def _list(obj: object, reason: str) -> list[Any]:
    if not isinstance(obj, list):
        raise _schema(reason)
    return obj


def _notice_codes(notices: object) -> list[str]:
    if notices is None:
        return []
    return [n["Code"] for n in _list(notices, "notices")
            if isinstance(n, dict) and isinstance(n.get("Code"), str)]


def _coords(line_string: object) -> tuple[LonLat, ...]:
    points = _list(line_string, "linestring")
    if not points:
        raise _schema("linestring")
    out: list[LonLat] = []
    for p in points:
        if not (isinstance(p, list) and len(p) >= 2 and _is_number(p[0]) and _is_number(p[1])):
            raise _schema("linestring_point")
        out.append((float(p[0]), float(p[1])))
    return tuple(out)


def _leg(leg: object) -> tuple[RawLeg, list[str]]:
    leg_type = _get(leg, "Type", "leg_type")
    travel_mode = _get(leg, "TravelMode", "leg_mode")
    if not isinstance(leg_type, str) or not isinstance(travel_mode, str):
        raise _schema("leg_type")
    if leg_type != "Vehicle":
        # Ferry and pedestrian legs carry other detail blocks; the route is out of scope.
        raise AppError("UNSUPPORTED_ROUTE", log_reason="route_non_vehicle_leg")
    coords = _coords(_get(_get(leg, "Geometry", "geometry"), "LineString", "linestring"))
    details = _get(leg, "VehicleLegDetails", "vehicle_details")
    overview = _get(_get(details, "Summary", "leg_summary"), "Overview", "leg_overview")
    distance_m = _get(overview, "Distance", "leg_distance")
    duration_s = _get(overview, "Duration", "leg_duration")
    if not (_is_number(distance_m) and _is_number(duration_s)):
        raise _schema("leg_totals")
    notices = _notice_codes(details.get("Notices") if isinstance(details, dict) else None)
    return RawLeg(leg_type, travel_mode, coords, float(distance_m), float(duration_s)), notices


def parse_response(resp: object) -> RouteFetch:
    """Extract legs and metadata. Range checks are left to `core.route.normalize_route`."""
    routes = _list(_get(resp, "Routes", "routes"), "routes")
    if len(routes) != 1:
        raise _schema("route_count")
    route = routes[0]
    raw_legs = _list(_get(route, "Legs", "legs"), "legs")
    if not raw_legs:
        raise _schema("legs")

    legs: list[RawLeg] = []
    codes: list[str] = _notice_codes(resp.get("Notices") if isinstance(resp, dict) else None)
    for raw in raw_legs:
        leg, leg_codes = _leg(raw)
        legs.append(leg)
        codes.extend(leg_codes)

    summary_m = _get(_get(route, "Summary", "summary"), "Distance", "summary_distance")
    if not (_is_number(summary_m) and summary_m > 0):
        raise _schema("summary_distance")
    if abs(sum(leg.distance_m for leg in legs) - summary_m) > SUMMARY_REL_TOL * summary_m:
        raise _schema("summary_mismatch")

    bucket = resp.get("PricingBucket") if isinstance(resp, dict) else None
    return RouteFetch(
        legs=tuple(legs),
        pricing_bucket=bucket if isinstance(bucket, str) else None,
        notice_codes=tuple(sorted(set(codes))),
    )


# --- the call --------------------------------------------------------------------------------


def _classify(exc: Exception) -> tuple[bool, str]:
    """(transient, log_reason). Messages are never kept: they can echo request coordinates."""
    if isinstance(exc, ClientError):
        code = str(exc.response.get("Error", {}).get("Code", ""))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code == "AccessDeniedException":
            return False, "config_error"
        if code == "ValidationException":
            return False, "route_validation"
        if code in _TRANSIENT_CODES or (isinstance(status, int) and status >= 500):
            return True, f"route_{code or status}"
        return False, f"route_client_{code or status}"
    if isinstance(exc, _NETWORK_ERRORS):
        return True, f"route_network_{type(exc).__name__}"
    return False, f"route_sdk_{type(exc).__name__}"


def calculate_route(
    origin: LonLat,
    destination: LonLat,
    region: str,
    deadline: Deadline,
    stats: RequestStats,
    *,
    client_factory: ClientFactory | None = None,
) -> RouteFetch:
    """One car route, with at most one retry on throttling, 5xx or network errors."""
    client = (client_factory or _default_client)(region)
    params = request_params(origin, destination)
    for attempt in range(MAX_ATTEMPTS):
        if deadline.expired():
            raise AppError("TIMEOUT", log_reason="route_deadline")
        stats.route_calls += 1
        try:
            resp = client.calculate_routes(**params)
        except (ClientError, BotoCoreError) as exc:
            transient, reason = _classify(exc)
        else:
            return parse_response(resp)

        last = attempt == MAX_ATTEMPTS - 1
        if transient and not last and deadline.remaining_s() >= RETRY_MIN_REMAINING_S:
            stats.retries += 1
            continue
        if transient and deadline.expired():
            raise AppError("TIMEOUT", log_reason=reason) from None
        raise AppError("ROUTE_UNAVAILABLE", log_reason=reason) from None
    raise AssertionError("unreachable")  # pragma: no cover

