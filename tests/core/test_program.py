"""Tests for programs and how they run, without Home Assistant."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from time import monotonic
from typing import Any

import pytest

from custom_components.marble_run.core import program as program_module
from custom_components.marble_run.core.link import LinkError
from custom_components.marble_run.core.program import (
    MAX_BLOCKS,
    MAX_ROWS,
    MAX_SPEAKERS,
    MAX_TIME,
    MAX_WAITING_SIGNALS,
    MIN_ACT_TIME,
    Act,
    Change,
    Match,
    Position,
    Program,
    ProgramError,
    ProgramRunner,
    Sound,
    Stopwatch,
    source_of,
)
from custom_components.marble_run.core.protocol import (
    Color,
    Signal,
    Status,
    Stone,
    Target,
)
from custom_components.marble_run.core.times import MAX_LATEST, Times

SEND = {"type": "send", "target": "starter", "color": "red"}
SEND_BLUE = {"type": "send", "target": "switch", "color": "blue"}
WAIT = {"type": "wait", "source": "trigger", "color": "red", "count": 1}
PAUSE = {"type": "pause", "seconds": 0.5}
SOUND = {"type": "sound", "sound": "bell"}
LOUD = {**SOUND, "speakers": ["kitchen"], "page": False}
EVERYWHERE = {**SOUND, "speakers": ["kitchen", "attic"]}
QUIET = {**LOUD, "volume": 20}
BELL = Sound("bell")
ACT = {"type": "act", "thing": "lamp", "deed": "on"}
TINT = {"type": "act", "thing": "lamp", "deed": "color", "tint": "pink"}
DIM = {**ACT, "brightness": 30}
OPENS = {"thing": "door", "change": "on"}
WAIT_DOOR = {"type": "wait", **OPENS, "count": 1}
FROM = {"source": "starter", "color": "any"}
TO = {"source": "finish", "color": "red"}
TAP = {"tap": True}
STARTER_RED = (Target.STARTER, Color.RED)
SWITCH_BLUE = (Target.SWITCH, Color.BLUE)


def row(*blocks: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return a row that runs once."""
    return {"start": None, "repeat": False, "blocks": list(blocks), **changes}


