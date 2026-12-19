"""T-10 / T-11: route normalization and sampling (TC-001 … TC-009)."""

import math
import random
import time

import pytest

from core.models import RawLeg
from core.route import (
    RouteInvalid,
    bin_count,
    geo_length_m,
    haversine_m,
    normalize_route,
    sample_route,
)


def straight_leg(lon0, lon1, distance_m, duration_s, lat=28.0, n=5, **kw):
    coords = tuple((lon0 + (lon1 - lon0) * i / (n - 1), lat) for i in range(n))
    return RawLeg(
        type=kw.get("type", "Vehicle"),
        travel_mode=kw.get("travel_mode", "Car"),
        coords=coords,
        distance_m=distance_m,
        duration_s=duration_s,
    )


def morning_fog_route():
    return normalize_route(
        [
            straight_leg(77.0, 77.4, 40_000, 2_400),
            straight_leg(77.4, 77.8, 40_000, 1_800),
        ],
        source="synthetic",
    )


# --- haversine -----------------------------------------------------------------


def test_haversine_one_degree_of_latitude():
    # R = 6,371,008.8 m, so one degree of arc = R * pi / 180.
    expected = 6_371_008.8 * math.pi / 180
    assert haversine_m((77.0, 28.0), (77.0, 29.0)) == pytest.approx(expected, abs=1e-6)


def test_haversine_zero_and_symmetry():
    a, b = (77.1, 28.3), (77.9, 28.7)
    assert haversine_m(a, a) == 0.0
    assert haversine_m(a, b) == pytest.approx(haversine_m(b, a), abs=1e-9)


# --- TC-001 … TC-004: normalization --------------------------------------------


def test_tc001_duplicate_vertex_removed_length_unchanged():
    leg = straight_leg(77.0, 77.5, 50_000, 3_000)
    dup = RawLeg(
        "Vehicle", "Car", leg.coords[:2] + (leg.coords[1],) + leg.coords[2:], 50_000, 3_000
    )
    route = normalize_route([dup], source="synthetic")
    assert len(route.legs[0].coords) == len(dup.coords) - 1
    assert geo_length_m(route.legs[0].coords) == pytest.approx(geo_length_m(leg.coords), abs=1e-9)


@pytest.mark.parametrize(
    "coords",
    [
        ((77.0, 28.0), (77.0, 28.0)),  # < 2 distinct vertices
        ((77.0, 28.0),),
        ((77.0, 28.0), (float("nan"), 28.1)),
        ((77.0, 28.0), (float("inf"), 28.1)),
        ((77.0, 28.0), (77.5, 90.5)),  # latitude > 90
        ((77.0, 28.0), (180.5, 28.0)),  # longitude > 180
    ],
)
def test_tc002_bad_geometry_raises_schema(coords):
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([RawLeg("Vehicle", "Car", coords, 50_000, 3_000)], source="synthetic")
    assert exc.value.unsupported is False
    assert exc.value.reason


@pytest.mark.parametrize("distance_m,duration_s", [(0, 3_000), (50_000, 0), (-1, 3_000)])
def test_tc002_nonpositive_leg_totals_raise_schema(distance_m, duration_s):
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([straight_leg(77.0, 77.5, distance_m, duration_s)], source="synthetic")
    assert exc.value.unsupported is False


def test_tc003_leg_gap_over_50_m_raises_schema():
    leg1 = straight_leg(77.0, 77.4, 40_000, 2_400)
    # 60 m east of the end of leg 1 (at lat 28, 1e-3 deg lon ≈ 98 m).
    gap_deg = 60 / (6_371_008.8 * math.cos(math.radians(28.0)) * math.pi / 180)
    leg2 = straight_leg(77.4 + gap_deg, 77.8, 40_000, 1_800)
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([leg1, leg2], source="synthetic")
    assert exc.value.unsupported is False


def test_leg_gap_within_50_m_accepted():
    leg1 = straight_leg(77.0, 77.4, 40_000, 2_400)
    gap_deg = 40 / (6_371_008.8 * math.cos(math.radians(28.0)) * math.pi / 180)
    leg2 = straight_leg(77.4 + gap_deg, 77.8, 40_000, 1_800)
    route = normalize_route([leg1, leg2], source="synthetic")
    assert route.distance_m == 80_000


def test_tc004_too_many_vertices_unsupported_and_fast():
    n = 50_001
    coords = tuple((77.0 + 0.8 * i / (n - 1), 28.0) for i in range(n))
    started = time.perf_counter()
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([RawLeg("Vehicle", "Car", coords, 80_000, 4_000)], source="synthetic")
    assert time.perf_counter() - started < 1.0
    assert exc.value.unsupported is True


@pytest.mark.parametrize(
    "kw", [{"type": "Ferry"}, {"type": "Pedestrian"}, {"travel_mode": "Truck"}]
)
def test_non_vehicle_car_leg_is_unsupported(kw):
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([straight_leg(77.0, 77.5, 50_000, 3_000, **kw)], source="synthetic")
    assert exc.value.unsupported is True


@pytest.mark.parametrize(
    "distance_m,duration_s",
    [(39_999, 3_000), (400_001, 20_000), (100_000, 28_801)],
)
def test_route_totals_out_of_range_unsupported(distance_m, duration_s):
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([straight_leg(77.0, 77.5, distance_m, duration_s)], source="synthetic")
    assert exc.value.unsupported is True


