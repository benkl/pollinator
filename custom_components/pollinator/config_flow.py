"""Config and options flow for Pollinator."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME, CONF_TIME_ZONE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    LocationSelector,
    LocationSelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ALERT_THRESHOLD,
    CONF_ALLERGENS,
    CONF_COUNTRY,
    CONF_DWD_REGION,
    CONF_FREE_SOURCES,
    CONF_LOCATION,
    CONF_PLACE,
    CONF_POSTCODE,
    CONF_SEARCH,
    CONF_ZIP,
    DEFAULT_ALERT_THRESHOLD,
    DOMAIN,
    FREE_SOURCES,
    KEYED_SOURCES,
)
from .engine.geo import DWD_REGIONS, Location, in_cams_europe, nearest_dwd_region
from .engine.geocoding import Place, async_reverse, async_search
from .engine.models import Allergen
from .engine.sources import (
    SOURCES,
    SourceAuthError,
    SourceError,
    SourceRateLimitedError,
    SourceUnsupportedError,
)

try:  # Home Assistant ≥ 2026.x
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]


def _location(data: dict[str, Any]) -> Location:
    return Location(
        latitude=float(data[CONF_LATITUDE]),
        longitude=float(data[CONF_LONGITUDE]),
        country_code=data.get(CONF_COUNTRY),
        postcode=data.get(CONF_POSTCODE),
        timezone=data.get(CONF_TIME_ZONE),
    )


def _coverage_summary(location: Location) -> str:
    parts = [f"Country: {location.country_code or '?'}"]
    parts.append(
        "CAMS Europe: "
        + ("yes" if in_cams_europe(location.latitude, location.longitude) else "no")
    )
    if SOURCES["dwd"].covers(location):
        region = nearest_dwd_region(location.latitude, location.longitude)
        parts.append(f"DWD region: {DWD_REGIONS[region]}")
    if location.country_code == "US":
        parts.append(f"ZIP: {location.postcode or '?'}")
    return " · ".join(parts)


def _sources_schema(location: Location, current: dict[str, Any]) -> vol.Schema:
    """Schema for selecting sources and entering API keys."""
    default_free = current.get(
        CONF_FREE_SOURCES,
        [sid for sid in FREE_SOURCES if SOURCES[sid].covers(location)],
    )
    schema: dict[Any, Any] = {
        vol.Optional(CONF_FREE_SOURCES, default=default_free): SelectSelector(
            SelectSelectorConfig(
                options=list(FREE_SOURCES),
                multiple=True,
                mode=SelectSelectorMode.LIST,
                translation_key="free_source",
            )
        ),
    }
    if SOURCES["dwd"].covers(location):
        default_region = str(
            current.get(
                CONF_DWD_REGION,
                nearest_dwd_region(location.latitude, location.longitude),
            )
        )
        schema[vol.Optional(CONF_DWD_REGION, default=default_region)] = SelectSelector(
            SelectSelectorConfig(
                options=[
                    SelectOptionDict(value=str(rid), label=name)
                    for rid, name in DWD_REGIONS.items()
                ],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    if location.country_code == "US":
        schema[
            vol.Optional(
                CONF_ZIP,
                description={
                    "suggested_value": current.get(CONF_ZIP, location.postcode)
                },
            )
        ] = TextSelector()
    password = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
    for key in KEYED_SOURCES.values():
        schema[vol.Optional(key, description={"suggested_value": current.get(key)})] = (
            password
        )
    return vol.Schema(schema)


def _allergen_schema(current: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_ALLERGENS, default=current.get(CONF_ALLERGENS, [])
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[a.value for a in Allergen],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="allergen",
                )
            ),
            vol.Optional(
                CONF_ALERT_THRESHOLD,
                default=current.get(CONF_ALERT_THRESHOLD, DEFAULT_ALERT_THRESHOLD),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=1, max=5, step=0.5, mode=NumberSelectorMode.SLIDER
                )
            ),
        }
    )


async def _validate_sources(
    hass: HomeAssistant,
    location: Location,
    user_input: dict[str, Any],
    previous: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Clean the sources step input and test any new API keys."""
    errors: dict[str, str] = {}
    cleaned = dict(user_input)
    for key in KEYED_SOURCES.values():
        value = (cleaned.get(key) or "").strip()
        if value:
            cleaned[key] = value
        else:
            cleaned.pop(key, None)
    if CONF_ZIP in cleaned:
        cleaned[CONF_ZIP] = (cleaned[CONF_ZIP] or "").strip()[:5]

    session = async_get_clientsession(hass)
    for source_id, key in KEYED_SOURCES.items():
        api_key = cleaned.get(key)
        if not api_key or api_key == previous.get(key):
            continue
        source = SOURCES[source_id](session, location, api_key=api_key)
        try:
            await source.async_fetch()
        except SourceAuthError:
            errors[key] = "invalid_auth"
        except SourceUnsupportedError:
            errors[key] = "not_covered"
        except SourceRateLimitedError:
            pass  # the key works, the quota is just spent for now
        except SourceError:
            errors[key] = "cannot_connect"
    return cleaned, errors


class PollinatorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise."""
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}
        self._places: list[Place] = []

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PollinatorOptionsFlow:
        """Return the options flow."""
        return PollinatorOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a location on the map or search for a place."""
        errors: dict[str, str] = {}
        if user_input is not None:
            query = (user_input.get(CONF_SEARCH) or "").strip()
            self._data[CONF_NAME] = user_input[CONF_NAME]
            if query:
                try:
                    self._places = await async_search(
                        async_get_clientsession(self.hass),
                        query,
                        self.hass.config.language or "en",
                    )
                except SourceError:
                    errors["base"] = "cannot_connect"
                else:
                    if self._places:
                        return await self.async_step_place()
                    errors[CONF_SEARCH] = "place_not_found"
            else:
                loc = user_input[CONF_LOCATION]
                return await self._async_set_location(
                    float(loc[CONF_LATITUDE]), float(loc[CONF_LONGITUDE])
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_NAME,
                        default=self._data.get(
                            CONF_NAME, self.hass.config.location_name
                        ),
                    ): TextSelector(),
                    vol.Required(
                        CONF_LOCATION,
                        default={
                            CONF_LATITUDE: self.hass.config.latitude,
                            CONF_LONGITUDE: self.hass.config.longitude,
                        },
                    ): LocationSelector(LocationSelectorConfig(radius=False)),
                    vol.Optional(CONF_SEARCH): TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_place(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose among search results."""
        if user_input is not None:
            place = self._places[int(user_input[CONF_PLACE])]
            if self._data.get(CONF_NAME) in (None, "", self.hass.config.location_name):
                self._data[CONF_NAME] = place.name
            postcode = place.postcode
            country = place.country_code
            if postcode is None:
                rev_country, postcode = await async_reverse(
                    async_get_clientsession(self.hass), place.latitude, place.longitude
                )
                country = country or rev_country
            return await self._async_set_location(
                place.latitude,
                place.longitude,
                country=country,
                postcode=postcode,
                timezone=place.timezone,
            )
        return self.async_show_form(
            step_id="place",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PLACE, default="0"): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=str(i), label=p.label or p.name)
                                for i, p in enumerate(self._places)
                            ],
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def _async_set_location(
        self,
        latitude: float,
        longitude: float,
        *,
        country: str | None = None,
        postcode: str | None = None,
        timezone: str | None = None,
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(f"{latitude:.3f}_{longitude:.3f}")
        self._abort_if_unique_id_configured()
        if country is None and postcode is None:
            country, postcode = await async_reverse(
                async_get_clientsession(self.hass), latitude, longitude
            )
        self._data.update(
            {
                CONF_LATITUDE: round(latitude, 5),
                CONF_LONGITUDE: round(longitude, 5),
                CONF_COUNTRY: (country or self.hass.config.country or "").upper()
                or None,
                CONF_POSTCODE: postcode,
                CONF_TIME_ZONE: timezone or self.hass.config.time_zone,
            }
        )
        return await self.async_step_sources()

    async def async_step_sources(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose data sources and enter optional API keys."""
        location = _location(self._data)
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned, errors = await _validate_sources(
                self.hass, location, user_input, {}
            )
            if not errors:
                self._options.update(cleaned)
                return await self.async_step_allergens()
            user_input = cleaned
        return self.async_show_form(
            step_id="sources",
            data_schema=_sources_schema(location, user_input or {}),
            errors=errors,
            description_placeholders={"coverage": _coverage_summary(location)},
        )

    async def async_step_allergens(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose personal allergens and the alert threshold."""
        if user_input is not None:
            self._options.update(user_input)
            return self.async_create_entry(
                title=self._data[CONF_NAME], data=self._data, options=self._options
            )
        return self.async_show_form(
            step_id="allergens", data_schema=_allergen_schema(self._options)
        )


class PollinatorOptionsFlow(OptionsFlowWithReload):
    """Change sources, keys and allergens."""

    def __init__(self) -> None:
        """Initialise."""
        self._options: dict[str, Any] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sources and API keys."""
        location = _location(dict(self.config_entry.data))
        current = dict(self.config_entry.options)
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned, errors = await _validate_sources(
                self.hass, location, user_input, current
            )
            if not errors:
                self._options = {
                    k: v
                    for k, v in current.items()
                    if k in (CONF_ALLERGENS, CONF_ALERT_THRESHOLD)
                }
                self._options.update(cleaned)
                return await self.async_step_allergens()
            current = {**current, **cleaned}
        return self.async_show_form(
            step_id="init",
            data_schema=_sources_schema(location, current),
            errors=errors,
            description_placeholders={"coverage": _coverage_summary(location)},
        )

    async def async_step_allergens(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allergens and threshold."""
        if user_input is not None:
            self._options.update(user_input)
            return self.async_create_entry(data=self._options)
        return self.async_show_form(
            step_id="allergens",
            data_schema=_allergen_schema(dict(self.config_entry.options)),
        )
