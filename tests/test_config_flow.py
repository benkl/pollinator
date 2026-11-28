"""Config and options flow."""

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pollinator.const import (
    CONF_ALERT_THRESHOLD,
    CONF_ALLERGENS,
    CONF_DWD_REGION,
    CONF_FREE_SOURCES,
    CONF_GOOGLE_KEY,
    CONF_LOCATION,
    CONF_SEARCH,
    DOMAIN,
)
from custom_components.pollinator.engine.geocoding import REVERSE_URL, SEARCH_URL
from custom_components.pollinator.engine.sources.google import URL as GOOGLE_URL

from .conftest import load_fixture

FREIBURG = {CONF_LATITUDE: 47.9959, CONF_LONGITUDE: 7.8522}


@pytest.fixture(autouse=True)
def no_setup():
    with patch("custom_components.pollinator.async_setup_entry", return_value=True):
        yield


async def test_map_location_flow(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(
        REVERSE_URL, json={"address": {"country_code": "de", "postcode": "79098"}}
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: FREIBURG}
    )
    assert result["step_id"] == "sources"
    placeholders = result["description_placeholders"]
    assert placeholders["dwd_region"].startswith("Baden-Württemberg")
    assert placeholders["cams"] == "✓"
    assert placeholders["zip"] == "—"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_FREE_SOURCES: ["open_meteo", "dwd"], CONF_DWD_REGION: "111"},
    )
    assert result["step_id"] == "allergens"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ALLERGENS: ["birch"], CONF_ALERT_THRESHOLD: 3.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"]["country_code"] == "DE"
    assert result["options"][CONF_FREE_SOURCES] == ["open_meteo", "dwd"]
    assert result["options"][CONF_ALLERGENS] == ["birch"]


async def test_search_flow(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(SEARCH_URL, json=load_fixture("geocoding.json"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NAME: hass.config.location_name,
            CONF_LOCATION: FREIBURG,
            CONF_SEARCH: "Freiburg",
        },
    )
    assert result["step_id"] == "place"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"place": "0"}
    )
    assert result["step_id"] == "sources"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Freiburg im Breisgau"
    assert result["data"]["postcode"] == "79098"
    assert result["data"]["time_zone"] == "Europe/Berlin"
    # Free sources default to those covering the location.
    assert set(result["options"][CONF_FREE_SOURCES]) == {"open_meteo", "dwd"}


async def test_search_not_found(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(SEARCH_URL, json={})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "X", CONF_LOCATION: FREIBURG, CONF_SEARCH: "Nowhereville"},
    )
    assert result["errors"] == {CONF_SEARCH: "place_not_found"}


async def test_invalid_api_key(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(REVERSE_URL, json={"address": {"country_code": "de"}})
    aioclient_mock.get(GOOGLE_URL, status=403)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: FREIBURG}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_GOOGLE_KEY: "bad"}
    )
    assert result["errors"] == {CONF_GOOGLE_KEY: "invalid_auth"}


async def test_already_configured(hass: HomeAssistant, aioclient_mock) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="47.996_7.852").add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: FREIBURG}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(GOOGLE_URL, json=load_fixture("google.json"))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**FREIBURG, "country_code": "DE", "postcode": "79098", CONF_NAME: "Home"},
        options={CONF_FREE_SOURCES: ["dwd"], CONF_ALLERGENS: ["birch"]},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_FREE_SOURCES: ["dwd", "open_meteo"], CONF_GOOGLE_KEY: " good "},
    )
    assert result["step_id"] == "allergens"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ALLERGENS: ["birch", "grass"], CONF_ALERT_THRESHOLD: 4}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_GOOGLE_KEY] == "good"
    assert entry.options[CONF_ALLERGENS] == ["birch", "grass"]
