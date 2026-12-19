"""TC-030: invariants over 500 seeded random inputs."""

import random

from core.exposure import analyse, weather_window
from core.route import RouteInvalid, normalize_route, sample_route
from core.timeseries import HourlySeries
from tests.unit.test_route import random_route

H = 3600
EPS = 1e-9


def random_series(rng, start_s, end_s, with_gaps):
    times = list(range(start_s, end_s + H, H))
    fog_level = rng.choice([0.0, 200.0, 800.0, 3000.0])
    values = []
    for _ in times:
        if with_gaps and rng.random() < 0.02:
            values.append(None)
        elif rng.random() < 0.5:
            values.append(rng.uniform(0.0, 1500.0))
        else:
            values.append(fog_level + rng.uniform(0.0, 9000.0))
    return HourlySeries.from_samples(times, values)


def test_tc030_invariants_hold_on_random_inputs():
    rng = random.Random(30)
    checked = 0
    statuses = set()
    while checked < 500:
        try:
            route = normalize_route(random_route(rng), source="synthetic")
        except RouteInvalid:
            continue
        bins = sample_route(route)
        d0 = 1_768_003_200 + rng.randint(0, 24) * 900
        b = rng.randint(0, 6)
        start, end = weather_window(d0, b, route.duration_s)
        with_gaps = rng.random() < 0.2
        series = tuple(random_series(rng, start, end, with_gaps) for _ in bins)
        a = analyse(route, bins, series, d0, b)
        total_km = route.distance_m / 1000

        assert len(a.candidates) == b + 1
        deps = [c.departure_s for c in a.candidates]
        assert deps == sorted(deps) and deps[0] == d0 and deps[-1] == d0 + b * H

        for c in a.candidates:
            for e in c.by_scenario.values():
                if e is not None:
                    assert -EPS <= e <= total_km + EPS
            if c.rankable:
                assert c.minimum - EPS <= c.nominal <= c.worst + EPS
                assert c.worst == max(c.by_scenario.values())
                assert c.minimum == min(c.by_scenario.values())
            if c.km_below_500 is not None:
                assert -EPS <= c.km_below_200 <= c.km_below_500 + EPS
                assert c.km_below_500 <= total_km + EPS
                assert 0 <= c.minutes_below_500 <= route.duration_s / 60 + EPS

        s = a.selection
        statuses.add(s.status)
        if s.status == "insufficient_data":
            assert s.selected_id is None
            assert any(not c.rankable for c in a.candidates)
        else:
            sel = next(c for c in a.candidates if c.id == s.selected_id)
            assert 0 <= sel.delay_hours <= b
            base = a.candidates[0]
            if sel is not base:
                assert sel.worst < base.worst
                assert s.improvement_km > 0
            assert sel.worst <= s.min_worst_km + s.tolerance_km + EPS
        checked += 1

    # The generator must exercise every outcome, or the invariants prove little.
    assert statuses == {"comparison_available", "no_material_benefit", "insufficient_data"}
