"""Stores the programs of a Connect and runs one of them."""

import asyncio
from collections.abc import Callable, Collection, Coroutine, Mapping
from dataclasses import dataclass, replace
from functools import partial
import logging
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError

from .const import DOMAIN, SIGNAL_PROGRAMS_CHANGED
from .core.device import ConnectDevice
from .core.link import LinkError, NotConnectedError
from .core.program import (
    MAX_NAME_LENGTH,
    SOUNDS,
    Act,
    Change,
    Program,
    ProgramError,
    ProgramRunner,
    Sound,
    Stopwatch,
    source_of,
)
from .core.protocol import Color, Signal, Target
from .echo import async_is_echo, async_voice
from .home import (
    ActionCall,
    Home,
    echo_call,
    service_call,
    sound_call,
    stop_call,
    volume_call,
)
from .panel import async_sound_path
from .speaker import SpeakerWatch
from .store import TimesStore

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
MAX_PROGRAMS = 50

# How long a program survives without a connection, and how often it tries to send.
RECONNECT_TIMEOUT = 20.0
SEND_RETRY_DELAY = 0.25

# How long a program waits for a thing at home before it goes on without it.
ACT_TIMEOUT = 2.0
# How long the thing has in all. After that the page is told, and the call is given up.
ANSWER_TIMEOUT = 10.0

