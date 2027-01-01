"""Tests for the programming page: storage, commands and running programs."""

import asyncio
from collections.abc import Awaitable, Callable
from itertools import accumulate, count
from time import monotonic
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from freezegun.api import FrozenDateTimeFactory
from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.components.frontend import (
    DATA_EXTRA_MODULE_URL,
    DATA_PANELS,
    UrlManager,
    async_panel_exists,
)
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import (
    ATTR_DEVICE_ID,
    CONF_ADDRESS,
    EVENT_HOMEASSISTANT_STOP,
    EVENT_PANELS_UPDATED,
    STATE_UNKNOWN,
)
from homeassistant.core import Context, CoreState, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.file import WriteError
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockUser,
    async_capture_events,
    async_fire_time_changed,
)
from pytest_homeassistant.typing import (
    ClientSessionGenerator,
    MockHAClientWebSocket,
    WebSocketGenerator,
)

from custom_components.marble_run import panel
from custom_components.marble_run.const import CONF_SHOW_PAGE, DOMAIN
from custom_components.marble_run.core.program import (
    MAX_TIME,
    SOURCES,
    Match,
    Stopwatch,
)
from custom_components.marble_run.core.protocol import (
    MARBLES,
    Color,
    Signal,
    Status,
    Stone,
    Target,
)
from custom_components.marble_run.event import STONES
from custom_components.marble_run.programs import MAX_PROGRAMS
from custom_components.marble_run.store import MAX_STOPWATCHES, TIMES_SAVE_DELAY
from tests.core.fakes import received
from tests.core.test_program import PAUSE, SEND, SOUND, TAP, WAIT, data, row

from .conftest import OTHER_ADDRESS, TITLE, FakeConnect, entity_id, wait_for

LOCK = [(Status.LOCK, color) for color in Color]
UNLOCK = [(Status.UNLOCK, color) for color in Color]
STARTER_RED = (Target.STARTER, Color.RED)
SIGNAL = received(Stone.TRIGGER, Target.ALL, Color.RED)

LAP = {"source": "trigger", "color": "red"}
STOPWATCH = row(start=LAP, stop=LAP)
PACKAGE = "custom_components.marble_run"
# Between two series of laps so much time passes that the clock begins anew.
SERIES = count()

