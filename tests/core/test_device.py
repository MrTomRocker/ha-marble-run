"""Tests for commands, bridge mode and listeners."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import suppress
import logging
from typing import Any

import pytest

from custom_components.marble_run.core import device as device_module
from custom_components.marble_run.core.device import ConnectDevice
from custom_components.marble_run.core.link import LinkError, NotConnectedError
from custom_components.marble_run.core.model import ConnectSettings
from custom_components.marble_run.core.protocol import (
    Color,
    Signal,
    Status,
    Stone,
    Target,
)

from .fakes import FakeLink, received

LOCK = [(Status.LOCK, color) for color in Color]
UNLOCK = [(Status.UNLOCK, color) for color in Color]


class Store:
    """Records what was saved."""

    def __init__(self) -> None:
        """Start with the defaults."""
        self.settings = ConnectSettings()
        self.saved: list[dict[str, Any]] = []

    async def save(self) -> None:
        """Record a save."""
        self.saved.append(self.settings.as_dict())


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shorten the waiting times."""
    monkeypatch.setattr(device_module, "MODE_ROUND_GAP", 0)
    monkeypatch.setattr(device_module, "MODE_RETRY_INTERVAL", 0.01)


@pytest.fixture
def store() -> Store:
    """Return default settings."""
    return Store()


@pytest.fixture
def link() -> FakeLink:
    """Return a link that works."""
    return FakeLink()


@pytest.fixture
def device(store: Store) -> ConnectDevice:
    """Return a device that sends every signal once and never refreshes."""
    return ConnectDevice(store.settings, store.save, resends=1, refresh_interval=0)


@pytest.fixture
async def refreshing(device: ConnectDevice) -> AsyncGenerator[ConnectDevice]:
    """Run the refresh in the background, as the integration does."""
    task = asyncio.create_task(device.run_refresh())
    yield device
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


# Connection


async def test_connect(device: ConnectDevice, link: FakeLink) -> None:
    """Connecting reads versions and battery and tells the listeners."""
    seen: list[bool] = []
    device.add_listener(lambda: seen.append(device.state.connected))
    await device.connect(link)
    assert device.state.connected
    assert (device.state.firmware, device.state.hardware) == (17, 3)
    assert device.state.battery == 75
    assert seen == [True]
    assert link.written == []


async def test_connect_fails(device: ConnectDevice, link: FakeLink) -> None:
    """After a failed attempt the next one can succeed."""
    link.fail_connect = True
    with pytest.raises(LinkError):
        await device.connect(link)
    assert not device.state.connected
    await device.connect(FakeLink())
    assert device.state.connected


async def test_connect_twice(device: ConnectDevice, link: FakeLink) -> None:
    """A second link is refused and the first one stays."""
    await device.connect(link)
    with pytest.raises(LinkError):
        await device.connect(FakeLink())
    assert device.state.connected


