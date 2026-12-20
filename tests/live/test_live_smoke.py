"""TC-066 live smoke (opt-in): real Amazon Location and Open-Meteo.

    AWS_PROFILE=drishtiroute-dev pytest -m live -s tests/live            # local handler only
    DRISHTIROUTE_URL=https://<api>.execute-api.ap-south-1.amazonaws.com \\
        AWS_PROFILE=drishtiroute-dev pytest -m live -s tests/live        # plus the cloud URL

Each live analysis makes exactly one route call and one weather call. Only aggregates are
printed (status, rounded totals, counts, timings); nothing from a provider is written to
disk or kept (AWS Service Terms §82).
"""

import json
import os
import time
import urllib.error
import urllib.request

import pytest

from handler import DEFAULT_PROVIDERS, handle
from tests.api_schema import validate_error, validate_success

pytestmark = pytest.mark.live

LIVE = {"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}
# TC-072: delhi_karnal is smoke-tested here before it is enabled (FR-030).
CORRIDOR_IDS = ("delhi_agra", "delhi_karnal")
REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1", "max_delay_hours": 4}
ENV = {"LIVE_ENABLED": "true", "WEATHER_MODEL": "ecmwf_ifs", "AWS_REGION": "ap-south-1"}
URL = os.environ.get("DRISHTIROUTE_URL", "").rstrip("/")


class _Ctx:
    aws_request_id = "live-smoke-local"

    def get_remaining_time_in_millis(self):
        return 25_000


def _event(body):
    return {
        "version": "2.0",
        "rawPath": "/analyse",
        "headers": {"content-type": "application/json"},
        "requestContext": {"http": {"method": "POST"}},
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


def _check_tc066(b):
    """TC-066: plausible route, N bins, and full coverage or an explicit insufficient_data."""
    validate_success(b, "live")
    r = b["route"]
    assert 40_000 <= r["distance_m"] <= 400_000
    assert 0 < r["nominal_duration_s"] <= 8 * 3600
    assert r["bin_count"] == min(16, max(4, -(-int(r["distance_m"]) // 20_000)))
    full = all(c["rankable"] for c in b["candidates"])
    assert full or b["status"] == "insufficient_data"


def _summary(where, b, elapsed_s):
    r = b["route"]
    worst = [c["burden"]["max"] if c["burden"] else None for c in b["candidates"]]
    min_vis = [c["min_visibility_m"] for c in b["candidates"]]
    print(
        f"\n[{where}] status={b['status']} selected={b['selected_candidate_id']} "
        f"reason={b['selection']['reason_code']} km={r['distance_m'] / 1000:.1f} "
        f"h={r['nominal_duration_s'] / 3600:.2f} bins={r['bin_count']} "
        f"candidates={len(b['candidates'])} worst_case_eqkm={worst} min_vis_m={min_vis} "
        f"grid_offset_km_max={max(x['grid_offset_km'] for x in r['bins']):.1f} "
        f"model_run_utc={b['provenance']['model_run_utc']} "
        f"warnings={sorted(w['code'] for w in b['warnings'])} elapsed_s={elapsed_s:.2f}"
    )


@pytest.mark.parametrize("corridor_id", CORRIDOR_IDS)
def test_local_live_analysis(corridor_id):
    t = time.monotonic()
    body = {**LIVE, "corridor_id": corridor_id}
    out = handle(_event(body), _Ctx(), DEFAULT_PROVIDERS, environ=ENV)
    elapsed = time.monotonic() - t
    b = json.loads(out["body"])
    if out["statusCode"] != 200:
        validate_error(b, out["statusCode"])
        pytest.fail(f"live analysis returned {b['error']['code']}")
    _check_tc066(b)
    assert b["route"]["corridor_id"] == corridor_id
    _summary(f"local {corridor_id}", b, elapsed)


def _post(body):
    req = urllib.request.Request(
        URL + "/analyse",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
        method="POST",
    )
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    return status, json.loads(raw), time.monotonic() - t


@pytest.mark.skipif(not URL, reason="DRISHTIROUTE_URL not set")
def test_cloud_replay_and_live():
    status, b, elapsed = _post(REPLAY)
    assert status == 200
    validate_success(b, "replay")
    print(f"\n[cloud replay] status={b['status']} selected={b['selected_candidate_id']} "
          f"elapsed_s={elapsed:.2f}")

    time.sleep(1.5)  # POST /analyse is throttled to 1 rps
    status, b, elapsed = _post(LIVE)
    if status != 200:
        validate_error(b, status)
        pytest.fail(f"cloud live returned {status} {b['error']['code']}")
    _check_tc066(b)
    _summary("cloud", b, elapsed)


@pytest.mark.skipif(not URL, reason="DRISHTIROUTE_URL not set")
def test_cloud_static_page():
    with urllib.request.urlopen(URL + "/", timeout=10) as resp:
        assert resp.status == 200
        assert resp.headers["Content-Type"].startswith("text/html")
        assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