def data(*rows: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return a program as the page sends it."""
    return {
        "id": "1",
        "name": "Test",
        "icon": "star",
        "exclusive": False,
        "rows": list(rows),
        **changes,
    }


def signal(
    stone: int = Stone.TRIGGER, color: Color = Color.RED, status: int = Target.ALL
) -> Signal:
    """Return a signal of an element."""
    return Signal(stone, status, color, b"")


class Run:
    """A running program that writes down what it does."""

    def __init__(self, *rows: dict[str, Any], tapped: int | None = None) -> None:
        """Start it, or only the row that was tapped."""
        self.log: list[Any] = []
        self.times: list[float] = []
        self.best = Times()
        self.on_send: Callable[[], None] = lambda: None
        self.runner = ProgramRunner(
            Program.from_dict(data(*rows)),
            send=self._send,
            play=self.log.append,
            act=self._act,
            progress=lambda: None,
            measured=self._measured,
            only_tapped=tapped is not None,
        )
        if tapped is not None:
            assert self.runner.tap(tapped)
        self.task = asyncio.create_task(self.runner.run())

    async def _send(self, target: Target, color: Color) -> None:
        self.log.append((target, color))
        self.on_send()

    async def _act(self, act: Act) -> None:
        self.log.append((act.thing, act.deed))

    def _measured(self, stopwatch: Stopwatch, seconds: float) -> bool:
        self.times.append(seconds)
        return self.best.add(seconds)

    async def receive(self, *signals: Signal | Change) -> None:
        """Receive signals, all at once."""
        for received in signals:
            self.runner.receive(received)
        await self.settle()

    async def tap(self, *rows: int) -> None:
        """Tap rows, all at once."""
        for index in rows:
            assert self.runner.tap(index)
        await self.settle()

    async def settle(self) -> None:
        """Let the program do what it can do without waiting."""
        for _ in range(20):
            await asyncio.sleep(0)

    async def stop(self) -> None:
        """Stop it."""
        self.task.cancel()
        with suppress(asyncio.CancelledError):
            await self.task


@pytest.fixture(autouse=True)
def _fast(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shorten what is only there for real elements."""
    monkeypatch.setattr(program_module, "MIN_LOOP_TIME", 0.01)
    monkeypatch.setattr(program_module, "MIN_PAUSE", 0.01)


def test_storage() -> None:
    """A program survives being stored."""
    stored = data(
        row(SEND, WAIT, PAUSE, SOUND, LOUD, QUIET, EVERYWHERE, repeat=True),
        row(SEND, start={"source": "gold", "color": "any"}),
        row(ACT, TINT, WAIT_DOOR, {**ACT, "thing": None}, start=OPENS),
        row(DIM, {**DIM, "deed": "toggle"}, {**TINT, "brightness": 1}),
        row({**WAIT_DOOR, "change": "changed"}),
        exclusive=True,
    )
    assert Program.from_dict(stored).as_dict() == stored


@pytest.mark.parametrize(
    "wrong",
    [
        None,
        {},
        data(id=""),
        data(id=5),
        data(name="  "),
        data(name="x" * 41),
        data(icon="house"),
        data(rows=None),
        data(*[row()] * (MAX_ROWS + 1)),
        data("row"),
        data(row(*[SEND] * (MAX_BLOCKS + 1))),
        data(row({})),
        data(row({"type": "explode"})),
        data(row({**SEND, "color": "any"})),
        data(row({**SEND, "target": "trigger"})),
        data(row({**SEND, "target": ["starter"]})),
        data(row({**WAIT, "count": 0})),
        data(row({**WAIT, "count": 21})),
        data(row({**WAIT, "count": 1.5})),
        data(row({**WAIT, "count": True})),
        data(row({**WAIT, "count": "2"})),
        data(row({**PAUSE, "seconds": 0})),
        data(row({**PAUSE, "seconds": float("nan")})),
        data(row({**SOUND, "sound": "../bell"})),
        data(row({**SOUND, "speaker": ""})),
        data(row({**SOUND, "speaker": ["kitchen"]})),
        data(row({**SOUND, "speakers": "kitchen"})),
        data(row({**SOUND, "speakers": [""]})),
        data(row({**SOUND, "speakers": [["kitchen"]]})),
        data(row({**SOUND, "speakers": ["kitchen"] * (MAX_SPEAKERS + 1)})),
        data(row({**SOUND, "volume": 0})),
        data(row({**SOUND, "volume": 101})),
        data(row({**SOUND, "volume": 0.5})),
        data(row({**SOUND, "volume": "50"})),
        data(row(start={"source": "switch", "color": "red"})),
        data(row(start="now")),
        data(row({**ACT, "thing": ""})),
        data(row({**ACT, "thing": 5})),
        data(row({**ACT, "thing": "x" * 256})),
        data(row({**ACT, "deed": "explode"})),
        data(row({**TINT, "tint": "#ff0000"})),
        data(row({"type": "act", "thing": "lamp", "deed": "color"})),
        data(row({**DIM, "brightness": 0})),
        data(row({**DIM, "brightness": 101})),
        data(row({**TINT, "brightness": "30"})),
        data(row({**WAIT_DOOR, "change": "open"})),
        data(row(start={"thing": "door"})),
    ],
)
def test_invalid(wrong: Any) -> None:
    """Whatever the page sends, only valid programs are accepted."""
    with pytest.raises(ProgramError):
        Program.from_dict(wrong)


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        # From before there could be several.
        ({**SOUND, "speaker": "kitchen"}, LOUD),
        ({**SOUND, "speaker": None}, SOUND),
        ({**EVERYWHERE, "speakers": ["kitchen", "attic", "kitchen"]}, EVERYWHERE),
        ({**EVERYWHERE, "page": True}, EVERYWHERE),
        # Somebody has to play it.
        ({**LOUD, "speakers": []}, SOUND),
        ({**SOUND, "page": False}, SOUND),
    ],
)
def test_who_plays_a_sound(block: dict[str, Any], expected: dict[str, Any]) -> None:
    """A sound comes from the page, from speakers, or from both."""
    stored = Program.from_dict(data(row(block))).as_dict()
    assert stored["rows"][0]["blocks"] == [expected]


def test_dark_lamp_has_no_brightness() -> None:
    """Only what may turn a lamp on keeps how bright it gets."""
    stored = Program.from_dict(data(row({**DIM, "deed": "off"}))).as_dict()
    assert stored["rows"][0]["blocks"] == [{**ACT, "deed": "off"}]


