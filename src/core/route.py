"""Route normalization and distance-equal sampling (docs/04 §5.1–5.2)."""

import math
from bisect import bisect_left
from collections.abc import Sequence

from core.models import Bin, Leg, LonLat, NormalizedRoute, RawLeg, RouteSource

EARTH_RADIUS_M = 6_371_008.8
MAX_LEG_GAP_M = 50.0
MIN_ROUTE_M = 40_000.0
MAX_ROUTE_M = 400_000.0
MAX_ROUTE_S = 28_800.0
MAX_VERTICES = 50_000
BIN_TARGET_M = 20_000.0
MIN_BINS = 4
MAX_BINS = 16
CONSERVATION_REL_TOL = 1e-6


class RouteInvalid(Exception):
    """The route cannot be analysed. ``unsupported`` separates out-of-scope routes from bad data."""

    def __init__(self, reason: str, unsupported: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.unsupported = unsupported


def haversine_m(a: LonLat, b: LonLat) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def _cumulative_m(coords: Sequence[LonLat]) -> list[float]:
    cum = [0.0]
    for p, q in zip(coords, coords[1:], strict=False):
        cum.append(cum[-1] + haversine_m(p, q))
    return cum


def geo_length_m(coords: Sequence[LonLat]) -> float:
    return _cumulative_m(coords)[-1]


def _is_real(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _valid_point(p: object) -> bool:
    if not isinstance(p, (tuple, list)) or len(p) != 2:
        return False
    lon, lat = p
    return (
        _is_real(lon)
        and _is_real(lat)
        and math.isfinite(lon)
        and math.isfinite(lat)
        and -180.0 <= lon <= 180.0
        and -90.0 <= lat <= 90.0
    )


def _positive_finite(x: object) -> bool:
    return _is_real(x) and math.isfinite(x) and x > 0


def _dedupe(coords: Sequence[LonLat]) -> tuple[LonLat, ...]:
    out: list[LonLat] = []
    for lon, lat in coords:
        p = (float(lon), float(lat))
        if not out or out[-1] != p:
            out.append(p)
    return tuple(out)


def normalize_route(raw_legs: Sequence[RawLeg], source: RouteSource) -> NormalizedRoute:
    if not raw_legs:
        raise RouteInvalid("no legs", unsupported=False)
    legs: list[Leg] = []
    for raw in raw_legs:
        if raw.type != "Vehicle" or raw.travel_mode != "Car":
            raise RouteInvalid("leg is not a Vehicle/Car leg", unsupported=True)
        if not all(_valid_point(p) for p in raw.coords):
            raise RouteInvalid("invalid coordinate", unsupported=False)
        pts = _dedupe(raw.coords)
        if len(pts) < 2 or geo_length_m(pts) <= 0:
            raise RouteInvalid("leg geometry has fewer than two distinct points", False)
        if not (_positive_finite(raw.distance_m) and _positive_finite(raw.duration_s)):
            raise RouteInvalid("leg distance and duration must be positive", unsupported=False)
        if legs and haversine_m(legs[-1].coords[-1], pts[0]) > MAX_LEG_GAP_M:
            raise RouteInvalid("legs are not contiguous", unsupported=False)
        legs.append(Leg(pts, float(raw.distance_m), float(raw.duration_s)))

    distance_m = duration_s = 0.0
    vertices = 0
    for leg in legs:
        distance_m += leg.distance_m
        duration_s += leg.duration_s
        vertices += len(leg.coords)
    if not (MIN_ROUTE_M <= distance_m <= MAX_ROUTE_M):
        raise RouteInvalid("route distance out of range", unsupported=True)
    if not (0 < duration_s <= MAX_ROUTE_S):
        raise RouteInvalid("route duration out of range", unsupported=True)
    if vertices > MAX_VERTICES:
        raise RouteInvalid("too many vertices", unsupported=True)
    return NormalizedRoute(tuple(legs), distance_m, duration_s, source)


def bin_count(distance_m: float) -> int:
    return min(MAX_BINS, max(MIN_BINS, math.ceil(distance_m / BIN_TARGET_M)))


def sample_route(route: NormalizedRoute) -> tuple[Bin, ...]:
    legs = route.legs
    d_total, t_total = route.distance_m, route.duration_s
    n = bin_count(d_total)

    x_cum = [0.0]
    tau_cum = [0.0]
    for leg in legs:
        x_cum.append(x_cum[-1] + leg.distance_m)
        tau_cum.append(tau_cum[-1] + leg.duration_s)
    geo_cums = [_cumulative_m(leg.coords) for leg in legs]

    def leg_index(x: float) -> int:
        # Smallest j with x <= X[j+1]; the last leg is inclusive.
        return min(len(legs) - 1, max(0, bisect_left(x_cum, x, lo=1) - 1))

    def fraction(j: int, x: float) -> float:
        return min(1.0, max(0.0, (x - x_cum[j]) / legs[j].distance_m))

    def time_at(x: float) -> float:
        j = leg_index(x)
        return tau_cum[j] + fraction(j, x) * legs[j].duration_s

    def point_at(x: float) -> LonLat:
        j = leg_index(x)
        coords, cum = legs[j].coords, geo_cums[j]
        g = fraction(j, x) * cum[-1]
        k = min(len(cum) - 1, max(1, bisect_left(cum, g)))
        seg = cum[k] - cum[k - 1]
        f = 0.0 if seg <= 0 else min(1.0, max(0.0, (g - cum[k - 1]) / seg))
        (lon_a, lat_a), (lon_b, lat_b) = coords[k - 1], coords[k]
        return (lon_a + (lon_b - lon_a) * f, lat_a + (lat_b - lat_a) * f)

    bins: list[Bin] = []
    for i in range(n):
        start = d_total * i / n
        end = d_total if i == n - 1 else d_total * (i + 1) / n
        mid = (start + end) / 2
        lon, lat = point_at(mid)
        bins.append(
            Bin(
                index=i,
                start_m=start,
                end_m=end,
                distance_m=end - start,
                mid_lon=lon,
                mid_lat=lat,
                midpoint_offset_s=time_at(mid),
                nominal_duration_s=time_at(end) - time_at(start),
            )
        )

    if abs(sum(b.distance_m for b in bins) - d_total) > CONSERVATION_REL_TOL * d_total:
        raise ArithmeticError("bin distances do not sum to the route distance")
    if abs(sum(b.nominal_duration_s for b in bins) - t_total) > CONSERVATION_REL_TOL * t_total:
        raise ArithmeticError("bin durations do not sum to the route duration")
    return tuple(bins)
