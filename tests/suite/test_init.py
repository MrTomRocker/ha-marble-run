"""Tests for connecting, disconnecting and what survives a restart."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
import logging
from typing import Any
from unittest.mock import patch

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import HaBluetoothConnector
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from homeassistant.util.file import WriteError
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.components.bluetooth import (
    FakeRemoteScanner,
    MockBleakClient,
)

from custom_components.marble_run.const import DOMAIN
from custom_components.marble_run.core.link import LinkError
from custom_components.marble_run.core.protocol import Color, Status
from tests.core.fakes import FakeLink

from .conftest import ADDRESS, TITLE, FakeConnect, settle, wait_for

MODULE = "custom_components.marble_run.connection"
LOCK = [(Status.LOCK, color) for color in Color]
UNLOCK = [(Status.UNLOCK, color) for color in Color]


def registered(hass: HomeAssistant, entry: MockConfigEntry) -> dr.DeviceEntry:
    """Return the only device of the entry."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device


async def test_setup(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The device carries what the Connect tells about itself."""
    assert loaded.state is ConfigEntryState.LOADED
    device = registered(hass, loaded)
    assert device.identifiers == {(DOMAIN, ADDRESS)}
    assert device.connections == {(dr.CONNECTION_BLUETOOTH, ADDRESS)}
    assert device.name == TITLE
    assert (device.sw_version, device.hw_version) == ("17", "3")
    assert not connect.link.written


async def test_setup_without_connect(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The entry loads while the Connect is off and connects once it shows up."""
    caplog.set_level(logging.INFO, MODULE)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    await settle(hass)
    assert not connect.links
    assert not entry.runtime_data.device.state.connected
    assert registered(hass, entry).sw_version is None
    assert caplog.text.count("is not reachable") == 1

    connect.advertise()
    await wait_for(lambda: connect.connected)
    await wait_for(lambda: registered(hass, entry).sw_version == "17")


async def test_reconnect_at_once(
    connect: FakeConnect, loaded: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    """A short interruption needs no new advertisement. It is logged once."""
    caplog.set_level(logging.INFO, MODULE)
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2 and connect.connected)
    await wait_for(lambda: "again" in caplog.text)
    assert caplog.text.count("lost") == 1
    assert caplog.text.count("again") == 1


async def test_reconnect_after_same_advertisement(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The unchanged advertisement of a Connect that is back is noticed."""
    caplog.set_level(logging.INFO, MODULE)
    connect.on = False
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2)
    await settle(hass)
    # No further attempts while nothing is heard from the Connect.
    assert len(connect.links) == 2

    # It advertises, but the attempt fails: the next advertisement counts again.
    for attempts in (3, 4):
        connect.advertise()
        await wait_for(lambda attempts=attempts: len(connect.links) == attempts)
        await settle(hass)
        assert len(connect.links) == attempts

    connect.on = True
    connect.advertise()
    await wait_for(lambda: connect.connected)
    await settle(hass)
    assert caplog.text.count("lost") == 1
    assert "is not reachable" not in caplog.text
    assert caplog.text.count("again") == 1


async def test_reconnect_despite_scanner_that_cannot_connect(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """A Connect is noticed although Home Assistant prefers another scanner.

    Home Assistant keeps the advertisement of the scanner that heard it first,
    unless another one hears it much better. If the first one has no connections
    to offer, the others still count.
    """
    monitor, proxy = (
        FakeRemoteScanner(name, name, connector, connectable)
        for name, connector, connectable in (
            ("monitor", None, False),
            ("proxy", HaBluetoothConnector(MockBleakClient, "proxy", bool), True),
        )
    )
    for scanner in (monitor, proxy):
        loaded.async_on_unload(bluetooth.async_register_scanner(hass, scanner))
    connect.on = False
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2)
    await settle(hass)

    connect.on = True
    connect.advertise_to(monitor)
    await settle(hass)
    assert len(connect.links) == 2
    connect.advertise_to(proxy)
    await wait_for(lambda: connect.connected)


async def test_pause_between_attempts(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Connect that advertises but refuses does not keep the proxy busy."""
    monkeypatch.setattr(f"{MODULE}.RETRY_DELAY", 0.2)
    connect.on = False
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: len(connect.links) == 1)
    connect.on = True
    connect.advertise()
    await settle(hass)
    assert len(connect.links) == 1
    await wait_for(lambda: connect.connected)


async def test_unexpected_error(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A bug in one attempt does not end the attempts."""

    def _faulty(link: FakeLink) -> None:
        link.info = None  # type: ignore[assignment]

    connect.prepare = _faulty
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: "Unexpected error connecting" in caplog.text)
    assert not connect.connected

    connect.prepare = lambda _: None
    connect.advertise()
    await wait_for(lambda: connect.connected)


async def test_switched_off(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Without a wish for a connection nothing connects, even after a reload."""
    await loaded.runtime_data.async_set_enabled(False)
    assert not connect.connected
    connect.advertise()
    await settle(hass)
    assert len(connect.links) == 1

    assert await hass.config_entries.async_reload(loaded.entry_id)
    connect.advertise()
    await settle(hass)
    assert len(connect.links) == 1

    await loaded.runtime_data.async_set_enabled(True)
    await wait_for(lambda: connect.connected)

    # Nothing is left over that would connect a second time.
    await loaded.runtime_data.async_set_enabled(False)
    await loaded.runtime_data.async_set_enabled(True)
    await wait_for(lambda: len(connect.links) == 3 and connect.connected)
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 4 and connect.connected)
    await settle(hass)
    assert len(connect.links) == 4


async def test_switched_off_while_connecting(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """An attempt that takes long is given up."""
    started = asyncio.Event()
    given_up = asyncio.Event()

    async def _hang(*_: object) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            given_up.set()

    def _slow(link: FakeLink) -> None:
        link.connect = _hang  # type: ignore[method-assign]

    connect.prepare = _slow
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await started.wait()
    async with asyncio.timeout(1):
        await entry.runtime_data.async_set_enabled(False)
    assert given_up.is_set()
    assert not entry.runtime_data.device.state.connected


async def test_changed_while_connecting(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A setting changed during an attempt is not mistaken for a lost connection."""
    caplog.set_level(logging.INFO, MODULE)
    reading = asyncio.Event()
    proceed = asyncio.Event()

    def _slow(link: FakeLink) -> None:
        async def _read_info() -> bytes:
            reading.set()
            await proceed.wait()
            return link.info

        link.read_info = _read_info  # type: ignore[method-assign]

    connect.prepare = _slow
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await reading.wait()
    await entry.runtime_data.async_set_bridge_mode({Color.RED}, True)
    proceed.set()
    await wait_for(lambda: entry.runtime_data.device.state.connected)
    await settle(hass)
    assert "lost" not in caplog.text
    assert len(connect.links) == 1

    # The real end is still noticed, without a new advertisement.
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2 and connect.connected)
    assert caplog.text.count("lost") == 1


async def test_settings_cannot_be_saved(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A full disk is logged, but the marble run goes on and is let go of."""
    with patch(
        "homeassistant.helpers.storage.Store.async_save", side_effect=WriteError("full")
    ):
        await loaded.runtime_data.async_set_bridge_mode({Color.RED}, True)
        assert connect.link.sent == [(Status.LOCK, Color.RED)] * 3
        assert "Could not save the settings" in caplog.text
        assert await hass.config_entries.async_unload(loaded.entry_id)
    assert connect.link.sent[3:] == [(Status.UNLOCK, Color.RED)] * 3
    assert not connect.connected


async def _reload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def _unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)


async def _stop(hass: HomeAssistant, _: MockConfigEntry) -> None:
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()


async def _disable_device(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    dr.async_get(hass).async_update_device(
        registered(hass, entry).id, disabled_by=dr.DeviceEntryDisabler.USER
    )
    await hass.async_block_till_done()


async def _switch_off(_: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_set_enabled(False)


@pytest.mark.parametrize(
    "leave", [_unload, _stop, _disable_device, _switch_off, _reload]
)
async def test_elements_are_unlocked(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    hass_storage: dict[str, Any],
    leave: Callable[..., Any],
) -> None:
    """Whenever the Connect is left alone, the elements work on their own again."""
    device = loaded.runtime_data.device
    # As fast as possible, to catch a refresh that comes after unlocking.
    device.refresh_interval = 0.001
    await device.set_bridge_mode(Color, True)
    link = connect.link
    stored = hass_storage[f"{DOMAIN}.{loaded.entry_id}"]
    assert stored["data"]["unlock_colors"] == ["red", "green", "blue"]
    await wait_for(lambda: len(link.written) > 20)

    await leave(hass, loaded)

    assert not link.connected
    assert link.sent[-3:] == UNLOCK
    assert not device.settings.unlock_colors
    # The wish survives.
    assert device.settings.bridge_colors == set(Color)
    count = len(link.written)
    await settle(hass)
    assert len(link.written) == count


async def test_failed_unload(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """If the entities cannot be unloaded, they keep their connection."""
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.FAILED_UNLOAD
    assert connect.connected
    # Home Assistant would only try again after a restart, the clean-up has to.
    loaded.mock_state(hass, ConfigEntryState.LOADED)


async def test_bridge_mode_after_restart(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The elements are locked again after the entry was loaded again."""
    await loaded.runtime_data.device.set_bridge_mode(Color, True)
    await hass.config_entries.async_reload(loaded.entry_id)
    await wait_for(lambda: len(connect.links) == 2 and len(connect.link.sent) >= 9)
    assert connect.link.sent[:9] == LOCK * 3


async def test_unlocking_is_made_up_for(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    hass_storage: dict[str, Any],
) -> None:
    """After a crash with locked elements, the next connection unlocks them."""
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {
            "connection_enabled": True,
            "bridge_colors": [],
            "unlock_colors": ["red", "green", "blue"],
        },
    }
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: not hass_storage[key]["data"]["unlock_colors"])
    assert connect.link.sent == UNLOCK * 3


async def test_hanging_unlock(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unloading does not wait forever for a proxy that does not answer."""
    monkeypatch.setattr(f"{MODULE}.UNLOCK_TIMEOUT", 0.05)
    await loaded.runtime_data.device.set_bridge_mode(Color, True)

    async def _hang(_: bytes) -> None:
        await asyncio.Event().wait()

    connect.link.write = _hang  # type: ignore[method-assign]
    async with asyncio.timeout(1):
        assert await hass.config_entries.async_unload(loaded.entry_id)
    assert not connect.connected
    assert "may still be locked" in caplog.text


async def test_device_disabled(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """A disabled device lets go of the Connect until it is enabled again."""
    registry = dr.async_get(hass)
    device_id = registered(hass, loaded).id
    await _disable_device(hass, loaded)
    assert not connect.connected
    # Other changes do not matter.
    registry.async_update_device(device_id, name_by_user="Track")
    connect.advertise()
    await settle(hass)
    assert len(connect.links) == 1

    await _reload(hass, loaded)
    connect.advertise()
    await settle(hass)
    assert len(connect.links) == 1

    registry.async_update_device(device_id, disabled_by=None)
    await wait_for(lambda: connect.connected)
    assert len(connect.links) == 2


async def test_removed(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    hass_storage: dict[str, Any],
) -> None:
    """Removing deletes the file, and the Connect can be set up again."""
    await loaded.runtime_data.async_set_enabled(True)
    key = f"{DOMAIN}.{loaded.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(loaded.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
    assert not connect.connected
    assert len(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == 1


async def test_battery_is_read_every_hour(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The battery stays current during a long connection."""
    caplog.set_level(logging.DEBUG, MODULE)
    device = loaded.runtime_data.device
    assert device.state.battery == 75

    async def _an_hour_later(hours: int) -> None:
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=hours))
        await hass.async_block_till_done()

    connect.link.battery = bytes((64,))
    await _an_hour_later(1)
    assert device.state.battery == 0

    with patch.object(connect.link, "read_battery", side_effect=LinkError("no")):
        await _an_hour_later(2)
    assert "Could not read the battery" in caplog.text
    assert device.state.battery == 0

    connect.on = False
    connect.link.drop()
    with patch.object(connect.link, "read_battery") as read:
        await _an_hour_later(3)
    read.assert_not_called()


async def test_other_devices_are_ignored(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """Only the own address wakes the connection up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    connect.advertise("02:47:54:00:00:98")
    await settle(hass)
    assert not connect.links