type Listener = Callable[[dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class Measurement:
    """What a stopwatch has measured last."""

    seconds: float
    # Whether nobody was faster before.
    record: bool
    best: float | None
    count: int
    # The name of the program, and the row of the stopwatch, counted from 1.
    program: str
    row: int


class ProgramManager:
    """The programs of one Connect. At most one of them runs."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, device: ConnectDevice
    ) -> None:
        """Prepare the storage. Nothing is read yet."""
        self._hass = hass
        self._entry = entry
        self._device = device
        self._store = _store(hass, entry.entry_id)
        self._programs: dict[str, Program] = {}
        self._times = TimesStore(hass, entry.entry_id)
        # Since Home Assistant was started.
        self.measurement: Measurement | None = None
        # Colours that are locked for the running program only.
        self._borrowed: set[Color] = set()
        self.home = Home(hass, publish=self._publish, changed=self._home_changed)
        # What at home did not work, since the running program was started.
        self._failed: set[str | None] = set()
        # What the speakers play next, and those that are being told to play.
        self._next_sounds: dict[str, tuple[Context, Sound]] = {}
        self._playing: set[str] = set()
        self._watches: dict[str, SpeakerWatch] = {}
        self._runner: ProgramRunner | None = None
        self._task: asyncio.Task[None] | None = None
        # How long the running program still waits for a lost connection.
        self._patience: asyncio.Timeout | None = None
        self._finishing = False
        # What starts as soon as the running program has stopped.
        self._next: Program | None = None
        self._error: str | None = None
        self._closed = False
        # Serialises starting and stopping.
        self._lock = asyncio.Lock()
        self._listeners: list[Listener] = []

    async def async_load(self) -> None:
        """Read the programs, and undo what a crash left behind."""
        data = await self._store.async_load() or {}
        for stored in data.get("programs", ()):
            try:
                program = Program.from_dict(stored)
            except ProgramError as err:
                _LOGGER.warning("A stored program cannot be used: %s", err)
            else:
                self._programs[program.id] = program
        await self._times.async_load()
        # Not connected yet, so this only changes what is wanted. The elements are
        # unlocked with the next connection.
        self._borrowed = {c for c in Color if c.key in data.get("borrowed", ())}
        await self._give_back()
        self._entry.async_on_unload(self._device.add_listener(self._device_changed))
        self._entry.async_on_unload(
            self._device.add_signal_listener(self._signal_received)
        )
        self._entry.async_on_unload(self.home.async_stop)
        self._entry.async_on_unload(self._end_watches)

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "programs": [program.as_dict() for program in self._programs.values()],
                "borrowed": [color.key for color in sorted(self._borrowed)],
            }
        )

    async def _async_save_programs(self) -> None:
        """Save what the user changed, and tell them if that fails."""
        try:
            await self._async_save()
        except WriteError as err:
            raise self._failure("programs_not_saved") from err
        finally:
            self._publish_state()

    def _failure(self, translation_key: str) -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=translation_key,
            translation_placeholders={"name": self._entry.title},
        )

    @property
    def running(self) -> Program | None:
        """The program that is running, as it was when it started."""
        return self._runner.program if self._runner else None

    # What the page shows

    @callback
    def async_subscribe(self, listener: Listener) -> Callable[[], None]:
        """Report the state now, and everything that happens from now on."""
        self._listeners.append(listener)
        listener(self.home.as_event())
        listener({"type": "times", "times": self._times.as_dict()})
        listener(self._state())
        return partial(self._unsubscribe, listener)

    @callback
    def _unsubscribe(self, listener: Listener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _state(self) -> dict[str, Any]:
        # A program can be saved while it runs. Shown is what really runs.
        programs = self._programs | (
            {self.running.id: self.running} if self.running else {}
        )
        return {
            "type": "state",
            "connected": self._device.state.connected,
            "enabled": self._device.settings.connection_enabled,
            "programs": [program.as_dict() for program in programs.values()],
            "running": self.running.id if self.running else None,
            **self._positions(),
            "error": self._error,
        }

    def _positions(self) -> dict[str, Any]:
        """Return where the rows are, and how long their clocks have been running."""
        runner = self._runner
        return {
            "positions": [(p.block, p.left) for p in runner.positions]
            if runner
            else [],
            "clocks": runner.clocks if runner else [],
        }

    @callback
    def _publish(self, event: dict[str, Any]) -> None:
        for listener in list(self._listeners):
            listener(event)

    @callback
    def _publish_state(self) -> None:
        if self._listeners:
            self._publish(self._state())
        async_dispatcher_send(self._hass, SIGNAL_PROGRAMS_CHANGED)

    @callback
    def _progress(self) -> None:
        # Every block gets here, and most of the time no page is open.
        if self._listeners:
            self._publish({"type": "progress", **self._positions()})

    @callback
    def _publish_times(self, program_id: str) -> None:
        self._publish({"type": "times", "times": self._times.as_dict(program_id)})

    @callback
    def _measured(self, program: Program, stopwatch: Stopwatch, seconds: float) -> bool:
        """Keep a time. Returns whether it is a record."""
        times, record = self._times.async_add(program.id, stopwatch, seconds)
        self.measurement = Measurement(
            seconds,
            record,
            times.best,
            times.count,
            program.name,
            [row.stopwatch for row in program.rows].index(stopwatch) + 1,
        )
        self._publish_times(program.id)
        async_dispatcher_send(self._hass, SIGNAL_PROGRAMS_CHANGED)
        return record

    @callback
    def _signal_received(self, signal: Signal) -> None:
        if self._runner:
            self._runner.receive(signal)
        self._publish(
            {
                "type": "signal",
                "source": source_of(signal),
                "color": signal.color.key if signal.color else None,
            }
        )

    @callback
    def _home_changed(self, change: Change) -> None:
        if self._runner:
            self._runner.receive(change)

    @callback
    def _device_changed(self) -> None:
        self._follow_connection()
        self._publish_state()

    # What the user does

    async def async_save(self, data: Mapping[str, Any]) -> Program:
        """Add a program, or replace the one with the same ID."""
        new = data.get("id") is None
        if new:
            if len(self._programs) >= MAX_PROGRAMS:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="too_many_programs",
                    translation_placeholders={"count": str(MAX_PROGRAMS)},
                )
            data = {**data, "id": uuid4().hex}
        try:
            program = Program.from_dict(data)
        except ProgramError as err:
            raise self._invalid(err) from err
        if new:
            program = replace(program, name=self._free_name(program.name))
        else:
            # Only what is there can be replaced.
            self._program(program.id)
        self._programs[program.id] = program
        await self._async_save_programs()
        return program

    @staticmethod
    def _invalid(err: ProgramError) -> ServiceValidationError:
        _LOGGER.debug("A program was refused: %s", err)
        return ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_program"
        )

    def _free_name(self, name: str) -> str:
        """Number a name that is taken: automations tell programs apart by it."""
        taken = {program.name.casefold() for program in self._programs.values()}
        free = name
        number = 1
        while free.casefold() in taken:
            number += 1
            suffix = f" {number}"
            free = name[: MAX_NAME_LENGTH - len(suffix)].rstrip() + suffix
        return free

    async def async_delete(self, program_id: str) -> None:
        """Delete a program. It is stopped first."""
        await self._uninterrupted(self._delete(program_id))

    async def _delete(self, program_id: str) -> None:
        async with self._lock:
            self._program(program_id)
            if self.running and self.running.id == program_id:
                await self._stop()
            del self._programs[program_id]
            self._times.async_forget(program_id)
            await self._async_save_programs()

    async def async_clear_times(self, program_id: str, data: Mapping[str, Any]) -> None:
        """Forget the times of one stopwatch, also its record."""
        try:
            stopwatch = Stopwatch.from_dict(data)
        except ProgramError as err:
            raise self._invalid(err) from err
        self._times.async_forget(self._program(program_id).id, stopwatch)
        self._publish_times(program_id)

    def _program(self, program_id: str) -> Program:
        if program_id not in self._programs:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_program"
            )
        return self._programs[program_id]

    def find(self, name: str) -> str:
        """Return the ID of the program with this name, however it is capitalised."""
        wanted = name.strip().casefold()
        found = [p.id for p in self._programs.values() if p.name.casefold() == wanted]
        if not found:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_program_with_name",
                translation_placeholders={"name": self._entry.title, "program": name},
            )
        if len(found) > 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="several_programs_with_name",
                translation_placeholders={"name": self._entry.title, "program": name},
            )
        return found[0]

    async def async_start(self, program_id: str, context: Context) -> None:
        """Start a program, instead of the one that is running.

        At home it may do what the user of the context may do.
        """
        await self._uninterrupted(self._start(program_id, context))

    async def _start(self, program_id: str, context: Context) -> None:
        async with self._lock:
            await self._begin(self._program(program_id), context)

    async def async_tap(self, program_id: str, row: int, context: Context) -> None:
        """Run one row of a program now, whatever it waits for.

        If the program is not running, only the rows that are tapped run.
        """
        await self._uninterrupted(self._tap(program_id, row, context))

    async def _tap(self, program_id: str, row: int, context: Context) -> None:
        async with self._lock:
            runner = self._runner
            if runner and runner.program.id == program_id:
                # Tapped was what runs, even if it has been changed since.
                self._check(self._only(runner.program, row))
                if runner.tap(row):
                    return
            await self._begin(self._program(program_id), context, row)

    @staticmethod
    def _only(program: Program, row: int) -> Program:
        """Return the program with a single row, if that can be tapped."""
        if not 0 <= row < len(program.rows) or program.rows[row].stopwatch:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="row_not_tappable"
            )
        return replace(program, rows=(program.rows[row],))

    def _check(self, program: Program) -> None:
        """Raise an error if the program cannot run now."""
        if not self.home.has_all_for(program):
            # It could only do a part of what it should.
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="thing_missing",
                translation_placeholders={"program": program.name},
            )
        if self._closed or not self._device.state.connected:
            raise self._failure("not_connected")

    async def _begin(
        self, program: Program, context: Context, tapped: int | None = None
    ) -> None:
        """Start a program, or only the row that was tapped. The caller holds the lock.

        A program that cannot start leaves the running one alone.
        """
        self._check(program if tapped is None else self._only(program, tapped))
        await self._stop(program)
        self._error = None
        self._failed = set()
        self._finishing = False
        self._runner = ProgramRunner(
            program,
            send=self._send,
            play=partial(self._play, context),
            act=partial(self._act, context),
            progress=self._progress,
            measured=partial(self._measured, program),
            only_tapped=tapped is not None,
        )
        if tapped is not None:
            self._runner.tap(tapped)
        self._task = self._entry.async_create_background_task(
            self._hass, self._run(self._runner), f"{self._entry.title} program"
        )
        self._publish_state()

    async def async_stop(self) -> None:
        """Stop the program. Returns once the elements are unlocked."""
        await self._uninterrupted(self._stop_running())

    async def _stop_running(self) -> None:
        async with self._lock:
            await self._stop()

    async def _uninterrupted(self, work: Coroutine[Any, Any, None]) -> None:
        """Finish what was begun, even if nobody waits for it any more.

        An automation that starts over is cancelled in the middle of its action. The
        elements would stay locked.
        """
        await asyncio.shield(
            self._entry.async_create_task(
                self._hass, work, f"{self._entry.title} program change"
            )
        )

    async def async_shut_down(self) -> None:
        """Stop the program for good, before the connection is closed."""
        self._closed = True
        await self.async_stop()
        await self._times.async_flush()
        self._publish({"type": "closed"})
        self._listeners.clear()

    async def _stop(self, replacement: Program | None = None) -> None:
        """Stop the program. The caller holds the lock."""
        if self._task is None:
            return
        self._next = replacement
        self._next_sounds.clear()
        if not self._finishing:
            self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        self._task = None
        self._next = None

    # Running

    async def _run(self, runner: ProgramRunner) -> None:
        try:
            if runner.program.exclusive:
                await self._borrow()
            await self._run_while_connected(runner)
        except LinkError as err:
            _LOGGER.debug("Program stopped: %s", err)
            self._error = "connection_lost"
        except Exception:
            _LOGGER.exception("Unexpected error in a program")
            self._error = "unknown"
        finally:
            self._finishing = True
            # In between two programs there is no moment without one, and no moment
            # in which the elements obey each other.
            if self._next is None:
                self._runner = None
            if self._next is None or not self._next.exclusive:
                await self._give_back()
            self._publish_state()

    async def _run_while_connected(self, runner: ProgramRunner) -> None:
        """Run the program. It waits for a lost connection, but not for long.

        A program that only listens would otherwise go on for days, and surprise
        whoever switches the Connect on again.
        """
        try:
            async with asyncio.timeout(None) as self._patience:
                self._follow_connection()
                await runner.run()
        except TimeoutError as err:
            raise NotConnectedError("Not connected for too long") from err
        finally:
            self._patience = None

    @callback
    def _follow_connection(self) -> None:
        """Pause the program while the connection is lost."""
        if not self._runner or not self._patience or self._patience.expired():
            return
        if self._device.state.connected:
            self._runner.resume()
            self._patience.reschedule(None)
        elif self._patience.when() is None:
            self._runner.pause()
            self._patience.reschedule(self._hass.loop.time() + RECONNECT_TIMEOUT)

    async def _send(self, target: Target, color: Color) -> None:
        """Send a signal, and get over a short interruption of the connection."""
        try:
            async with asyncio.timeout(RECONNECT_TIMEOUT):
                while True:
                    try:
                        await self._device.send(target, color)
                    except LinkError as err:
                        _LOGGER.debug("The program tries to send again: %s", err)
                    else:
                        return
                    await asyncio.sleep(SEND_RETRY_DELAY)
        except TimeoutError as err:
            raise NotConnectedError("Not connected for too long") from err

    async def _act(self, context: Context, act: Act) -> None:
        """Switch something at home. The program goes on, whatever comes of it."""
        call = self._entry.async_create_background_task(
            self._hass,
            self._call(context, act.thing, partial(service_call, act)),
            f"{self._entry.title} {act.thing}",
        )
        await asyncio.wait((call,), timeout=ACT_TIMEOUT)

    @callback
    def _play(self, context: Context, sound: Sound) -> None:
        """Play a sound. The program does not wait for it."""
        if sound.page:
            self._publish(sound.as_dict())
        for speaker in sound.speakers:
            # A slow speaker must not fall further and further behind the marbles: only
            # the newest sound waits for it.
            self._next_sounds[speaker] = (context, sound)
            if speaker not in self._playing:
                self._entry.async_create_background_task(
                    self._hass,
                    self._play_next(speaker),
                    f"{self._entry.title} {speaker}",
                )

    async def _play_next(self, speaker: str) -> None:
        self._playing.add(speaker)
        try:
            while queued := self._next_sounds.pop(speaker, None):
                context, sound = queued
                if async_is_echo(self._hass, speaker):
                    await self._play_on_echo(context, speaker, sound)
                else:
                    await self._play_file(context, speaker, sound)
        finally:
            self._playing.discard(speaker)

    async def _play_file(self, context: Context, speaker: str, sound: Sound) -> None:
        watch = self._watches.setdefault(speaker, SpeakerWatch(self._hass, speaker))
        await watch.async_prepare()
        await self._set_volume(context, speaker, sound)
        path = async_sound_path(self._hass, sound.sound)
        if await self._call(
            context, speaker, partial(sound_call, self._hass, speaker, path)
        ):
            watch.async_watch(
                SOUNDS[sound.sound], partial(self._silence, context, speaker)
            )

    async def _play_on_echo(self, context: Context, echo: str, sound: Sound) -> None:
        if (voice := async_voice(self._hass, echo)) is None:
            self._report(echo, "its entity to speak is missing")
            return
        await self._set_volume(context, echo, sound)
        if await self._call(context, echo, partial(echo_call, voice, sound.sound)):
            # Amazon takes every sound at once and lets them wait for each other.
            await asyncio.sleep(SOUNDS[sound.sound])

    async def _set_volume(self, context: Context, speaker: str, sound: Sound) -> None:
        thing = self.home.things.get(speaker)
        if sound.volume and thing and thing.volume:
            await self._call(
                context, speaker, partial(volume_call, speaker, sound.volume)
            )

    @callback
    def _silence(self, context: Context, speaker: str) -> asyncio.Task[bool]:
        """Stop what a speaker plays after a sound, see SpeakerWatch."""
        return self._entry.async_create_background_task(
            self._hass,
            self._call(context, speaker, partial(stop_call, speaker)),
            f"{self._entry.title} {speaker} stop",
        )

    @callback
    def _end_watches(self) -> None:
        for watch in self._watches.values():
            watch.async_end()

    async def _call(
        self, context: Context, thing: str | None, action: Callable[[], ActionCall]
    ) -> bool:
        """Ask something at home, if programs may use it. Return whether it worked."""
        # An adult may have changed the choice while the program is running.
        if thing is None or thing not in self.home.things:
            self._report(thing, "it is not available to programs")
            return False
        state = self._hass.states.get(thing)
        if state is None or state.state == STATE_UNAVAILABLE:
            self._report(thing, "it is not available")
            return False
        try:
            domain, service, data = action()
            async with asyncio.timeout(ANSWER_TIMEOUT):
                await self._hass.services.async_call(
                    domain, service, data, blocking=True, context=context
                )
        except TimeoutError:
            self._report(thing, "it did not answer in time")
        except HomeAssistantError as err:
            self._report(thing, str(err) or type(err).__name__)
        except Exception:
            _LOGGER.exception("Unexpected error with %s", thing)
            self._report(thing, "unexpected error")
        else:
            return True
        return False

    @callback
    def _report(self, thing: str | None, reason: str) -> None:
        """Tell the page and the log, but only once: programs repeat themselves."""
        if thing in self._failed:
            return
        self._failed.add(thing)
        _LOGGER.warning("A program could not use %s: %s", thing, reason)
        self._publish({"type": "failed", "thing": thing})

    async def async_keep_mode(self, colors: Collection[Color]) -> None:
        """Leave the elements of these colours as the user has just set them."""
        if self._borrowed.isdisjoint(colors):
            return
        self._borrowed.difference_update(colors)
        try:
            await self._async_save()
        except WriteError as err:
            _LOGGER.error("Could not save the state of the program: %s", err)

    async def _borrow(self) -> None:
        """Lock all elements that are not locked already."""
        self._borrowed |= set(Color) - self._device.settings.bridge_colors
        await self._change_mode(True)

    async def _give_back(self) -> None:
        """Unlock what was only locked for the program."""
        await self._change_mode(False)

    async def _change_mode(self, enabled: bool) -> None:
        if not self._borrowed:
            return
        try:
            if enabled:
                # Saved first: after a crash nobody else would know.
                await self._async_save()
            try:
                await self._device.set_bridge_mode(frozenset(self._borrowed), enabled)
            except LinkError as err:
                # The device makes up for it.
                _LOGGER.debug("Could not change the bridge mode: %s", err)
            if not enabled:
                self._borrowed = set()
                await self._async_save()
        except WriteError as err:
            _LOGGER.error("Could not save the state of the program: %s", err)


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.programs")


async def async_remove_programs(hass: HomeAssistant, entry_id: str) -> None:
    """Delete the programs of a Connect that was removed."""
    await _store(hass, entry_id).async_remove()
    await TimesStore(hass, entry_id).async_remove()
