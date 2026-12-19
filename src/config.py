"""Configuration. The only module that reads the environment.

Algorithm constants are defined in ``core`` (which must stay pure) and re-exported here.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass

from core.exposure import ALGORITHM_VERSION, CUTOFF_M, MAX_DELAY_H, MULTIPLIERS
from core.route import MAX_ROUTE_S, MAX_VERTICES

__all__ = [
    "ALGORITHM_VERSION",
    "CUTOFF_M",
    "DEADLINE_S",
    "DEFAULT_DELAY_H",
    "FUTURE_LIMIT_S",
    "LAMBDA_RESERVE_S",
    "MAX_BODY_BYTES",
    "MAX_DELAY_H",
    "MAX_ROUTE_S",
    "MAX_VERTICES",
    "MULTIPLIERS",
    "PAST_TOLERANCE_S",
    "Settings",
    "load_settings",
]

DEFAULT_DELAY_H = 4
MAX_BODY_BYTES = 4096
DEADLINE_S = 18.0
LAMBDA_RESERVE_S = 2.0
PAST_TOLERANCE_S = 300
FUTURE_LIMIT_S = 43_200
ALLOWED_WEATHER_MODELS = frozenset({"ecmwf_ifs"})
DEFAULT_REGION = "ap-south-1"


class ConfigError(RuntimeError):
    """The deployment environment is misconfigured."""


@dataclass(frozen=True, slots=True)
class Settings:
    live_enabled: bool
    weather_model: str
    routes_region: str


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    model = env.get("WEATHER_MODEL", "ecmwf_ifs")
    if model not in ALLOWED_WEATHER_MODELS:
        # GFS is flat at 24,140 m over this region; never fall back silently.
        raise ConfigError("unsupported WEATHER_MODEL")
    return Settings(
        live_enabled=env.get("LIVE_ENABLED", "") == "true",
        weather_model=model,
        routes_region=env.get("AWS_REGION", DEFAULT_REGION),
    )
