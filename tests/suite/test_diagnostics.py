"""Tests for the diagnostics download."""

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.marble_run.const import CONF_AREAS, CONF_THINGS

from .conftest import ADDRESS


async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, loaded: MockConfigEntry
) -> None:
    """The download helps with a bug report and contains nothing private."""
    hass.config_entries.async_update_entry(
        loaded,
        options={
            CONF_THINGS: ["switch.bedroom", "light.bedroom"],
            CONF_AREAS: ["bedroom", "bedroom_2"],
        },
    )
    result = await get_diagnostics_for_config_entry(hass, hass_client, loaded)
    assert result == {
        "options": {"things": ["light", "switch"], "areas": 2},
        "settings": {
            "connection_enabled": True,
            "bridge_colors": [],
            "unlock_colors": [],
        },
        "state": {"connected": True, "battery": 75, "firmware": 17, "hardware": 3},
        "bluetooth": {"connectable_scanners": 1, "rssi": -60, "service_uuids": []},
    }
    text = json.dumps(result).upper()
    assert "BEDROOM" not in text
    assert ADDRESS not in text
    assert ADDRESS[-5:].replace(":", "") not in text
