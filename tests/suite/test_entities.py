"""Tests for what the entities show and do."""

import json
from typing import Any

from homeassistant.components.button import DOMAIN as BUTTON, SERVICE_PRESS
from homeassistant.components.switch import DOMAIN as SWITCH
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)
from syrupy.assertion import SnapshotAssertion

from custom_components.marble_run.core.protocol import Color, Status
from tests.core.fakes import FakeLink, received

from .conftest import TITLE, FakeConnect, entity_id, settle, wait_for

LOCK = [(Status.LOCK, color) for color in Color]
UNLOCK = [(Status.UNLOCK, color) for color in Color]

# Written down here once more: a wrong number would reach the wrong elements.
TARGETS = {
    "all": 0,
    "starter": 1,
    "switch": 2,
    "sound": 4,
    "lever": 6,
    "cannon": 7,
    "cannon_low_shot": 208,
}
COLORS = {"red": 1, "green": 2, "blue": 3}
BRIDGE = 6

ALWAYS_AVAILABLE = {
    ("binary_sensor", "connected"),
    ("binary_sensor", "program"),
    ("sensor", "stopwatch"),
    ("switch", "connection"),
}


def entries(hass: HomeAssistant, entry: MockConfigEntry) -> list[er.RegistryEntry]:
    """Return the entities of the Connect."""
    return sorted(
        er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id),
        key=lambda item: item.entity_id,
    )


def state(hass: HomeAssistant, platform: str, key: str) -> str:
    """Return the state of an entity."""
    return hass.states.get(entity_id(hass, platform, key)).state


async def switch(hass: HomeAssistant, key: str, on: bool) -> None:
    """Operate a switch."""
    await hass.services.async_call(
        SWITCH,
        SERVICE_TURN_ON if on else SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: entity_id(hass, SWITCH, key)},
        blocking=True,
    )


async def lose(hass: HomeAssistant, connect: FakeConnect) -> None:
    """Switch the Connect off."""
    connect.on = False
    connect.link.drop()
    await settle(hass)


async def test_inventory(
    hass: HomeAssistant, loaded: MockConfigEntry, snapshot: SnapshotAssertion
) -> None:
    """Every entity with everything automations and the user rely on.

    Only selected fields, so the snapshot suits all versions of Home Assistant.
    """
    found = {
        item.entity_id: {
            "unique_id": item.unique_id,
            "name": item.original_name,
            "translation_key": item.translation_key,
            "category": item.entity_category,
            "disabled": item.disabled,
            "state": hass.states.get(item.entity_id).state,
            "attributes": dict(hass.states.get(item.entity_id).attributes),
        }
        for item in entries(hass, loaded)
    }
    assert len(found) == 38
    # As JSON, since enums look different from version to version.
    assert json.loads(json.dumps(found)) == snapshot