type Ask = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
async def client(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> MockHAClientWebSocket:
    """Return the connection of a page."""
    return await hass_ws_client(hass)


@pytest.fixture
def ask(loaded: MockConfigEntry, client: MockHAClientWebSocket) -> Ask:
    """Return a function that sends a command and returns the answer."""

    async def _ask(command: str, **values: Any) -> dict[str, Any]:
        await client.send_json_auto_id(
            {"type": f"{DOMAIN}/{command}", "entry_id": loaded.entry_id, **values}
        )
        while (answer := await client.receive_json())["type"] == "event":
            pass
        return answer

    return _ask


async def save(ask: Ask, *rows: dict[str, Any], **changes: Any) -> str:
    """Save a new program and return its ID. Its name is free unless one is given."""
    program = data(*rows, **{"name": uuid4().hex, **changes})
    del program["id"]
    answer = await ask("programs/save", program=program)
    assert answer["success"], answer
    assert answer["result"] == {**program, "id": answer["result"]["id"]}
    return answer["result"]["id"]


def running(entry: MockConfigEntry) -> str | None:
    """Return the ID of the running program."""
    events: list[dict[str, Any]] = []
    entry.runtime_data.programs.async_subscribe(events.append)()
    return events[-1]["running"]


def events_now(entry: MockConfigEntry, kind: str) -> dict[str, Any]:
    """Return what a page gets to know first."""
    events: list[dict[str, Any]] = []
    entry.runtime_data.programs.async_subscribe(events.append)()
    return next(event for event in events if event["type"] == kind)


async def measure(entry: MockConfigEntry, program_id: str, *laps: float) -> None:
    """Let marbles pass the trigger. The program runs after that."""
    programs = entry.runtime_data.programs
    if running(entry) != program_id:
        await programs.async_start(program_id, Context())
        await wait_for(lambda: events_now(entry, "state")["positions"])
    lap = Signal(Stone.TRIGGER, Target.ALL, Color.RED, b"")
    with patch(f"{PACKAGE}.core.program.monotonic") as now:
        began = monotonic() + next(SERIES) * 2 * MAX_TIME
        for now.return_value in accumulate((began, *laps)):
            programs._signal_received(lap)


async def call(
    hass: HomeAssistant, entry: MockConfigEntry, action: str, **values: Any
) -> None:
    """Call an action for the Connect."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    await hass.services.async_call(
        DOMAIN, action, {ATTR_DEVICE_ID: device.id, **values}, blocking=True
    )


async def test_save_and_delete(
    hass: HomeAssistant, loaded: MockConfigEntry, ask: Ask
) -> None:
    """Programs are stored, and are still there after a reload."""
    first = await save(ask, row(SEND, WAIT))
    second = await save(ask, name="Other")
    changed = data(row(SOUND), id=first, name="Changed")
    assert (await ask("programs/save", program=changed))["result"] == changed
    assert (await ask("programs/delete", program_id=second))["success"]

    assert await hass.config_entries.async_reload(loaded.entry_id)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert events[-1]["programs"] == [changed]


async def test_errors(ask: Ask, hass_storage: dict[str, Any]) -> None:
    """The page learns what is wrong."""
    answer = await ask("programs/save", program=data())
    assert answer["error"]["translation_key"] == "unknown_program"
    for program in ({"name": "No rows"}, data(name=""), {**data(), "id": ["a"]}):
        answer = await ask("programs/save", program=program)
        assert answer["error"]["translation_key"] == "invalid_program"
    for command in ("start", "delete"):
        answer = await ask(f"programs/{command}", program_id="unknown")
        assert answer["error"]["translation_key"] == "unknown_program"
    with patch(
        "homeassistant.helpers.storage.Store.async_save", side_effect=WriteError("full")
    ):
        program = {**data(), "id": None}
        answer = await ask("programs/save", program=program)
    assert answer["error"]["translation_key"] == "programs_not_saved"


async def test_name_is_taken(loaded: MockConfigEntry, ask: Ask) -> None:
    """A new program gets a number, an existing one is left as the user named it."""
    names = []
    for name in ("Lap", "lap", "Lap", "x" * 40, "x" * 40):
        program = {**data(name=name), "id": None}
        names.append((await ask("programs/save", program=program))["result"]["name"])
    assert names == ["Lap", "lap 2", "Lap 3", "x" * 40, "x" * 38 + " 2"]


async def test_too_many(ask: Ask) -> None:
    """There is a limit to what is stored."""
    for _ in range(MAX_PROGRAMS):
        await save(ask)
    answer = await ask("programs/save", program={**data(), "id": None})
    assert answer["error"]["translation_key"] == "too_many_programs"


async def test_unknown_connect(
    hass: HomeAssistant, client: MockHAClientWebSocket
) -> None:
    """Entries of other integrations are never touched."""
    other = MockConfigEntry(domain="other", state=ConfigEntryState.LOADED)
    other.add_to_hass(hass)
    for command, values in (
        ("programs/subscribe", {}),
        ("programs/save", {"program": {}}),
        ("programs/stop", {}),
    ):
        await client.send_json_auto_id(
            {"type": f"{DOMAIN}/{command}", "entry_id": other.entry_id, **values}
        )
        answer = await client.receive_json()
        assert answer["error"]["code"] == "not_found"
        assert answer["error"]["translation_key"] == "not_loaded"


async def test_rights(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_admin_user: MockUser,
    ask: Ask,
) -> None:
    """Children without further rights may use the page, onlookers may not."""
    program_id = await save(ask, row(WAIT))
    hass_admin_user.groups = [await hass.auth.async_get_group("system-users")]
    assert (await ask("programs/start", program_id=program_id))["success"]
    hass_admin_user.groups = [await hass.auth.async_get_group(GROUP_ID_READ_ONLY)]
    answer = await ask("programs/stop")
    assert answer["error"]["code"] == "unauthorized"
    assert running(loaded) == program_id


@pytest.mark.parametrize(
    ("groups", "may_read"), [([GROUP_ID_READ_ONLY], True), ([], False)]
)
async def test_rights_to_watch(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_admin_user: MockUser,
    client: MockHAClientWebSocket,
    groups: list[str],
    may_read: bool,
) -> None:
    """Onlookers see what the Connect does, but nobody who may not see its entities."""
    hass_admin_user.groups = [await hass.auth.async_get_group(g) for g in groups]
    await client.send_json_auto_id({"type": f"{DOMAIN}/connects/subscribe"})
    assert (await client.receive_json())["success"]
    connects = (await client.receive_json())["event"]["connects"]
    assert [one["entry_id"] for one in connects] == [loaded.entry_id] * may_read

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/programs/subscribe", "entry_id": loaded.entry_id}
    )
    answer = await client.receive_json()
    assert answer["success"] is may_read
    if not may_read:
        assert answer["error"]["code"] == "unauthorized"


async def test_run(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    client: MockHAClientWebSocket,
    ask: Ask,
) -> None:
    """The page sees everything a program does."""
    program_id = await save(ask, row(SEND, WAIT, SOUND))
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/programs/subscribe", "entry_id": loaded.entry_id}
    )
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"] == {"type": "things", "things": []}
    assert (await client.receive_json())["event"] == {"type": "times", "times": {}}
    state = (await client.receive_json())["event"]
    assert state["connected"] and state["enabled"]
    assert state["running"] is None and state["error"] is None
    assert [program["id"] for program in state["programs"]] == [program_id]

    await loaded.runtime_data.programs.async_start(program_id, Context())
    await wait_for(lambda: STARTER_RED in connect.link.sent)
    connect.link.on_data(SIGNAL)
    await wait_for(lambda: running(loaded) is None)

    events = []
    while not events or events[-1].get("running", "") is not None:
        events.append((await client.receive_json())["event"])
    assert [e["positions"] for e in events if e["type"] == "progress"] == [
        [[0, 0]],
        [[1, 1]],
        [[2, 0]],
        [[None, 0]],
    ]
    assert {"type": "sound", "sound": "bell"} in events
    assert {"type": "signal", "source": "trigger", "color": "red"} in events
    assert connect.link.sent == [STARTER_RED] * 3


@pytest.mark.parametrize(
    ("stone", "status", "event_type"),
    [
        (description.stone, status, event_type)
        for description in STONES
        for status, event_type in description.special.items()
    ],
)
async def test_special_events(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    stone: Stone,
    status: Status,
    event_type: str,
) -> None:
    """What an element reports besides its colour reaches events and programs alike."""
    (source,) = [key for key, value in SOURCES.items() if value == (stone, status)]
    # A silver or gold marble has no colour to choose.
    any_color = (stone, status) in MARBLES
    start = {"source": source, "color": "any" if any_color else "green"}
    program_id = await save(ask, row(SOUND, start=start))
    await ask("programs/start", program_id=program_id)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    sound = {"type": "sound", "sound": "bell"}

    # Another colour and an ordinary signal of the same element do not count.
    if any_color:
        connect.link.on_data(received(stone, Target.ALL, Color.BLUE))
    else:
        connect.link.on_data(received(stone, status, Color.BLUE))
    connect.link.on_data(received(stone, Target.ALL, Color.GREEN))
    await wait_for(lambda: len([e for e in events if e["type"] == "signal"]) == 2)
    assert sound not in events
    connect.link.on_data(received(stone, status, Color.GREEN))
    await wait_for(lambda: sound in events)
    assert {"type": "signal", "source": source, "color": "green"} in events
    state = hass.states.get(entity_id(hass, "event", stone.key))
    assert (state.attributes["event_type"], state.attributes["color"]) == (
        event_type,
        "green",
    )


async def test_exclusive(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """The elements are locked while the program runs, except those that already are."""
    device = loaded.runtime_data.device
    await device.set_bridge_mode([Color.GREEN], True)
    connect.link.written.clear()
    program_id = await save(ask, row(WAIT), exclusive=True)
    await ask("programs/start", program_id=program_id)
    await wait_for(lambda: len(connect.link.sent) == 6)
    assert device.settings.bridge_colors == set(Color)
    assert set(connect.link.sent) == {LOCK[0], LOCK[2]}
    connect.link.written.clear()
    await ask("programs/stop")
    assert device.settings.bridge_colors == {Color.GREEN}
    assert set(connect.link.sent) == {UNLOCK[0], UNLOCK[2]}
    assert running(loaded) is None


async def test_exclusive_after_exclusive(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """The elements stay locked in between, and there is no moment without a program."""
    first = await save(ask, row(WAIT), name="One", exclusive=True)
    second = await save(ask, row(WAIT), name="Two", exclusive=True)
    await ask("programs/start", program_id=first)
    await wait_for(lambda: len(connect.link.sent) == 9)
    states: list[Any] = []
    async_track_state_change_event(
        hass,
        entity_id(hass, "binary_sensor", "program"),
        lambda event: states.append(event.data["new_state"]),
    )
    await ask("programs/start", program_id=second)
    await wait_for(lambda: len(connect.link.sent) == 18)
    assert connect.link.sent == LOCK * 6
    await ask("programs/stop")
    assert connect.link.sent[18:] == UNLOCK * 3
    assert not loaded.runtime_data.device.settings.bridge_colors
    await hass.async_block_till_done()
    assert [(state.state, state.attributes["program"]) for state in states] == [
        ("on", "Two"),
        ("off", None),
    ]


async def test_shared_after_exclusive(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """A program that needs no lock does not inherit it."""
    first = await save(ask, row(WAIT), exclusive=True)
    second = await save(ask, row(WAIT))
    await ask("programs/start", program_id=first)
    await ask("programs/start", program_id=second)
    assert running(loaded) == second
    assert not loaded.runtime_data.device.settings.bridge_colors
    assert connect.link.sent[-9:] == UNLOCK * 3


@pytest.mark.parametrize("action", ["turn_on", "turn_off"])
async def test_switch_during_exclusive(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    hass_storage: dict[str, Any],
    action: str,
) -> None:
    """What the user switches meanwhile stays when the program ends."""
    program_id = await save(ask, row(WAIT), exclusive=True)
    await ask("programs/start", program_id=program_id)
    await hass.services.async_call(
        "switch",
        action,
        {"entity_id": entity_id(hass, "switch", "bridge_mode_red")},
        blocking=True,
    )
    stored = hass_storage[f"{DOMAIN}.{loaded.entry_id}.programs"]["data"]
    assert stored["borrowed"] == ["green", "blue"]
    await ask("programs/stop")
    wanted = {Color.RED} if action == "turn_on" else set()
    assert loaded.runtime_data.device.settings.bridge_colors == wanted
    assert connect.link.sent[-6:] == UNLOCK[1:] * 3


async def test_starting_is_interrupted(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """An automation that starts over is cancelled. The program changes anyway."""
    first = await save(ask, row(WAIT), exclusive=True)
    second = await save(ask, row(WAIT))
    await ask("programs/start", program_id=first)
    programs = loaded.runtime_data.programs
    for _ in range(3):
        start = hass.async_create_task(programs.async_start(second, Context()))
        await asyncio.sleep(0)
        start.cancel()
    await wait_for(lambda: running(loaded) == second)
    await ask("programs/stop")
    assert not loaded.runtime_data.device.settings.bridge_colors
    assert not loaded.runtime_data.device.settings.unlock_colors
    assert connect.link.sent[-9:] == UNLOCK * 3


async def test_saved_while_running(loaded: MockConfigEntry, ask: Ask) -> None:
    """The page shows what runs, and the change as soon as it has ended."""

    def shown() -> str:
        events: list[dict[str, Any]] = []
        loaded.runtime_data.programs.async_subscribe(events.append)()
        return events[-1]["programs"][0]["name"]

    program_id = await save(ask, row(WAIT), name="Old")
    await ask("programs/start", program_id=program_id)
    await ask("programs/save", program=data(row(SOUND), id=program_id, name="New"))
    assert shown() == "Old"
    await ask("programs/stop")
    assert shown() == "New"


async def test_start_replaces_running(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """Only one program runs at a time. Deleting it stops it."""
    first = await save(ask, row(WAIT), exclusive=True)
    second = await save(ask, row(WAIT), exclusive=True)
    await ask("programs/start", program_id=first)
    await ask("programs/start", program_id=second)
    assert running(loaded) == second
    await ask("programs/delete", program_id=second)
    assert running(loaded) is None
    assert not loaded.runtime_data.device.settings.bridge_colors


async def test_tap(connect: FakeConnect, loaded: MockConfigEntry, ask: Ask) -> None:
    """A row runs on its own, or once more in the program that is running."""
    program_id = await save(ask, row(WAIT), row(SEND, start=TAP), exclusive=True)
    assert (await ask("programs/tap", program_id=program_id, row=1))["success"]
    await wait_for(lambda: running(loaded) is None)
    # Its other row did not wait for anything, and the elements are free again.
    assert connect.link.sent.count(STARTER_RED) == 3
    assert set(connect.link.sent) == {STARTER_RED, *LOCK, *UNLOCK}

    await ask("programs/start", program_id=program_id)
    await wait_for(lambda: events_now(loaded, "state")["positions"][0] == (0, 1))
    task = loaded.runtime_data.programs._task
    connect.link.written.clear()
    for _ in range(2):
        assert (await ask("programs/tap", program_id=program_id, row=1))["success"]
        await wait_for(lambda: events_now(loaded, "state")["positions"][1] == (-1, 1))
    assert connect.link.sent == [STARTER_RED] * 6
    assert loaded.runtime_data.programs._task is task
    assert running(loaded) == program_id


async def test_tap_while_another_runs(loaded: MockConfigEntry, ask: Ask) -> None:
    """The other program stops, as if this one had been started."""
    first = await save(ask, row(WAIT))
    second = await save(ask, row(WAIT), row(WAIT))
    await ask("programs/start", program_id=first)
    await ask("programs/tap", program_id=second, row=1)
    assert running(loaded) == second
    assert events_now(loaded, "state")["positions"][0] == (-1, 0)
    # From the beginning, and this time all of it.
    await ask("programs/start", program_id=second)
    assert events_now(loaded, "state")["positions"][0][0] == 0


async def test_tap_what_runs(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """The page shows the program as it was when it started, so that is what runs."""
    program_id = await save(ask, row(WAIT), row(SEND, start=TAP))
    await ask("programs/start", program_id=program_id)
    await ask("programs/save", program=data(row(WAIT), id=program_id))
    assert (await ask("programs/tap", program_id=program_id, row=1))["success"]
    await wait_for(lambda: STARTER_RED in connect.link.sent)
    await ask("programs/stop")
    answer = await ask("programs/tap", program_id=program_id, row=1)
    assert answer["error"]["translation_key"] == "row_not_tappable"


async def test_tap_while_it_ends(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """A tap is not lost while the program that failed still frees the elements."""
    programs = loaded.runtime_data.programs
    program_id = await save(ask, row(WAIT), row(SEND, start=TAP), exclusive=True)
    await ask("programs/start", program_id=program_id)
    await wait_for(lambda: events_now(loaded, "state")["positions"][0] == (0, 1))
    free = asyncio.Event()
    give_back = programs._give_back

    async def _slowly() -> None:
        await free.wait()
        await give_back()

    with (
        patch.object(loaded.runtime_data.device, "send", side_effect=ValueError),
        patch.object(programs, "_give_back", _slowly),
    ):
        await ask("programs/tap", program_id=program_id, row=1)
        await wait_for(lambda: running(loaded) is None)
    assert events_now(loaded, "state")["error"] == "unknown"
    tap = asyncio.create_task(programs.async_tap(program_id, 1, Context()))
    await asyncio.sleep(0)
    free.set()
    await tap
    await wait_for(lambda: running(loaded) is None)
    assert connect.link.sent.count(STARTER_RED) == 3
    assert events_now(loaded, "state")["error"] is None


async def test_cannot_tap(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """What does not work leaves the running program alone."""
    lamp = {"type": "act", "thing": "light.missing", "deed": "on"}
    other = await save(ask, row(WAIT), STOPWATCH, row(lamp), row(SOUND))
    program_id = await save(ask, row(WAIT), STOPWATCH, row(SOUND, start=TAP))
    await ask("programs/start", program_id=program_id)

    async def error(program_id: str, index: int) -> str:
        answer = await ask("programs/tap", program_id=program_id, row=index)
        return answer["error"]["translation_key"]

    for program in (program_id, other):
        for index in (-1, 1, 4):
            assert await error(program, index) == "row_not_tappable"
    assert await error(other, 2) == "thing_missing"
    assert await error("gone", 0) == "unknown_program"
    assert running(loaded) == program_id
    # Its other rows need something that is missing, but this one does not.
    assert (await ask("programs/tap", program_id=other, row=0))["success"]
    assert running(loaded) == other
    assert await error(other, 2) == "thing_missing"

    connect.on = False
    connect.link.drop()
    await wait_for(lambda: not loaded.runtime_data.device.state.connected)
    assert await error(other, 3) == "not_connected"
    assert await error(program_id, 2) == "not_connected"
    assert running(loaded) == other


async def test_actions(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """Automations start a program by its name, and stop whatever runs."""
    program = await save(ask, row(SEND, WAIT), name="Große Runde")
    await call(hass, loaded, "start_program", program=" große RUNDE ")
    assert running(loaded) == program
    await wait_for(lambda: STARTER_RED in connect.link.sent)

    await call(hass, loaded, "stop_program")
    assert running(loaded) is None
    await call(hass, loaded, "stop_program")


async def test_action_cannot_start(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """The name has to be clear, and the running program goes on if it is not."""
    first = await save(ask, row(WAIT), name="One")
    await save(ask, name="Twice")
    # New programs never have a name that is taken, but they can be renamed.
    other = await save(ask, name="Other")
    await ask("programs/save", program=data(id=other, name="twice"))
    await call(hass, loaded, "start_program", program="One")
    for name, error in (
        ("Three", "no_program_with_name"),
        ("Twice", "several_programs_with_name"),
    ):
        with pytest.raises(ServiceValidationError) as raised:
            await call(hass, loaded, "start_program", program=name)
        assert raised.value.translation_key == error
        assert f"“{name}”" in str(raised.value)
    assert running(loaded) == first

    connect.on = False
    connect.link.drop()
    await wait_for(lambda: not loaded.runtime_data.device.state.connected)
    with pytest.raises(HomeAssistantError) as raised:
        await call(hass, loaded, "start_program", program="One")
    assert raised.value.translation_key == "not_connected"
    assert running(loaded) == first


async def test_short_interruption(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """A program goes on after the connection was lost for a moment."""
    program_id = await save(ask, row(WAIT, SEND, WAIT))
    await ask("programs/start", program_id=program_id)
    connect.link.on_data(SIGNAL)
    connect.link.drop()
    await wait_for(lambda: len(connect.links) == 2 and connect.connected)
    await wait_for(lambda: STARTER_RED in connect.link.sent)
    assert running(loaded) == program_id


async def test_sending_is_repeated(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """A signal that could not be written is sent as soon as that works again."""
    connect.link.fail_write = True
    program_id = await save(ask, row(SEND, WAIT))
    await ask("programs/start", program_id=program_id)
    await asyncio.sleep(0.05)
    assert running(loaded) == program_id
    assert not connect.link.sent
    connect.link.fail_write = False
    await wait_for(lambda: STARTER_RED in connect.link.sent)
    assert running(loaded) == program_id


async def test_sending_is_given_up(
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Connect that is connected but takes nothing does not keep a program alive."""
    monkeypatch.setattr("custom_components.marble_run.programs.RECONNECT_TIMEOUT", 0.05)
    connect.link.fail_write = True
    await ask("programs/start", program_id=await save(ask, row(SEND, WAIT)))
    await wait_for(lambda: running(loaded) is None)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert events[-1]["error"] == "connection_lost"


async def test_pause_without_connection(
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """While the connection is lost, nothing new begins."""
    monkeypatch.setattr("custom_components.marble_run.core.program.MIN_PAUSE", 0.1)
    program_id = await save(ask, row({**PAUSE, "seconds": 0.1}, SOUND))
    await ask("programs/start", program_id=program_id)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    connect.on = False
    connect.link.drop()
    await asyncio.sleep(0.2)
    assert not events[-1]["connected"]
    assert events[-1]["running"] == program_id
    assert not [event for event in events if event["type"] == "sound"]
    connect.on = True
    connect.advertise()
    await wait_for(lambda: running(loaded) is None)
    assert [event for event in events if event["type"] == "sound"]
    assert events[-1]["error"] is None


@pytest.mark.parametrize("blocks", [(PAUSE, SEND), (WAIT,)])
async def test_long_interruption(
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    monkeypatch: pytest.MonkeyPatch,
    blocks: tuple[dict[str, Any], ...],
) -> None:
    """Without a connection a program stops at some point, and cannot start.

    Also one that only listens.
    """
    monkeypatch.setattr("custom_components.marble_run.programs.RECONNECT_TIMEOUT", 0.05)
    program_id = await save(ask, row(*blocks), exclusive=True)
    await ask("programs/start", program_id=program_id)
    connect.on = False
    connect.link.drop()
    await wait_for(lambda: running(loaded) is None)
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    assert events[-1]["error"] == "connection_lost"
    assert not loaded.runtime_data.device.settings.bridge_colors
    answer = await ask("programs/start", program_id=program_id)
    assert answer["error"]["translation_key"] == "not_connected"


async def test_unexpected_error(
    loaded: MockConfigEntry, ask: Ask, caplog: pytest.LogCaptureFixture
) -> None:
    """A bug ends the program, not more."""
    program_id = await save(ask, row(SEND))
    with patch.object(
        loaded.runtime_data.device, "send", side_effect=RuntimeError("bug")
    ):
        await ask("programs/start", program_id=program_id)
        await wait_for(lambda: running(loaded) is None)
    assert "Unexpected error in a program" in caplog.text


@pytest.mark.parametrize("how", ["switch", "disable", "unload", "stop"])
async def test_ends_before_the_connection(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    client: MockHAClientWebSocket,
    ask: Ask,
    how: str,
) -> None:
    """Whatever closes the connection, the elements are unlocked before."""
    program_id = await save(ask, row(WAIT, repeat=True), exclusive=True)
    await ask("programs/start", program_id=program_id)
    await wait_for(lambda: len(connect.link.sent) == 9)
    device = loaded.runtime_data.device
    if how == "switch":
        await loaded.runtime_data.async_set_enabled(False)
    elif how == "disable":
        registry = dr.async_get(hass)
        (entry,) = dr.async_entries_for_config_entry(registry, loaded.entry_id)
        registry.async_update_device(entry.id, disabled_by=dr.DeviceEntryDisabler.USER)
    elif how == "unload":
        await hass.config_entries.async_unload(loaded.entry_id)
    else:
        await client.close()
        hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await wait_for(lambda: not connect.link.connected)
    assert connect.link.sent[-9:] == UNLOCK * 3
    assert not device.settings.bridge_colors
    assert not device.settings.unlock_colors


async def test_crash(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """After a crash only the elements the program locked are unlocked."""
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {
            "connection_enabled": True,
            "bridge_colors": ["red", "green", "blue"],
            "unlock_colors": ["red", "green", "blue"],
        },
    }
    hass_storage[f"{DOMAIN}.{entry.entry_id}.programs"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}.programs",
        "data": {"programs": [data(), {"id": "2"}], "borrowed": ["red", "blue"]},
    }
    connect.advertise()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: len(connect.link.sent) == 9)
    assert connect.link.sent == [UNLOCK[0], UNLOCK[2]] * 3 + [LOCK[1]] * 3
    assert entry.runtime_data.device.settings.bridge_colors == {Color.GREEN}
    # A program that cannot be read does not take the others with it.
    assert "A stored program cannot be used: name is missing" in caplog.text
    events: list[dict[str, Any]] = []
    entry.runtime_data.programs.async_subscribe(events.append)
    assert events[-1]["programs"] == [data()]
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}.programs"]["data"]
    assert stored["borrowed"] == []


