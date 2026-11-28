"""Data update coordinator: schedules every source and runs the fusion."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_TIME_ZONE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALLERGENS,
    CONF_COUNTRY,
    CONF_DWD_REGION,
    CONF_FREE_SOURCES,
    CONF_POSTCODE,
    CONF_ZIP,
    DOMAIN,
    FORECAST_DAYS,
    KEYED_SOURCES,
    UPDATE_INTERVAL,
    WEATHER_REFRESH,
)
from .engine.fusion import PollenReport, build_report
from .engine.geo import Location
from .engine.models import Allergen, SourceReading, WeatherReading
from .engine.sources import (
    SOURCES,
    OpenMeteoWeather,
    PollenSource,
    SourceAuthError,
    SourceError,
    SourceRateLimitedError,
    SourceUnsupportedError,
)

_LOGGER = logging.getLogger(__name__)

type PollinatorConfigEntry = ConfigEntry[PollinatorCoordinator]

_RETRY_UNSUPPORTED = timedelta(hours=24)
_RETRY_AUTH = timedelta(hours=6)
_RETRY_RATE_LIMIT = timedelta(hours=1)
_RETRY_ERROR = timedelta(minutes=15)
_FETCH_TIMEOUT = 45


@dataclass
class SourceState:
    """Runtime bookkeeping for one source."""

    source: PollenSource
    reading: SourceReading | None = None
    status: str = "pending"
    error: str | None = None
    last_attempt: datetime | None = None
    last_success: datetime | None = None
    retry_after: datetime | None = None

    def due(self, now: datetime) -> bool:
        """Whether this source should be fetched now."""
        if self.retry_after is not None and now < self.retry_after:
            return False
        if self.last_success is None:
            return True
        return now - self.last_success >= self.source.refresh_interval

    def weight(self, now: datetime) -> float:
        """Effective fusion weight: reliability decayed by data age."""
        if self.reading is None:
            return 0.0
        age = now - self.reading.fetched_at
        if age > self.source.max_age:
            return 0.0
        if age <= self.source.refresh_interval * 2:
            return self.source.reliability
        return self.source.reliability * 0.6

    def as_dict(self, now: datetime) -> dict[str, Any]:
        """Diagnostics/attribute view."""
        return {
            "name": self.source.name,
            "status": self.status,
            "error": self.error,
            "weight": round(self.weight(now), 2),
            "last_success": self.last_success.isoformat()
            if self.last_success
            else None,
            "attribution": self.source.attribution,
            **(
                {"meta": self.reading.meta}
                if self.reading and self.reading.meta
                else {}
            ),
        }


def location_from_entry(entry: ConfigEntry) -> Location:
    """Build the engine location from a config entry."""
    return Location(
        latitude=float(entry.data[CONF_LATITUDE]),
        longitude=float(entry.data[CONF_LONGITUDE]),
        country_code=entry.data.get(CONF_COUNTRY),
        postcode=entry.data.get(CONF_POSTCODE),
        timezone=entry.data.get(CONF_TIME_ZONE),
    )


def enabled_source_ids(options: dict[str, Any]) -> list[str]:
    """Source ids enabled by the options."""
    ids = [s for s in options.get(CONF_FREE_SOURCES, []) if s in SOURCES]
    ids += [sid for sid, key in KEYED_SOURCES.items() if options.get(key)]
    return ids


class PollinatorCoordinator(DataUpdateCoordinator[PollenReport]):
    """Fetches all sources on their own cadence and fuses them."""

    config_entry: PollinatorConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PollinatorConfigEntry) -> None:
        """Initialise."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
        )
        session = async_get_clientsession(hass)
        self.location = location_from_entry(entry)
        options = dict(entry.options)
        self.selected_allergens: list[Allergen] = [
            Allergen(a) for a in options.get(CONF_ALLERGENS, []) if a in Allergen
        ]
        self.states: dict[str, SourceState] = {}
        for source_id in enabled_source_ids(options):
            cls = SOURCES[source_id]
            key_option = KEYED_SOURCES.get(source_id)
            extra: dict[str, Any] = {}
            if source_id == "dwd" and options.get(CONF_DWD_REGION):
                extra["region"] = int(options[CONF_DWD_REGION])
            if source_id == "pollen_com" and options.get(CONF_ZIP):
                extra["zip"] = options[CONF_ZIP]
            source = cls(
                session,
                self.location,
                api_key=options.get(key_option) if key_option else None,
                **extra,
            )
            self.states[source_id] = SourceState(source)
        self._weather_client = OpenMeteoWeather(session, self.location)
        self.weather: WeatherReading | None = None
        self._weather_fetched: datetime | None = None

    @property
    def provided_allergens(self) -> set[Allergen]:
        """Allergens any enabled source can resolve."""
        provided: set[Allergen] = set()
        for state in self.states.values():
            provided |= set(state.source.provides)
            if state.reading:
                for day in state.reading.days:
                    provided |= set(day.allergens)
        return provided

    async def _fetch_source(self, state: SourceState, now: datetime) -> None:
        state.last_attempt = now
        try:
            async with asyncio.timeout(_FETCH_TIMEOUT):
                reading = await state.source.async_fetch()
        except SourceUnsupportedError as err:
            state.status, state.error = "unsupported", str(err)
            state.reading = None
            state.retry_after = now + _RETRY_UNSUPPORTED
        except SourceAuthError as err:
            state.status, state.error = "auth_failed", str(err)
            state.retry_after = now + _RETRY_AUTH
        except SourceRateLimitedError as err:
            state.status, state.error = "rate_limited", str(err)
            state.retry_after = now + _RETRY_RATE_LIMIT
        except (SourceError, TimeoutError) as err:
            state.status, state.error = "error", str(err) or "timeout"
            state.retry_after = now + _RETRY_ERROR
        except Exception as err:
            _LOGGER.exception("Unexpected error from %s", state.source.name)
            state.status, state.error = "error", repr(err)
            state.retry_after = now + _RETRY_ERROR
        else:
            state.reading = reading
            state.status, state.error = "ok", None
            state.last_success = now
            state.retry_after = None
            return
        _LOGGER.debug("%s: %s", state.source.name, state.error)
        if state.reading is not None and state.weight(now) > 0:
            state.status = f"{state.status} (using cached)"

    async def _fetch_weather(self, now: datetime) -> None:
        if self._weather_fetched and now - self._weather_fetched < WEATHER_REFRESH:
            return
        try:
            async with asyncio.timeout(_FETCH_TIMEOUT):
                self.weather = await self._weather_client.async_fetch()
            self._weather_fetched = now
        except (SourceError, TimeoutError) as err:
            _LOGGER.debug("Weather unavailable: %s", err)

    def _today(self) -> date:
        """Today's date at the monitored location (not necessarily HA's)."""
        tz_name = (
            self.weather.timezone if self.weather else None
        ) or self.location.timezone
        tz = dt_util.get_time_zone(tz_name) if tz_name else None
        return dt_util.now(tz or dt_util.get_default_time_zone()).date()

    async def _async_update_data(self) -> PollenReport:
        now = dt_util.utcnow()
        jobs = [
            self._fetch_source(state, now)
            for state in self.states.values()
            if state.due(now)
        ]
        jobs.append(self._fetch_weather(now))
        await asyncio.gather(*jobs)

        readings = {sid: s.reading for sid, s in self.states.items() if s.reading}
        weights = {sid: s.weight(now) for sid, s in self.states.items()}
        return build_report(
            readings,
            weights,
            today=self._today(),
            latitude=self.location.latitude,
            weather=self.weather,
            selected=self.selected_allergens,
            horizon_days=FORECAST_DAYS,
        )

    def source_status(self) -> dict[str, dict[str, Any]]:
        """Status of all sources."""
        now = dt_util.utcnow()
        return {sid: state.as_dict(now) for sid, state in self.states.items()}
