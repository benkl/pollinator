"""The dashboard card is served and registered with the frontend."""

import json
from pathlib import Path
import re
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant

from custom_components.pollinator import async_setup
from custom_components.pollinator.const import CARD_FILENAME, CARD_URL_BASE
from custom_components.pollinator.engine.models import Allergen, Category

ROOT = Path(__file__).parents[1] / "custom_components" / "pollinator"
CARD = (ROOT / "frontend" / CARD_FILENAME).read_text(encoding="utf-8")
STRINGS = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))


async def test_card_registered(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")
    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    with patch("custom_components.pollinator.add_extra_js_url") as add_js:
        assert await async_setup(hass, {})
    (paths,) = hass.http.async_register_static_paths.call_args.args
    assert paths[0].url_path == CARD_URL_BASE
    assert Path(paths[0].path, CARD_FILENAME).is_file()
    version = json.loads((ROOT / "manifest.json").read_text())["version"]
    add_js.assert_called_once_with(hass, f"{CARD_URL_BASE}/{CARD_FILENAME}?v={version}")


async def test_card_skipped_without_frontend(hass: HomeAssistant) -> None:
    with patch("custom_components.pollinator.add_extra_js_url") as add_js:
        assert await async_setup(hass, {})
    add_js.assert_not_called()


def test_card_version_matches_manifest():
    version = json.loads((ROOT / "manifest.json").read_text())["version"]
    assert re.search(r'const VERSION = "([^"]+)"', CARD).group(1) == version


def test_card_uses_existing_translation_keys():
    sensors = STRINGS["entity"]["sensor"]
    for key in re.findall(r'_state\(keys, "([a-z_]+)"\)', CARD):
        assert key in sensors or key in STRINGS["entity"]["binary_sensor"], key
    for category in Category:
        assert f"category_{category.value}" in sensors
    assert set(sensors["dominant_allergen"]["state"]) >= {a.value for a in Allergen}


def test_card_translations_complete():
    tables = dict(re.findall(r"\n  (\w\w): \{(.*?)\n  \},", CARD, re.S))
    assert set(tables) == {"en", "de", "fr"}
    keys = {
        lang: set(re.findall(r"\n    (\w+):", body)) for lang, body in tables.items()
    }
    assert keys["en"] == keys["de"] == keys["fr"]
