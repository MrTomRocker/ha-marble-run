"""Tests for speakers that go on with their own music after a sound."""

import asyncio
from datetime import timedelta
from typing import Any

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.marble_run import speaker
from custom_components.marble_run.const import CONF_THINGS
from custom_components.marble_run.core.program import SOUNDS
from tests.core.test_program import row

from .conftest import settle, wait_for
from .test_home import LOUD, PLAYS, SPEAKER, start

STOPS = PLAYS | MediaPlayerEntityFeature.STOP
# With HEOS, all sounds have the same name.
SOUND = "1"
SONG, NEXT_SONG = "B0SONG", "B0NEXT"


class Player:
    """A speaker of which the tests say what it reports, and when."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Be silent, after a song some time ago."""
        self._hass = hass
        self._now = dt_util.utcnow().timestamp()
        self.features = STOPS
        self.calls: list[ServiceCall] = []
        self.answer = asyncio.Event()
        self.answer.set()
        self.error: Exception | None = None
        for action in ("play_media", "media_stop"):
            hass.services.async_register("media_player", action, self._call)
        self.report("idle", SONG)

    async def _call(self, call: ServiceCall) -> None:
        self.calls.append(call)
        if self.error:
            raise self.error
        await self.answer.wait()

    @property
    def called(self) -> list[str]:
        """Return the names of the actions."""
        return [call.service for call in self.calls]

    @property
    def stops(self) -> int:
        """Return how often it was stopped."""
        return self.called.count("media_stop")

    def report(self, state: str, content: str | None, after: float = 0.01) -> None:
        """Change the state, some seconds after the last change."""
        self._now += after
        attributes: dict[str, Any] = {"supported_features": self.features}
        if content:
            attributes["media_content_id"] = content
        self._hass.states.async_set(SPEAKER, state, attributes, timestamp=self._now)


@pytest.fixture
async def player(hass: HomeAssistant, loaded: MockConfigEntry) -> Player:
    """Share a speaker that has a song in its queue."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    player = Player(hass)
    hass.config_entries.async_update_entry(loaded, options={CONF_THINGS: [SPEAKER]})
    await hass.async_block_till_done()
    return player


async def play(hass: HomeAssistant, entry: MockConfigEntry, player: Player) -> None:
    """Let a program play a sound, and wait until the speaker knows."""
    count = player.called.count("play_media")
    await start(entry, row(LOUD), context=Context(user_id="child"))
    await wait_for(lambda: player.called.count("play_media") > count)
    await settle(hass)


async def test_queue_goes_on(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """This is what a receiver with HEOS reported, with the times in between."""
    await play(hass, loaded, player)
    # It plays, but it still says what it had played before.
    player.report("playing", SONG, 0.2)
    player.report("playing", SOUND, 0.004)
    await settle(hass)
    assert not player.stops

    # The next sound interrupts the first one.
    await play(hass, loaded, player)
    player.report("idle", SOUND, 1.2)
    player.report("playing", SOUND, 0.67)
    await settle(hass)
    assert not player.stops

    player.report("playing", SONG, 3.4)
    await settle(hass)
    assert player.called == ["play_media", "play_media", "media_stop"]
    assert player.calls[-1].data == {"entity_id": SPEAKER}
    assert player.calls[-1].context.user_id == "child"

    # Whatever it plays now is none of our business.
    player.report("idle", SONG, 0.1)
    player.report("playing", NEXT_SONG, 0.1)
    await settle(hass)
    assert player.stops == 1


async def test_queue_goes_on_after_every_sound(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """The next sound finds the song that was stopped."""
    for count, song in enumerate((SONG, NEXT_SONG, SONG), 1):
        await play(hass, loaded, player)
        player.report("playing", SOUND, 0.3)
        player.report("idle", SOUND, 2)
        player.report("playing", song, 0.3)
        await wait_for(lambda count=count: player.stops == count)
        player.report("idle", song, 0.1)


async def test_last_one_was_a_sound(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """After a restart of Home Assistant, nobody knows what a sound is called."""
    player.report("idle", SOUND)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("playing", SONG, 1.9)
    await wait_for(lambda: player.stops == 1)


async def test_next_sound_waits_for_the_stop(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """Otherwise the sound would be stopped instead of the song."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.answer.clear()
    player.report("playing", SONG, 2)
    await wait_for(lambda: player.stops == 1)
    await start(loaded, row(LOUD))
    await settle(hass)
    assert player.called == ["play_media", "media_stop"]
    player.answer.set()
    await wait_for(lambda: len(player.calls) == 3)
    await settle(hass)

    # The report that it has stopped comes late, but the song goes on again.
    player.report("playing", SOUND, 0.1)
    player.report("playing", NEXT_SONG, 2)
    await wait_for(lambda: player.stops == 2)


