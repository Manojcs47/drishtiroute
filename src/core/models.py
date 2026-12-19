"""Immutable data models for the pure core.

Units are explicit in field names. Coordinates are (lon, lat) in degrees. Times are
UTC epoch seconds; conversion to ISO happens only at the handler boundary.
"""

from dataclasses import dataclass
from typing import Literal

from core.timeseries import HourlySeries

__all__ = [
    "Analysis",
    "Bin",
    "CandidateResult",
    "HourlySeries",
    "Leg",
    "LonLat",
    "NormalizedRoute",
    "RawLeg",
    "Selection",
]

type LonLat = tuple[float, float]
type RouteSource = Literal["amazon_location", "synthetic"]
type SelectionStatus = Literal["comparison_available", "no_material_benefit", "insufficient_data"]


@dataclass(frozen=True, slots=True)
class RawLeg:
    """A leg as handed to the core by an adapter or fixture loader, before validation."""

    type: str
    travel_mode: str
    coords: tuple[LonLat, ...]
    distance_m: float
    duration_s: float


@dataclass(frozen=True, slots=True)
class Leg:
    coords: tuple[LonLat, ...]
    distance_m: float
    duration_s: float


@dataclass(frozen=True, slots=True)
class NormalizedRoute:
    legs: tuple[Leg, ...]
    distance_m: float
    duration_s: float
    source: RouteSource


@dataclass(frozen=True, slots=True)
class Bin:
    index: int
    start_m: float
    end_m: float
    distance_m: float
    mid_lon: float
    mid_lat: float
    midpoint_offset_s: float
    nominal_duration_s: float


@dataclass(frozen=True, slots=True)
class CandidateResult:
    id: str
    delay_hours: int
    departure_s: float
    rankable: bool
    coverage: float
    by_scenario: dict[float, float | None]
    nominal: float | None
    minimum: float | None
    worst: float | None
    km_below_500: float | None
    km_below_200: float | None
    minutes_below_500: float | None
    min_visibility_m: float | None
    bin_visibility_nominal: tuple[float | None, ...]
    bin_eta_nominal_s: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Selection:
    status: SelectionStatus
    selected_id: str | None
    reason_code: str
    tolerance_km: float
    min_worst_km: float | None
    improvement_km: float | None
    nominal_improvement_km: float | None
    improvement_percent: float | None


@dataclass(frozen=True, slots=True)
class Analysis:
    distance_m: float
    duration_s: float
    baseline_s: float
    max_delay_hours: int
    window_start_s: int
    window_end_s: int
    bins: tuple[Bin, ...]
    candidates: tuple[CandidateResult, ...]
    selection: Selection