def test_empty_route_raises_schema():
    with pytest.raises(RouteInvalid) as exc:
        normalize_route([], source="synthetic")
    assert exc.value.unsupported is False


def test_normalized_totals_and_source():
    route = morning_fog_route()
    assert route.distance_m == 80_000
    assert route.duration_s == 4_200
    assert route.source == "synthetic"


# --- TC-005 … TC-009: sampling -------------------------------------------------


@pytest.mark.parametrize(
    "km,n", [(30, 4), (80, 4), (100, 5), (230, 12), (400, 16), (40, 4), (100.001, 6)]
)
def test_tc005_bin_count(km, n):
    assert bin_count(km * 1000) == n


def test_tc006_morning_fog_offsets_durations_weights():
    bins = sample_route(morning_fog_route())
    assert [b.index for b in bins] == [0, 1, 2, 3]
    for b, off, dur in zip(bins, (600, 1800, 2850, 3750), (1200, 1200, 900, 900), strict=True):
        assert b.midpoint_offset_s == pytest.approx(off, abs=1e-6)
        assert b.nominal_duration_s == pytest.approx(dur, abs=1e-6)
        assert b.distance_m == pytest.approx(20_000, abs=1e-6)
    assert bins[0].start_m == 0 and bins[-1].end_m == 80_000


def test_morning_fog_midpoints_use_provider_fraction():
    # Geometric length ≈ 78.5 km while the provider says 80 km: bin 0's midpoint is at
    # 10 km / 40 km = 1/4 of leg 0's geometry, i.e. lon 77.1, not 10 km of arc.
    bins = sample_route(morning_fog_route())
    assert bins[0].mid_lon == pytest.approx(77.1, abs=1e-9)
    assert bins[2].mid_lon == pytest.approx(77.5, abs=1e-9)
    assert all(b.mid_lat == pytest.approx(28.0, abs=1e-12) for b in bins)


def random_route(rng):
    legs = []
    lon, lat = 76.0 + rng.random(), 27.0 + rng.random()
    total_d = rng.uniform(40_000, 400_000)
    n_legs = rng.randint(1, 4)
    shares = [rng.uniform(0.2, 1.0) for _ in range(n_legs)]
    total_t = rng.uniform(1_800, 28_800)
    for share in shares:
        d = total_d * share / sum(shares)
        t = total_t * rng.uniform(0.5, 1.5) * share / sum(shares)
        coords = [(lon, lat)]
        for _ in range(rng.randint(1, 30)):
            lon += rng.uniform(-0.05, 0.1)
            lat += rng.uniform(-0.05, 0.1)
            coords.append((lon, lat))
        legs.append(RawLeg("Vehicle", "Car", tuple(coords), d, t))
    return legs


def test_tc007_conservation_on_random_routes():
    rng = random.Random(20261219)
    checked = 0
    while checked < 200:
        raw = random_route(rng)
        try:
            route = normalize_route(raw, source="synthetic")
        except RouteInvalid:
            continue
        bins = sample_route(route)
        D, T = route.distance_m, route.duration_s
        assert len(bins) == bin_count(D)
        assert abs(sum(b.distance_m for b in bins) - D) <= 1e-6 * D
        assert abs(sum(b.nominal_duration_s for b in bins) - T) <= 1e-6 * T
        assert all(b.distance_m > 0 for b in bins)
        offsets = [b.midpoint_offset_s for b in bins]
        assert all(a < b for a, b in zip(offsets, offsets[1:], strict=False))
        assert all(0 < o < T for o in offsets)
        checked += 1


def test_tc008_leg_crossing_bin():
    route = normalize_route(
        [straight_leg(77.0, 77.3, 30_000, 1_800), straight_leg(77.3, 77.8, 50_000, 1_500)],
        source="synthetic",
    )
    bins = sample_route(route)
    assert len(bins) == 4
    assert bins[1].start_m == pytest.approx(20_000) and bins[1].end_m == pytest.approx(40_000)
    assert bins[1].nominal_duration_s == pytest.approx(900, abs=1e-6)
    assert bins[1].midpoint_offset_s == pytest.approx(1_800, abs=1e-6)
    assert bins[1].mid_lon == pytest.approx(77.3, abs=1e-9)


def _dist_to_segment_m(p, a, b):
    # Local equirectangular projection; adequate for sub-metre checks over ~100 km.
    lat0 = math.radians(p[1])
    k = 6_371_008.8 * math.pi / 180

    def xy(q):
        return (q[0] * k * math.cos(lat0), q[1] * k)

    (px, py), (ax, ay), (bx, by) = xy(p), xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def test_tc009_midpoints_lie_on_l_shaped_polyline():
    coords = ((77.0, 28.0), (77.5, 28.0), (77.5, 28.5))
    length = geo_length_m(coords)
    route = normalize_route([RawLeg("Vehicle", "Car", coords, length, 6_000)], source="synthetic")
    bins = sample_route(route)
    for b in bins:
        p = (b.mid_lon, b.mid_lat)
        d = min(_dist_to_segment_m(p, coords[0], coords[1]), _dist_to_segment_m(p, *coords[1:]))
        assert d < 1.0
    # The chord midpoint would be ~(77.25, 28.25); the route midpoint must not be near it.
    mid = bins[len(bins) // 2]
    assert haversine_m((mid.mid_lon, mid.mid_lat), (77.25, 28.25)) > 10_000