async def test_sound_starts_when_the_queue_goes_on(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """The song is just starting while the speaker gets the next sound."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.answer.clear()
    await play(hass, loaded, player)
    player.report("playing", SONG, 2)
    player.answer.set()
    await settle(hass)
    player.report("playing", SOUND, 0.1)
    await settle(hass)
    assert not player.stops
    player.report("playing", NEXT_SONG, 2)
    await wait_for(lambda: player.stops == 1)


def pass_time(hass: HomeAssistant, seconds: float) -> None:
    """Let all timers of the next seconds run out."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))


@pytest.mark.parametrize("before", [SONG, SOUND, None])
async def test_older_sounds(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player, before: str | None
) -> None:
    """With HEOS, older sounds wait in the queue behind the new one."""
    player.report("idle", before)
    await play(hass, loaded, player)
    player.report("playing", before, 0.2)
    player.report("playing", SOUND, 0.004)
    pass_time(hass, SOUNDS["bell"])
    await settle(hass)
    assert not player.stops
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await wait_for(lambda: player.stops == 1)

    # The next sound finds the older one that was stopped.
    player.report("idle", SOUND, 0.1)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await wait_for(lambda: player.stops == 2)


async def test_older_sounds_of_a_fast_speaker(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """It reports the sound before it has answered."""
    player.answer.clear()
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.1)
    player.answer.set()
    await settle(hass)
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await wait_for(lambda: player.stops == 1)


async def test_queue_is_empty(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """Nothing needs to be stopped, and what comes later was started by somebody."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("idle", SOUND, 2)
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await settle(hass)
    pass_time(hass, speaker.MAX_GAP)
    player.report("playing", SONG, 1)
    await settle(hass)
    assert not player.stops


async def test_time_starts_with_the_sound(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    player: Player,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The speaker was still busy with the last sound when it was given the next."""
    monkeypatch.setattr(speaker, "TAIL", 0.5 - SOUNDS["bell"])
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    await play(hass, loaded, player)
    await asyncio.sleep(0.25)
    player.report("idle", SOUND, 0.3)
    player.report("playing", SOUND, 0.3)
    await asyncio.sleep(0.3)
    assert not player.stops
    await wait_for(lambda: player.stops == 1)


@pytest.mark.parametrize("state", ["playing", "buffering", "on", "unknown"])
async def test_not_silent_before(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player, state: str
) -> None:
    """Whoever listens to music wants it to go on."""
    player.report(state, SONG)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("playing", NEXT_SONG, 2)
    await settle(hass)
    assert not player.stops


@pytest.mark.parametrize(
    "features", [PLAYS, STOPS | MediaPlayerEntityFeature.MEDIA_ANNOUNCE]
)
async def test_other_features(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    player: Player,
    features: MediaPlayerEntityFeature,
) -> None:
    """It cannot be stopped, or it goes back to what it did all by itself."""
    player.features = features
    player.report("idle", SONG)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("playing", NEXT_SONG, 2)
    await settle(hass)
    assert not player.stops


async def test_somebody_starts_music(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """The queue does not take a break before it goes on."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("idle", SOUND, 2)
    player.report("playing", NEXT_SONG, speaker.MAX_GAP + 0.1)
    await settle(hass)
    assert not player.stops

    # Long after a sound nobody looks at it any more.
    player.report("idle", SOUND)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("idle", SOUND, 2)
    pass_time(hass, speaker.WATCH_TIME)
    await settle(hass)
    pass_time(hass, speaker.WATCH_TIME)
    player.report("playing", NEXT_SONG, 2)
    await settle(hass)
    assert not player.stops


async def test_stopped_long_ago(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    player: Player,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Music that somebody has started since then goes on after the next sound."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("playing", SONG, 2)
    await wait_for(lambda: player.stops == 1)
    monkeypatch.setattr(speaker, "MAX_GAP", 0)
    player.report("playing", SONG, 60)
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    player.report("playing", NEXT_SONG, 2)
    await settle(hass)
    assert player.stops == 1


async def test_speaker_reports_the_address(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """Two different sounds are both sounds."""
    await play(hass, loaded, player)
    address = player.calls[0].data["media_content_id"]
    player.report("playing", address, 0.3)
    player.report("playing", address.replace("bell", "drum"), 2)
    player.report("playing", None, 1)
    # A slow speaker still loads the sound when it should be over.
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await settle(hass)
    assert not player.stops
    player.report("playing", NEXT_SONG, 1)
    await wait_for(lambda: player.stops == 1)

    # The same sound again.
    player.report("idle", address)
    await play(hass, loaded, player)
    player.report("playing", address, 0.3)
    pass_time(hass, SOUNDS["bell"] + speaker.TAIL)
    await settle(hass)
    assert player.stops == 1
    pass_time(hass, speaker.WATCH_TIME)
    player.report("playing", SONG, 1)
    await settle(hass)
    assert player.stops == 1


async def test_sound_never_came(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """If the speaker did not play the sound, the music is from somebody else."""
    player.error = HomeAssistantError("no")
    await play(hass, loaded, player)
    player.report("playing", SONG, 1)
    player.report("playing", NEXT_SONG, 1)
    await settle(hass)
    assert not player.stops


async def test_unload(
    hass: HomeAssistant, loaded: MockConfigEntry, player: Player
) -> None:
    """Without the integration nobody watches the speaker."""
    await play(hass, loaded, player)
    player.report("playing", SOUND, 0.3)
    assert await hass.config_entries.async_unload(loaded.entry_id)
    player.report("playing", SONG, 2)
    await settle(hass)
    assert not player.stops
