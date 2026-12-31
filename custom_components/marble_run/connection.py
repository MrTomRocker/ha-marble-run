"""Keeps a Connect connected through the Bluetooth of Home Assistant."""

import asyncio
from collections.abc import Callable, Collection
from contextlib import suppress
from datetime import datetime, timedelta
import logging

from bleak.backends.device import BLEDevice
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import (
    async_track_device_registry_updated_event,
    async_track_time_interval,
)

from .const import DOMAIN, MANUFACTURER, MODEL
from .core.ble import BleLink
from .core.device import ConnectDevice
from .core.link import LinkError, NotConnectedError
from .core.protocol import Color, Target
from .programs import ProgramManager

_LOGGER = logging.getLogger(__name__)

# Pause after a failed attempt, so an unreachable Connect does not keep a proxy busy.
RETRY_DELAY = 5.0
UNLOCK_TIMEOUT = 10.0
BATTERY_INTERVAL = timedelta(hours=1)

type GravitraxConfigEntry = ConfigEntry[ConnectConnection]


async def async_test_connection(hass: HomeAssistant, address: str, name: str) -> None:
    """Connect once and read from the Connect. Raises LinkError if that fails."""
    ble_device = bluetooth.async_ble_device_from_address(
        hass, address, connectable=True
    )
    if ble_device is None:
        raise NotConnectedError("Not in range")
    link = BleLink(ble_device, name, attempts=1)
    try:
        await link.connect(lambda _: None, lambda: None)
        await link.read_info()
    finally:
        with suppress(LinkError):
            await link.disconnect()


