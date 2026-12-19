"""Per-request deadline and counters shared by the handler and the adapters."""

import time
from collections.abc import Callable
from dataclasses import dataclass


class Deadline:
    """A monotonic budget for one request."""

    def __init__(self, budget_s: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._expires_at = clock() + budget_s

    def remaining_s(self) -> float:
        return self._expires_at - self._clock()

    def expired(self) -> bool:
        return self.remaining_s() <= 0


@dataclass(slots=True)
class RequestStats:
    """Counts and timings for the request_summary log line. Never holds payloads."""

    route_calls: int = 0
    weather_calls: int = 0
    retries: int = 0
    pricing_bucket: str | None = None
    bin_count: int | None = None
    t_route_ms: int | None = None
    t_weather_ms: int | None = None
    t_compute_ms: int | None = None
