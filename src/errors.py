"""Application error codes (docs/05 §6). One table maps each code to HTTP status and safe text."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CodeSpec:
    http_status: int
    retryable: bool
    message: str


CODES: dict[str, CodeSpec] = {
    "BAD_INPUT": CodeSpec(400, False, "Invalid request: {field} {problem}."),
    "NOT_FOUND": CodeSpec(404, False, "Not found."),
    "INTERNAL": CodeSpec(500, False, "Unexpected server error. No recommendation was made."),
    "UPSTREAM_SCHEMA": CodeSpec(
        502,
        False,
        "A data provider returned an unexpected response. No recommendation was made.",
    ),
    "UNSUPPORTED_ROUTE": CodeSpec(
        502,
        False,
        "The route for this corridor is outside supported limits. No recommendation was made.",
    ),
    "ROUTE_UNAVAILABLE": CodeSpec(
        503, True, "The route service is unavailable right now. No recommendation was made."
    ),
    "WEATHER_UNAVAILABLE": CodeSpec(
        503, True, "The weather service did not respond. No recommendation was made."
    ),
    "TIMEOUT": CodeSpec(
        503, True, "The analysis took too long and was stopped. No recommendation was made."
    ),
    "LIVE_DISABLED": CodeSpec(
        503,
        False,
        "Live analysis is switched off on this deployment. The illustrative replay is still "
        "available.",
    ),
}


class AppError(Exception):
    """An error with a public code. ``log_reason`` is a short internal category, never shown."""

    def __init__(
        self,
        code: str,
        *,
        field: str | None = None,
        problem: str | None = None,
        log_reason: str | None = None,
        mode: str | None = None,
    ) -> None:
        spec = CODES[code]
        super().__init__(code)
        self.code = code
        self.http_status = spec.http_status
        self.retryable = spec.retryable
        self.field = field
        self.log_reason = log_reason
        self.mode = mode
        if code == "BAD_INPUT":
            self.message = spec.message.format(field=field or "body", problem=problem or "invalid")
        else:
            self.message = spec.message


def bad_input(field: str, problem: str, mode: str | None = None) -> AppError:
    return AppError("BAD_INPUT", field=field, problem=problem, mode=mode)