@pytest.mark.parametrize(
    ("source", "color", "received", "expected"),
    [
        ("trigger", Color.RED, signal(), True),
        ("trigger", Color.RED, signal(color=Color.BLUE), False),
        ("trigger", None, signal(color=Color.BLUE), True),
        ("trigger", Color.RED, signal(Stone.FINISH), False),
        ("any", Color.RED, signal(Stone.FINISH), True),
        ("any", None, signal(99), True),
        # A pressed starter also sends an ordinary signal, so this must not count.
        ("any", None, signal(Stone.STARTER, status=Status.STARTER_PRESSED), False),
        ("starter", None, signal(Stone.STARTER, status=Status.STARTER_PRESSED), False),
        (
            "starter_pressed",
            None,
            signal(Stone.STARTER, status=Status.STARTER_PRESSED),
            True,
        ),
        ("gold", None, signal(Stone.COLOR_SENSOR, status=Status.GOLD), True),
        ("gold", None, signal(Stone.COLOR_SENSOR, status=Status.SILVER), False),
        ("gold", None, signal(Stone.COLOR_SENSOR), False),
        # A status nobody knows still has a colour.
        ("color_sensor", Color.RED, signal(Stone.COLOR_SENSOR, status=222), True),
        ("cannon", None, signal(Stone.CANNON, status=Target.CANNON_LOW_SHOT), True),
    ],
)
def test_match(
    source: str, color: Color | None, received: Signal, expected: bool
) -> None:
    """A row only listens to what it waits for."""
    assert Match(source, color).matches(received) is expected


@pytest.mark.parametrize(
    ("received", "expected"),
    [
        (signal(Stone.CANNON), "cannon"),
        (signal(Stone.CANNON, status=Target.CANNON_LOW_SHOT), "cannon"),
        (signal(Stone.STARTER, status=Status.STARTER_PRESSED), "starter_pressed"),
        (signal(Stone.COLOR_SENSOR, status=Status.SILVER), "silver"),
        (signal(Stone.COLOR_SENSOR, status=Status.GOLD), "gold"),
        # A status that belongs to another element says nothing.
        (signal(Stone.TRIGGER, status=Status.GOLD), "trigger"),
        (signal(99), "unknown"),
    ],
)
def test_source_of(received: Signal, expected: str) -> None:
    """A signal is named after what a row would wait for."""
    assert source_of(received) == expected


@pytest.mark.parametrize("source", ["silver", "gold"])
def test_marble_has_no_color(source: str) -> None:
    """Whatever colour was chosen once for a silver or gold marble is forgotten."""
    stored = Program.from_dict(
        data(row(SEND, start={"source": source, "color": "blue"}))
    )
    assert stored.as_dict()["rows"][0]["start"] == {"source": source, "color": "any"}
    status = Status[source.upper()]
    assert Match(source, None).matches(Signal(Stone.COLOR_SENSOR, status, None, b""))
    assert not Match("any", None).matches(Signal(Stone.COLOR_SENSOR, status, None, b""))


def test_things() -> None:
    """Whoever runs a program learns what it needs at home."""
    program = Program.from_dict(
        data(
            row(ACT, SEND, WAIT, LOUD, SOUND, EVERYWHERE),
            row(ACT, TINT, WAIT_DOOR),
            row(start=OPENS),
        )
    )
    assert program.acts == {Act("lamp", "on", None), Act("lamp", "color", "pink")}
    assert program.changes == {Change("door", "on")}
    assert program.speakers == {"kitchen", "attic"}


async def test_home() -> None:
    """Things at home are switched and waited for like elements."""
    run = Run(row(WAIT_DOOR, ACT), row(WAIT, SOUND, LOUD), row(SEND, start=OPENS))
    await run.receive(Change("door", "off"), Change("window", "on"))
    assert not run.log
    await run.receive(Change("door", "on"))
    assert sorted(map(str, run.log)) == sorted(
        map(str, [("lamp", "on"), (Target.STARTER, Color.RED)])
    )
    await run.receive(signal())
    assert run.log[-2:] == [BELL, Sound("bell", ("kitchen",), page=False)]
    await run.stop()


async def test_any_change() -> None:
    """A row can wait until a thing changes, whatever to."""
    changes = {**WAIT_DOOR, "change": "changed", "count": 2}
    run = Run(row(changes, ACT))
    await run.receive(Change("window", "on"), signal(), Change("door", "off"))
    assert not run.log
    await run.receive(Change("door", "on"))
    assert run.log == [("lamp", "on")]
    await run.stop()


