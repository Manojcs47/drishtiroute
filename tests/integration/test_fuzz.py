"""T-51: deterministic fuzzing of POST /analyse and the event shape (FR-024, NFR-005).

Invariants for every generated input:
- the handler returns, never raises, and never answers 500;
- the body is JSON with the documented error shape when status is not 200;
- a 400 never reaches a provider;
- no traceback or Python exception text appears in the body.
"""

import json
import random
import string

import pytest

from handler import handle
from tests.integration.support import (
    LIVE_ENV,
    FakeContext,
    FakeRoute,
    FakeWeather,
    event,
    providers,
)

SEED = 20261219
CASES = 600
KEYS = ("mode", "corridor_id", "scenario_id", "max_delay_hours", "planned_start_utc")
ALLOWED_STATUS = {200, 400, 404, 503}


def _scalar(rng: random.Random):
    return rng.choice(
        [
            None,
            True,
            False,
            0,
            -1,
            4,
            7,
            2**63,
            -(2**70),
            4.0,
            1e308,
            -0.0,
            "",
            "4",
            "live",
            "replay",
            "delhi_agra",
            "morning_fog_v1",
            "DELHI_AGRA",
            "delhi_agra ",
            "<script>alert(1)</script>",
            "../../etc/passwd",
            "\u0000\u202e\ud7ff",
            "2026-12-19T06:00:00Z",
            "2026-12-19T06:00:00",
            "2026-12-19T06:00:00+05:30",
            "9999-12-31T23:59:59Z",
            "0001-01-01T00:00:00Z",
            "2026-02-30T00:00:00Z",
            "x" * rng.randint(1, 300),
            "".join(rng.choice(string.printable) for _ in range(rng.randint(0, 40))),
        ]
    )


def _value(rng: random.Random, depth: int = 0):
    roll = rng.random()
    if depth < 3 and roll < 0.1:
        return [_value(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    if depth < 3 and roll < 0.2:
        return {_key(rng): _value(rng, depth + 1) for _ in range(rng.randint(0, 3))}
    return _scalar(rng)


def _key(rng: random.Random) -> str:
    if rng.random() < 0.8:
        return rng.choice(KEYS)
    return rng.choice(["MODE", "mode ", "extra", "__proto__", "", "constructor", "é"])


def _json_body(rng: random.Random) -> str:
    obj = {}
    if rng.random() < 0.7:
        obj["mode"] = rng.choice(["live", "replay", _scalar(rng)])
    for _ in range(rng.randint(0, 5)):
        obj[_key(rng)] = _value(rng)
    return json.dumps(obj)


def _raw_body(rng: random.Random) -> str:
    valid = json.dumps({"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4})
    choice = rng.randrange(10)
    if choice == 0:
        return valid[: rng.randint(0, len(valid) - 1)]  # truncated
    if choice == 1:
        return "[" * rng.randint(500, 4000)  # deep nesting
    if choice == 2:
        return '{"mode": "live", "max_delay_hours": NaN}'
    if choice == 3:
        return '{"mode": "live", "mode": "replay"}'
    if choice == 4:
        return '{"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 1e400}'
    if choice == 5:
        head = '{"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": '
        return head + "9" * 4000 + "}"
    if choice == 6:
        return "".join(chr(rng.randint(0, 0x2FFF)) for _ in range(rng.randint(0, 200)))
    if choice == 7:
        return json.dumps(_value(rng))  # top level not an object
    if choice == 8:
        return valid + " " * rng.randint(0, 5000)
    return ""


def _headers(rng: random.Random):
    return rng.choice(
        [
            {"content-type": "application/json"},
            {"Content-Type": "application/json; charset=utf-8"},
            {"content-type": "text/plain"},
            {"content-type": ""},
            {},
            {"content-type": None},
            {"content-type": ["application/json"]},
            None,
            ["content-type", "application/json"],
        ]
    )


def _event(rng: random.Random) -> dict:
    body = _json_body(rng) if rng.random() < 0.6 else _raw_body(rng)
    evt = event(body=None, headers=_headers(rng))
    evt["body"] = body
    roll = rng.random()
    if roll < 0.05:
        evt["body"] = rng.choice([None, 42, b"{}", ["x"], {"mode": "live"}])
    elif roll < 0.15:
        evt["isBase64Encoded"] = True
        evt["body"] = rng.choice(["!!!not base64!!!", "e30=", "", "e30", "////"])
    elif roll < 0.2:
        evt["isBase64Encoded"] = rng.choice(["true", 1, None])
    if rng.random() < 0.05:
        evt["requestContext"] = rng.choice([None, {}, {"http": None}, {"http": {"method": 7}}])
    if rng.random() < 0.05:
        evt["rawPath"] = rng.choice([None, 5, "/analyse/", "//analyse", "/ANALYSE", "/analyse?x=1"])
    return evt


def _generated():
    rng = random.Random(SEED)
    return [_event(rng) for _ in range(CASES)]


@pytest.mark.parametrize("evt", _generated())
def test_fuzzed_requests_never_500_and_never_leak(evt):
    route, weather = FakeRoute(), FakeWeather()
    r = handle(evt, FakeContext(), providers(route, weather), environ=LIVE_ENV)

    assert r["statusCode"] in ALLOWED_STATUS
    assert r["headers"]["X-Content-Type-Options"] == "nosniff"
    body = json.loads(r["body"])
    text = r["body"]
    assert "Traceback" not in text and "Error:" not in text and 'File "' not in text
    if r["statusCode"] != 200:
        assert body["status"] == "error"
        assert set(body["error"]) == {"code", "message", "retryable", "field"}
    if r["statusCode"] == 400:
        assert body["error"]["code"] == "BAD_INPUT"
        assert route.calls == 0 and weather.calls == []


def test_fuzz_corpus_reaches_every_outcome():
    """Guard against a generator that only ever produces one kind of input."""
    seen = set()
    for evt in _generated():
        r = handle(evt, FakeContext(), providers(), environ=LIVE_ENV)
        seen.add(r["statusCode"])
    assert {200, 400, 404} <= seen
