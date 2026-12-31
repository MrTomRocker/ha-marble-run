"""A test Home Assistant with Bluetooth and a stand-in for the Connect.

Advertisements pass through the real Bluetooth integration. Only the connection
itself is replaced.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from typing import Any
from unittest.mock import patch

from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service_info.bluetooth import BluetoothServiceInfo
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.bluetooth import (
    FakeRemoteScanner,
    generate_advertisement_data,
    generate_ble_device,
    inject_bluetooth_service_info,
)

from custom_components.marble_run.const import DOMAIN
from tests.core.fakes import FakeLink

ADDRESS = "02:47:54:00:00:99"
OTHER_ADDRESS = "02:47:54:00:00:98"
TITLE = "GraviTrax Connect (0099)"


def service_info(address: str = ADDRESS) -> BluetoothServiceInfo:
    """Return the advertisement of a Connect, always the same."""
    return BluetoothServiceInfo(
        name="GravitraxConnect",
        address=address,
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=[],
        source="local",
    )


class FakeConnect:
    """A Connect that can be switched off and hands out its connections."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Create a Connect that is on."""
        self._hass = hass
        self.on = True
        self.error: Exception | None = None
        self.prepare: Callable[[FakeLink], None] = lambda _: None
        self.links: list[FakeLink] = []

    def __call__(self, device: Any, name: str, **kwargs: Any) -> FakeLink:
        """Replace BleLink."""
        if self.error:
            raise self.error
        link = FakeLink()
        link.fail_connect = not self.on
        self.prepare(link)
        self.links.append(link)
        return link

    @property
    def link(self) -> FakeLink:
        """Return the latest connection."""
        return self.links[-1]

    @property
    def connected(self) -> bool:
        """Return whether the latest connection stands."""
        return bool(self.links) and self.link.connected

    def advertise(self, address: str = ADDRESS) -> None:
        """Send an advertisement."""
        inject_bluetooth_service_info(self._hass, service_info(address))

    @staticmethod
    def advertise_to(scanner: FakeRemoteScanner) -> None:
        """Send an advertisement that only one scanner hears."""
        info = service_info()
        scanner.inject_advertisement(
            generate_ble_device(info.address, info.name),
            generate_advertisement_data(
                local_name=info.name, service_uuids=info.service_uuids, rssi=info.rssi
            ),
        )


async def wait_for(condition: Callable[[], Any]) -> None:
    """Wait until something that runs in the background has happened."""
    async with asyncio.timeout(2):
        while not condition():  # noqa: ASYNC110 (any condition, not only events)
            await asyncio.sleep(0.001)


async def settle(hass: HomeAssistant) -> None:
    """Give background tasks the time to do something they should not do."""
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    """Return the entity ID, which depends on the names of device and entity."""
    result = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{ADDRESS}_{key}"
    )
    assert result, f"{platform} {key} does not exist"
    return result


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Keep what Home Assistant writes, like blueprints, out of the source tree."""
    return hass_tmp_config_dir


@pytest.fixture(autouse=True)
def _integration(
    enable_custom_integrations: None,
    enable_bluetooth: None,
    hass_storage: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load custom integrations and Bluetooth, and shorten the waiting times."""
    package = "custom_components.marble_run"
    monkeypatch.setattr(f"{package}.connection.RETRY_DELAY", 0)
    monkeypatch.setattr(f"{package}.core.device.MODE_ROUND_GAP", 0)


@pytest.fixture
async def connect(hass: HomeAssistant) -> AsyncGenerator[FakeConnect]:
    """Return a Connect that has not advertised yet."""
    fake = FakeConnect(hass)
    with patch("custom_components.marble_run.connection.BleLink", fake):
        yield fake


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry that is not loaded yet."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=ADDRESS, title=TITLE, data={CONF_ADDRESS: ADDRESS}
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> AsyncGenerator[MockConfigEntry]:
    """Return a loaded entry with a connected Connect."""
    connect.advertise()
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: entry.runtime_data.device.state.connected)
    yield entry
    if hass.config_entries.async_get_entry(entry.entry_id):
        await hass.config_entries.async_unload(entry.entry_id)
