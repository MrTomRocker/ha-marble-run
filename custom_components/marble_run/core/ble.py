"""The Bluetooth connection to a Connect."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
import logging

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakCharacteristicNotFoundError, BleakError
from bleak_retry_connector import (
    BLEAK_RETRY_EXCEPTIONS,
    BleakClientWithServiceCache,
    establish_connection,
)

from .link import LinkError, NotConnectedError

_LOGGER = logging.getLogger(__name__)

UUID_SIGNAL_WRITE = "0000ff02-0000-1000-8000-00805f9b34fb"
UUID_SIGNAL_NOTIFY = "0000ff03-0000-1000-8000-00805f9b34fb"
UUID_BATTERY = "00002a19-0000-1000-8000-00805f9b34fb"

# A connection that cannot be closed must not hold up unloading or a shutdown.
DISCONNECT_TIMEOUT = 10.0

_ERRORS = (*BLEAK_RETRY_EXCEPTIONS, BleakError)


class BleLink:
    """A Link over bleak.

    Whether the device is reached through a local adapter or a proxy is decided
    by whoever provides the BLEDevice. Nothing here may depend on it.
    """

    def __init__(
        self,
        device: BLEDevice,
        name: str,
        *,
        fresh_device: Callable[[], BLEDevice] | None = None,
        attempts: int = 3,
    ) -> None:
        """Prepare a connection to this device."""
        self._device = device
        self._name = name
        self._fresh_device = fresh_device
        self._attempts = attempts
        self._client: BleakClientWithServiceCache | None = None
        self._established = False
        self._acknowledged = False

    async def connect(
        self,
        on_data: Callable[[bytes], None],
        on_disconnect: Callable[[], None],
    ) -> None:
        """Connect and start to receive notifications."""

        def _notified(_: BleakGATTCharacteristic, data: bytearray) -> None:
            on_data(bytes(data))

        def _disconnected(_: object) -> None:
            # Also called for an attempt that breaks off before the next one works.
            if self._established:
                on_disconnect()

        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                self._device,
                self._name,
                disconnected_callback=_disconnected,
                max_attempts=self._attempts,
                ble_device_callback=self._fresh_device,
            )
        except _ERRORS as err:
            raise LinkError(f"Could not connect: {err}") from err

        self._client = client
        self._established = True
        try:
            writable = client.services.get_characteristic(UUID_SIGNAL_WRITE)
            if writable is None:
                raise BleakCharacteristicNotFoundError(UUID_SIGNAL_WRITE)
            self._acknowledged = "write" in writable.properties
            await client.start_notify(UUID_SIGNAL_NOTIFY, _notified)
        except BleakCharacteristicNotFoundError as err:
            # A stale cache would make every further attempt fail as well.
            with suppress(*_ERRORS):
                await client.clear_cache()
            await self._abandon()
            raise LinkError(f"Not a GraviTrax Connect: {err}") from err
        except _ERRORS as err:
            await self._abandon()
            raise LinkError(f"Could not subscribe: {err}") from err

    async def _abandon(self) -> None:
        """Close a connection that never became usable."""
        with suppress(LinkError):
            await self.disconnect()

    async def disconnect(self) -> None:
        """Close the connection."""
        client, self._client = self._client, None
        if client is None:
            return
        try:
            async with asyncio.timeout(DISCONNECT_TIMEOUT):
                await client.disconnect()
        except _ERRORS as err:
            raise LinkError(f"Could not disconnect: {err}") from err

    def _connected_client(self) -> BleakClientWithServiceCache:
        if self._client is None or not self._client.is_connected:
            raise NotConnectedError("Not connected")
        return self._client

    async def write(self, data: bytes) -> None:
        """Send one signal, acknowledged if the Connect supports it."""
        client = self._connected_client()
        try:
            await client.write_gatt_char(
                UUID_SIGNAL_WRITE, data, response=self._acknowledged
            )
        except _ERRORS as err:
            raise LinkError(f"Could not send: {err}") from err

    async def read_info(self) -> bytes:
        """Read the block that contains firmware and hardware version."""
        return await self._read(UUID_SIGNAL_WRITE)

    async def read_battery(self) -> bytes:
        """Read the battery step."""
        return await self._read(UUID_BATTERY)

    async def _read(self, uuid: str) -> bytes:
        client = self._connected_client()
        try:
            return bytes(await client.read_gatt_char(uuid))
        except _ERRORS as err:
            raise LinkError(f"Could not read: {err}") from err
