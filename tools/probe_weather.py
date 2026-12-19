"""Gate B probe: Open-Meteo ecmwf_ifs visibility at the real route's bin midpoints.

Dev-only. Makes one Amazon Location route call (held in memory only, never printed or
saved) to get the real geometry, samples bin midpoints with the core, then makes one
batched forecast request through `adapters.weather.fetch_visibility`, so the adapter's
validation runs too. Prints per-point summary statistics only; stores nothing.

Flags:
  data_valid                 the adapter accepted the response (list of N, units m, UTC)
                             and every point has a value for every hour of the window
  useful_variation_observed  at least one point has samples both below and at/above the
                             1000 m cutoff inside the window, so departure time can matter

Usage:
    AWS_PROFILE=drishtiroute-dev .venv/bin/python tools/probe_weather.py [corridor_id] [hours]
"""

from __future__ import annotations

import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from probe_route import calculate_route, identity_name, load_corridor  # noqa: E402

from adapters.weather import fetch_visibility  # noqa: E402
from core.exposure import CUTOFF_M  # noqa: E402
from core.models import RawLeg  # noqa: E402
from core.route import normalize_route, sample_route  # noqa: E402
from runtime import Deadline, RequestStats  # noqa: E402

HOUR_S = 3600


def _raw_legs(resp: dict) -> list[RawLeg]:
    legs = resp["Routes"][0]["Legs"]
    return [
        RawLeg(
            type=leg["Type"],
            travel_mode=leg["TravelMode"],
            coords=tuple((float(p[0]), float(p[1])) for p in leg["Geometry"]["LineString"]),
            distance_m=float(leg["VehicleLegDetails"]["Summary"]["Overview"]["Distance"]),
            duration_s=float(leg["VehicleLegDetails"]["Summary"]["Overview"]["Duration"]),
        )
        for leg in legs
    ]


def main(argv: list[str]) -> int:
    corridor_id = argv[1] if len(argv) > 1 else "delhi_agra"
    hours = int(argv[2]) if len(argv) > 2 else 30
    print(f"identity: {identity_name()}")

    resp = calculate_route(load_corridor(corridor_id))
    route = normalize_route(_raw_legs(resp), "amazon_location")
    del resp  # nothing from the route provider is kept
    bins = sample_route(route)
    points = [(b.mid_lon, b.mid_lat) for b in bins]
    print(f"corridor: {corridor_id}, route {route.distance_m / 1000:.1f} km, bins: {len(bins)}")

    now_s = int(time.time())
    start_s = (now_s // HOUR_S) * HOUR_S
    end_s = start_s + hours * HOUR_S
    expected = list(range(start_s, end_s + 1, HOUR_S))

    def iso(t: int) -> str:
        return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%MZ")

    print(f"window: {iso(start_s)} .. {iso(end_s)} ({len(expected)} hourly samples expected)")

    snap = fetch_visibility(points, start_s, end_s, Deadline(20.0), RequestStats())
    print(f"model: {snap.model}, series returned: {len(snap.series)} (requested {len(points)})")

    data_valid = len(snap.series) == len(points)
    useful = False
    print("bin  km_mid  n  missing  min_m     max_m     distinct  below_cutoff  grid_off_km")
    for b, s, off in zip(bins, snap.series, snap.grid_offset_km, strict=True):
        by_time = dict(zip(s.times_s, s.values_m, strict=True))
        vals = [by_time.get(t) for t in expected]
        present = [v for v in vals if v is not None]
        missing = len(vals) - len(present)
        if missing:
            data_valid = False
        lo = min(present) if present else float("nan")
        hi = max(present) if present else float("nan")
        below = sum(1 for v in present if v < CUTOFF_M)
        if below and any(v >= CUTOFF_M for v in present):
            useful = True
        km_mid = (b.start_m + b.end_m) / 2000
        print(
            f"{b.index:>3}  {km_mid:6.1f}  {len(vals):>2}  {missing:>7}  {lo:8.0f}  {hi:8.0f}  "
            f"{len(set(present)):>8}  {below:>12}  {off:11.1f}"
        )

    print(f"data_valid: {data_valid}")
    print(f"useful_variation_observed: {useful}")
    print("GATE B: PASS" if data_valid else "GATE B: FAIL")
    return 0 if data_valid else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
