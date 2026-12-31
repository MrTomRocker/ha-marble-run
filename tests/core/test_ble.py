"""Tests for the Bluetooth connection, with a stand-in for the bleak client."""

import asyncio
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakCharacteristicNotFoundError, BleakError
import pytest

from custom_components.marble_run.core import ble
from custom_components.marble_run.core.ble import BleLink
from custom_components.marble_run.core.link import LinkError, NotConnectedError


class FakeClient:
    """The part of a bleak client that BleLink uses."""

    def __init__(self) -> None:
        """Create a client that works."""
        self.is_connected = True
        self.properties: list[str] | None = ["write", "write-without-response"]
        self.error: Exception | None = None
        self.notify_error: Exception | None = None
        self.writes: list[tuple[bytes, bool]] = []
        self.cache_cleared = False
        self.notify: Callable[[Any, bytearray], None]
        self.disconnected: Callable[[Any], None]
        self.services = SimpleNamespace(get_characteristic=self._characteristic)

    def _characteristic(self, uuid: str) -> SimpleNamespace | None:
        assert uuid == ble.UUID_SIGNAL_WRITE
        if self.properties is None:
            return None
        return SimpleNamespace(properties=self.properties)

    async def start_notify(self, uuid: str, callback: Callable[..., None]) -> None:
        """Subscribe."""
        assert uuid == ble.UUID_SIGNAL_NOTIFY
        if self.notify_error:
            raise self.notify_error
        self.notify = callback

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool) -> None:
        """Record a write."""
        if self.error:
            raise self.error
        self.writes.append((data, response))

    async def read_gatt_char(self, uuid: str) -> bytearray:
        """Return something that shows what was read."""
        if self.error:
            raise self.error
        return bytearray(uuid[4:8].encode())

    async def clear_cache(self) -> bool:
        """Remember that the cache was cleared."""
        self.cache_cleared = True
        return True

    async def disconnect(self) -> None:
        """Disconnect."""
        if self.error:
            raise self.error
        self.is_connected = False
        self.disconnected(self)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    """Let establish_connection return the fake client."""
    fake = FakeClient()

    async def _establish(*_: Any, disconnected_callback: Any, **__: Any) -> FakeClient:
        fake.disconnected = disconnected_callback
        return fake

    monkeypatch.setattr(ble, "establish_connection", _establish)
    return fake


@pytest.fixture
def link() -> BleLink:
    """Return an unused link."""
    return BleLink(BLEDevice("02:00:00:00:00:99", "GravitraxConnect", {}), "test")


async def test_use(client: FakeClient, link: BleLink) -> None:
    """Connect, receive, read, write and disconnect."""
    data: list[bytes] = []
    ends: list[bool] = []
    await link.connect(data.append, lambda: ends.append(True))
    client.notify(None, bytearray(b"\x13\x01"))
    assert data == [b"\x13\x01"]
    assert isinstance(data[0], bytes)
    await link.write(b"\x01")
    assert client.writes == [(b"\x01", True)]
    assert await link.read_info() == b"ff02"
    assert await link.read_battery() == b"2a19"
    await link.disconnect()
    assert ends == [True]
    await link.disconnect()
    with pytest.raises(NotConnectedError):
        await link.write(b"\x01")


async def test_write_without_response(client: FakeClient, link: BleLink) -> None:
    """Acknowledged writes are only used if the Connect offers them."""
    client.properties = ["write-without-response"]
    await link.connect(lambda _: None, lambda: None)
    await link.write(b"\x01")
    assert client.writes == [(b"\x01", False)]


async def test_connection_fails(link: BleLink, monkeypatch: pytest.MonkeyPatch) -> None:
    """Errors of bleak become ours."""

    async def _fail(*_: Any, **__: Any) -> None:
        raise BleakError("no slot")

    monkeypatch.setattr(ble, "establish_connection", _fail)
    with pytest.raises(LinkError, match="no slot"):
        await link.connect(lambda _: None, lambda: None)


async def test_attempt_breaks_off(
    client: FakeClient, link: BleLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the end of a finished connection counts, not that of an attempt."""

    async def _second_try(*_: Any, disconnected_callback: Any, **__: Any) -> FakeClient:
        disconnected_callback(client)
        client.disconnected = disconnected_callback
        return client

    monkeypatch.setattr(ble, "establish_connection", _second_try)
    ends: list[bool] = []
    await link.connect(lambda _: None, lambda: ends.append(True))
    assert ends == []
    client.disconnected(client)
    assert ends == [True]


async def test_wrong_device(client: FakeClient, link: BleLink) -> None:
    """Without the characteristic the cache is cleared and the link closed."""
    client.properties = None
    with pytest.raises(LinkError, match="Not a GraviTrax"):
        await link.connect(lambda _: None, lambda: None)
    assert client.cache_cleared
    assert not client.is_connected


@pytest.mark.parametrize(
    ("error", "cleared"),
    [
        (BleakError("busy"), False),
        (BleakCharacteristicNotFoundError(ble.UUID_SIGNAL_NOTIFY), True),
        (TimeoutError(), False),
    ],
)
async def test_subscribing_fails(
    client: FakeClient, link: BleLink, error: Exception, cleared: bool
) -> None:
    """A link without notifications is useless and gets closed."""
    client.notify_error = error
    with pytest.raises(LinkError):
        await link.connect(lambda _: None, lambda: None)
    assert client.cache_cleared is cleared
    assert not client.is_connected


async def test_errors_while_connected(client: FakeClient, link: BleLink) -> None:
    """Writing, reading and disconnecting report errors as ours."""
    await link.connect(lambda _: None, lambda: None)
    client.error = BleakError("gone")
    with pytest.raises(LinkError, match="send"):
        await link.write(b"\x01")
    with pytest.raises(LinkError, match="read"):
        await link.read_info()
    with pytest.raises(LinkError, match="disconnect"):
        await link.disconnect()


async def test_broken_connection(client: FakeClient, link: BleLink) -> None:
    """A connection bleak reports as gone is not used any more."""
    await link.connect(lambda _: None, lambda: None)
    client.is_connected = False
    with pytest.raises(NotConnectedError):
        await link.read_battery()


async def test_hanging_disconnect(
    client: FakeClient, link: BleLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A proxy that does not answer does not hold up disconnecting."""

    async def _hang() -> None:
        await asyncio.Event().wait()

    await link.connect(lambda _: None, lambda: None)
    monkeypatch.setattr(client, "disconnect", _hang)
    monkeypatch.setattr(ble, "DISCONNECT_TIMEOUT", 0.01)
    with pytest.raises(LinkError, match="disconnect"):
        async with asyncio.timeout(1):
            await link.disconnect()
