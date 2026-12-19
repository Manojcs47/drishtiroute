"""T-24: the dev server builds payload-2.0 events the handler accepts."""

import importlib.util
import json
from pathlib import Path

from handler import handle
from tests.integration.support import FakeContext, providers

_PATH = Path(__file__).resolve().parents[2] / "tools" / "dev_server.py"
_spec = importlib.util.spec_from_file_location("dev_server", _PATH)
dev_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dev_server)


def test_event_shape_and_lowercased_headers():
    e = dev_server.build_event(
        "POST", "/analyse?x=1", {"Content-Type": "application/json"}, b'{"mode":"replay"}'
    )
    assert e["rawPath"] == "/analyse" and e["rawQueryString"] == "x=1"
    assert e["requestContext"]["http"]["method"] == "POST"
    assert e["headers"] == {"content-type": "application/json"}
    assert e["body"] == '{"mode":"replay"}' and e["isBase64Encoded"] is False


def test_binary_body_is_base64_and_empty_body_is_none():
    assert dev_server.build_event("POST", "/analyse", {}, b"\xff\xfe")["isBase64Encoded"] is True
    assert dev_server.build_event("GET", "/", {}, b"")["body"] is None


def test_event_round_trips_through_handler():
    body = json.dumps({"mode": "replay", "scenario_id": "morning_fog_v1"}).encode()
    e = dev_server.build_event("POST", "/analyse", {"Content-Type": "application/json"}, body)
    r = handle(e, FakeContext(), providers(), environ={})
    assert r["statusCode"] == 200
    assert json.loads(r["body"])["selected_candidate_id"] == "d+3"


def test_fake_context_counts_down():
    ctx = dev_server.FakeContext()
    assert 0 < ctx.get_remaining_time_in_millis() <= 25_000
    assert ctx.aws_request_id.startswith("local-")
