"""Storage of what the user wants from a Connect, and of what its marbles did."""

import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util.file import WriteError

from .const import DOMAIN
from .core.model import ConnectSettings
from .core.program import ProgramError, Stopwatch
from .core.times import Times

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

# In seconds. A marble may arrive every few of them, and memory cards wear out.
TIMES_SAVE_DELAY = 60
# Somebody who tries out many colours does not need the times of all of them.
MAX_STOPWATCHES = 20


class SettingsStore:
    """Loads and saves the settings of one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prepare the storage. Nothing is read yet."""
        self._store = Store[dict[str, Any]](
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )

    async def async_load(self) -> ConnectSettings:
        """Return the stored settings, or the defaults."""
        return ConnectSettings.from_dict(await self._store.async_load() or {})

    async def async_save(self, settings: ConnectSettings) -> None:
        """Save at once: after a crash the elements may have to be unlocked.

        A failure only matters after a restart, so it must not stop what is going on.
        """
        try:
            await self._store.async_save(settings.as_dict())
        except WriteError as err:
            _LOGGER.error("Could not save the settings: %s", err)

    async def async_remove(self) -> None:
        """Delete the file."""
        await self._store.async_remove()


class TimesStore:
    """The times that the programs of one config entry have measured.

    They belong to a program and to what was measured. Whoever changes a stopwatch
    begins anew, and finds the old times again after changing it back.
    """

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prepare the storage. Nothing is read yet."""
        self._store = Store[dict[str, Any]](
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.times"
        )
        self._times: dict[str, dict[Stopwatch, Times]] = {}
        self._waiting = False

    async def async_load(self) -> None:
        """Read the times."""
        for program_id, stored in (await self._store.async_load() or {}).items():
            times = self._times[program_id] = {}
            for data in stored:
                try:
                    stopwatch = Stopwatch.from_dict(data)
                except ProgramError as err:
                    _LOGGER.warning("Stored times cannot be used: %s", err)
                else:
                    times[stopwatch] = Times(**data["times"])

    def as_dict(self, program_id: str | None = None) -> dict[str, Any]:
        """Return the times of all programs or of one, for storage and for the page."""
        wanted = self._times if program_id is None else (program_id,)
        return {
            key: [
                {**stopwatch.as_dict(), "times": times.as_dict()}
                for stopwatch, times in self._times.get(key, {}).items()
            ]
            for key in wanted
        }

    @callback
    def async_add(
        self, program_id: str, stopwatch: Stopwatch, seconds: float
    ) -> tuple[Times, bool]:
        """Add a time. Returns all times of the stopwatch, and whether it is a record."""
        program = self._times.setdefault(program_id, {})
        # The one that was used last is at the end.
        times = program[stopwatch] = program.pop(stopwatch, Times())
        if len(program) > MAX_STOPWATCHES:
            del program[next(iter(program))]
        record = times.add(seconds)
        self._save_later()
        return times, record

    @callback
    def async_forget(self, program_id: str, stopwatch: Stopwatch | None = None) -> None:
        """Forget the times of a stopwatch, or of all in the program."""
        forgotten: Any
        if stopwatch is None:
            forgotten = self._times.pop(program_id, None)
        else:
            forgotten = self._times.get(program_id, {}).pop(stopwatch, None)
        if forgotten:
            self._save_later()

    def _save_later(self) -> None:
        # Asking again would put it off, and with many marbles nothing would be saved.
        if not self._waiting:
            self._waiting = True
            self._store.async_delay_save(self._to_save, TIMES_SAVE_DELAY)

    def _to_save(self) -> dict[str, Any]:
        self._waiting = False
        return self.as_dict()

    async def async_flush(self) -> None:
        """Save now what is still waiting for it."""
        if not self._waiting:
            return
        try:
            await self._store.async_save(self._to_save())
        except WriteError as err:
            _LOGGER.error("Could not save the times: %s", err)

    async def async_remove(self) -> None:
        """Delete the file."""
        await self._store.async_remove()
