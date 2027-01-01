"""Tests for the sounds of a program on an Echo."""

from hashlib import sha1
from pathlib import Path
import re
import subprocess
from typing import Any

from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service

from custom_components.marble_run.const import CONF_ALL_THINGS, CONF_THINGS
from custom_components.marble_run.core.program import SOUNDS
from custom_components.marble_run.echo import SOUNDS_COMMIT, SOUNDS_URL
from tests.core.test_program import WAIT, row

from .conftest import FakeConnect, wait_for
from .test_home import shared, start

ROOT = Path(__file__).parents[2]
FILES = ROOT / "echo-sounds"

ECHO, VOICE = "media_player.echo", "notify.echo_speak"
BELL = {"type": "sound", "sound": "bell", "speakers": [ECHO], "page": False}
# What the integration Alexa Devices reports: no browsing of the media.
FEATURES = {
    "supported_features": MediaPlayerEntityFeature.PLAY_MEDIA
    | MediaPlayerEntityFeature.VOLUME_SET
}


def add_echo(hass: HomeAssistant, name: str = "echo", *, speaks: bool = True) -> None:
    """Add an Echo, or a group of them, which cannot speak."""
    alexa = MockConfigEntry(domain="alexa_devices")
    alexa.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=alexa.entry_id, identifiers={("alexa_devices", name)}
    )
    for domain, key in (
        ("media_player", None),
        ("notify", "announce"),
        ("notify", "speak"),
    ):
        if key == "speak" and not speaks:
            continue
        object_id = f"{name}_{key}" if key else name
        er.async_get(hass).async_get_or_create(
            domain,
            "alexa_devices",
            object_id,
            suggested_object_id=object_id,
            config_entry=alexa,
            device_id=device.id,
            translation_key=key,
        )
    hass.states.async_set(f"media_player.{name}", "idle", FEATURES)


@pytest.fixture
async def page(hass: HomeAssistant, loaded: MockConfigEntry) -> list[dict[str, Any]]:
    """Share an Echo. Return what the page is told."""
    add_echo(hass)
    hass.config_entries.async_update_entry(loaded, options={CONF_THINGS: [ECHO]})
    await hass.async_block_till_done()
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    return events


async def test_sound(
    hass: HomeAssistant, loaded: MockConfigEntry, page: list[dict[str, Any]]
) -> None:
    """It says the sound, without words, on behalf of who started the program."""
    (thing,) = shared(page)
    assert (thing["id"], thing["kind"], thing["volume"]) == (ECHO, "speaker", True)
    files = async_mock_service(hass, "media_player", "play_media")
    volumes = async_mock_service(hass, "media_player", "volume_set")
    calls = async_mock_service(hass, "notify", "send_message")
    await start(loaded, row({**BELL, "volume": 30}), context=Context(user_id="child"))
    await wait_for(lambda: calls)
    assert calls[0].data == {
        "entity_id": VOICE,
        "message": f'<audio src="{SOUNDS_URL}/bell.mp3"/>',
    }
    assert calls[0].context.user_id == "child"
    assert [call.data for call in volumes] == [{"entity_id": ECHO, "volume_level": 0.3}]
    assert not files


async def test_many_sounds(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    page: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It gets the next sound when the last one is over, and only the newest."""
    monkeypatch.setitem(SOUNDS, "bell", 0.5)
    said: list[str] = []

    def _say(call: ServiceCall) -> None:
        said.extend(re.findall(r"(\w+)\.mp3", call.data["message"]))

    hass.services.async_register("notify", "send_message", _say)
    sounds = [{**BELL, "sound": sound} for sound in ("bell", "drum", "laser")]
    send = {"type": "send", "target": "all", "color": "red"}
    await start(loaded, row(*sounds, send, WAIT))
    # The marbles do not wait for it.
    await wait_for(lambda: connect.link.sent)
    assert said == ["bell"]
    await wait_for(lambda: len(said) == 2)
    assert said == ["bell", "laser"]


async def test_it_cannot_speak(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    page: list[dict[str, Any]],
) -> None:
    """Without its entity for that the program goes on, and the page says so."""
    files = async_mock_service(hass, "media_player", "play_media")
    calls = async_mock_service(hass, "notify", "send_message")
    er.async_get(hass).async_update_entity(
        VOICE, disabled_by=er.RegistryEntryDisabler.USER
    )
    send = {"type": "send", "target": "all", "color": "red"}
    await start(loaded, row(BELL, send))
    await wait_for(lambda: connect.link.sent)
    await wait_for(lambda: {"type": "failed", "thing": ECHO} in page)
    assert not calls
    # It would look for a song of this name.
    assert not files


async def test_amazon_does_not_answer(
    hass: HomeAssistant, loaded: MockConfigEntry, page: list[dict[str, Any]]
) -> None:
    """The next sound does not wait for one that was never played."""
    calls = async_mock_service(
        hass, "notify", "send_message", raise_exception=HomeAssistantError("no")
    )
    await start(loaded, row(BELL, WAIT))
    await wait_for(lambda: {"type": "failed", "thing": ECHO} in page)
    await start(loaded, row(BELL, WAIT))
    await wait_for(lambda: len(calls) == 2)


async def test_choice(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """A group of them cannot speak, so it is no choice, and it is never shared."""
    add_echo(hass)
    add_echo(hass, "group", speaks=False)
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    (selector,) = (
        field
        for key, field in result["data_schema"].schema.items()
        if key == CONF_THINGS
    )
    assert {"domain": ["media_player"], "integration": "alexa_devices"} in (
        selector.config["filter"]
    )
    excluded = selector.config["exclude_entities"]
    assert "media_player.group" in excluded
    assert ECHO not in excluded

    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    hass.config_entries.async_update_entry(loaded, options={CONF_ALL_THINGS: True})
    await hass.async_block_till_done()
    assert [thing["id"] for thing in shared(events)] == [ECHO]

    # It is there as soon as it can speak, and gone when it cannot any more.
    er.async_get(hass).async_update_entity(
        VOICE, disabled_by=er.RegistryEntryDisabler.USER
    )
    await hass.async_block_till_done()
    assert not shared(events)
    er.async_get(hass).async_update_entity(VOICE, disabled_by=None)
    await hass.async_block_till_done()
    assert [thing["id"] for thing in shared(events)] == [ECHO]


def test_files() -> None:
    """Amazon finds every sound, in a format that it accepts."""
    files = {path.stem: path.read_bytes() for path in FILES.glob("*.mp3")}
    assert files.keys() == SOUNDS.keys()
    for content in files.values():
        # MPEG 2, layer 3, with 48 kbit/s and 24 kHz, from the first byte on.
        assert content[:2] == b"\xff\xf3"
        assert content[2] & 0xFC == 0x64
    lengths = {sound: len(content) / 6_000 for sound, content in files.items()}
    assert lengths == pytest.approx(SOUNDS, abs=0.1)


def test_commit() -> None:
    """The commit that Amazon is sent to has the same sounds as this one."""
    tree = subprocess.run(
        ["git", "ls-tree", f"{SOUNDS_COMMIT}:echo-sounds"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    found = re.findall(r"blob (\w+)\t(\w+)\.mp3$", tree, re.M)
    there = {sound: blob for blob, sound in found}
    here = {
        path.stem: sha1(b"blob %d\0" % len(content) + content).hexdigest()
        for path in FILES.glob("*.mp3")
        if (content := path.read_bytes())
    }
    assert there == here
