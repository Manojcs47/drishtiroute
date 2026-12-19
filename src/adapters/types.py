"""Provider-neutral results handed from adapters to the handler. Held in memory only."""

from dataclasses import dataclass

from core.models import RawLeg


@dataclass(frozen=True, slots=True)
class RouteFetch:
    """The parts of a route response the core needs. Never stored, logged or returned whole."""

    legs: tuple[RawLeg, ...]
    pricing_bucket: str | None
    notice_codes: tuple[str, ...]
