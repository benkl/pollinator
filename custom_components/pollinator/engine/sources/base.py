"""Common source plumbing."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

import aiohttp

from ..geo import Location
from ..models import Allergen, SourceReading

USER_AGENT = "HomeAssistant-Pollinator/1.0"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)


class SourceError(Exception):
    """A source failed to deliver data."""


class SourceAuthError(SourceError):
    """API key rejected."""


class SourceRateLimitedError(SourceError):
    """Quota exhausted / rate limited."""


class SourceUnsupportedError(SourceError):
    """The provider does not cover this location."""


class PollenSource(ABC):
    """Base class for a pollen data provider."""

    id: ClassVar[str]
    name: ClassVar[str]
    attribution: ClassVar[str]
    # Base trust in this provider, 0–1. Expert regional forecasts that use
    # real measurement networks score highest; generic models lower.
    reliability: ClassVar[float]
    refresh_interval: ClassVar[timedelta]
    # Data older than this is discarded.
    max_age: ClassVar[timedelta] = timedelta(hours=36)
    requires_api_key: ClassVar[bool] = False
    # Allergens this provider can resolve individually.
    provides: ClassVar[frozenset[Allergen]] = frozenset()

    def __init__(
        self,
        session: aiohttp.ClientSession,
        location: Location,
        api_key: str | None = None,
        **options: Any,
    ) -> None:
        """Initialise the source."""
        self._session = session
        self.location = location
        self._api_key = api_key
        self.options = options

    @classmethod
    def covers(cls, location: Location) -> bool | None:
        """Whether the provider covers a location (None = unknown/global)."""
        return None

    @abstractmethod
    async def async_fetch(self) -> SourceReading:
        """Fetch and normalise current data."""

    @staticmethod
    def _now() -> datetime:
        return datetime.now(UTC)

    async def _get_json(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Any:
        return await async_get_json(
            self._session,
            url,
            name=self.name,
            params=params,
            headers=headers,
            body_hook=self._raise_for_body,
        )

    def _raise_for_body(self, status: int, body: str) -> None:  # noqa: B027
        """Hook for providers that signal coverage errors in the body."""


async def async_get_json(
    session: aiohttp.ClientSession,
    url: str,
    *,
    name: str,
    params: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    body_hook: Callable[[int, str], None] | None = None,
) -> Any:
    """GET a JSON document, mapping failures onto source errors."""
    merged = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        merged.update(headers)
    try:
        async with session.get(
            url, params=params, headers=merged, timeout=REQUEST_TIMEOUT
        ) as resp:
            if resp.status in (401, 403):
                raise SourceAuthError(f"{name}: authentication failed")
            if resp.status == 429:
                raise SourceRateLimitedError(f"{name}: rate limited")
            if resp.status >= 400:
                if body_hook is not None:
                    body_hook(resp.status, await resp.text())
                raise SourceError(f"{name}: HTTP {resp.status}")
            return await resp.json(content_type=None)
    except TimeoutError as err:
        raise SourceError(f"{name}: timeout") from err
    except aiohttp.ClientError as err:
        # Never echo the exception text: it can contain the URL incl. API key.
        raise SourceError(f"{name}: {type(err).__name__}") from err
    except ValueError as err:
        raise SourceError(f"{name}: invalid JSON") from err
