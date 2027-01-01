"""The Connect as a device: commands, bridge mode and listeners."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from datetime import UTC, datetime
from functools import partial
import logging
import random

from .link import Link, LinkError, NotConnectedError
from .model import ConnectSettings, ConnectState
from .protocol import (
    BATTERY_LEVELS,
    Color,
    DuplicateFilter,
    Signal,
    Status,
    Stone,
    Target,
    decode,
    encode,
)

_LOGGER = logging.getLogger(__name__)

# Proven with a real Connect and a Cannon. The options can change both.
DEFAULT_RESENDS = 3
DEFAULT_REFRESH_INTERVAL = 2.0

# Locking and unlocking is announced several times, each time as a new message:
# an element that misses it would stay in the wrong mode.
MODE_ROUNDS = 3
MODE_ROUND_GAP = 0.2

# How long to wait before locking or unlocking is tried again after a failure.
MODE_RETRY_INTERVAL = 5.0

# How many of the last signals are kept for the diagnostics.
HISTORY_LENGTH = 50

type Unsubscribe = Callable[[], None]


class ConnectDevice:
    """State and commands of one Connect, independent of the connection."""

    def __init__(
        self,
        settings: ConnectSettings,
        save: Callable[[], Awaitable[None]],
        *,
        resends: int = DEFAULT_RESENDS,
        refresh_interval: float = DEFAULT_REFRESH_INTERVAL,
    ) -> None:
        """Create the device. `save` is called after every change of settings."""
        self.settings = settings
        self.state = ConnectState()
        self.resends = resends
        self._refresh_interval = refresh_interval
        self._save = save
        self._link: Link | None = None
        self._closing = False
        # Colours that were not locked completely since that became due.
        self._lock_due: set[Color] = set()
        # Received before the connection was announced.
        self._early: list[bytes] = []
        self._duplicates = DuplicateFilter()
        # The last signals without their repeats: when, which bytes, and whether they
        # counted. Shows what an element sends that we do not understand yet.
        self.history: deque[tuple[datetime, bytes, bool]] = deque(maxlen=HISTORY_LENGTH)
        self._message_id = random.randrange(256)
        self._listeners: list[Callable[[], None]] = []
        self._signal_listeners: list[Callable[[Signal], None]] = []
        # Serialises writes, so a signal and its repeats stay together.
        self._write_lock = asyncio.Lock()
        # Serialises locking and unlocking as a whole.
        self._mode_lock = asyncio.Lock()
        self._refresh_changed = asyncio.Event()

    # Listeners

    def add_listener(self, listener: Callable[[], None]) -> Unsubscribe:
        """Call the listener whenever state or settings changed."""
        self._listeners.append(listener)
        return partial(self._listeners.remove, listener)

    def add_signal_listener(self, listener: Callable[[Signal], None]) -> Unsubscribe:
        """Call the listener for every signal an element sends."""
        self._signal_listeners.append(listener)
        return partial(self._signal_listeners.remove, listener)

    def _changed(self) -> None:
        self._refresh_changed.set()
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:
                _LOGGER.exception("Error in a state listener")

    # Connection

    async def set_connection_enabled(self, enabled: bool) -> None:
        """Remember whether a connection is wanted. The caller acts on it."""
        self.settings.connection_enabled = enabled
        await self._save()
        self._changed()

    async def connect(self, link: Link) -> None:
        """Take over a fresh link and bring the elements into the wanted mode."""
        if self._link is not None:
            raise LinkError("Already connected")
        self._link = link
        self._early.clear()
        try:
            await link.connect(self._received, partial(self._disconnected, link))
            info = await link.read_info()
            battery = await link.read_battery()
            if self._link is not link:
                raise NotConnectedError("Connection lost during setup")
        except BaseException:
            if self._link is link:
                self._link = None
            with suppress(LinkError):
                await link.disconnect()
            raise
        self.state = ConnectState(
            connected=True,
            battery=self._battery_level(battery),
            firmware=info[1] if len(info) > 1 else None,
            hardware=info[2] if len(info) > 2 else None,
        )
        self._lock_due = set(self.settings.bridge_colors)
        self._changed()
        early, self._early = self._early, []
        for data in early:
            self._received(data)
        try:
            await self._apply_mode()
        except LinkError as err:
            # The connection stands. run_refresh tries again.
            _LOGGER.debug("Could not restore the bridge mode: %s", err)

    async def disconnect(self, unlock_timeout: float = 10) -> None:
        """Unlock the elements if necessary, then close the connection.

        The wish for bridge mode is kept: the next connection locks again.
        """
        link = self._link
        if link is None:
            return
        self._closing = True
        try:
            if self.settings.unlock_colors:
                async with asyncio.timeout(unlock_timeout):
                    await self._apply_mode()
        except (LinkError, TimeoutError) as err:
            _LOGGER.warning(
                "The elements may still be locked, unlocking failed: %s",
                err or type(err).__name__,
            )
        finally:
            # Whatever went wrong: an open connection would block the Connect.
            if self._link is link:
                self._link = None
            try:
                await link.disconnect()
            except LinkError as err:
                _LOGGER.debug("Error while disconnecting: %s", err)
            finally:
                self._closing = False
                self.state.connected = False
                self._changed()

    def _disconnected(self, link: Link) -> None:
        """Handle a connection that broke off."""
        if self._link is not link:
            return
        self._link = None
        if self.state.connected:
            self.state.connected = False
            self._changed()

    async def update_battery(self) -> None:
        """Read the battery again."""
        if self._link is None:
            raise NotConnectedError("Not connected")
        self.state.battery = self._battery_level(await self._link.read_battery())
        self._changed()

    @staticmethod
    def _battery_level(data: bytes) -> int | None:
        level = BATTERY_LEVELS.get(data[0]) if data else None
        if level is None:
            _LOGGER.debug("Unknown battery value: %s", data.hex(" "))
        return level

    # Receiving

    def _received(self, data: bytes) -> None:
        """Handle a notification."""
        if not self.state.connected:
            # Nobody would notice it yet: the entities are still unavailable.
            self._early.append(data)
            return
        signals, rejected = decode(data)
        for block in rejected:
            _LOGGER.debug("Signal rejected: %s", block.hex(" "))
            if all(block != known for _, known, _ in self.history):
                self._remember(block, counted=False)
        for signal in signals:
            if not self._duplicates.is_new(signal):
                continue
            _LOGGER.debug("Signal received: %s", signal.raw.hex(" "))
            if signal.stone == Stone.BRIDGE:
                continue
            self._remember(signal.raw, counted=True)
            for listener in list(self._signal_listeners):
                try:
                    listener(signal)
                except Exception:
                    _LOGGER.exception("Error in a signal listener")

    def _remember(self, block: bytes, *, counted: bool) -> None:
        self.history.append((datetime.now(UTC), block, counted))

    # Sending

    async def send(
        self,
        target: Target,
        color: Color,
        *,
        count: int = 1,
        interval: float = 0,
        resends: int | None = None,
    ) -> None:
        """Send a signal, or a series of them."""
        for index in range(count):
            if index:
                await asyncio.sleep(interval)
            async with self._write_lock:
                await self._write(target, color, resends or self.resends)

    async def _write(self, status: int, color: Color, resends: int) -> None:
        """Write one signal. The caller holds the write lock."""
        self._message_id = (self._message_id + 1) % 256
        data = encode(status, color, random.randrange(256), self._message_id)
        for _ in range(resends):
            if self._link is None:
                raise NotConnectedError("Not connected")
            await self._link.write(data)
        _LOGGER.debug("Signal sent: %s", data.hex(" "))

    # Bridge mode

    @property
    def refresh_interval(self) -> float:
        """Seconds between two refreshes of the lock, 0 for never."""
        return self._refresh_interval

    @refresh_interval.setter
    def refresh_interval(self, value: float) -> None:
        self._refresh_interval = value
        self._refresh_changed.set()

    @property
    def _lock_wanted(self) -> set[Color]:
        """The colours that have to be locked right now."""
        return set() if self._closing else self.settings.bridge_colors

    @property
    def _mode_due(self) -> set[Color]:
        """The colours whose elements may still be in the wrong mode."""
        wanted = self._lock_wanted
        return (self.settings.unlock_colors - wanted) | (self._lock_due & wanted)

    async def set_bridge_mode(self, colors: Collection[Color], enabled: bool) -> None:
        """Let the elements of these colours obey only the Connect, or each other.

        Without a connection the wish is stored and applied later.
        """
        if enabled:
            self.settings.bridge_colors.update(colors)
            self._lock_due.update(colors)
        else:
            self.settings.bridge_colors.difference_update(colors)
        await self._save()
        self._changed()
        await self._apply_mode(colors)

    async def _apply_mode(self, colors: Collection[Color] = tuple(Color)) -> None:
        """Lock or unlock the elements of these colours, whichever is due."""
        async with self._mode_lock:
            # While it is still connecting, connect() does this at its end.
            if not self.state.connected:
                return
            await self._unlock(
                (self.settings.unlock_colors - self._lock_wanted) & set(colors)
            )
            await self._lock(self._lock_wanted & set(colors), MODE_ROUNDS)
            self._lock_due.difference_update(colors)

    async def _lock(self, colors: set[Color], rounds: int) -> None:
        """Lock the elements of these colours, as long as that is wanted."""
        for index in range(rounds):
            if index:
                await asyncio.sleep(MODE_ROUND_GAP)
            async with self._write_lock:
                due = colors & self._lock_wanted
                if not due:
                    return
                if new := due - self.settings.unlock_colors:
                    self.settings.unlock_colors |= new
                    await self._save()
                for color in sorted(due):
                    # Checked right before writing: nothing may lock the elements
                    # after they were unlocked.
                    if color in self._lock_wanted:
                        await self._write(Status.LOCK, color, 1)

    async def _unlock(self, colors: set[Color]) -> None:
        """Unlock the elements of these colours, as long as that is wanted."""
        for index in range(MODE_ROUNDS):
            if not colors:
                return
            if index:
                await asyncio.sleep(MODE_ROUND_GAP)
            async with self._write_lock:
                for color in sorted(colors):
                    if color in self._lock_wanted:
                        # Not finished, so it stays in unlock_colors.
                        colors.discard(color)
                    else:
                        await self._write(Status.UNLOCK, color, 1)
        self.settings.unlock_colors -= colors
        await self._save()

    async def run_refresh(self) -> None:
        """Keep the elements in the wanted mode. Runs until it is cancelled.

        Elements that were switched on or woke up do not know about the lock.
        """
        while True:
            self._refresh_changed.clear()
            try:
                async with asyncio.timeout(self._refresh_delay()):
                    await self._refresh_changed.wait()
                continue
            except TimeoutError:
                pass
            try:
                if overdue := self._mode_due:
                    await self._apply_mode(overdue)
                if self._refresh_interval:
                    await self._lock(set(self._lock_wanted), 1)
            except LinkError as err:
                _LOGGER.debug("Could not refresh the bridge mode: %s", err)

    def _refresh_delay(self) -> float | None:
        """Return the seconds until there is something to do, None for never."""
        if not self.state.connected or self._closing:
            return None
        delays: list[float] = []
        if self.settings.bridge_colors and self._refresh_interval:
            delays.append(self._refresh_interval)
        if self._mode_due:
            delays.append(MODE_RETRY_INTERVAL)
        return min(delays, default=None)
