"""Tests for what programs may do at home."""

import asyncio
import re
from typing import Any
from unittest.mock import patch

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.components.fan import FanEntityFeature
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.core import Context, HomeAssistant, ServiceCall, State
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.marble_run.const import (
    CONF_ALL_THINGS,
    CONF_AREAS,
    CONF_THINGS,
)
from custom_components.marble_run.core.program import (
    DEEDS,
    SOUNDS,
    TINTS,
    Act,
    Change,
)
from custom_components.marble_run.home import (
    DOMAINS,
    TINTS as TINT_COLORS,
    async_change,
    async_things,
    service_call,
)
from tests.core.test_program import WAIT, data, row

from .conftest import FakeConnect, wait_for
from .test_programs import SIGNAL

LAMP, PLUG, DOOR = "light.lamp", "switch.plug", "binary_sensor.door"
ON = {"type": "act", "thing": LAMP, "deed": "on"}
PINK = {"type": "act", "thing": LAMP, "deed": "color", "tint": "pink"}
OPENS = {"thing": DOOR, "change": "on"}
SPEAKER = "media_player.kitchen"
BELL = {"type": "sound", "sound": "bell"}
LOUD = {**BELL, "speakers": [SPEAKER], "page": False}
PLAYS = MediaPlayerEntityFeature.PLAY_MEDIA | MediaPlayerEntityFeature.BROWSE_MEDIA
CAN_PLAY = {"supported_features": PLAYS | MediaPlayerEntityFeature.PAUSE}
SHUTTER = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
ADJUSTABLE = {"supported_features": PLAYS | MediaPlayerEntityFeature.VOLUME_SET}


@pytest.fixture
async def home(hass: HomeAssistant, loaded: MockConfigEntry) -> list[dict[str, Any]]:
    """Share a lamp, a plug, a door and a speaker. Return what the page is told."""
    hass.states.async_set(
        LAMP, "off", {"friendly_name": "Lamp", "supported_color_modes": ["hs"]}
    )
    hass.states.async_set(PLUG, "off", {"icon": "mdi:disco"})
    hass.states.async_set(DOOR, "off", {"device_class": "door"})
    hass.states.async_set(SPEAKER, "idle", CAN_PLAY)
    hass.config_entries.async_update_entry(
        loaded, options={CONF_THINGS: [LAMP, PLUG, DOOR, SPEAKER, "light.missing"]}
    )
    await hass.async_block_till_done()
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    return events