async def test_state_cannot_be_saved(
    loaded: MockConfigEntry, ask: Ask, caplog: pytest.LogCaptureFixture
) -> None:
    """A full disk does not keep a program from running or from unlocking."""
    program_id = await save(ask, row(WAIT), exclusive=True)
    with patch(
        "homeassistant.helpers.storage.Store.async_save", side_effect=WriteError("full")
    ):
        await ask("programs/start", program_id=program_id)
        assert running(loaded) == program_id
        await ask("programs/stop")
    assert "Could not save the state of the program" in caplog.text
    assert not loaded.runtime_data.device.settings.bridge_colors


async def test_locking_fails(
    connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """The program runs anyway, the device tries to lock again."""
    program_id = await save(ask, row(WAIT), exclusive=True)
    connect.link.fail_write = True
    await ask("programs/start", program_id=program_id)
    assert running(loaded) == program_id
    connect.link.fail_write = False


async def test_reload_tells_the_page(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """The page has to look for the Connect again."""
    events: list[dict[str, Any]] = []
    unsubscribe = loaded.runtime_data.programs.async_subscribe(events.append)
    await hass.config_entries.async_unload(loaded.entry_id)
    assert events[-1] == {"type": "closed"}
    unsubscribe()
    unsubscribe()


async def test_removed(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ask: Ask,
    hass_storage: dict[str, Any],
) -> None:
    """The programs go with the Connect."""
    program_id = await save(ask, STOPWATCH)
    await measure(loaded, program_id, 1)
    # Unloading saves the times.
    await hass.config_entries.async_unload(loaded.entry_id)
    keys = {f"{DOMAIN}.{loaded.entry_id}.{name}" for name in ("programs", "times")}
    assert keys <= hass_storage.keys()
    await hass.config_entries.async_remove(loaded.entry_id)
    assert keys.isdisjoint(hass_storage)


async def test_connects(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    client: MockHAClientWebSocket,
) -> None:
    """The page follows which Connects there are, and what each of them does."""
    await client.send_json_auto_id({"type": f"{DOMAIN}/connects/subscribe"})
    assert (await client.receive_json())["success"]

    async def reported() -> list[dict[str, Any]]:
        return (await client.receive_json())["event"]["connects"]

    registry = dr.async_get(hass)
    (device,) = dr.async_entries_for_config_entry(registry, loaded.entry_id)
    expected = {
        "entry_id": loaded.entry_id,
        "device_id": device.id,
        "name": TITLE,
        "connected": True,
        "enabled": True,
        "running": None,
    }
    assert await reported() == [expected]
    registry.async_update_device(device.id, name_by_user="Attic")
    expected["name"] = "Attic"
    assert await reported() == [expected]

    programs = loaded.runtime_data.programs
    program = {**data(row(WAIT), name="Lap"), "id": None}
    program_id = (await programs.async_save(program)).id
    await programs.async_start(program_id, Context())
    assert await reported() == [{**expected, "running": "Lap"}]
    await programs.async_stop()
    assert await reported() == [expected]

    connect.on = False
    connect.link.drop()
    assert await reported() == [{**expected, "connected": False}]
    await loaded.runtime_data.async_set_enabled(False)
    expected |= {"connected": False, "enabled": False}
    assert await reported() == [expected]

    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert await reported() == []
    assert await hass.config_entries.async_setup(loaded.entry_id)
    assert await reported() == [expected]


async def test_two_connects(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry, ask: Ask
) -> None:
    """Each Connect has its own programs and runs one of them."""
    connect.advertise(OTHER_ADDRESS)
    other = MockConfigEntry(
        domain=DOMAIN, unique_id=OTHER_ADDRESS, data={CONF_ADDRESS: OTHER_ADDRESS}
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await wait_for(lambda: other.runtime_data.device.state.connected)
    first = await save(ask, row(WAIT), name="Lap")
    second = await other.runtime_data.programs.async_save(
        {**data(row(WAIT), name="Lap"), "id": None}
    )
    assert second.name == "Lap"
    await call(hass, loaded, "start_program", program="Lap")
    await call(hass, other, "start_program", program="Lap")
    assert (running(loaded), running(other)) == (first, second.id)
    answer = await ask("programs/start", program_id=second.id)
    assert answer["error"]["translation_key"] == "unknown_program"
    await call(hass, other, "stop_program")
    assert (running(loaded), running(other)) == (first, None)
    assert await hass.config_entries.async_unload(other.entry_id)


@pytest.fixture
def modules(hass: HomeAssistant) -> UrlManager:
    """Pretend that the frontend is there. Returns what browsers load with it."""
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *_: None, [])
    return hass.data[DATA_EXTRA_MODULE_URL]


@pytest.mark.usefixtures("modules")
async def test_panel(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    hass_client_no_auth: ClientSessionGenerator,
) -> None:
    """The page comes with the first Connect and goes with the last."""
    hass.config.language = "de"
    other = MockConfigEntry(
        domain=DOMAIN, unique_id=OTHER_ADDRESS, data={CONF_ADDRESS: OTHER_ADDRESS}
    )
    assert not async_panel_exists(hass, panel.PANEL_URL)
    assert await hass.config_entries.async_setup(entry.entry_id)
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    (shown,) = [
        p for url, p in hass.data["frontend_panels"].items() if url == panel.PANEL_URL
    ]
    assert shown.sidebar_title == "Marble Run"
    assert not shown.require_admin

    http = await hass_client_no_auth()
    script = await http.get(shown.config["_panel_custom"]["module_url"])
    assert script.status == 200
    text = await script.text()
    assert f'customElements.define("{panel.ELEMENT}"' in text

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert async_panel_exists(hass, panel.PANEL_URL)
    await hass.config_entries.async_set_disabled_by(
        other.entry_id, ConfigEntryDisabler.USER
    )
    assert not async_panel_exists(hass, panel.PANEL_URL)


@pytest.mark.parametrize(
    ("state", "icons"),
    [
        (CoreState.not_running, panel.OWN_ICONS),
        # Open browsers do not know the own ones yet.
        (CoreState.running, panel.COMMON_ICONS),
    ],
)
async def test_sidebar_icon(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    modules: UrlManager,
    hass_client_no_auth: ClientSessionGenerator,
    state: CoreState,
    icons: dict[bool, str],
) -> None:
    """The sidebar shows whether a program runs, on whichever Connect."""
    hass.set_state(state)
    other = MockConfigEntry(
        domain=DOMAIN, unique_id=OTHER_ADDRESS, data={CONF_ADDRESS: OTHER_ADDRESS}
    )
    other.add_to_hass(hass)
    connect.advertise()
    connect.advertise(OTHER_ADDRESS)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    for one in (entry, other):
        await wait_for(lambda one=one: one.runtime_data.device.state.connected)
    updates = async_capture_events(hass, EVENT_PANELS_UPDATED)

    def shown() -> str | None:
        return hass.data[DATA_PANELS][panel.PANEL_URL].sidebar_icon

    before = hass.data[DATA_PANELS][panel.PANEL_URL].to_response()
    assert shown() == icons[False]
    first, second = entry.runtime_data.programs, other.runtime_data.programs
    ids = [
        (await programs.async_save({**data(row(WAIT)), "id": None})).id
        for programs in (first, first, second)
    ]
    await first.async_start(ids[0], Context())
    assert shown() == icons[True]
    await second.async_start(ids[2], Context())
    # Another program takes over, and one of two ends: something still runs.
    await first.async_start(ids[1], Context())
    await first.async_stop()
    await hass.async_block_till_done()
    assert shown() == icons[True]
    assert len(updates) == 1
    assert await hass.config_entries.async_unload(other.entry_id)
    await hass.async_block_till_done()
    assert len(updates) == 2
    # Nothing but the icon has changed on the way.
    assert hass.data[DATA_PANELS][panel.PANEL_URL].to_response() == before

    (url,) = modules.urls
    script = await (await (await hass_client_no_auth()).get(url)).text()
    assert f"window.customIcons.{DOMAIN} =" in script
    for icon in panel.OWN_ICONS.values():
        assert f"  {icon.removeprefix(f'{DOMAIN}:')}: `" in script
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_icons_go_with_the_last_connect(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    modules: UrlManager,
) -> None:
    """Browsers load the file with the icons only while there is a Connect."""
    hass.set_state(CoreState.not_running)
    other = MockConfigEntry(
        domain=DOMAIN, unique_id=OTHER_ADDRESS, data={CONF_ADDRESS: OTHER_ADDRESS}
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    (url,) = modules.urls

    def icon() -> str | None:
        return hass.data[DATA_PANELS][panel.PANEL_URL].sidebar_icon

    assert icon() == panel.OWN_ICONS[False]
    hass.set_state(CoreState.running)
    await hass.config_entries.async_remove(other.entry_id)
    assert modules.urls == {url}

    # A reload must not leave a gap, nor change the icon.
    changes: list[str] = []
    modules._on_change = lambda change, _: changes.append(change)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert (changes, icon()) == ([], panel.OWN_ICONS[False])

    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    assert not modules.urls
    # Browsers that were opened meanwhile do not know the own icons.
    await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    assert modules.urls == {url}
    assert icon() == panel.COMMON_ICONS[False]

    await hass.config_entries.async_remove(entry.entry_id)
    assert not modules.urls
    assert changes == ["removed", "added", "removed"]


@pytest.mark.usefixtures("modules")
async def test_hidden_page(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    ask: Ask,
    client: MockHAClientWebSocket,
) -> None:
    """The page shows the Connects that want it, and goes with the last of them."""
    connect.advertise(OTHER_ADDRESS)
    other = MockConfigEntry(
        domain=DOMAIN,
        unique_id=OTHER_ADDRESS,
        data={CONF_ADDRESS: OTHER_ADDRESS},
        options={CONF_SHOW_PAGE: False},
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await wait_for(lambda: other.runtime_data.device.state.connected)

    async def show(entry: MockConfigEntry, wanted: bool) -> None:
        hass.config_entries.async_update_entry(entry, options={CONF_SHOW_PAGE: wanted})
        await hass.async_block_till_done()

    def icon() -> str | None:
        return hass.data[DATA_PANELS][panel.PANEL_URL].sidebar_icon

    stopped, runs = panel.COMMON_ICONS[False], panel.COMMON_ICONS[True]
    assert icon() == stopped
    program_id = await save(ask, row(WAIT), name="Lap")
    hidden = (
        await other.runtime_data.programs.async_save(
            {**data(row(WAIT), name="Other"), "id": None}
        )
    ).id
    await client.send_json_auto_id({"type": f"{DOMAIN}/connects/subscribe"})
    assert (await client.receive_json())["success"]

    async def reported() -> list[str]:
        connects = (await client.receive_json())["event"]["connects"]
        return [one["entry_id"] for one in connects]

    assert await reported() == [loaded.entry_id]

    # Actions start its programs as before, and the sidebar does not tell.
    await call(hass, other, "start_program", program="Other")
    assert running(other) == hidden
    assert icon() == stopped
    await show(other, True)
    assert icon() == runs
    assert set(await reported()) == {loaded.entry_id, other.entry_id}

    await show(other, False)
    assert icon() == stopped
    assert await reported() == [loaded.entry_id]
    await call(hass, loaded, "start_program", program="Lap")
    assert await reported() == [loaded.entry_id]
    await show(loaded, False)
    assert await reported() == []
    assert not async_panel_exists(hass, panel.PANEL_URL)
    # Nothing was stopped.
    assert (running(loaded), running(other)) == (program_id, hidden)
    assert connect.connected

    # It comes back with what is going on.
    await show(loaded, True)
    assert icon() == runs
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert not async_panel_exists(hass, panel.PANEL_URL)


@pytest.mark.usefixtures("modules")
async def test_page_that_stays_hidden(
    hass: HomeAssistant, connect: FakeConnect, entry: MockConfigEntry
) -> None:
    """After a restart the page is still hidden."""
    hass.config_entries.async_update_entry(entry, options={CONF_SHOW_PAGE: False})
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert not async_panel_exists(hass, panel.PANEL_URL)


async def test_without_frontend(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Without the frontend everything else still works."""
    assert not async_panel_exists(hass, panel.PANEL_URL)
    assert loaded.state is ConfigEntryState.LOADED


# Stopwatches


async def test_times(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ask: Ask,
    freezer: FrozenDateTimeFactory,
    hass_storage: dict[str, Any],
) -> None:
    """Every time is kept, shown and saved, but not every time at once."""
    sensor = entity_id(hass, "sensor", "stopwatch")
    assert hass.states.get(sensor).state == STATE_UNKNOWN
    program_id = await save(ask, row(SOUND), STOPWATCH, name="Laps")
    events: list[dict[str, Any]] = []
    loaded.runtime_data.programs.async_subscribe(events.append)
    await measure(loaded, program_id, 4.04, 3.96, 5)

    expected = {
        "start": LAP,
        "stop": LAP,
        "times": {"count": 3, "total": 13.0, "best": 4.0, "latest": [5.0, 4.0, 4.0]},
    }
    assert [e for e in events if e["type"] == "times"][-1]["times"] == {
        program_id: [expected]
    }
    assert events_now(loaded, "times")["times"] == {program_id: [expected]}
    clocks = events_now(loaded, "state")["clocks"]
    assert clocks[0] is None and clocks[1] is not None
    state = hass.states.get(sensor)
    assert state.state == "5.0"
    assert {
        key: state.attributes[key]
        for key in ("program", "row", "record", "best", "count")
    } == {"program": "Laps", "row": 2, "record": False, "best": 4.0, "count": 3}

    key = f"{DOMAIN}.{loaded.entry_id}.times"
    assert key not in hass_storage
    for _ in range(2):
        # More marbles do not put it off.
        freezer.tick(TIMES_SAVE_DELAY / 2 + 1)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        await measure(loaded, program_id, 6)
    assert hass_storage[key]["data"][program_id][0]["times"]["count"] == 4


async def test_times_survive(
    hass: HomeAssistant, loaded: MockConfigEntry, ask: Ask
) -> None:
    """A record still stands after a restart, the clock begins anew."""
    program_id = await save(ask, STOPWATCH)
    await measure(loaded, program_id, 2, 3)
    before = events_now(loaded, "times")
    assert await hass.config_entries.async_reload(loaded.entry_id)
    await wait_for(lambda: loaded.runtime_data.device.state.connected)
    assert events_now(loaded, "times") == before
    assert events_now(loaded, "state")["clocks"] == []
    await measure(loaded, program_id, 2.5)
    measurement = loaded.runtime_data.programs.measurement
    assert not measurement.record
    assert (measurement.best, measurement.count) == (2.0, 3)


async def test_times_cannot_be_saved(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    ask: Ask,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A full disk does not keep the Connect from being unloaded."""
    await measure(loaded, await save(ask, STOPWATCH), 2)
    with patch(f"{PACKAGE}.store.Store.async_save", side_effect=WriteError):
        assert await hass.config_entries.async_unload(loaded.entry_id)
    assert "Could not save the times" in caplog.text


async def test_unknown_stored_times(
    hass: HomeAssistant,
    connect: FakeConnect,
    entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Times of something that no longer exists are left out."""
    times = {"count": 1, "total": 2.0, "best": 2.0, "latest": [2.0]}
    moon = {"source": "moon", "color": "red"}
    key = f"{DOMAIN}.{entry.entry_id}.times"
    hass_storage[key] = {
        "version": 1,
        "key": key,
        "data": {
            "1": [
                {"start": moon, "stop": LAP, "times": times},
                {"start": LAP, "stop": LAP, "times": times},
            ]
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert events_now(entry, "times")["times"] == {
        "1": [{"start": LAP, "stop": LAP, "times": times}]
    }
    assert "Stored times cannot be used" in caplog.text
    await hass.config_entries.async_unload(entry.entry_id)


async def test_clear_times(loaded: MockConfigEntry, ask: Ask) -> None:
    """Times can be cleared for one stopwatch, and go with their program."""
    other = {"source": "trigger", "color": "any"}
    program_id = await save(ask, STOPWATCH, row(start=other, stop=other))
    await measure(loaded, program_id, 2)
    known = events_now(loaded, "times")["times"]
    assert [entry["start"] for entry in known[program_id]] == [LAP, other]

    values = {"program_id": program_id, "stopwatch": {"start": LAP, "stop": LAP}}
    assert (await ask("programs/clear_times", **values))["success"]
    known = events_now(loaded, "times")["times"]
    assert [entry["start"] for entry in known[program_id]] == [other]
    # It goes on, and the next time is a record again.
    await measure(loaded, program_id, 9)
    known = events_now(loaded, "times")["times"]
    assert [entry["times"]["best"] for entry in known[program_id]] == [9.0, 2.0]

    for wrong, key in (
        ({"program_id": "?"}, "unknown_program"),
        ({"stopwatch": {"start": LAP}}, "invalid_program"),
    ):
        answer = await ask("programs/clear_times", **{**values, **wrong})
        assert answer["error"]["translation_key"] == key
    assert (await ask("programs/delete", program_id=program_id))["success"]
    assert events_now(loaded, "times")["times"] == {}


async def test_many_stopwatches(loaded: MockConfigEntry, ask: Ask) -> None:
    """Whoever tries out everything leaves only the latest behind."""
    program_id = await save(ask, STOPWATCH)
    times = loaded.runtime_data.programs._times
    stopwatches = [
        Stopwatch(Match(source, None), Match(end, color))
        for source in SOURCES
        for end in ("trigger", "finish")
        for color in Color
    ][: MAX_STOPWATCHES + 1]
    for stopwatch in (*stopwatches[:-1], stopwatches[0], stopwatches[-1]):
        times.async_add(program_id, stopwatch, 1)
    kept = [
        Stopwatch.from_dict(stored) for stored in times.as_dict(program_id)[program_id]
    ]
    assert kept == [*stopwatches[2:-1], stopwatches[0], stopwatches[-1]]
