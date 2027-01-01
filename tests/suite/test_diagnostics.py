"""Tests for the diagnostics download."""

import json

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.marble_run.const import CONF_AREAS, CONF_THINGS
from tests.core.fakes import received

from .conftest import ADDRESS, FakeConnect


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    connect: FakeConnect,
    loaded: MockConfigEntry,
) -> None:
    """The download helps with a bug report and contains nothing private."""
    hass.config_entries.async_update_entry(
        loaded,
        options={
            CONF_THINGS: ["switch.bedroom", "light.bedroom"],
            CONF_AREAS: ["bedroom", "bedroom_2"],
        },
    )
    good, bad = received(8, 209, 1), received(8, 0, 4)
    # Repeats would only push the others out.
    for data in (good, good, bad, bad, received(6, 0, 1)):
        connect.link.on_data(data)
    result = await get_diagnostics_for_config_entry(hass, hass_client, loaded)
    signals = result.pop("signals")
    assert [(item["data"], item["counted"]) for item in signals] == [
        (good.hex(" "), True),
        (bad.hex(" "), False),
    ]
    assert all(dt_util.parse_datetime(item["time"]) for item in signals)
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
