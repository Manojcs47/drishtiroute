"""Strict hourly visibility series and gap-aware linear interpolation (docs/04 §5.3)."""

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass

MAX_GAP_S = 3600


class SeriesInvalid(ValueError):
    """A series could not be constructed from the given samples."""


def _is_real(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


@dataclass(frozen=True, slots=True)
class HourlySeries:
    """Visibility samples at strictly increasing UTC epoch seconds. None marks a missing value."""

    times_s: tuple[int, ...]
    values_m: tuple[float | None, ...]

    @classmethod
    def from_samples(
        cls, times_s: Sequence[int], values: Sequence[float | int | None]
    ) -> HourlySeries:
        if len(times_s) == 0 or len(times_s) != len(values):
            raise SeriesInvalid("times and values must be non-empty and of equal length")
        for t in times_s:
            if not isinstance(t, int) or isinstance(t, bool):
                raise SeriesInvalid("times must be integer epoch seconds")
        if any(b <= a for a, b in zip(times_s, times_s[1:], strict=False)):
            raise SeriesInvalid("times must be strictly increasing")
        out: list[float | None] = []
        for v in values:
            if v is None:
                out.append(None)
                continue
            if not _is_real(v) or not math.isfinite(v) or v < 0:
                raise SeriesInvalid("values must be finite, non-negative numbers or None")
            out.append(float(v))
        return cls(tuple(times_s), tuple(out))


def interpolate(series: HourlySeries, t_s: float) -> float | None:
    """Value at t_s, or None if outside the series, next to a missing value, or across a gap."""
    times, values = series.times_s, series.values_m
    i = bisect_left(times, t_s)
    if i < len(times) and times[i] == t_s:
        return values[i]
    if i == 0 or i == len(times):
        return None
    a, b = i - 1, i
    va, vb = values[a], values[b]
    if va is None or vb is None:
        return None
    if times[b] - times[a] > MAX_GAP_S:
        return None
    return va + (vb - va) * (t_s - times[a]) / (times[b] - times[a])