async def test_no_flicker(monkeypatch: pytest.MonkeyPatch) -> None:
    """However many rows switch a lamp, it changes at most five times a second."""
    assert (
        MIN_ACT_TIME >= 1 / 6
    )  # Two changes are a flash, three a second are too many.
    monkeypatch.setattr(program_module, "MIN_ACT_TIME", 0.03)
    began = asyncio.get_running_loop().time()
    run = Run(*[row(ACT, ACT)] * 2, row({**ACT, "thing": "plug"}))
    await run.settle()
    assert run.log == [("lamp", "on"), ("plug", "on")]
    await run.task
    assert len(run.log) == 5
    assert asyncio.get_running_loop().time() - began >= 0.085


async def test_one_after_the_other() -> None:
    """Blocks run in order, and the program ends after the last one."""
    run = Run(row(SEND, WAIT, SOUND, SEND_BLUE))
    await run.settle()
    assert run.log == [(Target.STARTER, Color.RED)]
    assert run.runner.positions == [Position(1, 1)]
    await run.receive(signal(color=Color.GREEN), signal(Stone.FINISH))
    assert run.runner.positions == [Position(1, 1)]
    await run.receive(signal())
    assert run.log[1:] == [BELL, (Target.SWITCH, Color.BLUE)]
    await run.task
    assert run.runner.positions == [Position(None)]


async def test_count() -> None:
    """Signals that arrive at once all count, and the page sees how many are left."""
    run = Run(row({**WAIT, "count": 3}, SOUND, WAIT, SOUND))
    await run.receive(signal())
    assert run.runner.positions == [Position(0, 2)]
    await run.receive(signal(), signal(), signal())
    assert run.log == [BELL, BELL]


async def test_signal_while_sending() -> None:
    """A marble that is faster than the program is not lost."""
    run = Run(row(SEND, WAIT, SOUND))
    run.on_send = lambda: run.runner.receive(signal())
    await run.settle()
    assert run.log == [(Target.STARTER, Color.RED), BELL]


async def test_pause_does_not_listen() -> None:
    """What arrives during a pause does not count."""
    run = Run(row({**PAUSE, "seconds": 0.02}, WAIT, SOUND))
    await run.receive(signal())
    await asyncio.sleep(0.04)
    assert run.log == []
    await run.receive(signal())
    assert run.log == [BELL]


async def test_repeat() -> None:
    """A row starts again at the end."""
    run = Run(row(WAIT, SOUND, repeat=True))
    await run.receive(signal(), signal(), signal())
    assert run.log == [BELL] * 3
    assert run.runner.positions == [Position(0, 1)]
    await run.stop()


async def test_repeat_without_waiting() -> None:
    """A row that never waits is slowed down."""
    began = monotonic()
    run = Run(row(SEND, repeat=True))

    def possible() -> float:
        """Return how many rounds fit in, on a busy computer more than expected."""
        return 1 + (monotonic() - began) / program_module.MIN_LOOP_TIME

    await run.settle()
    assert 1 <= len(run.log) <= possible()
    await asyncio.sleep(0.05)
    assert 2 <= len(run.log) <= possible()
    await run.stop()


async def test_start_with_a_signal() -> None:
    """Such a row runs again and again, beside the others."""
    start = {"source": "finish", "color": "red"}
    run = Run(row(SEND), row(SOUND, start=start))
    await run.settle()
    assert run.log == [(Target.STARTER, Color.RED)]
    assert run.runner.positions == [Position(None), Position(-1, 1)]
    await run.receive(signal(Stone.FINISH), signal(), signal(Stone.FINISH))
    assert run.log[1:] == [BELL, BELL]
    assert not run.task.done()
    await run.stop()


async def test_pause() -> None:
    """A paused program begins nothing, and does not hear what happens."""
    start = {"source": "any", "color": "any"}
    run = Run(row({**PAUSE, "seconds": 0.01}, SEND), row(SOUND, start=start))
    run.runner.pause()
    await run.receive(signal())
    await asyncio.sleep(0.03)
    assert not run.log
    run.runner.resume()
    await asyncio.sleep(0.03)
    assert run.log == [(Target.STARTER, Color.RED)]
    await run.receive(signal())
    assert run.log[1:] == [BELL]
    await run.stop()