def shared(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the things the page knows after these events."""
    things: dict[str, dict[str, Any]] = {}
    for event in events:
        if event["type"] == "things":
            things = {thing["id"]: thing for thing in event["things"]}
        elif event["type"] == "thing" and event["thing"]:
            things[event["id"]] = event["thing"]
        elif event["type"] == "thing":
            del things[event["id"]]
    return list(things.values())


async def start(
    entry: MockConfigEntry, *rows: dict[str, Any], context: Context | None = None
) -> None:
    """Start a program with these rows."""
    programs = entry.runtime_data.programs
    program = await programs.async_save({**data(*rows), "id": None})
    await programs.async_start(program.id, context or Context())


def test_every_deed_can_be_called() -> None:
    """Whatever the page offers leads to an action."""
    for deed in DEEDS:
        assert service_call(Act(LAMP, deed, None))[0] == "light"
    assert TINT_COLORS.keys() == set(TINTS)
    assert service_call(Act(LAMP, "color", "white")) == (
        "light",
        "turn_on",
        {"entity_id": LAMP, "rgb_color": (255, 255, 255)},
    )
    assert service_call(Act("cover.a", "open"))[:2] == ("cover", "open_cover")
    assert service_call(Act("cover.a", "stop"))[:2] == ("cover", "stop_cover")
    assert service_call(Act("button.a", "press"))[:2] == ("button", "press")
    assert service_call(Act("script.a", "start"))[:2] == ("script", "turn_on")
    # From a program that had a lamp here before.
    assert service_call(Act(PLUG, "on", brightness=30)) == (
        "switch",
        "turn_on",
        {"entity_id": PLUG},
    )


@pytest.mark.parametrize(
    ("entity_id", "attributes", "expected"),
    [
        ("light.a", {}, ("light", ("on", "off", "toggle"), ("on", "off", "changed"))),
        (
            "light.a",
            {"supported_color_modes": ["color_temp", "xy"]},
            ("light", ("on", "off", "toggle", "color"), ("on", "off", "changed")),
        ),
        ("switch.a", {}, ("switch", ("on", "off", "toggle"), ("on", "off", "changed"))),
        (
            "input_boolean.a",
            {},
            ("switch", ("on", "off", "toggle"), ("on", "off", "changed")),
        ),
        ("scene.a", {}, ("scene", ("start",), ())),
        ("input_button.a", {}, ("button", ("press",), ("pressed",))),
        ("button.a", {}, ("button", ("press",), ("pressed",))),
        ("script.a", {}, ("script", ("start",), ())),
        (
            "fan.a",
            {"supported_features": FanEntityFeature.TURN_ON},
            ("fan", ("on",), ("on", "off", "changed")),
        ),
        (
            "fan.a",
            {
                "supported_features": FanEntityFeature.TURN_ON
                | FanEntityFeature.TURN_OFF
                | FanEntityFeature.SET_SPEED
            },
            ("fan", ("on", "off", "toggle"), ("on", "off", "changed")),
        ),
        (
            "cover.a",
            {"device_class": "shutter", "supported_features": SHUTTER},
            ("cover", ("open", "close", "stop", "toggle"), ("on", "off", "changed")),
        ),
        ("cover.a", {}, ("cover", (), ("on", "off", "changed"))),
        (
            "event.a",
            {"device_class": "button", "event_types": ["press_end", "multi_press"]},
            ("button", (), ("pressed",)),
        ),
        (
            "event.a",
            {"device_class": "doorbell", "event_types": ["ring"]},
            ("button", (), ("pressed",)),
        ),
        (
            "binary_sensor.a",
            {"device_class": "window"},
            ("door", (), ("on", "off", "changed")),
        ),
        (
            "binary_sensor.a",
            {"device_class": "motion"},
            ("motion", (), ("on", "off", "changed")),
        ),
        ("media_player.a", CAN_PLAY, ("speaker", (), ())),
        # A group does not tell whether its members can browse.
        (
            "media_player.a",
            {
                "supported_features": MediaPlayerEntityFeature.PLAY_MEDIA,
                "entity_id": [SPEAKER],
            },
            ("speaker", (), ()),
        ),
        # Whatever is in the options, nothing else gets through. Some players know only
        # the songs of a service, and some televisions only channels.
        (
            "media_player.a",
            {"supported_features": MediaPlayerEntityFeature.PLAY_MEDIA},
            None,
        ),
        (
            "media_player.a",
            {"supported_features": MediaPlayerEntityFeature.PAUSE},
            None,
        ),
        ("media_player.a", {}, None),
        ("binary_sensor.a", {"device_class": "smoke"}, None),
        ("event.a", {"device_class": "motion", "event_types": ["motion"]}, None),
        ("event.a", {"device_class": "button", "event_types": ["other"]}, None),
        ("lock.a", {}, None),
        ("climate.a", {}, None),
        ("alarm_control_panel.a", {}, None),
        ("cover.a", {"device_class": "garage", "supported_features": SHUTTER}, None),
        ("cover.a", {"device_class": "gate", "supported_features": SHUTTER}, None),
        ("cover.a", {"device_class": "door", "supported_features": SHUTTER}, None),
        ("button.a", {"device_class": "restart"}, None),
        ("button.a", {"device_class": "update"}, None),
    ],
)
async def test_kinds(
    hass: HomeAssistant,
    entity_id: str,
    attributes: dict[str, Any],
    expected: tuple[str, tuple[str, ...], tuple[str, ...]] | None,
) -> None:
    """The page offers what a thing can do."""
    hass.states.async_set(entity_id, "on", attributes)
    things = async_things(hass, [entity_id])
    if expected is None:
        assert not things
    else:
        thing = things[entity_id]
        assert (thing.kind, thing.deeds, thing.changes) == expected


@pytest.mark.parametrize(
    ("entity_id", "modes", "expected"),
    [
        ("light.a", None, False),
        ("light.a", ["onoff"], False),
        ("light.a", ["brightness"], True),
        ("light.a", ["color_temp"], True),
        ("light.a", ["rgb"], True),
        ("switch.a", ["brightness"], False),
    ],
)
async def test_what_can_be_dimmed(
    hass: HomeAssistant, entity_id: str, modes: list[str] | None, expected: bool
) -> None:
    """The page offers a brightness for lamps that have one, with or without colours."""
    hass.states.async_set(entity_id, "on", {"supported_color_modes": modes})
    assert async_things(hass, [entity_id])[entity_id].brightness is expected


PRESS = {"device_class": "button", "event_types": ["press_start", "press_end"]}


@pytest.mark.parametrize(
    ("entity_id", "attributes", "old", "new", "expected"),
    [
        (LAMP, {}, "off", "on", "on"),
        (LAMP, {}, "on", "off", "off"),
        (LAMP, {}, "on", "on", None),
        (LAMP, {}, STATE_UNAVAILABLE, "on", None),
        (LAMP, {}, STATE_UNKNOWN, "on", None),
        (LAMP, {}, "on", STATE_UNAVAILABLE, None),
        (LAMP, {}, "on", STATE_UNKNOWN, None),
        ("input_button.a", {}, "1", STATE_UNKNOWN, None),
        ("scene.a", {}, "1", "2", None),
        ("lock.a", {}, "off", "on", None),
        ("input_button.a", {}, "1", "2", "pressed"),
        ("button.a", {}, STATE_UNKNOWN, "1", "pressed"),
        ("fan.a", {}, "off", "on", "on"),
        # A cover opens as soon as it moves, and is closed when it arrives.
        ("cover.a", {}, "closed", "opening", "on"),
        ("cover.a", {}, "opening", "open", None),
        ("cover.a", {}, "open", "closing", None),
        ("cover.a", {}, "closing", "closed", "off"),
        ("cover.a", {}, STATE_UNKNOWN, "closed", None),
        ("script.a", {}, "off", "on", None),
        # The very first press.
        ("input_button.a", {}, STATE_UNKNOWN, "1", "pressed"),
        ("input_button.a", {}, STATE_UNAVAILABLE, "1", None),
        ("event.a", {**PRESS, "event_type": "press_end"}, "1", "2", "pressed"),
        # One press must not count twice.
        ("event.a", {**PRESS, "event_type": "press_start"}, "1", "2", None),
    ],
)
def test_changes(
    entity_id: str, attributes: dict[str, Any], old: str, new: str, expected: str | None
) -> None:
    """Only what really happened counts."""
    change = async_change(State(entity_id, old), State(entity_id, new, attributes))
    assert change == (Change(entity_id, expected) if expected else None)
    assert async_change(None, State(entity_id, new, attributes)) is None
    assert async_change(State(entity_id, old), None) is None


async def test_program(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
) -> None:
    """The door opens, the lamp turns pink. It acts on behalf of who started it."""
    calls = async_mock_service(hass, "light", "turn_on")
    context = Context(user_id="child")
    await start(loaded, row(ON, start=OPENS), row(WAIT, PINK), context=context)
    hass.states.async_set(DOOR, "on", {"device_class": "door"})
    await wait_for(lambda: len(calls) == 1)
    assert calls[0].data == {"entity_id": LAMP}
    assert calls[0].context.user_id == "child"
    connect.link.on_data(SIGNAL)
    await wait_for(lambda: len(calls) == 2)
    assert calls[1].data == {"entity_id": LAMP, "rgb_color": (255, 70, 160)}


async def test_brightness(
    hass: HomeAssistant, loaded: MockConfigEntry, home: list[dict[str, Any]]
) -> None:
    """A real lamp is dimmed when it goes on, and only if somebody wants that."""
    levels = async_mock_service(hass, "test", "level")
    lit = async_mock_service(hass, "test", "on")
    dark = async_mock_service(hass, "test", "off")
    lamp = {
        "default_entity_id": "light.desk",
        "name": "Desk",
        "turn_on": {"action": "test.on"},
        "turn_off": {"action": "test.off"},
        "set_level": {"action": "test.level", "data": {"to": "{{ brightness }}"}},
    }
    assert await async_setup_component(hass, "template", {"template": {"light": lamp}})
    hass.config_entries.async_update_entry(
        loaded, options={CONF_THINGS: ["light.desk"]}
    )
    await hass.async_block_till_done()
    assert shared(home)[0]["deeds"] == ("on", "off", "toggle")
    assert shared(home)[0]["brightness"]
    on = {**ON, "thing": "light.desk", "brightness": 40}
    toggle = {**on, "deed": "toggle", "brightness": 20}

    await start(loaded, row(on, toggle, toggle))
    await wait_for(lambda: len(levels) == 2)
    assert [call.data["to"] for call in levels] == [102, 51]
    assert len(dark) == 1
    assert not lit

    await start(loaded, row({**on, "deed": "off"}, {**on, "brightness": None}))
    await wait_for(lambda: lit)
    assert len(levels) == 2


async def test_page_knows_the_things(
    hass: HomeAssistant, loaded: MockConfigEntry, home: list[dict[str, Any]]
) -> None:
    """The page is told what there is, and when that changes."""
    lamp, plug, door, _ = shared(home)
    assert lamp == {
        "id": LAMP,
        "name": "Lamp",
        "kind": "light",
        "icon": None,
        "deeds": ("on", "off", "toggle", "color"),
        "changes": ("on", "off", "changed"),
        "volume": False,
        "brightness": True,
    }
    assert plug["icon"] == "mdi:disco"
    assert door["deeds"] == ()

    count = len(home)
    hass.states.async_set(PLUG, "on", {"icon": "mdi:disco"})
    await hass.async_block_till_done()
    assert len(home) == count
    hass.states.async_set("light.missing", "on", {"friendly_name": "Late"})
    await hass.async_block_till_done()
    assert shared(home)[-1]["name"] == "Late"
    hass.states.async_remove(LAMP)
    await hass.async_block_till_done()
    assert LAMP not in [thing["id"] for thing in shared(home)]


@pytest.mark.parametrize(
    "block",
    [
        {**ON, "thing": None},
        {**ON, "thing": "light.not_shared"},
        {**ON, "thing": "light.missing"},
        {**ON, "deed": "start"},
        {**PINK, "thing": PLUG},
        {"type": "wait", "thing": DOOR, "change": "pressed", "count": 1},
        {"type": "wait", "thing": None, "change": "on", "count": 1},
        {**LOUD, "speakers": [SPEAKER, "media_player.not_shared"]},
        {**LOUD, "speakers": [LAMP]},
        {**ON, "thing": SPEAKER},
    ],
)
async def test_something_is_missing(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
    block: dict[str, Any],
) -> None:
    """A program that needs something else does not start, and stops no other."""
    hass.states.async_set("light.not_shared", "off")
    await start(loaded, row(WAIT))
    with pytest.raises(ServiceValidationError) as error:
        await start(loaded, row(block))
    assert error.value.translation_key == "thing_missing"
    assert home[-1]["running"] == home[-1]["programs"][0]["id"]


async def test_choice_is_taken_back(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
) -> None:
    """An adult can stop a running program from switching something."""
    calls = async_mock_service(hass, "light", "turn_on")
    await start(loaded, row(WAIT, ON, LOUD, BELL))
    hass.config_entries.async_update_entry(loaded, options={CONF_THINGS: [PLUG]})
    await hass.async_block_till_done()
    connect.link.on_data(SIGNAL)
    await wait_for(lambda: BELL in home)
    assert {"type": "failed", "thing": LAMP} in home
    assert {"type": "failed", "thing": SPEAKER} in home
    assert not calls


@pytest.mark.parametrize(
    "error", [HomeAssistantError("broken"), RuntimeError("bug"), None]
)
async def test_failure(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
    caplog: pytest.LogCaptureFixture,
    error: Exception | None,
) -> None:
    """A lamp that does not answer does not stop the marbles, and is reported once."""

    async def _fail(call: ServiceCall) -> None:
        assert error
        raise error

    hass.services.async_register("light", "turn_on", _fail)
    if error is None:
        hass.states.async_set(LAMP, STATE_UNAVAILABLE, {"friendly_name": "Lamp"})
    await start(loaded, row(ON, ON, {"type": "send", "target": "all", "color": "red"}))
    await wait_for(lambda: connect.link.sent)
    assert home.count({"type": "failed", "thing": LAMP}) == 1
    assert caplog.text.count(f"A program could not use {LAMP}") == 1


async def test_slow_lamp(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The program does not wait for ever, but the lamp still gets its time."""
    monkeypatch.setattr("custom_components.marble_run.programs.ACT_TIMEOUT", 0.02)
    answer = asyncio.Event()
    done: list[str] = []

    async def _slow(call: ServiceCall) -> None:
        await answer.wait()
        done.append(call.service)

    hass.services.async_register("light", "turn_on", _slow)
    await start(loaded, row(ON, {"type": "send", "target": "all", "color": "red"}))
    await wait_for(lambda: connect.link.sent)
    assert not done
    answer.set()
    await wait_for(lambda: done)


async def test_silent_lamp(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A lamp that never answers is given up and reported once."""
    programs = "custom_components.marble_run.programs"
    monkeypatch.setattr(f"{programs}.ACT_TIMEOUT", 0.02)
    monkeypatch.setattr(f"{programs}.ANSWER_TIMEOUT", 0.05)
    given_up: list[str] = []

    async def _silent(call: ServiceCall) -> None:
        try:
            await asyncio.Event().wait()
        finally:
            given_up.append(call.service)

    hass.services.async_register("light", "turn_on", _silent)
    await start(loaded, row(ON, ON, {"type": "send", "target": "all", "color": "red"}))
    await wait_for(lambda: connect.link.sent)
    await wait_for(lambda: len(given_up) == 2)
    assert home.count({"type": "failed", "thing": LAMP}) == 1


async def test_speaker(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    """A speaker plays the sound instead of the page, on behalf of who started it."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    calls = async_mock_service(hass, "media_player", "play_media")
    await start(loaded, row(LOUD), context=Context(user_id="child"))
    await wait_for(lambda: len(calls) == 1)
    assert calls[0].context.user_id == "child"
    url = calls[0].data["media_content_id"]
    assert calls[0].data == {
        "entity_id": SPEAKER,
        "media_content_id": url,
        "media_content_type": "music",
        "announce": True,
    }
    assert BELL not in home

    # Speakers have no account: every sound is there for everybody.
    client = await hass_client_no_auth()
    base = "http://ha.test:8123"
    for sound in SOUNDS:
        response = await client.get(url.removeprefix(base).replace("bell", sound))
        assert response.status == 200
        assert response.content_type == "audio/mpeg"
        assert len(await response.read()) > 1000


async def test_several_speakers(
    hass: HomeAssistant, loaded: MockConfigEntry, home: list[dict[str, Any]]
) -> None:
    """The page and all chosen speakers play it. None of them waits for another."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    attic = "media_player.attic"
    hass.states.async_set(attic, "idle", ADJUSTABLE)
    hass.config_entries.async_update_entry(
        loaded, options={CONF_THINGS: [SPEAKER, attic]}
    )
    await hass.async_block_till_done()
    calls: list[tuple[str, str]] = []

    async def _call(call: ServiceCall) -> None:
        calls.append((call.service, call.data["entity_id"]))
        if call.data["entity_id"] == SPEAKER:
            raise HomeAssistantError("no")

    for action in ("play_media", "volume_set"):
        hass.services.async_register("media_player", action, _call)
    sound = {**BELL, "speakers": [SPEAKER, attic], "volume": 20}
    await start(loaded, row(sound))
    await wait_for(lambda: len(calls) == 3)
    # Only one of them can be set.
    assert set(calls) == {
        ("play_media", SPEAKER),
        ("volume_set", attic),
        ("play_media", attic),
    }
    assert sound in home
    await wait_for(lambda: {"type": "failed", "thing": SPEAKER} in home)
    assert {"type": "failed", "thing": attic} not in home


async def test_volume(
    hass: HomeAssistant, loaded: MockConfigEntry, home: list[dict[str, Any]]
) -> None:
    """The volume is set before the sound, but only if somebody wants that."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    calls: list[ServiceCall] = []
    for action in ("play_media", "volume_set"):
        hass.services.async_register("media_player", action, calls.append)
    quiet = {**LOUD, "volume": 20}

    assert not shared(home)[-1]["volume"]
    await start(loaded, row(quiet), context=Context(user_id="child"))
    await wait_for(lambda: calls)
    await hass.async_block_till_done()
    # This speaker cannot do it, so it plays as loud as it is.
    assert [call.service for call in calls] == ["play_media"]

    calls.clear()
    hass.states.async_set(SPEAKER, "idle", ADJUSTABLE)
    await hass.async_block_till_done()
    assert shared(home)[-1]["volume"]
    await start(loaded, row(quiet), context=Context(user_id="child"))
    await wait_for(lambda: len(calls) == 2)
    assert [call.service for call in calls] == ["volume_set", "play_media"]
    assert calls[0].data == {"entity_id": SPEAKER, "volume_level": 0.2}
    assert calls[0].context.user_id == "child"

    calls.clear()
    await start(loaded, row(LOUD))
    await wait_for(lambda: calls)
    await hass.async_block_till_done()
    assert [call.service for call in calls] == ["play_media"]

    # On the page every sound has its own volume.
    await start(loaded, row({**BELL, "volume": 80}))
    await wait_for(lambda: {**BELL, "volume": 80} in home)


async def test_volume_cannot_be_set(
    hass: HomeAssistant, loaded: MockConfigEntry, home: list[dict[str, Any]]
) -> None:
    """The sound comes anyway."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    hass.states.async_set(SPEAKER, "idle", ADJUSTABLE)
    await hass.async_block_till_done()
    async_mock_service(
        hass, "media_player", "volume_set", raise_exception=HomeAssistantError("no")
    )
    calls = async_mock_service(hass, "media_player", "play_media")
    await start(loaded, row({**LOUD, "volume": 20}))
    await wait_for(lambda: calls)
    assert {"type": "failed", "thing": SPEAKER} in home


async def test_slow_speaker(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
) -> None:
    """The marbles do not wait for a speaker, and it does not fall behind."""
    await async_process_ha_core_config(hass, {"internal_url": "http://ha.test:8123"})
    answer = asyncio.Event()
    played: list[str] = []

    async def _slow(call: ServiceCall) -> None:
        played.append(re.findall(r"(\w+)\.mp3", call.data["media_content_id"])[0])
        await answer.wait()

    hass.services.async_register("media_player", "play_media", _slow)
    sounds = [{**LOUD, "sound": sound} for sound in ("bell", "drum", "laser", "boing")]
    send = {"type": "send", "target": "all", "color": "red"}
    await start(loaded, row(*sounds, send, WAIT))
    await wait_for(lambda: connect.link.sent)
    assert played == ["bell"]
    answer.set()
    await wait_for(lambda: len(played) == 2)
    assert played == ["bell", "boing"]

    # The last sound still comes when the program has already ended.
    answer.clear()
    await start(loaded, row(*sounds[:2]))
    await wait_for(lambda: home[-1].get("running", "") is None)
    answer.set()
    await wait_for(lambda: len(played) == 4)
    assert played[2:] == ["bell", "drum"]

    # But nothing is played any more once it was stopped.
    answer.clear()
    await start(loaded, row(*sounds, WAIT))
    await wait_for(lambda: len(played) == 5)
    await loaded.runtime_data.programs.async_stop()
    answer.set()
    await hass.async_block_till_done()
    assert played[4:] == ["bell"]


async def test_speaker_cannot_reach_home_assistant(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    home: list[dict[str, Any]],
) -> None:
    """Without an address for the speaker the program goes on, and says so."""
    calls = async_mock_service(hass, "media_player", "play_media")
    with patch(
        "homeassistant.components.media_player.browse_media.get_url",
        side_effect=NoURLAvailableError,
    ):
        await start(
            loaded, row(LOUD, {"type": "send", "target": "all", "color": "red"})
        )
        await wait_for(lambda: connect.link.sent)
    assert {"type": "failed", "thing": SPEAKER} in home
    assert not calls


async def test_options(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The switches of the Connect itself are no choice, and the garage is none."""
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})
    hass.states.async_set("cover.shutter", "closed", {"device_class": "shutter"})
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    (selector,) = (
        field
        for key, field in result["data_schema"].schema.items()
        if key == CONF_THINGS
    )
    own = {
        entity.entity_id
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), loaded.entry_id
        )
    }
    assert set(selector.config["exclude_entities"]) == {*own, "cover.garage"}
    # The user interface shows a player that has any of these features.
    players = [
        (choice.get("integration"), choice.get("supported_features"))
        for choice in selector.config["filter"]
        if "media_player" in choice["domain"]
    ]
    assert players == [
        (None, [MediaPlayerEntityFeature.BROWSE_MEDIA]),
        ("group", [MediaPlayerEntityFeature.PLAY_MEDIA]),
        ("alexa_devices", None),
    ]
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_THINGS: [LAMP], "refresh_interval": 2, "resends": 3}
    )
    hass.states.async_set(LAMP, "off")
    await hass.async_block_till_done()
    assert loaded.options[CONF_THINGS] == [LAMP]
    assert loaded.options[CONF_ALL_THINGS] is False
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert [thing["id"] for thing in events[0]["things"]] == [LAMP]