class ConnectConnection:
    """Connects a device whenever a connection is wanted and possible.

    It is wanted unless the user switched it off, disabled the device or Home
    Assistant is about to let go of it.
    """

    def __init__(
        self, hass: HomeAssistant, entry: GravitraxConfigEntry, device: ConnectDevice
    ) -> None:
        """Register the device. Nothing is connected yet."""
        self.device = device
        self.programs = ProgramManager(hass, entry, device)
        self._hass = hass
        self._entry = entry
        self._address: str = entry.data[CONF_ADDRESS]
        self._device_id = (
            dr.async_get(hass)
            .async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, self._address)},
                connections={(dr.CONNECTION_BLUETOOTH, self._address)},
                manufacturer=MANUFACTURER,
                model=MODEL,
                name=entry.title,
            )
            .id
        )
        self._closed = False
        self._loss_reported = False
        self._advertised = asyncio.Event()
        self._lost = asyncio.Event()
        # Serialises starting and stopping.
        self._lock = asyncio.Lock()
        self._tasks: list[asyncio.Task[None]] = []
        self._unsubscribe: list[Callable[[], None]] = []

    # What is wanted

    @callback
    def async_setup(self) -> None:
        """Follow the device registry and start to connect in the background."""
        self._entry.async_on_unload(
            async_track_device_registry_updated_event(
                self._hass, self._device_id, self._registry_updated
            )
        )
        self._schedule_update()

    async def async_set_enabled(self, enabled: bool) -> None:
        """Connect, or disconnect and free the proxy for other devices."""
        await self.device.set_connection_enabled(enabled)
        await self._async_update()

    async def async_send(
        self,
        target: Target,
        color: Color,
        *,
        count: int = 1,
        interval: float = 0,
        resends: int | None = None,
    ) -> None:
        """Send a signal or a series, and tell the user if that fails."""
        try:
            await self.device.send(
                target, color, count=count, interval=interval, resends=resends
            )
        except NotConnectedError as err:
            raise self._error("not_connected") from err
        except LinkError as err:
            raise self._error("send_failed") from err

    async def async_set_bridge_mode(
        self, colors: Collection[Color], enabled: bool
    ) -> None:
        """Lock or unlock the elements, and tell the user if that fails."""
        await self.programs.async_keep_mode(colors)
        try:
            await self.device.set_bridge_mode(colors, enabled)
        except LinkError as err:
            raise self._error("bridge_mode_failed") from err

    def _error(self, translation_key: str) -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=translation_key,
            translation_placeholders={"name": self._entry.title},
        )

    async def async_shut_down(self) -> None:
        """Unlock the elements and disconnect for good."""
        await self.programs.async_shut_down()
        self._closed = True
        await self._async_update()

    @callback
    def _registry_updated(
        self, event: Event[dr.EventDeviceRegistryUpdatedData]
    ) -> None:
        """Handle a device that was disabled or enabled.

        Home Assistant only disables the entities and leaves the rest to us.
        """
        if event.data["action"] == "update" and "disabled_by" in event.data["changes"]:
            self._schedule_update()

    @callback
    def _schedule_update(self) -> None:
        self._entry.async_create_task(
            self._hass, self._async_update(), f"{self._entry.title} connection"
        )

    @property
    def _wanted(self) -> bool:
        if self._closed or not self.device.settings.connection_enabled:
            return False
        registered = dr.async_get(self._hass).async_get(self._device_id)
        return registered is not None and not registered.disabled

    async def _async_update(self) -> None:
        """Start or stop, whichever is due."""
        async with self._lock:
            if self._wanted and not self._tasks:
                self._start()
            elif not self._wanted and self._tasks:
                await self._stop()

    @callback
    def _start(self) -> None:
        self._loss_reported = False
        self._unsubscribe = [
            self.device.add_listener(self._state_changed),
            # Reports every advertisement. The usual callback leaves out those that
            # did not change, and a Connect always advertises the same.
            bluetooth.async_register_advertisement_callback(
                self._hass, self._seen, self._address
            ),
            async_track_time_interval(
                self._hass, self._async_read_battery, BATTERY_INTERVAL
            ),
        ]
        self._tasks = [
            self._entry.async_create_background_task(
                self._hass, target, f"{self._entry.title} {name}"
            )
            for name, target in (
                ("connect", self._keep_connected()),
                ("refresh", self.device.run_refresh()),
            )
        ]

    async def _stop(self) -> None:
        """Stop everything that sends before the elements are unlocked."""
        await self.programs.async_stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        await self.device.disconnect(UNLOCK_TIMEOUT)

    # Connecting

    @callback
    def _seen(self, service_info: bluetooth.BluetoothServiceInfoBleak) -> None:
        """Handle an advertisement, which any scanner may have heard."""
        if service_info.connectable:
            self._advertised.set()

    @callback
    def _state_changed(self) -> None:
        if not self.device.state.connected:
            self._lost.set()

    def _ble_device(self) -> BLEDevice | None:
        """Return the Connect by the best way to reach it right now."""
        return bluetooth.async_ble_device_from_address(
            self._hass, self._address, connectable=True
        )

    async def _keep_connected(self) -> None:
        """Connect, and again whenever the connection is lost."""
        while True:
            ble_device = self._ble_device()
            if ble_device is not None and await self._connect(ble_device):
                # Settings that changed during the attempt have set the event, too.
                while self.device.state.connected:
                    self._lost.clear()
                    await self._lost.wait()
                self._report_loss("Connection to %s lost")
                continue
            self._report_loss("%s is not reachable, waiting for it")
            self._advertised.clear()
            if ble_device is not None:
                await asyncio.sleep(RETRY_DELAY)
            await self._advertised.wait()

    async def _connect(self, ble_device: BLEDevice) -> bool:
        """Try to connect."""
        link = BleLink(
            ble_device,
            self._entry.title,
            fresh_device=lambda: self._ble_device() or ble_device,
        )
        try:
            await self.device.connect(link)
        except LinkError as err:
            _LOGGER.debug("Could not connect to %s: %s", self._entry.title, err)
            return False
        except Exception:
            _LOGGER.exception("Unexpected error connecting to %s", self._entry.title)
            await self.device.disconnect(UNLOCK_TIMEOUT)
            return False
        self._report_return()
        self._update_registry()
        return True

    @callback
    def _report_loss(self, message: str) -> None:
        """Log once that the Connect is gone."""
        if not self._loss_reported:
            _LOGGER.info(message, self._entry.title)
        self._loss_reported = True

    @callback
    def _report_return(self) -> None:
        """Log once that the Connect is back."""
        if self._loss_reported:
            _LOGGER.info("Connected to %s again", self._entry.title)
        self._loss_reported = False

    @callback
    def _update_registry(self) -> None:
        """Store the versions, so they are known while the Connect is off."""
        state = self.device.state
        if state.firmware is not None:
            dr.async_get(self._hass).async_update_device(
                self._device_id, sw_version=str(state.firmware)
            )
        if state.hardware is not None:
            dr.async_get(self._hass).async_update_device(
                self._device_id, hw_version=str(state.hardware)
            )

    async def _async_read_battery(self, _: datetime) -> None:
        """Read the battery, which the Connect does not report by itself."""
        if not self.device.state.connected:
            return
        try:
            await self.device.update_battery()
        except LinkError as err:
            _LOGGER.debug("Could not read the battery: %s", err)
