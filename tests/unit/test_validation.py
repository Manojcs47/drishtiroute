"""V1–V9 request validation (TC-043, TC-080) at the unit level."""

import base64
import json
from datetime import UTC, datetime

import pytest

from errors import AppError
from validation import parse_request

NOW = datetime(2026, 12, 18, 18, 0, tzinfo=UTC).timestamp()
CORRIDORS = {"delhi_agra"}
SCENARIOS = {"morning_fog_v1"}


def ev(body, content_type="application/json", b64=False, raw=False):
    text = body if raw else json.dumps(body)
    if b64:
        text = base64.b64encode(text.encode()).decode()
    headers = {} if content_type is None else {"content-type": content_type}
    return {"headers": headers, "body": text, "isBase64Encoded": b64}


def parse(e, now=NOW):
    return parse_request(e, now, CORRIDORS, SCENARIOS)


def bad(e, now=NOW):
    with pytest.raises(AppError) as exc:
        parse(e, now)
    assert exc.value.code == "BAD_INPUT"
    assert exc.value.http_status == 400
    return exc.value.field


LIVE = {"mode": "live", "corridor_id": "delhi_agra"}
REPLAY = {"mode": "replay", "scenario_id": "morning_fog_v1"}


def test_valid_live_defaults():
    r = parse(ev(LIVE))
    assert (r.mode, r.corridor_id, r.scenario_id) == ("live", "delhi_agra", None)
    assert r.max_delay_hours == 4 and r.baseline_s is None


def test_valid_replay():
    r = parse(ev({**REPLAY, "max_delay_hours": 0}))
    assert (r.mode, r.scenario_id, r.corridor_id, r.max_delay_hours) == (
        "replay",
        "morning_fog_v1",
        None,
        0,
    )


def test_content_type_with_charset_and_case_insensitive_header():
    e = ev(LIVE, content_type=None)
    e["headers"] = {"Content-Type": "application/json; charset=utf-8"}
    assert parse(e).mode == "live"


def test_base64_body_accepted():
    assert parse(ev(LIVE, b64=True)).corridor_id == "delhi_agra"


# --- V1 … V3 ------------------------------------------------------------------------


@pytest.mark.parametrize("ct", [None, "text/plain", "application/x-www-form-urlencoded", ""])
def test_v1_content_type(ct):
    assert bad(ev(LIVE, content_type=ct)) == "content-type"


def test_v2_body_too_large():
    big = {**LIVE, "corridor_id": "x" * 5000}
    assert bad(ev(big)) == "body"


def test_v2_body_too_large_after_base64_decoding():
    text = json.dumps({**LIVE, "pad": "x" * 4100})
    assert bad(ev(text, raw=True, b64=True)) == "body"


def test_v2_exactly_4096_bytes_is_allowed_size():
    text = json.dumps(LIVE)
    text = text[:-1] + " " * (4096 - len(text)) + "}"
    assert len(text.encode()) == 4096
    assert parse(ev(text, raw=True)).mode == "live"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        '{"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": NaN}',
        '{"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": Infinity}',
        '{"mode": "live", "mode": "replay", "corridor_id": "delhi_agra"}',
        '["live"]',
        '"live"',
        "null",
    ],
)
def test_v3_body_must_be_json_object(text):
    assert bad(ev(text, raw=True)) == "body"


def test_v3_invalid_base64():
    e = ev(LIVE)
    e["isBase64Encoded"] = True
    e["body"] = "!!!not-base64!!!"
    assert bad(e) == "body"


def test_v3_missing_body():
    e = ev(LIVE)
    e["body"] = None
    assert bad(e) == "body"


# --- V4 … V7 --------------------------------------------------------------------------


def test_v4_unknown_key():
    assert bad(ev({**LIVE, "debug": True})) == "debug"


@pytest.mark.parametrize("mode", [None, "fast", 1, ["live"], {"m": 1}])
def test_v5_mode(mode):
    body = {"corridor_id": "delhi_agra"} if mode is None else {**LIVE, "mode": mode}
    assert bad(ev(body)) == "mode"


@pytest.mark.parametrize(
    "body,field",
    [
        ({"mode": "live"}, "corridor_id"),
        ({**LIVE, "scenario_id": "morning_fog_v1"}, "scenario_id"),
        ({"mode": "replay"}, "scenario_id"),
        ({**REPLAY, "corridor_id": "delhi_agra"}, "corridor_id"),
        ({**REPLAY, "planned_start_utc": "2026-12-19T06:00:00Z"}, "planned_start_utc"),
    ],
)
def test_v6_mode_combinations(body, field):
    assert bad(ev(body)) == field


@pytest.mark.parametrize(
    "body,field",
    [
        ({"mode": "live", "corridor_id": "mumbai_pune"}, "corridor_id"),
        ({"mode": "live", "corridor_id": "delhi_karnal"}, "corridor_id"),
        ({"mode": "live", "corridor_id": 5}, "corridor_id"),
        ({"mode": "live", "corridor_id": ["delhi_agra"]}, "corridor_id"),
        ({"mode": "replay", "scenario_id": "archived_fog_2025_12_30"}, "scenario_id"),
        ({"mode": "replay", "scenario_id": "../handler"}, "scenario_id"),
    ],
)
def test_v7_allowlists(body, field):
    assert bad(ev(body)) == field


def test_error_carries_mode_once_known():
    with pytest.raises(AppError) as exc:
        parse(ev({"mode": "live", "corridor_id": "mumbai_pune"}))
    assert exc.value.mode == "live"
    with pytest.raises(AppError) as exc:
        parse(ev("nope", raw=True))
    assert exc.value.mode is None


# --- V8 ---------------------------------------------------------------------------------


@pytest.mark.parametrize("value", [True, False, 4.0, "4", 7, -1, None, [4]])
def test_v8_max_delay_hours(value):
    assert bad(ev({**LIVE, "max_delay_hours": value})) == "max_delay_hours"


@pytest.mark.parametrize("value", [0, 3, 6])
def test_v8_valid_values(value):
    assert parse(ev({**LIVE, "max_delay_hours": value})).max_delay_hours == value


# --- V9 ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-19T06:00:00",  # naive
        "2026-12-19",  # date only
        "2026-12-19T06:00:00+0530",  # offset without colon
        "2026-12-18T17:54:00Z",  # 6 minutes in the past
        "2026-12-19T06:00:01Z",  # more than 12 h ahead
        "tomorrow morning",
        "2026-13-40T06:00:00Z",
        1766080800,
        "2026-12-19T06:00:00Z" + " " * 60,
    ],
)
def test_v9_planned_start_rejected(value):
    assert bad(ev({**LIVE, "planned_start_utc": value})) == "planned_start_utc"


def test_v9_bounds_inclusive():
    r = parse(ev({**LIVE, "planned_start_utc": "2026-12-18T17:55:00Z"}))
    assert r.baseline_s == NOW - 300
    r = parse(ev({**LIVE, "planned_start_utc": "2026-12-19T06:00:00Z"}))
    assert r.baseline_s == NOW + 43_200


def test_tc080_ist_offset_across_midnight_equals_z():
    a = parse(ev({**LIVE, "planned_start_utc": "2026-12-19T00:15:00+05:30"}))
    b = parse(ev({**LIVE, "planned_start_utc": "2026-12-18T18:45:00Z"}))
    assert a.baseline_s == b.baseline_s == NOW + 45 * 60


def test_baseline_truncated_to_whole_seconds():
    r = parse(ev({**LIVE, "planned_start_utc": "2026-12-18T18:45:00.750Z"}))
    assert r.baseline_s == NOW + 45 * 60