async def test_nothing_to_do() -> None:
    """Empty rows do not keep a program running."""
    run = Run(row(), row(repeat=True), row(start={"source": "any", "color": "any"}))
    await asyncio.wait_for(run.task, 1)


async def test_flood_of_signals() -> None:
    """Signals nobody looks at do not pile up without end."""
    run = Run(row({**PAUSE, "seconds": 0.02}, WAIT))
    await run.receive(*[signal()] * (MAX_WAITING_SIGNALS + 5))
    await run.stop()


async def test_error_ends_all_rows() -> None:
    """An error in one row does not leave the others behind."""
    run = Run(row(WAIT), row(SEND))

    def _fail() -> None:
        raise LinkError("gone")

    run.on_send = _fail
    with pytest.raises(LinkError, match="gone"):
        await run.task


# Rows that are tapped


def test_tap_storage() -> None:
    """A row that starts with a tap is stored as such."""
    stored = data(row(SOUND, start=TAP))
    assert Program.from_dict(stored).as_dict() == stored


@pytest.mark.parametrize("wrong", [{"tap": False}, {"tap": 1}, {"tap": None}])
def test_invalid_tap(wrong: dict[str, Any]) -> None:
    """There is only one kind of tap."""
    with pytest.raises(ProgramError):
        Program.from_dict(data(row(start=wrong)))


async def test_start_with_a_tap() -> None:
    """Such a row waits for a tap, again and again, and for nothing else."""
    run = Run(row(SOUND, start=TAP), row(SEND, start=TAP))
    await run.receive(signal())
    assert run.runner.positions == [Position(-1, 1)] * 2
    assert not run.log
    await run.tap(0)
    await run.tap(0)
    await run.tap(1)
    assert run.log == [BELL, BELL, STARTER_RED]
    assert not run.task.done()
    await run.stop()


async def test_tap_instead_of_the_signal() -> None:
    """A row that waits for a signal runs at once, and waits for it again."""
    run = Run(row(WAIT, SOUND, start=TO))
    await run.receive(signal())
    await run.tap(0)
    # What arrived before does not count, and the tap is not what the block waits for.
    assert run.runner.positions == [Position(0, 1)]
    await run.receive(signal())
    assert run.log == [BELL]
    assert run.runner.positions == [Position(-1, 1)]
    await run.receive(signal(Stone.FINISH), signal())
    assert run.log == [BELL, BELL]
    await run.stop()


async def test_tap_while_running() -> None:
    """Taps do not pile up."""
    run = Run(row(WAIT, SOUND, start=TAP), row(WAIT, SEND))
    await run.tap(0, 0, 1)
    await run.tap(0, 1)
    await run.receive(signal(), signal())
    assert sorted(run.log, key=str) == sorted([BELL, STARTER_RED], key=str)
    assert run.runner.positions == [Position(-1, 1), Position(None)]
    await run.stop()


async def test_tap_together_with_the_signal() -> None:
    """A tap only starts the row. It is never what a block waits for."""
    run = Run(row(WAIT, SOUND, start=TO))
    await run.settle()
    run.runner.receive(signal(Stone.FINISH))
    await run.tap(0)
    assert run.runner.positions == [Position(0, 1)]
    assert not run.log
    await run.stop()


async def test_tap_a_finished_row() -> None:
    """A row that started with the program runs once more."""
    run = Run(row(WAIT, SEND), row(SOUND, start=TAP))
    await run.receive(signal(), signal(), signal())
    assert run.runner.positions[0] == Position(None)
    await run.tap(0)
    # The marbles in between are gone.
    assert run.log == [STARTER_RED]
    await run.receive(signal())
    assert run.log == [STARTER_RED] * 2
    assert run.runner.positions[0] == Position(None)
    await run.stop()


async def test_tap_while_paused() -> None:
    """The row runs as soon as the program goes on."""
    run = Run(row(SOUND, start=TAP))
    await run.settle()
    run.runner.pause()
    await run.tap(0)
    await run.tap(0)
    assert not run.log
    run.runner.resume()
    await run.settle()
    assert run.log == [BELL]
    await run.stop()


