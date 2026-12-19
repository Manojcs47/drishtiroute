"""Allowlisted corridor presets. Endpoint coordinates come only from corridors.json (FR-002)."""

import json
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from core.models import LonLat

CORRIDORS_PATH = Path(__file__).resolve().parent / "corridors.json"


@dataclass(frozen=True, slots=True)
class Corridor:
    corridor_id: str
    label: str
    origin: LonLat
    destination: LonLat


def _point(value: object) -> LonLat:
    if not (isinstance(value, list) and len(value) == 2):
        raise ValueError("corridor endpoint must be [lon, lat]")
    lon, lat = value
    for x in (lon, lat):
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x):
            raise ValueError("corridor coordinates must be finite numbers")
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("corridor coordinates out of range")
    return (float(lon), float(lat))


@cache
def load_corridors() -> dict[str, Corridor]:
    data = json.loads(CORRIDORS_PATH.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("corridors"), dict):
        raise ValueError("corridors.json has an unsupported shape")
    out = {}
    for cid, c in data["corridors"].items():
        if not isinstance(c.get("label"), str) or not c["label"]:
            raise ValueError("corridor label is required")
        out[cid] = Corridor(cid, c["label"], _point(c.get("origin")), _point(c.get("destination")))
    return out
