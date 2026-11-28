"""Pollen data providers."""

from __future__ import annotations

from .ambee import AmbeeSource
from .base import (
    PollenSource,
    SourceAuthError,
    SourceError,
    SourceRateLimitedError,
    SourceUnsupportedError,
)
from .dwd import DwdPollenSource
from .google import GooglePollenSource
from .open_meteo import OpenMeteoPollenSource
from .pollen_com import PollenComSource
from .tomorrow import TomorrowIoSource
from .weather import OpenMeteoWeather

SOURCES: dict[str, type[PollenSource]] = {
    cls.id: cls
    for cls in (
        DwdPollenSource,
        GooglePollenSource,
        OpenMeteoPollenSource,
        PollenComSource,
        AmbeeSource,
        TomorrowIoSource,
    )
}

__all__ = [
    "SOURCES",
    "AmbeeSource",
    "DwdPollenSource",
    "GooglePollenSource",
    "OpenMeteoPollenSource",
    "OpenMeteoWeather",
    "PollenComSource",
    "PollenSource",
    "SourceAuthError",
    "SourceError",
    "SourceRateLimitedError",
    "SourceUnsupportedError",
    "TomorrowIoSource",
]
