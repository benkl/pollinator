"""Open-Meteo weather forecast: the context that drives pollen release."""

from __future__ import annotations

from datetime import UTC, date, datetime

import aiohttp

from ..geo import Location
from ..models import WeatherDay, WeatherNow, WeatherReading
from .base import async_get_json

URL = "https://api.open-meteo.com/v1/forecast"
DAILY = (
    "precipitation_sum,precipitation_hours,wind_speed_10m_max,"
    "relative_humidity_2m_mean,temperature_2m_max,weather_code"
)
CURRENT = (
    "precipitation,wind_speed_10m,relative_humidity_2m,temperature_2m,weather_code"
)


class OpenMeteoWeather:
    """Fetches the weather context (free, global, no key)."""

    attribution = "Weather data by Open-Meteo.com"

    def __init__(self, session: aiohttp.ClientSession, location: Location) -> None:
        """Initialise."""
        self._session = session
        self.location = location

    async def async_fetch(self) -> WeatherReading:
        """Fetch daily and current weather."""
        data = await async_get_json(
            self._session,
            URL,
            name="Open-Meteo weather",
            params={
                "latitude": f"{self.location.latitude:.4f}",
                "longitude": f"{self.location.longitude:.4f}",
                "daily": DAILY,
                "current": CURRENT,
                "forecast_days": 5,
                "timezone": "auto",
            },
        )
        return parse(data, datetime.now(UTC))


def _at(values: list, index: int):
    return values[index] if index < len(values) else None


def parse(data: dict, fetched_at: datetime) -> WeatherReading:
    """Parse an Open-Meteo forecast response."""
    daily = data.get("daily") or {}
    days: list[WeatherDay] = []
    for i, stamp in enumerate(daily.get("time") or []):
        code = _at(daily.get("weather_code") or [], i)
        days.append(
            WeatherDay(
                day=date.fromisoformat(stamp),
                precipitation_sum=_at(daily.get("precipitation_sum") or [], i),
                precipitation_hours=_at(daily.get("precipitation_hours") or [], i),
                wind_speed_max=_at(daily.get("wind_speed_10m_max") or [], i),
                humidity_mean=_at(daily.get("relative_humidity_2m_mean") or [], i),
                temperature_max=_at(daily.get("temperature_2m_max") or [], i),
                weather_code=None if code is None else int(code),
            )
        )
    cur = data.get("current") or {}
    now = None
    if cur:
        now = WeatherNow(
            precipitation=cur.get("precipitation"),
            wind_speed=cur.get("wind_speed_10m"),
            humidity=cur.get("relative_humidity_2m"),
            temperature=cur.get("temperature_2m"),
            weather_code=cur.get("weather_code"),
        )
    return WeatherReading(
        fetched_at=fetched_at, timezone=data.get("timezone"), days=days, now=now
    )