async def test_everything(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """One tick shares all there is, except what is hidden or only a setting."""
    registry = er.async_get(hass)

    def _register(name: str, **kwargs: Any) -> str:
        domain, _, unique_id = name.partition(".")
        entity = registry.async_get_or_create(
            domain, "test", unique_id, suggested_object_id=unique_id, **kwargs
        )
        assert entity.entity_id == name
        return name

    _register(LAMP)
    _register("switch.led", entity_category=EntityCategory.CONFIG)
    _register("light.secret", hidden_by=er.RegistryEntryHider.USER)
    for entity_id in (LAMP, PLUG, "switch.led", "light.secret", "lock.a"):
        hass.states.async_set(entity_id, "off")
    hass.states.async_set("sensor.a", "5")
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(loaded.entry_id)
    assert result["description_placeholders"] == {"count": "2"}
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert not shared(events)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ALL_THINGS: True,
            CONF_THINGS: ["light.secret"],
            "refresh_interval": 2,
            "resends": 3,
        },
    )
    await hass.async_block_till_done()

    def _ids() -> set[str]:
        return {thing["id"] for thing in shared(events)}

    # What is chosen on its own is there, even if it is hidden.
    assert _ids() == {LAMP, PLUG, "light.secret"}

    # Whatever comes and goes later is followed, and told one by one.
    states = [event for event in events if event["type"] == "state"]
    hass.states.async_set("fan.new", "off", {"supported_features": 48})
    hass.states.async_set("sensor.b", "5")
    hass.states.async_remove(PLUG)
    registry.async_update_entity(LAMP, hidden_by=er.RegistryEntryHider.USER)
    await hass.async_block_till_done()
    assert _ids() == {"fan.new", "light.secret"}
    assert [event for event in events if event["type"] == "state"] == states

    # Programs can use all of it, but nothing else.
    calls = async_mock_service(hass, "fan", "turn_on")
    fan = {"thing": "fan.new", "change": "off"}
    await start(loaded, row({**ON, "thing": "fan.new"}, start=fan))
    hass.states.async_set("fan.new", "on", {"supported_features": 48})
    hass.states.async_set("fan.new", "off", {"supported_features": 48})
    await wait_for(lambda: calls)
    with pytest.raises(ServiceValidationError):
        await start(loaded, row(ON))

    # And without the tick, only what was chosen is left.
    hass.config_entries.async_update_entry(
        loaded, options={CONF_THINGS: ["light.secret"]}
    )
    await hass.async_block_till_done()
    assert _ids() == {"light.secret"}
    hass.states.async_set("fan.another", "off", {"supported_features": 48})
    await hass.async_block_till_done()
    assert _ids() == {"light.secret"}