@pytest.mark.parametrize(
    "changes", [{}, {"repeat": True}, {"start": TO}, {"start": TAP}]
)
async def test_only_tapped(changes: dict[str, Any]) -> None:
    """Without the program a row runs once, however it starts, and no other does."""
    run = Run(
        row(SEND), row(SOUND, **changes), row(SEND, start=FROM, stop=TO), tapped=1
    )
    assert run.runner.positions == [Position(-1), Position(0), Position(-1)]
    await asyncio.wait_for(run.task, 1)
    assert run.log == [BELL]
    assert run.runner.positions == [Position(-1), Position(None), Position(-1)]
    # Whoever wants more has to start it again.
    assert not run.runner.tap(1)


async def test_tap_another_row() -> None:
    """Rows can join in, and the program ends with the last of them."""
    run = Run(
        row(WAIT, SOUND),
        row(SEND, start=FROM),
        row(SEND, start=FROM, stop=TO),
        row(WAIT, SEND_BLUE),
        tapped=0,
    )
    # Nobody listens for a signal to start with, and nothing is measured.
    await run.receive(START, FINISH)
    await run.tap(1)
    await run.tap(1)
    await run.tap(2)
    assert run.log == [STARTER_RED] * 2
    assert run.runner.clocks == [None] * 4
    await run.tap(3)
    await run.receive(signal())
    await run.task
    assert run.log[2:] == [BELL, SWITCH_BLUE]
    assert not run.times


async def test_tap_nothing() -> None:
    """An empty row has nothing to do, and a stopwatch is not started by hand."""
    run = Run(row(), row(SOUND, start=FROM, stop=TO))
    await run.tap(0, 1)
    assert run.runner.positions == [Position(None), Position(-1, 1)]
    assert run.runner.clocks == [None, None]
    assert not run.log
    await run.stop()
    await asyncio.wait_for(Run(row(), row(SOUND), tapped=0).task, 1)
    # Nor does an empty row keep the program running after that.
    run = Run(row(start=TO), row(WAIT))
    await run.tap(0)
    await run.receive(signal())
    await asyncio.wait_for(run.task, 1)


# Stopwatches

START = signal(Stone.STARTER, Color.BLUE)
FINISH = signal(Stone.FINISH)
RECORD = {**SOUND, "sound": "fanfare", "record": True}
FANFARE = Sound("fanfare", record=True)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    """Return a function that lets time pass."""
    now = 1000.0
    monkeypatch.setattr(program_module, "monotonic", lambda: now)

    def _pass(seconds: float) -> None:
        nonlocal now
        now += seconds

    return _pass


def test_stopwatch_storage() -> None:
    """A stopwatch is stored with its end, and with what runs only after a record."""
    stored = data(row(SOUND, RECORD, start=FROM, stop=TO), row(SOUND))
    program = Program.from_dict(stored)
    assert program.as_dict() == stored
    stopwatch = program.rows[0].stopwatch
    assert stopwatch
    assert Stopwatch.from_dict(stopwatch.as_dict()) == stopwatch
    assert program.rows[1].stopwatch is None
    # In any other row there are no records.
    assert Program.from_dict(data(row(RECORD))).rows[0].blocks == (Sound("fanfare"),)


@pytest.mark.parametrize(
    "wrong",
    [
        row(stop=TO),
        row(start=TAP, stop=TO),
        row(start=FROM, stop=TAP),
        row(start=FROM, stop={"source": "moon", "color": "red"}),
    ],
)
def test_invalid_stopwatch(wrong: dict[str, Any]) -> None:
    """A stopwatch needs a start, and something that exists."""
    with pytest.raises(ProgramError):
        Program.from_dict(data(wrong))


async def test_stopwatch(clock: Callable[[float], None]) -> None:
    """It measures again and again, and knows a record."""
    run = Run(row(SEND, RECORD, start=FROM, stop=TO))
    await run.settle()
    assert run.runner.clocks == [None]
    assert run.runner.positions == [Position(-1, 1)]
    # Too early, and nothing that counts.
    await run.receive(FINISH, signal())
    await run.receive(START)
    clock(1.26)
    assert run.runner.clocks == [pytest.approx(1.26)]
    # The wrong colour.
    await run.receive(signal(Stone.FINISH, Color.GREEN))
    assert not run.times
    await run.receive(FINISH)
    assert run.times == [1.3]
    assert run.runner.clocks == [None]
    starter = (Target.STARTER, Color.RED)
    assert run.log == [starter, FANFARE]
    for seconds in (2, 1.3, 1.2):
        await run.receive(START)
        clock(seconds)
        await run.receive(FINISH)
    assert run.times == [1.3, 2.0, 1.3, 1.2]
    # As fast as before is no record.
    assert run.log[2:] == [starter, starter, starter, FANFARE]
    await run.stop()


