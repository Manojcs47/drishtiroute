"""TC-054: the fixture loader rejects malformed scenarios."""

import copy
import json
from pathlib import Path

import pytest

from replay import (
    FIXTURE_DIR,
    ScenarioInvalid,
    UnknownScenario,
    load_scenario,
    parse_scenario,
)

GOOD = json.loads((FIXTURE_DIR / "morning_fog_v1.json").read_text(encoding="utf-8"))


def mutated(fn):
    data = copy.deepcopy(GOOD)
    fn(data)
    return data


def test_good_fixture_parses():
    sc = parse_scenario(copy.deepcopy(GOOD), "morning_fog_v1")
    assert sc.source == "synthetic"
    assert sc.label.startswith("Illustrative synthetic corridor")
    assert sc.weather_model is None


def _drop_last_bin(d):
    d["weather"]["visibility_m"].pop()


def _extra_bin(d):
    d["weather"]["visibility_m"].append(list(d["weather"]["visibility_m"][0]))


def _short_hours(d):
    # Ends at 07:00Z; the B = 6 window needs 08:00Z.
    d["weather"]["times_utc"] = d["weather"]["times_utc"][:8]
    d["weather"]["visibility_m"] = [row[:8] for row in d["weather"]["visibility_m"]]


def _late_start(d):
    d["weather"]["times_utc"] = d["weather"]["times_utc"][1:]
    d["weather"]["visibility_m"] = [row[1:] for row in d["weather"]["visibility_m"]]


def _non_hourly(d):
    d["weather"]["times_utc"][3] = "2026-01-10T03:30:00Z"


def _naive_time(d):
    d["baseline_departure_utc"] = "2026-01-10T00:30:00"


def _offset_time(d):
    d["baseline_departure_utc"] = "2026-01-10T06:00:00+05:30"


def _model_on_synthetic(d):
    d["weather"]["model"] = "ecmwf_ifs"


def _archived_without_attribution(d):
    d["source"] = "archived_model"
    d["weather"]["model"] = "ecmwf_ifs"
    d["weather"]["retrieved_utc"] = "2026-12-19T00:00:00Z"
    d["weather"]["archive_api"] = "historical-forecast-api.open-meteo.com"


@pytest.mark.parametrize(
    "fn",
    [
        lambda d: d.pop("label"),
        lambda d: d.update(label="  "),
        lambda d: d.update(source="observations"),
        lambda d: d.update(schema_version=2),
        lambda d: d.update(schema_version=True),
        lambda d: d.update(scenario_id="other"),
        lambda d: d.pop("description"),
        lambda d: d["route"].pop("label"),
        lambda d: d["route"].update(legs=[]),
        lambda d: d["route"]["legs"][0].update(distance_m="40000"),
        lambda d: d["route"]["legs"][0]["coordinates"].append([77.5]),
        lambda d: d["route"]["legs"][1]["coordinates"][0].__setitem__(1, 28.01),  # leg gap
        lambda d: d["weather"]["visibility_m"][0].__setitem__(2, -5),
        lambda d: d["weather"]["visibility_m"][0].pop(),
        lambda d: d.update(notes="not a list"),
        lambda d: d.update(attribution=[{"text": "x", "url": "http://example.com"}]),
        _drop_last_bin,
        _extra_bin,
        _short_hours,
        _late_start,
        _non_hourly,
        _naive_time,
        _offset_time,
        _model_on_synthetic,
        _archived_without_attribution,
    ],
)
def test_tc054_invalid_fixtures_raise(fn):
    with pytest.raises(ScenarioInvalid):
        parse_scenario(mutated(fn), "morning_fog_v1")


def test_non_object_rejected():
    with pytest.raises(ScenarioInvalid):
        parse_scenario([], "morning_fog_v1")


def test_unknown_scenario_id_rejected_before_any_file_access():
    with pytest.raises(UnknownScenario):
        load_scenario("../handler")
    with pytest.raises(UnknownScenario):
        load_scenario("archived_fog_2025_12_31")  # look-alike id, not allowlisted


def test_label_with_markup_is_kept_verbatim():
    data = mutated(lambda d: d.update(label="<script>alert(1)</script>"))
    assert parse_scenario(data, "morning_fog_v1").label == "<script>alert(1)</script>"


def test_fixture_dir_is_inside_src():
    assert FIXTURE_DIR.parent.name == "src"
    assert Path(FIXTURE_DIR / "morning_fog_v1.json").is_file()