async def test_areas(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """A room shares what is in it, also what is moved there later."""
    areas, devices = ar.async_get(hass), dr.async_get(hass)
    registry = er.async_get(hass)
    room, attic = areas.async_create("Room").id, areas.async_create("Attic").id
    device = devices.async_get_or_create(
        config_entry_id=loaded.entry_id, identifiers={("test", "device")}
    )
    devices.async_update_device(device.id, area_id=room)

    def _register(name: str, area: str | None = None, **kwargs: Any) -> None:
        domain, _, unique_id = name.partition(".")
        registry.async_get_or_create(
            domain,
            "test",
            unique_id,
            suggested_object_id=unique_id,
            original_name=unique_id,
            **kwargs,
        )
        registry.async_update_entity(name, area_id=area)
        hass.states.async_set(name, "off")

    _register(LAMP, room)
    _register("light.secret", room, hidden_by=er.RegistryEntryHider.USER)
    _register("switch.led", room, entity_category=EntityCategory.CONFIG)
    _register("switch.in_device", device_id=device.id)
    _register("switch.elsewhere", attic, device_id=device.id)
    _register("light.attic", attic)
    # Not in the registry, so it cannot be in a room.
    hass.states.async_set(PLUG, "off")
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(loaded.entry_id)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ALL_THINGS: False,
            CONF_AREAS: [room],
            CONF_THINGS: [PLUG],
            "refresh_interval": 2,
            "resends": 3,
        },
    )
    await hass.async_block_till_done()

    def _ids() -> set[str]:
        return {thing["id"] for thing in shared(events)}

    assert _ids() == {LAMP, PLUG, "switch.in_device"}

    registry.async_update_entity("light.attic", area_id=room)
    registry.async_update_entity(LAMP, area_id=attic)
    await hass.async_block_till_done()
    assert _ids() == {"light.attic", PLUG, "switch.in_device"}
    with pytest.raises(ServiceValidationError):
        await start(loaded, row(ON))

    devices.async_update_device(device.id, name_by_user="Shelf")
    devices.async_update_device(device.id, area_id=attic)
    await hass.async_block_till_done()
    assert _ids() == {"light.attic", PLUG}

    areas.async_delete(room)
    await hass.async_block_till_done()
    assert _ids() == {PLUG}


