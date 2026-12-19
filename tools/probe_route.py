"""Gate A probe: one Amazon Location Routes V2 call for a preset corridor.

Dev-only. Prints a summary only: counts, key names, rounded totals, pricing bucket
and notice codes. It never prints coordinates and never writes the response to disk
(AWS Service Terms §82).

Usage:
    AWS_PROFILE=drishtiroute-dev .venv/bin/python tools/probe_route.py [corridor_id]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config

REGION = "ap-south-1"
CORRIDORS_PATH = Path(__file__).resolve().parent.parent / "src" / "corridors.json"
PLAUSIBLE_KM = (200.0, 260.0)
PLAUSIBLE_H = (2.0, 5.0)  # widened from 3–5 h after Gate A (19 Dec 2026); free-flow time


def _summarise(resp: dict[str, Any]) -> tuple[list[str], bool]:
    lines: list[str] = []
    ok = True
    routes = resp.get("Routes") or []
    lines.append(f"routes: {len(routes)}")
    lines.append(f"pricing_bucket: {resp.get('PricingBucket')}")
    if len(routes) != 1:
        return lines + ["FAIL: expected exactly 1 route"], False

    route = routes[0]
    legs = route.get("Legs") or []
    lines.append(f"legs: {len(legs)}")
    for j, leg in enumerate(legs):
        line_string = (leg.get("Geometry") or {}).get("LineString")
        overview = (
            ((leg.get("VehicleLegDetails") or {}).get("Summary") or {}).get("Overview") or {}
        )
        notices = (leg.get("VehicleLegDetails") or {}).get("Notices") or []
        lines.append(
            f"leg[{j}]: type={leg.get('Type')} travel_mode={leg.get('TravelMode')} "
            f"linestring={'present' if line_string else 'missing'} "
            f"vertices={len(line_string) if line_string else 0} "
            f"overview_keys={sorted(overview)} "
            f"notice_codes={sorted({n.get('Code') for n in notices})}"
        )
        if leg.get("Type") != "Vehicle" or leg.get("TravelMode") != "Car" or not line_string:
            ok = False

    route_notices = route.get("Notices") or resp.get("Notices") or []
    lines.append(f"route_notice_codes: {sorted({n.get('Code') for n in route_notices})}")

    summary = route.get("Summary") or {}
    distance_m = summary.get("Distance")
    duration_s = summary.get("Duration")
    if not isinstance(distance_m, (int, float)) or not isinstance(duration_s, (int, float)):
        return lines + ["FAIL: Summary.Distance/Duration missing or non-numeric"], False
    km, h = distance_m / 1000.0, duration_s / 3600.0
    lines.append(f"summary: {km:.1f} km, {h:.2f} h (assuming metres and seconds)")
    if not (PLAUSIBLE_KM[0] <= km <= PLAUSIBLE_KM[1] and PLAUSIBLE_H[0] <= h <= PLAUSIBLE_H[1]):
        lines.append(f"FAIL: totals outside plausible {PLAUSIBLE_KM} km / {PLAUSIBLE_H} h")
        ok = False
    return lines, ok


def load_corridor(corridor_id: str) -> dict[str, Any]:
    return json.loads(CORRIDORS_PATH.read_text())["corridors"][corridor_id]


def calculate_route(corridor: dict[str, Any]) -> dict[str, Any]:
    """One CalculateRoutes call with the docs/04 §6.1 parameters. The caller must not persist it."""
    client = boto3.client(
        "geo-routes",
        region_name=REGION,
        config=Config(connect_timeout=3, read_timeout=6,
                      retries={"total_max_attempts": 1, "mode": "standard"}),
    )
    return client.calculate_routes(
        Origin=corridor["origin"],
        Destination=corridor["destination"],
        TravelMode="Car",
        LegGeometryFormat="Simple",
        LegAdditionalFeatures=["Summary"],
        MaxAlternatives=0,
        Traffic={"Usage": "IgnoreTrafficData"},
    )


def identity_name() -> str:
    return boto3.client("sts").get_caller_identity()["Arn"].split(":")[-1]


def main(argv: list[str]) -> int:
    corridor_id = argv[1] if len(argv) > 1 else "delhi_agra"
    corridor = load_corridor(corridor_id)
    print(f"identity: {identity_name()}")
    resp = calculate_route(corridor)
    lines, ok = _summarise(resp)
    del resp  # nothing from the provider is kept
    print(f"corridor: {corridor_id}")
    print("\n".join(lines))
    print("GATE A: PASS" if ok else "GATE A: FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