async def test_one_device(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The entities belong to the device that the connection registered."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)
    assert {item.device_id for item in entries(hass, loaded)} == {device.id}
    assert device.name == TITLE


async def test_availability(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """Without a connection only what still works is available."""

    def _available() -> set[tuple[str, str]]:
        return {
            (item.domain, item.unique_id.split("_", 1)[1])
            for item in entries(hass, entry)
            if hass.states.get(item.entity_id).state != STATE_UNAVAILABLE
        }

    assert await hass.config_entries.async_setup(entry.entry_id)
    await settle(hass)
    assert _available() == ALWAYS_AVAILABLE
    assert state(hass, "binary_sensor", "connected") == STATE_OFF

    connect.advertise()
    await wait_for(lambda: len(_available()) == 38)
    assert state(hass, "binary_sensor", "connected") == STATE_ON

    await lose(hass, connect)
    assert _available() == ALWAYS_AVAILABLE
    assert state(hass, "binary_sensor", "connected") == STATE_OFF


@pytest.mark.parametrize(("color", "number"), COLORS.items())
@pytest.mark.parametrize(
    ("stone", "status", "key", "special"),
    [
        (1, 0, "trigger", None),
        (2, 0, "finish", None),
        (5, 0, "remote", None),
        (4, 0, "starter", None),
        (4, 202, "starter", "pressed"),
        (8, 0, "color_sensor", None),
        (8, 209, "color_sensor", "silver"),
        (8, 210, "color_sensor", "gold"),
        (10, 0, "cannon", None),
        # Meant for one kind of element, but still an ordinary signal.
        (5, 1, "remote", None),
        (10, 208, "cannon", None),
    ],
)
async def test_events(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    stone: int,
    status: int,
    key: str,
    special: str | None,
    color: str,
    number: int,
) -> None:
    """A signal reaches its kind of element and the one for all."""
    changes = async_capture_events(hass, "state_changed")
    connect.link.on_data(received(stone, status, number))
    await hass.async_block_till_done()

    seen: dict[str, dict[str, Any]] = {
        change.data["entity_id"]: change.data["new_state"].attributes
        for change in changes
    }
    assert seen.keys() == {
        entity_id(hass, "event", "any"),
        entity_id(hass, "event", key),
    }
    assert len(changes) == 2
    assert seen[entity_id(hass, "event", "any")]["event_type"] == color
    assert seen[entity_id(hass, "event", "any")]["stone"] == key
    attributes = seen[entity_id(hass, "event", key)]
    assert attributes["event_type"] == (special or color)
    assert attributes.get("color") == (color if special else None)


@pytest.mark.parametrize(
    ("stone", "status", "name"),
    [
        (11, 0, "unknown"),
        (11, 222, "unknown"),
        # Known, but not from this kind of element.
        (1, 202, "trigger"),
        (1, 209, "trigger"),
        (10, 210, "cannon"),
    ],
)
async def test_unknown_signals(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    stone: int,
    status: int,
    name: str,
) -> None:
    """What we do not know is only reported by the event for all elements."""
    changes = async_capture_events(hass, "state_changed")
    connect.link.on_data(received(stone, status, 2))
    await hass.async_block_till_done()
    (change,) = changes
    assert change.data["entity_id"] == entity_id(hass, "event", "any")
    attributes = change.data["new_state"].attributes
    assert (attributes["event_type"], attributes["stone"]) == ("green", name)


async def test_unknown_status(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """A known element that says something new still reports its color."""
    connect.link.on_data(received(8, 222, 3))
    await hass.async_block_till_done()
    for key in ("any", "color_sensor"):
        current = hass.states.get(entity_id(hass, "event", key))
        assert current.attributes["event_type"] == "blue"


@pytest.mark.parametrize(("status", "marble"), [(209, "silver"), (210, "gold")])
@pytest.mark.parametrize("channel", [0, 4])
async def test_marble_without_color(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    status: int,
    marble: str,
    channel: int,
) -> None:
    """Only the Color Detector reports a silver or gold marble without a color."""
    changes = async_capture_events(hass, "state_changed")
    connect.link.on_data(received(8, status, channel))
    await hass.async_block_till_done()
    (change,) = changes
    assert change.data["entity_id"] == entity_id(hass, "event", "color_sensor")
    attributes = change.data["new_state"].attributes
    assert (attributes["event_type"], attributes["color"]) == (marble, None)


async def test_signals_of_a_connect_do_not_count(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Another Connect is not an element."""
    connect.link.on_data(received(BRIDGE, 0, 1))
    await hass.async_block_till_done()
    assert state(hass, "event", "any") == STATE_UNKNOWN


async def test_same_signal_twice(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Two balls are two events, the repeats of one signal are not."""
    changes = async_capture_events(hass, "state_changed")
    for message_id in (1, 1, 1, 2, 2):
        connect.link.on_data(received(2, 0, 1, message_id=message_id))
    await hass.async_block_till_done()
    finish = entity_id(hass, "event", "finish")
    states = [
        change.data["new_state"].state
        for change in changes
        if change.data["entity_id"] == finish
    ]
    assert len(states) == len(set(states)) == 2


@pytest.mark.parametrize("target", TARGETS)
async def test_buttons(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, target: str
) -> None:
    """A button sends its signal, with the repeats from the options."""
    for color, number in COLORS.items():
        connect.link.written.clear()
        await hass.services.async_call(
            BUTTON,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: entity_id(hass, BUTTON, f"{target}_{color}")},
            blocking=True,
        )
        assert connect.link.sent == [(TARGETS[target], number)] * 3
        assert {data[1] for data in connect.link.written} == {BRIDGE}


async def test_button_fails(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The user learns that a signal was not sent."""
    connect.link.fail_write = True
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            BUTTON,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: entity_id(hass, BUTTON, "all_red")},
            blocking=True,
        )
    assert str(error.value) == f"The signal could not be sent through {TITLE}"


async def test_connection_switch(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The switch shows the wish, the binary sensor what became of it."""
    assert state(hass, SWITCH, "connection") == STATE_ON
    await switch(hass, "connection", False)
    assert not connect.connected
    assert state(hass, SWITCH, "connection") == STATE_OFF
    assert state(hass, "binary_sensor", "connected") == STATE_OFF

    connect.on = False
    await switch(hass, "connection", True)
    await settle(hass)
    assert state(hass, SWITCH, "connection") == STATE_ON
    assert state(hass, "binary_sensor", "connected") == STATE_OFF

    connect.on = True
    connect.advertise()
    await wait_for(lambda: state(hass, "binary_sensor", "connected") == STATE_ON)


async def test_bridge_mode_switch(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The switch for all locks and unlocks every colour."""
    loaded.runtime_data.device.refresh_interval = 0
    assert state(hass, SWITCH, "bridge_mode") == STATE_OFF

    await switch(hass, "bridge_mode", True)
    assert state(hass, SWITCH, "bridge_mode") == STATE_ON
    assert connect.link.sent == LOCK * 3

    connect.link.written.clear()
    await switch(hass, "bridge_mode", False)
    assert state(hass, SWITCH, "bridge_mode") == STATE_OFF
    assert connect.link.sent == UNLOCK * 3


async def test_bridge_mode_switches_per_color(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Every colour has a switch. The one for all is on if all of them are."""
    loaded.runtime_data.device.refresh_interval = 0

    def _on() -> set[str]:
        return {
            key
            for key in ("", *(f"_{color}" for color in COLORS))
            if state(hass, SWITCH, f"bridge_mode{key}") == STATE_ON
        }

    for color, number in COLORS.items():
        connect.link.written.clear()
        await switch(hass, f"bridge_mode_{color}", True)
        assert connect.link.sent == [(Status.LOCK, number)] * 3
        if color != "blue":
            assert "" not in _on()
    assert _on() == {"", "_red", "_green", "_blue"}

    connect.link.written.clear()
    await switch(hass, "bridge_mode_green", False)
    assert connect.link.sent == [(Status.UNLOCK, 2)] * 3
    assert _on() == {"_red", "_blue"}

    await switch(hass, "bridge_mode", True)
    assert _on() == {"", "_red", "_green", "_blue"}
    await switch(hass, "bridge_mode", False)
    assert not _on()


async def test_bridge_mode_without_connection(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Nothing can be switched, and the elements are locked again afterwards."""
    await switch(hass, "bridge_mode", True)
    await lose(hass, connect)
    assert state(hass, SWITCH, "bridge_mode") == STATE_UNAVAILABLE
    await switch(hass, "bridge_mode", False)

    connect.on = True
    connect.advertise()
    await wait_for(lambda: connect.connected and len(connect.link.sent) >= 9)
    assert connect.link.sent[:9] == LOCK * 3
    assert state(hass, SWITCH, "bridge_mode") == STATE_ON


async def test_bridge_mode_fails(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The user learns about it, and the wish is made up for later."""
    connect.link.fail_write = True
    with pytest.raises(HomeAssistantError) as error:
        await switch(hass, "bridge_mode", True)
    assert str(error.value).startswith(f"The bridge mode of {TITLE} is saved")
    assert state(hass, SWITCH, "bridge_mode") == STATE_ON


async def test_sensors(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """The sensors follow the device. An unknown battery step is no error."""
    assert state(hass, "sensor", "battery") == "75"
    assert state(hass, "sensor", "firmware") == "17"
    connect.link.battery = bytes((64,))
    await loaded.runtime_data.device.update_battery()
    assert state(hass, "sensor", "battery") == "0"
    connect.link.battery = bytes((1,))
    await loaded.runtime_data.device.update_battery()
    assert state(hass, "sensor", "battery") == STATE_UNKNOWN


async def test_nothing_is_left_after_unloading(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Removed entities no longer listen."""
    device = loaded.runtime_data.device
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert not device._listeners
    assert not device._signal_listeners


async def test_signal_while_connecting(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """A marble that arrives while reconnecting still starts an automation."""
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: connect.connected)
    calls = async_mock_service(hass, "test", "arrived")
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "triggers": {
                    "trigger": "event.received",
                    "target": {"entity_id": entity_id(hass, "event", "finish")},
                    "options": {"event_type": ["red"]},
                },
                "actions": {"action": "test.arrived"},
            }
        },
    )
    await hass.async_block_till_done()

    def _marble_while_reading(link: FakeLink) -> None:
        async def _read_info() -> bytes:
            link.on_data(received(2, 0, 1))
            return link.info

        link.read_info = _read_info  # type: ignore[method-assign]

    connect.prepare = _marble_while_reading
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2 and connect.connected)
    await settle(hass)
    assert len(calls) == 1