async def test_stopwatch_without_blocks(clock: Callable[[float], None]) -> None:
    """It keeps the program running, even if nothing happens after the time."""
    run = Run(row(start=FROM, stop=TO), row(SOUND))
    for _ in range(2):
        await run.receive(START)
        clock(2)
        await run.receive(FINISH)
    assert run.times == [2.0, 2.0]
    assert not run.task.done()
    await run.stop()


async def test_laps(clock: Callable[[float], None]) -> None:
    """With the same signal at both ends every lap counts."""
    lap = {"source": "trigger", "color": "red"}
    run = Run(row(start=lap, stop=lap))
    await run.receive(signal())
    for seconds in (3, 4):
        clock(seconds)
        await run.receive(signal())
    assert run.times == [3.0, 4.0]
    # An echo neither ends the lap nor begins another one.
    clock(0.05)
    await run.receive(signal())
    clock(1.95)
    await run.receive(signal())
    assert run.times == [3.0, 4.0, 2.0]
    await run.stop()


async def test_second_start_counts(clock: Callable[[float], None]) -> None:
    """If a marble gets lost, the next one is measured."""
    run = Run(row(start=FROM, stop=TO))
    await run.receive(START)
    clock(30)
    await run.receive(START)
    clock(2)
    await run.receive(FINISH, FINISH)
    assert run.times == [2.0]
    await run.stop()


async def test_forgotten_stopwatch(clock: Callable[[float], None]) -> None:
    """What takes for ever is not a time."""
    run = Run(row(start=FROM, stop=TO))
    await run.receive(START)
    clock(MAX_TIME + 1)
    assert run.runner.clocks == [None]
    await run.receive(FINISH)
    assert not run.times
    await run.stop()


async def test_stopwatch_is_interrupted(clock: Callable[[float], None]) -> None:
    """Without a connection the end may have gone unnoticed."""
    run = Run(row(start=FROM, stop=TO))
    await run.receive(START)
    run.runner.pause()
    clock(1)
    await run.receive(FINISH)
    run.runner.resume()
    await run.receive(FINISH)
    assert not run.times
    await run.stop()


async def test_stopwatch_at_home(clock: Callable[[float], None]) -> None:
    """It can also measure how long a door is open."""
    run = Run(row(start=OPENS, stop={"thing": "door", "change": "off"}))
    assert run.runner.program.changes == {Change("door", "on"), Change("door", "off")}
    await run.receive(Change("door", "on"))
    clock(7)
    await run.receive(Change("door", "off"))
    assert run.times == [7.0]
    await run.stop()


async def test_same_stopwatch_twice(clock: Callable[[float], None]) -> None:
    """Two rows can do something with the same time, but it counts only once."""
    run = Run(row(SEND, start=FROM, stop=TO), row(RECORD, start=FROM, stop=TO))
    await run.receive(START)
    clock(2)
    assert run.runner.clocks == [2, 2]
    await run.receive(FINISH)
    assert run.times == [2.0]
    assert run.log == [(Target.STARTER, Color.RED), FANFARE]
    await run.stop()


async def test_measures_while_blocks_run(clock: Callable[[float], None]) -> None:
    """A slow row does not hold up the clock, and does not lose a record."""
    wait = {"type": "wait", "source": "trigger", "color": "any", "count": 1}
    run = Run(row(wait, RECORD, start=FROM, stop=TO))
    for seconds in (5, 4, 6):
        await run.receive(START)
        clock(seconds)
        await run.receive(FINISH)
    assert run.times == [5.0, 4.0, 6.0]
    assert not run.log
    # Once for the first time, and once for the two that came meanwhile.
    for expected in ([FANFARE], [FANFARE] * 2, [FANFARE] * 2):
        await run.receive(signal())
        assert run.log == expected
    await run.stop()


def test_times() -> None:
    """Only some of the times are kept, but the record is about all of them."""
    times = Times()
    assert times.add(1.5)
    assert not any(times.add(2.0 + i) for i in range(MAX_LATEST))
    assert times.latest == [11.0, 10.0, 9.0, 8.0, 7.0, 6.0, 5.0, 4.0, 3.0, 2.0]
    assert (times.count, times.best, times.total) == (11, 1.5, 66.5)
    assert Times(**times.as_dict()) == times
