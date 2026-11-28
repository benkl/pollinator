"""End-to-end setup with mocked providers."""

from datetime import timedelta

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_NAME, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.pollinator.const import (
    CONF_ALERT_THRESHOLD,
    CONF_ALLERGENS,
    CONF_FREE_SOURCES,
    CONF_GOOGLE_KEY,
    DOMAIN,
)
from custom_components.pollinator.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.pollinator.engine.sources.dwd import URL as DWD_URL
from custom_components.pollinator.engine.sources.google import URL as GOOGLE_URL
from custom_components.pollinator.engine.sources.open_meteo import URL as OM_URL
from custom_components.pollinator.engine.sources.weather import URL as WEATHER_URL

from .conftest import load_fixture


def _entry(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        data={
            CONF_NAME: "Home",
            CONF_LATITUDE: 47.9959,
            CONF_LONGITUDE: 7.8522,
            "country_code": "DE",
            "postcode": "79098",
            "time_zone": "Europe/Berlin",
        },
        options=options,
    )
    entry.add_to_hass(hass)
    return entry


def _spring_dwd():
    data = load_fixture("dwd.json")
    for item in data["content"]:
        if item["partregion_id"] == 111:
            item["Pollen"]["Birke"].update(today="3", tomorrow="2-3")
            item["Pollen"]["Esche"].update(today="1-2")
    return data


async def test_setup_and_entities(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    freezer.move_to("2026-11-28T13:00:00+00:00")
    aioclient_mock.get(DWD_URL, json=_spring_dwd())
    aioclient_mock.get(OM_URL, json=load_fixture("open_meteo.json"))
    aioclient_mock.get(WEATHER_URL, json=load_fixture("weather.json"))
    aioclient_mock.get(GOOGLE_URL, status=403)

    entry = _entry(
        hass,
        **{
            CONF_FREE_SOURCES: ["dwd", "open_meteo"],
            CONF_GOOGLE_KEY: "revoked",
            CONF_ALLERGENS: ["birch"],
            CONF_ALERT_THRESHOLD: 3.5,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_allergen_birch"
    )
    birch = hass.states.get(entity_id)
    # DWD says 3 (= 4.5), CAMS says 0 → robust fusion leans to the trusted
    # regional forecast but the disagreement lowers confidence.
    assert 2.5 < float(birch.state) < 4.5
    assert birch.attributes["confidence"] < 60
    assert set(birch.attributes["sources"]) == {"dwd", "open_meteo"}
    assert len(birch.attributes["forecast"]) == 5

    risk_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_allergy_risk"
    )
    risk = hass.states.get(risk_id)
    assert risk.state == birch.state
    assert risk.attributes["driver"] == "birch"

    alert_id = registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_pollen_alert"
    )
    assert hass.states.get(alert_id).state in (STATE_ON, "off")

    level_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_pollen_level"
    )
    assert hass.states.get(level_id).state in ("moderate", "high", "very_high")

    dominant_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_dominant_allergen"
    )
    assert hass.states.get(dominant_id).state == "birch"

    sources_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_active_sources"
    )
    sources = hass.states.get(sources_id)
    assert sources.state == "2"
    assert sources.attributes["sources"]["google"]["status"] == "auth_failed"
    assert "revoked" not in str(sources.attributes)

    # Hazel is a DWD species, so its entity exists; olive is CAMS-only.
    assert registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_allergen_hazel"
    )
    assert registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_allergen_olive"
    )
    # Nobody provides plane pollen here and it wasn't selected.
    assert not registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_allergen_plane"
    )

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"][CONF_LATITUDE] == "**REDACTED**"
    assert diag["entry"]["options"][CONF_GOOGLE_KEY] == "**REDACTED**"
    assert diag["report"]["sources_used"] == ["dwd", "open_meteo"]


async def test_source_failure_keeps_cache(
    hass: HomeAssistant, aioclient_mock, freezer
) -> None:
    freezer.move_to("2026-11-28T13:00:00+00:00")
    aioclient_mock.get(DWD_URL, json=_spring_dwd())
    aioclient_mock.get(WEATHER_URL, json=load_fixture("weather.json"))
    entry = _entry(hass, **{CONF_FREE_SOURCES: ["dwd"]})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    aioclient_mock.clear_requests()
    aioclient_mock.get(DWD_URL, status=500)
    aioclient_mock.get(WEATHER_URL, json=load_fixture("weather.json"))
    freezer.tick(timedelta(hours=4))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    assert coordinator.states["dwd"].status.startswith("error")
    assert coordinator.data.sources_used == ["dwd"]  # cached reading still used


async def test_no_sources_falls_back_to_seasonal(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(WEATHER_URL, status=500)
    entry = _entry(hass, **{CONF_FREE_SOURCES: []})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_pollen_index"
    )
    state = hass.states.get(entity_id)
    assert state.state not in ("unknown", "unavailable")
    assert state.attributes["sources_used"] == []
    assert await hass.config_entries.async_unload(entry.entry_id)