async def test_connection_lost_during_setup(
    device: ConnectDevice, link: FakeLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A connection that breaks while reading is not reported as connected."""

    async def _read() -> bytes:
        link.drop()
        return b"\xa0"

    monkeypatch.setattr(link, "read_battery", _read)
    with pytest.raises(NotConnectedError):
        await device.connect(link)
    assert not device.state.connected


async def test_connection_lost(device: ConnectDevice, link: FakeLink) -> None:
    """A lost connection is reported once, and a new link works."""
    await device.connect(link)
    seen: list[bool] = []
    device.add_listener(lambda: seen.append(device.state.connected))
    link.drop()
    assert seen == [False]
    with pytest.raises(NotConnectedError):
        await device.send(Target.ALL, Color.RED)
    second = FakeLink()
    await device.connect(second)
    link.on_disconnect()
    assert device.state.connected


async def test_connection_enabled(device: ConnectDevice, store: Store) -> None:
    """The wish for a connection is stored and announced."""
    calls: list[bool] = []
    device.add_listener(lambda: calls.append(device.settings.connection_enabled))
    await device.set_connection_enabled(False)
    assert calls == [False]
    assert store.saved[-1]["connection_enabled"] is False


async def test_short_info_and_unknown_battery(
    device: ConnectDevice, link: FakeLink
) -> None:
    """Unexpected answers leave the value unknown."""
    link.info, link.battery = b"\x00", b"\x01"
    await device.connect(link)
    assert device.state.firmware is None
    assert device.state.hardware is None
    assert device.state.battery is None


async def test_update_battery(device: ConnectDevice, link: FakeLink) -> None:
    """The battery can be read again."""
    with pytest.raises(NotConnectedError):
        await device.update_battery()
    await device.connect(link)
    link.battery = b"\x40"
    await device.update_battery()
    assert device.state.battery == 0


# Receiving


async def test_signals(device: ConnectDevice, link: FakeLink) -> None:
    """Signals arrive once, those of a Connect and broken ones not at all."""
    signals: list[Signal] = []
    unsubscribe = device.add_signal_listener(signals.append)
    await device.connect(link)
    finish = received(Stone.FINISH, 0, Color.RED)
    link.on_data(finish)
    link.on_data(finish)
    link.on_data(received(Stone.BRIDGE, Status.LOCK, Color.RED))
    link.on_data(finish[:5] + b"\x00\x01")
    assert [(signal.stone, signal.color) for signal in signals] == [(2, 1)]
    unsubscribe()
    link.on_data(received(Stone.FINISH, 0, Color.BLUE))
    assert len(signals) == 1


async def test_signals_while_connecting(
    device: ConnectDevice, link: FakeLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A signal before the connection is announced is passed on right after it."""
    seen: list[tuple[str, bool]] = []
    device.add_listener(lambda: seen.append(("state", device.state.connected)))
    device.add_signal_listener(
        lambda _: seen.append(("signal", device.state.connected))
    )

    async def _read_info() -> bytes:
        link.on_data(received(Stone.FINISH, Target.ALL, Color.RED))
        return link.info

    monkeypatch.setattr(link, "read_info", _read_info)
    await device.connect(link)
    assert seen == [("state", True), ("signal", True)]

    # What arrived in an attempt that failed is not reported later.
    link.drop()
    seen.clear()
    failing = FakeLink()

    async def _fail() -> bytes:
        failing.on_data(received(Stone.FINISH, Target.ALL, Color.RED, message_id=1))
        raise LinkError("no")

    monkeypatch.setattr(failing, "read_info", _fail)
    with pytest.raises(LinkError):
        await device.connect(failing)
    await device.connect(FakeLink())
    assert seen == [("state", True)]


async def test_faulty_listeners(
    device: ConnectDevice, link: FakeLink, caplog: pytest.LogCaptureFixture
) -> None:
    """A listener that raises does not keep the others from being called."""

    def _fail(*_: object) -> None:
        raise ValueError

    calls: list[object] = []
    device.add_listener(_fail)
    device.add_listener(lambda: calls.append("state"))
    device.add_signal_listener(_fail)
    device.add_signal_listener(lambda _: calls.append("signal"))
    await device.connect(link)
    link.on_data(received(Stone.TRIGGER, 0, Color.GREEN))
    assert calls == ["state", "signal"]
    assert len([r for r in caplog.records if r.levelno == logging.ERROR]) == 2


# Sending


async def test_send(device: ConnectDevice, link: FakeLink) -> None:
    """A signal is repeated with the same number, the next one gets a new one."""
    await device.connect(link)
    await device.send(Target.STARTER, Color.GREEN, resends=3)
    await device.send(Target.STARTER, Color.GREEN)
    assert link.sent == [(Target.STARTER, Color.GREEN)] * 4
    assert len(set(link.written[:3])) == 1
    assert link.written[3][4] == (link.written[0][4] + 1) % 256


async def test_send_series(device: ConnectDevice, link: FakeLink) -> None:
    """A series sends new signals and lets others in between."""
    await device.connect(link)
    series = asyncio.create_task(
        device.send(Target.STARTER, Color.RED, count=3, interval=0.02)
    )
    await asyncio.sleep(0.01)
    await device.send(Target.SOUND, Color.BLUE)
    await series
    assert link.sent == [(1, 1), (4, 3), (1, 1), (1, 1)]
    assert len({data[4] for data in link.written}) == 4


async def test_send_fails(device: ConnectDevice, link: FakeLink) -> None:
    """The caller learns about a failure."""
    with pytest.raises(NotConnectedError):
        await device.send(Target.ALL, Color.RED)
    await device.connect(link)
    link.fail_write = True
    with pytest.raises(LinkError):
        await device.send(Target.ALL, Color.RED)


async def test_repeats_stay_together(device: ConnectDevice, link: FakeLink) -> None:
    """Two signals sent at the same time do not mix their repeats."""
    await device.connect(link)
    await asyncio.gather(
        device.send(Target.STARTER, Color.RED, resends=3),
        device.send(Target.SWITCH, Color.RED, resends=3),
    )
    assert link.sent == [(1, 1)] * 3 + [(2, 1)] * 3


# Bridge mode


async def test_bridge_mode(device: ConnectDevice, link: FakeLink, store: Store) -> None:
    """Locking and unlocking reaches all three colours, several times."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    assert link.sent == LOCK * 3
    assert len({data[4] for data in link.written}) == 9
    assert store.saved[-1]["bridge_colors"]
    assert store.saved[-1]["unlock_colors"]
    link.written.clear()
    await device.set_bridge_mode(Color, False)
    assert link.sent == UNLOCK * 3
    assert not store.saved[-1]["bridge_colors"]
    assert not store.saved[-1]["unlock_colors"]


async def test_pending_is_saved_before_locking(
    device: ConnectDevice, link: FakeLink, store: Store
) -> None:
    """A crash right after the first write must not leave the elements locked."""
    pending: list[list[str]] = []
    link.on_write = lambda _: pending.append(store.saved[-1]["unlock_colors"])
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    assert pending == [["red", "green", "blue"]] * 9


async def test_bridge_mode_per_color(
    device: ConnectDevice, link: FakeLink, store: Store
) -> None:
    """Changing one colour sends nothing to the others."""
    await device.connect(link)
    await device.set_bridge_mode([Color.RED], True)
    await device.set_bridge_mode([Color.BLUE], True)
    assert link.sent == [(Status.LOCK, 1)] * 3 + [(Status.LOCK, 3)] * 3
    assert store.saved[-1]["bridge_colors"] == ["red", "blue"]
    assert store.saved[-1]["unlock_colors"] == ["red", "blue"]

    link.written.clear()
    await device.set_bridge_mode([Color.RED], False)
    assert link.sent == [(Status.UNLOCK, 1)] * 3
    assert store.saved[-1]["bridge_colors"] == ["blue"]
    assert store.saved[-1]["unlock_colors"] == ["blue"]

    # Only what is locked gets unlocked.
    link.written.clear()
    await device.disconnect()
    assert link.sent == [(Status.UNLOCK, 3)] * 3

    second = FakeLink()
    await device.connect(second)
    assert second.sent == [(Status.LOCK, 3)] * 3


async def test_colors_at_the_same_time(device: ConnectDevice, link: FakeLink) -> None:
    """Three switches used at once do not get in each other's way."""
    await device.connect(link)
    for enabled, status in ((True, Status.LOCK), (False, Status.UNLOCK)):
        link.written.clear()
        await asyncio.gather(
            *(device.set_bridge_mode([color], enabled) for color in Color)
        )
        assert sorted(link.sent) == sorted([(status, color) for color in Color] * 3)
    assert not device.settings.unlock_colors


async def test_unlock_and_lock_are_made_up_for(
    device: ConnectDevice, link: FakeLink
) -> None:
    """On the next connection one colour may need unlocking, another one locking."""
    device.settings.unlock_colors = {Color.RED, Color.GREEN}
    device.settings.bridge_colors = {Color.GREEN}
    await device.connect(link)
    assert link.sent == [(Status.UNLOCK, 1)] * 3 + [(Status.LOCK, 2)] * 3
    assert device.settings.unlock_colors == {Color.GREEN}


async def test_wanted_again_while_unlocking(
    device: ConnectDevice, link: FakeLink
) -> None:
    """Switched off and on again quickly: the colour ends up locked and noted."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.written.clear()

    def _on_again(_: bytes) -> None:
        device.settings.bridge_colors.add(Color.RED)

    link.on_write = _on_again
    await device.set_bridge_mode(Color, False)
    assert link.sent.count((Status.UNLOCK, 1)) == 1
    assert link.sent.count((Status.UNLOCK, 2)) == 3
    assert link.sent[-3:] == [(Status.LOCK, 1)] * 3
    assert device.settings.unlock_colors == {Color.RED}


async def test_off_on_off_while_unlocking(
    device: ConnectDevice, link: FakeLink
) -> None:
    """A colour that missed a round of unlocking is not taken for unlocked."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.written.clear()

    def _on_and_off(_: bytes) -> None:
        if len(link.written) == 6:
            device.settings.bridge_colors.add(Color.RED)
        elif len(link.written) == 7:
            device.settings.bridge_colors.discard(Color.RED)

    link.on_write = _on_and_off
    await device.set_bridge_mode(Color, False)
    assert device.settings.unlock_colors == {Color.RED}

    link.written.clear()
    await device.disconnect()
    assert link.sent == [(Status.UNLOCK, 1)] * 3
    assert not device.settings.unlock_colors


async def test_switched_off_before_locking(
    device: ConnectDevice,
    link: FakeLink,
    store: Store,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Switched off while storage is still busy: nothing gets locked any more."""
    await device.connect(link)
    storage = asyncio.Event()

    async def _slow_save() -> None:
        await storage.wait()

    device.settings.bridge_colors = set(Color)
    monkeypatch.setattr(device, "_save", _slow_save)
    device.refresh_interval = 0.001
    refresh = asyncio.create_task(device.run_refresh())
    await asyncio.sleep(0.01)
    off = asyncio.create_task(device.set_bridge_mode(Color, False))
    await asyncio.sleep(0)
    storage.set()
    await off
    await asyncio.sleep(0.01)
    refresh.cancel()
    assert link.sent == UNLOCK * 3
    assert not device.settings.unlock_colors


async def test_bridge_mode_without_connection(
    device: ConnectDevice, link: FakeLink
) -> None:
    """The wish is applied as soon as there is a connection."""
    await device.set_bridge_mode(Color, True)
    assert not device.settings.unlock_colors
    await device.connect(link)
    assert link.sent == LOCK * 3


async def test_bridge_mode_while_connecting(
    device: ConnectDevice, link: FakeLink
) -> None:
    """During an attempt the wish is stored, and applied once it succeeded."""
    connecting = asyncio.Event()
    proceed = asyncio.Event()
    connect = link.connect

    async def _slow(*args: Any) -> None:
        connecting.set()
        await proceed.wait()
        await connect(*args)

    link.connect = _slow  # type: ignore[method-assign]
    task = asyncio.create_task(device.connect(link))
    await connecting.wait()
    await device.set_bridge_mode(Color, True)
    assert device.settings.bridge_colors == set(Color)
    assert not link.written

    proceed.set()
    await task
    assert link.sent == LOCK * 3


async def test_unlock_is_made_up_for(device: ConnectDevice, link: FakeLink) -> None:
    """Switched off without a connection: unlocked on the next one."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.drop()
    await device.set_bridge_mode(Color, False)
    assert device.settings.unlock_colors == set(Color)
    second = FakeLink()
    await device.connect(second)
    assert second.sent == UNLOCK * 3
    assert not device.settings.unlock_colors


async def test_disconnect_unlocks(device: ConnectDevice, link: FakeLink) -> None:
    """A deliberate disconnect unlocks but keeps the wish."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.written.clear()
    await device.disconnect()
    assert link.sent == UNLOCK * 3
    assert not link.connected
    assert not device.state.connected
    assert device.settings.bridge_colors == set(Color)
    assert not device.settings.unlock_colors
    second = FakeLink()
    await device.connect(second)
    assert second.sent == LOCK * 3


async def test_disconnect_without_bridge_mode(
    device: ConnectDevice, link: FakeLink
) -> None:
    """Without bridge mode nothing is sent. Disconnecting twice is harmless."""
    await device.connect(link)
    await device.disconnect()
    await device.disconnect()
    assert link.written == []
    assert not link.connected


async def test_disconnect_survives_failed_unlock(
    device: ConnectDevice, link: FakeLink, caplog: pytest.LogCaptureFixture
) -> None:
    """If unlocking fails, the link is closed and the debt remembered."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.fail_write = True
    await device.disconnect()
    assert not link.connected
    assert device.settings.unlock_colors == set(Color)
    assert "may still be locked" in caplog.text


async def test_disconnect_survives_hanging_unlock(
    device: ConnectDevice, link: FakeLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If unlocking hangs, the time limit ends it."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)

    async def _hang(_: bytes) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr(link, "write", _hang)
    await device.disconnect(unlock_timeout=0.01)
    assert not link.connected
    assert device.settings.unlock_colors == set(Color)


async def test_disconnect_survives_loss_while_unlocking(
    device: ConnectDevice,
    link: FakeLink,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The connection may break off just then, and closing it may fail as well."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)
    link.on_write = lambda _: link.drop()

    async def _fail() -> None:
        raise LinkError("already gone")

    monkeypatch.setattr(link, "disconnect", _fail)
    await device.disconnect()
    assert not device.state.connected
    assert device.settings.unlock_colors == set(Color)
    assert "may still be locked" in caplog.text
    second = FakeLink()
    await device.connect(second)
    assert device.state.connected


async def test_disconnect_survives_failed_save(
    device: ConnectDevice, link: FakeLink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The connection is closed, whatever goes wrong before."""
    await device.connect(link)
    await device.set_bridge_mode(Color, True)

    async def _fail() -> None:
        raise OSError("disk full")

    monkeypatch.setattr(device, "_save", _fail)
    with pytest.raises(OSError, match="disk full"):
        await device.disconnect()
    assert not link.connected
    assert not device.state.connected


async def test_failed_lock_is_reported(device: ConnectDevice, link: FakeLink) -> None:
    """The switch learns that locking failed."""
    await device.connect(link)
    link.fail_write = True
    with pytest.raises(LinkError):
        await device.set_bridge_mode(Color, True)


async def test_connect_survives_failed_lock(
    device: ConnectDevice, link: FakeLink
) -> None:
    """A failed lock does not cost the connection."""
    device.settings.bridge_colors = set(Color)
    link.fail_write = True
    await device.connect(link)
    assert device.state.connected


# Refresh


async def test_refresh(refreshing: ConnectDevice, link: FakeLink) -> None:
    """With an interval the lock is repeated, once per colour and round."""
    await refreshing.connect(link)
    await refreshing.set_bridge_mode(Color, True)
    link.written.clear()
    await asyncio.sleep(0.03)
    assert link.written == []
    refreshing.refresh_interval = 0.01
    await asyncio.sleep(0.05)
    assert len(link.sent) >= 6
    assert link.sent[:3] == LOCK


async def test_refresh_only_locked_colors(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """The others are left alone."""
    refreshing.refresh_interval = 0.005
    await refreshing.connect(link)
    await refreshing.set_bridge_mode([Color.GREEN], True)
    await asyncio.sleep(0.03)
    assert len(link.sent) > 3
    assert set(link.sent) == {(Status.LOCK, Color.GREEN)}


async def test_refresh_stops(refreshing: ConnectDevice, link: FakeLink) -> None:
    """After unlocking nothing locks the elements again."""
    refreshing.refresh_interval = 0.001
    await refreshing.connect(link)
    for _ in range(5):
        await refreshing.set_bridge_mode(Color, True)
        await asyncio.sleep(0.005)
        await refreshing.set_bridge_mode(Color, False)
        assert link.sent[-9:] == UNLOCK * 3
        count = len(link.sent)
        await asyncio.sleep(0.005)
        assert len(link.sent) == count


async def test_refresh_and_disconnect(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """A deliberate disconnect ends with the elements unlocked."""
    refreshing.refresh_interval = 0.001
    await refreshing.connect(link)
    await refreshing.set_bridge_mode(Color, True)
    await asyncio.sleep(0.005)
    await refreshing.disconnect()
    assert link.sent[-9:] == UNLOCK * 3


async def test_refresh_survives_errors(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """A failed refresh is tried again."""
    refreshing.refresh_interval = 0.005
    await refreshing.connect(link)
    await refreshing.set_bridge_mode(Color, True)
    link.fail_write = True
    await asyncio.sleep(0.02)
    link.fail_write = False
    link.written.clear()
    await asyncio.sleep(0.02)
    assert link.sent[:3] == LOCK


async def test_refresh_retries_unlocking(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """A failed unlock is made up for while the connection stands."""
    await refreshing.connect(link)
    await refreshing.set_bridge_mode(Color, True)
    link.fail_write = True
    with pytest.raises(LinkError):
        await refreshing.set_bridge_mode(Color, False)
    link.fail_write = False
    link.written.clear()
    await asyncio.sleep(0.05)
    assert link.sent == UNLOCK * 3
    assert not refreshing.settings.unlock_colors


async def test_refresh_retries_unlocking_beside_a_lock(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """One colour stays locked without a refresh, the other one gets unlocked."""
    await refreshing.connect(link)
    await refreshing.set_bridge_mode([Color.RED, Color.BLUE], True)
    link.fail_write = True
    with pytest.raises(LinkError):
        await refreshing.set_bridge_mode([Color.RED], False)
    link.fail_write = False
    link.written.clear()
    await asyncio.sleep(0.05)
    assert link.sent == [(Status.UNLOCK, Color.RED)] * 3
    assert refreshing.settings.unlock_colors == {Color.BLUE}


async def test_failed_lock_is_made_up_for(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """Even without refreshing, a lock that failed is tried again."""
    await refreshing.connect(link)
    link.fail_write = True
    with pytest.raises(LinkError):
        await refreshing.set_bridge_mode({Color.RED}, True)
    link.fail_write = False
    await asyncio.sleep(0.05)
    assert link.sent == [(Status.LOCK, Color.RED)] * 3


async def test_failed_lock_after_connecting_is_made_up_for(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """The same when the lock could not be restored while connecting."""
    refreshing.settings.bridge_colors = {Color.GREEN}
    link.fail_write = True
    await refreshing.connect(link)
    link.fail_write = False
    await asyncio.sleep(0.05)
    assert link.sent == [(Status.LOCK, Color.GREEN)] * 3


async def test_failed_lock_that_is_no_longer_wanted(
    refreshing: ConnectDevice, link: FakeLink
) -> None:
    """Switched off meanwhile: the elements are only unlocked."""
    await refreshing.connect(link)
    link.fail_write = True
    for enabled in (True, False):
        with pytest.raises(LinkError):
            await refreshing.set_bridge_mode({Color.RED}, enabled)
    link.fail_write = False
    await asyncio.sleep(0.05)
    assert link.sent == [(Status.UNLOCK, Color.RED)] * 3
