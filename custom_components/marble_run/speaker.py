"""Keeps a speaker quiet that would go on with its own music after a sound.

Some speakers put a sound into their own queue, those with HEOS from Denon and Marantz
for example. When it is over they play what comes next there, such as older sounds, or an
album that somebody heard last week. Nobody asked for that, so it is stopped.

Music that somebody wants must never be stopped, and neither must a sound. Whenever it
is not clear what a speaker plays, nothing happens.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerEntityFeature,
    MediaPlayerEntityStateAttribute,
    MediaPlayerState,
)
from homeassistant.const import ATTR_SUPPORTED_FEATURES
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_track_state_change_event

from .panel import STATIC_URL

# In all other states something may be playing, or nobody knows.
_QUIET = (MediaPlayerState.IDLE, MediaPlayerState.OFF, MediaPlayerState.PAUSED)

# How long a speaker is watched after it was told to play. The longest sound has 4 s.
WATCH_TIME = 10.0
# How much later than expected a sound may end.
TAIL = 1.0
# The queue goes on at once. Whatever starts after a longer silence was started by
# somebody.
MAX_GAP = 2.0
# No sound is shorter. What a speaker still reports after this time is the sound, and
# not what it had played before.
SHORTEST_SOUND = 0.7


class SpeakerWatch:
    """Finds out when a speaker goes on with something else after a sound."""

    def __init__(self, hass: HomeAssistant, speaker: str) -> None:
        """Watch nothing until the first sound."""
        self._hass = hass
        self._speaker = speaker
        # What the speaker calls a sound if it does not report its address. With HEOS
        # all addresses have the same name.
        self._sound: str | None = None
        # What it had played before, and since when it reports that although it plays.
        self._before: str | None = None
        self._before_since: float | None = None
        # Whether the sound was there, and since when it is silent again.
        self._heard = False
        self._silent_since: float | None = None
        self._was_quiet = False
        # The sound that is watched.
        self._seconds = 0.0
        self._stop: Callable[[], asyncio.Task[Any]] | None = None
        self._unsubscribe: Callable[[], None] | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._stopping: asyncio.Task[Any] | None = None
        self._stopped_at = -MAX_GAP

    async def async_prepare(self) -> None:
        """Remember what the speaker does, just before it gets a sound."""
        if self._stopping:
            # The next sound must not be stopped instead of the music.
            await asyncio.wait((self._stopping,))
            self._stopping = None
        # It may not have reported yet that it has stopped.
        stopped = self._hass.loop.time() - self._stopped_at < MAX_GAP
        # While it is watched, nothing but sounds has been playing.
        watched = self._unsubscribe is not None
        self.async_end()
        if not watched and not self._heard:
            # Better learn it again than rely on something that never came.
            self._sound = None
        self._heard = False
        self._before_since = self._silent_since = None
        state = self._hass.states.get(self._speaker)
        self._before = _content(state)
        self._was_quiet = (
            state is not None
            and not _can(state, MediaPlayerEntityFeature.MEDIA_ANNOUNCE)
            and (watched or stopped or state.state in _QUIET)
        )

    @callback
    def async_watch(
        self, seconds: float, stop: Callable[[], asyncio.Task[Any]]
    ) -> None:
        """Stop what comes after the sound that the speaker has just been given."""
        if not self._was_quiet:
            return

        @callback
        def _changed(event: Event[EventStateChangedData]) -> None:
            if state := event.data["new_state"]:
                self._look(state)

        self._seconds = seconds
        self._stop = stop
        self._unsubscribe = async_track_state_change_event(
            self._hass, self._speaker, _changed
        )
        self._set_timer(WATCH_TIME, self.async_end)
        # It may be playing already.
        if state := self._hass.states.get(self._speaker):
            self._look(state)

    @callback
    def async_end(self) -> None:
        """Let the speaker do what it wants."""
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def _set_timer(self, seconds: float, action: Callable[[], None]) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = self._hass.loop.call_later(seconds, action)

    def _look(self, state: State) -> None:
        """Find out whether the speaker plays something else, right after the sound."""
        now = state.last_updated_timestamp
        if state.state in _QUIET:
            if self._silent_since is None:
                self._silent_since = now
            return
        content = _content(state)
        if state.state != MediaPlayerState.PLAYING or content is None:
            return
        silent_since, self._silent_since = self._silent_since, None
        if STATIC_URL in content:
            # It may still be loading, so nobody knows when it is over.
            self._heard = True
            return
        if self._sound is None and not self._heard:
            self._learn(content, now)
        if content == self._sound:
            if not self._heard or silent_since is not None:
                self._sound_begins()
            self._heard = True
        elif not self._heard:
            # Still the old one. Some players report that they play, and then what.
            pass
        elif silent_since is not None and now - silent_since > MAX_GAP:
            self.async_end()
        else:
            self._stop_now(state)

    def _sound_begins(self) -> None:
        """Take the time. Older sounds in the queue have the same name."""
        self._set_timer(self._seconds + TAIL, self._sound_is_over)

    @callback
    def _sound_is_over(self) -> None:
        """Stop the speaker if it still plays, whatever that is."""
        state = self._hass.states.get(self._speaker)
        if state and state.state == MediaPlayerState.PLAYING:
            self._stop_now(state)
        else:
            self._set_timer(MAX_GAP, self.async_end)

    def _stop_now(self, state: State) -> None:
        self.async_end()
        if self._stop and _can(state, MediaPlayerEntityFeature.STOP):
            self._stopping = self._stop()
            self._stopped_at = self._hass.loop.time()

    def _learn(self, content: str, now: float) -> None:
        """Find out what the speaker calls a sound."""
        if content == self._before:
            if self._before_since is None:
                self._before_since = now
                # Unless it says something else in a moment.
                self._sound_begins()
        elif (
            self._before_since is not None and now - self._before_since > SHORTEST_SOUND
        ):
            # That was a sound already, the last thing it had played was one too.
            self._sound = self._before
            self._heard = True
        else:
            self._sound = content


def _content(state: State | None) -> str | None:
    """Return what a speaker plays or has played last, if it tells."""
    if state is None:
        return None
    content = state.attributes.get(MediaPlayerEntityStateAttribute.MEDIA_CONTENT_ID)
    return str(content) if content else None


def _can(state: State, feature: MediaPlayerEntityFeature) -> bool:
    return bool((state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0) & feature)
