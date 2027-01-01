"""Diagnostics for the Marble Run integration."""

from dataclasses import asdict
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, split_entity_id

from .connection import GravitraxConfigEntry
from .const import CONF_AREAS, CONF_THINGS


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GravitraxConfigEntry
) -> dict[str, Any]:
    """Return what helps with a bug report.

    Addresses and the title, which contains a part of one, are left out. So are the
    names of rooms and of things at home.
    """
    device = entry.runtime_data.device
    seen = bluetooth.async_last_service_info(
        hass, entry.data[CONF_ADDRESS], connectable=True
    )
    return {
        "options": {
            **entry.options,
            CONF_AREAS: len(entry.options.get(CONF_AREAS, ())),
            CONF_THINGS: sorted(
                split_entity_id(thing)[0]
                for thing in entry.options.get(CONF_THINGS, ())
            ),
        },
        "settings": device.settings.as_dict(),
        "state": asdict(device.state),
        "signals": [
            {"time": time.isoformat(), "data": block.hex(" "), "counted": counted}
            for time, block, counted in device.history
        ],
        "bluetooth": {
            "connectable_scanners": bluetooth.async_scanner_count(
                hass, connectable=True
            ),
            "rssi": seen.rssi if seen else None,
            "service_uuids": seen.service_uuids if seen else None,
        },
    }
