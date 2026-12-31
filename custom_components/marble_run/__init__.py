"""The Marble Run integration for GraviTrax Connect."""

from functools import partial

from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .connection import ConnectConnection, GravitraxConfigEntry
from .const import (
    CONF_ALL_THINGS,
    CONF_AREAS,
    CONF_REFRESH_INTERVAL,
    CONF_RESENDS,
    CONF_THINGS,
    DOMAIN,
    PLATFORMS,
)
from .core.device import DEFAULT_REFRESH_INTERVAL, DEFAULT_RESENDS, ConnectDevice
from .panel import async_setup_panel, async_update_panel
from .programs import async_remove_programs
from .services import async_setup_services
from .store import SettingsStore
from .websocket import async_setup_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions, which exist even while no Connect is loaded."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_setup_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GravitraxConfigEntry) -> bool:
    """Set up a Connect. It may be switched off, it is connected once it shows up."""
    store = SettingsStore(hass, entry.entry_id)
    settings = await store.async_load()
    device = ConnectDevice(settings, partial(store.async_save, settings))
    connection = ConnectConnection(hass, entry, device)
    _apply_options(entry, connection)
    await connection.programs.async_load()
    entry.runtime_data = connection

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _async_stop(_: Event) -> None:
        """Unlock the elements: a shutdown does not unload config entries."""
        await connection.async_shut_down()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop)
    )
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    connection.async_setup()
    await async_update_panel(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GravitraxConfigEntry) -> bool:
    """Unlock the elements and disconnect."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shut_down()
    await async_update_panel(hass)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: GravitraxConfigEntry) -> None:
    """Delete the stored settings and let the Connect be discovered again.

    Home Assistant does the latter only for entries that came from a discovery.
    """
    await SettingsStore(hass, entry.entry_id).async_remove()
    await async_remove_programs(hass, entry.entry_id)
    await async_update_panel(hass)
    bluetooth.async_rediscover_address(hass, entry.data[CONF_ADDRESS])


async def _async_entry_updated(
    hass: HomeAssistant, entry: GravitraxConfigEntry
) -> None:
    """Apply changed options without a reload, which would drop the connection."""
    _apply_options(entry, entry.runtime_data)
    await async_update_panel(hass)


@callback
def _apply_options(entry: GravitraxConfigEntry, connection: ConnectConnection) -> None:
    device = connection.device
    device.resends = entry.options.get(CONF_RESENDS, DEFAULT_RESENDS)
    device.refresh_interval = entry.options.get(
        CONF_REFRESH_INTERVAL, DEFAULT_REFRESH_INTERVAL
    )
    connection.programs.home.async_choose(
        entry.options.get(CONF_THINGS, ()),
        areas=entry.options.get(CONF_AREAS, ()),
        everything=entry.options.get(CONF_ALL_THINGS, False),
    )
