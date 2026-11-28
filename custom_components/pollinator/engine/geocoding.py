"""Forward (Open-Meteo) and reverse (OpenStreetMap Nominatim) geocoding.

Used only while configuring a location, never during polling.
"""

from __future__ import annotations

from dataclasses import dataclass

import aiohttp

from .sources.base import SourceError, async_get_json

SEARCH_URL = "https://geocoding-api.open-meteo.com/v1/search"
REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"


@dataclass(frozen=True, slots=True)
class Place:
    """A geocoded place."""

    name: str
    latitude: float
    longitude: float
    country_code: str | None = None
    postcode: str | None = None
    timezone: str | None = None
    label: str = ""


async def async_search(
    session: aiohttp.ClientSession, query: str, language: str = "en"
) -> list[Place]:
    """Search places by name (city, town, postcode)."""
    data = await async_get_json(
        session,
        SEARCH_URL,
        name="Open-Meteo geocoding",
        params={"name": query, "count": 8, "language": language, "format": "json"},
    )
    places: list[Place] = []
    for item in data.get("results") or []:
        parts = [item.get("name"), item.get("admin1"), item.get("country")]
        postcodes = item.get("postcodes") or []
        places.append(
            Place(
                name=item.get("name", query),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                country_code=(item.get("country_code") or "").upper() or None,
                postcode=postcodes[0] if postcodes else None,
                timezone=item.get("timezone"),
                label=", ".join(p for p in parts if p),
            )
        )
    return places


async def async_reverse(
    session: aiohttp.ClientSession, latitude: float, longitude: float
) -> tuple[str | None, str | None]:
    """Return (country_code, postcode) for a coordinate, best effort."""
    try:
        data = await async_get_json(
            session,
            REVERSE_URL,
            name="Nominatim",
            params={
                "lat": f"{latitude:.4f}",
                "lon": f"{longitude:.4f}",
                "format": "jsonv2",
                "zoom": 16,
                "addressdetails": 1,
            },
        )
    except SourceError:
        return None, None
    address = data.get("address") or {}
    country = (address.get("country_code") or "").upper() or None
    return country, address.get("postcode")
