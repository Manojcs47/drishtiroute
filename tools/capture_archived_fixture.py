"""One-off capture of the P1-1 archived replay fixture `archived_fog_2025_12_30` (docs/04 §8.3).

Dev-only. It:
1. builds the AUTHORED route: one leg through approximate town centres (Delhi, Noida, Greater
   Noida, Jewar, Mathura, Agra). The distance is the polyline's haversine length and the
   duration assumes 70 km/h. Nothing comes from Amazon Location;
2. runs the real core sampler to get the bin midpoints (the loader rebuilds the same bins);
3. makes ONE request to the Open-Meteo Historical Forecast API (`models=ecmwf_ifs`,
   2025-12-30 00:00–12:00Z, `timezone=GMT`) and validates it with the production weather
   adapter's strict parser;
4. writes `src/fixtures/archived_fog_2025_12_30.json` with labels, capture time and CC BY 4.0
   attribution. Open-Meteo data is CC BY 4.0, which permits keeping it with attribution.

    .venv/bin/python tools/capture_archived_fixture.py [--dry-run]
"""

import argparse
import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from adapters.weather import USER_AGENT, parse_response  # noqa: E402
from core.models import RawLeg  # noqa: E402
from core.route import geo_length_m, normalize_route, sample_route  # noqa: E402

SCENARIO_ID = "archived_fog_2025_12_30"
OUT = ROOT / "src" / "fixtures" / f"{SCENARIO_ID}.json"
ARCHIVE_HOST = "historical-forecast-api.open-meteo.com"
TOWNS = [  # approximate town centres, authored (docs/04 §8.3)
    ("Delhi", 77.2090, 28.6139),
    ("Noida", 77.3910, 28.5355),
    ("Greater Noida", 77.5040, 28.4744),
    ("Jewar", 77.5560, 28.1300),
    ("Mathura", 77.6737, 27.4924),
    ("Agra", 78.0081, 27.1767),
]
SPEED_KMH = 70.0
START_HOUR, END_HOUR = "2025-12-30T00:00", "2025-12-30T12:00"
BASELINE = "2025-12-30T00:30:00Z"  # 06:00 IST


def authored_leg() -> dict:
    coords = [[lon, lat] for _, lon, lat in TOWNS]
    distance_m = round(geo_length_m([tuple(c) for c in coords]), 1)
    duration_s = round(distance_m / (SPEED_KMH / 3.6), 1)
    return {"coordinates": coords, "distance_m": distance_m, "duration_s": duration_s}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print a summary; do not write")
    args = ap.parse_args()

    leg = authored_leg()
    route = normalize_route(
        [RawLeg("Vehicle", "Car", tuple(tuple(c) for c in leg["coordinates"]),
                leg["distance_m"], leg["duration_s"])],
        source="synthetic",
    )
    bins = sample_route(route)
    points = [(b.mid_lon, b.mid_lat) for b in bins]
    print(f"route {route.distance_m / 1000:.1f} km, {route.duration_s / 3600:.2f} h, "
          f"{len(bins)} bins")

    params = [
        ("latitude", ",".join(f"{lat:.4f}" for _, lat in points)),
        ("longitude", ",".join(f"{lon:.4f}" for lon, _ in points)),
        ("hourly", "visibility"),
        ("models", "ecmwf_ifs"),
        ("timezone", "GMT"),
        ("start_hour", START_HOUR),
        ("end_hour", END_HOUR),
    ]
    url = f"https://{ARCHIVE_HOST}/v1/forecast?{urlencode(params, safe=',:')}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    retrieved = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (fixed https host)
        raw = resp.read(1_000_001)
    series, offsets = parse_response(raw, points)

    times = series[0].times_s
    assert all(s.times_s == times for s in series), "series times differ between points"
    times_utc = [datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ") for t in times]
    rows = [list(s.values_m) for s in series]
    print(f"hours {times_utc[0]} .. {times_utc[-1]} ({len(times)}), grid offsets "
          f"{min(offsets):.1f}–{max(offsets):.1f} km, missing "
          f"{sum(v is None for r in rows for v in r)}")
    for b, r in zip(bins, rows, strict=True):
        km = (b.start_m + b.end_m) / 2000
        print(f"  bin {b.index} @ {km:6.1f} km: " + " ".join(
            "  —  " if v is None else f"{v:5.0f}" for v in r))

    fixture = {
        "schema_version": 1,
        "scenario_id": SCENARIO_ID,
        "source": "archived_model",
        "label": "Archived model output — not observations (fog night, 30 Dec 2025)",
        "description": (
            "Archived ECMWF IFS visibility for the morning of 30 Dec 2025, retrieved from the "
            "Open-Meteo Historical Forecast API, which stitches the first hours of successive "
            "model runs. These are stitched short-lead forecasts, not observations and not what "
            "a forecast issued the evening before would have shown. The route is an authored, "
            "approximate Delhi–Agra corridor through town centres (not Amazon Location output); "
            f"its duration assumes {SPEED_KMH:.0f} km/h."
        ),
        "baseline_departure_utc": BASELINE,
        "route": {
            "label": "Approximate Delhi → Agra corridor via town centres "
                     f"({route.distance_m / 1000:.0f} km, authored)",
            "legs": [leg],
        },
        "weather": {
            "times_utc": times_utc,
            "visibility_m": rows,
            "model": "ecmwf_ifs",
            "retrieved_utc": retrieved,
            "archive_api": ARCHIVE_HOST,
        },
        "notes": [
            "Archived model output — not observations.",
            "Stitched short-lead forecasts from the Open-Meteo Historical Forecast API "
            f"({START_HOUR}Z to {END_HOUR}Z, models=ecmwf_ifs), captured {retrieved} by "
            "tools/capture_archived_fixture.py.",
            "Route authored through approximate town centres (Delhi, Noida, Greater Noida, Jewar, "
            f"Mathura, Agra); duration assumes {SPEED_KMH:.0f} km/h. Not Amazon Location output.",
            f"Model grid points are {min(offsets):.1f}–{max(offsets):.1f} km from the segment "
            "midpoints.",
        ],
        "attribution": [
            {"text": "Weather data by Open-Meteo.com (CC BY 4.0); model: ECMWF IFS, via the "
                     "Historical Forecast API", "url": "https://open-meteo.com/"},
            {"text": "Licence: Creative Commons Attribution 4.0 (CC BY 4.0)",
             "url": "https://creativecommons.org/licenses/by/4.0/"},
        ],
    }
    if args.dry_run:
        print("dry run: nothing written")
        return
    OUT.write_text(json.dumps(fixture, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