async def test_many_devices_move(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Devices that move together are looked at together, or everything would wait."""
    areas, devices = ar.async_get(hass), dr.async_get(hass)
    room = areas.async_create("Room").id
    for name in ("one", "two", "three"):
        device = devices.async_get_or_create(
            config_entry_id=loaded.entry_id, identifiers={("test", name)}
        )
        devices.async_update_device(device.id, area_id=room)
        er.async_get(hass).async_get_or_create(
            "switch", "test", name, suggested_object_id=name, device_id=device.id
        )
        hass.states.async_set(f"switch.{name}", "off")
    hass.config_entries.async_update_entry(loaded, options={CONF_AREAS: [room]})
    await hass.async_block_till_done()
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert len(shared(events)) == 3
    events.clear()

    areas.async_delete(room)
    await hass.async_block_till_done()
    assert [event for event in events if event["type"].startswith("thing")] == [
        {"type": "things", "things": []}
    ]


async def test_options_name_all_domains(hass: HomeAssistant) -> None:
    """The options say what can be shared."""
    for language in ("en", "de"):
        texts = await async_get_translations(hass, language, "options", ["marble_run"])
        text = texts["component.marble_run.options.step.init.description"]
        assert set(re.findall(r"`(\w+)`", text)) == DOMAINS
