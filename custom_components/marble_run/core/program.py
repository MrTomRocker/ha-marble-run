"""Programs: rows of blocks that send signals and wait for them.

Blocks can also switch things at home and wait for what happens there. In here such a
thing is only a name, whoever runs the program knows what is behind it.

All rows of a program run at the same time. A row starts with the program, or again
and again whenever a certain signal arrives or somebody taps it. A row can also be a
stopwatch: It measures the time from one signal to another, again and again, and runs
its blocks after that.

Every row except a stopwatch can be tapped, however it starts. Without the program only
the rows that are tapped run, each of them once.
"""

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from time import monotonic
from typing import Any, Self, override

from .protocol import MARBLES, Color, Signal, Status, Stone, Target

MAX_NAME_LENGTH = 40
MAX_ROWS = 6
MAX_BLOCKS = 40
MAX_COUNT = 20
MIN_PAUSE = 0.5
MAX_PAUSE = 60.0
MAX_THING_LENGTH = 255
MAX_SPEAKERS = 50
MAX_PERCENT = 100

# A row that repeats without ever waiting must not flood the radio channels.
MIN_LOOP_TIME = 0.5

# A lamp that a program switches as fast as it can must not flash more than three times
# a second, which is dangerous for some people.
MIN_ACT_TIME = 0.2

# In seconds. A stopwatch shows tenths, because Bluetooth delays every signal a little
# differently. Whatever ends sooner is an echo, and whatever takes longer was forgotten.
TIME_DIGITS = 1
MIN_TIME = 0.1
MAX_TIME = 3600.0

# Signals a row has not looked at yet. More than that is no marble run any more.
MAX_WAITING_SIGNALS = 64

ANY = "any"

# What a row can wait for: the kind of element, and the status of special signals.
# Without a status only ordinary signals count. Otherwise a pressed starter, which
# also sends an ordinary one, would count twice.
SOURCES: dict[str, tuple[Stone | None, Status | None]] = {
    ANY: (None, None),
    "trigger": (Stone.TRIGGER, None),
    "finish": (Stone.FINISH, None),
    "remote": (Stone.REMOTE, None),
    "starter": (Stone.STARTER, None),
    "starter_pressed": (Stone.STARTER, Status.STARTER_PRESSED),
    "color_sensor": (Stone.COLOR_SENSOR, None),
    "silver": (Stone.COLOR_SENSOR, Status.SILVER),
    "gold": (Stone.COLOR_SENSOR, Status.GOLD),
    "cannon": (Stone.CANNON, None),
}

# With their length in seconds.
SOUNDS = {
    "roll": 2.0,
    "clack": 1.8,
    "slide": 1.4,
    "whoosh": 1.0,
    "cannon": 2.0,
    "boing": 1.1,
    "bell": 2.2,
    "pling": 1.2,
    "whistle": 0.8,
    "laser": 0.9,
    "drum": 1.4,
    "drumroll": 2.8,
    "countdown": 2.3,
    "v8": 4.1,
    "race_car": 3.1,
    "race": 3.3,
    "gears": 3.8,
    "fanfare": 2.6,
    "applause": 2.7,
    "oops": 2.4,
}

ICONS = (
    "track",
    "loop",
    "jump",
    "spiral",
    "tower",
    "chain",
    "cannon",
    "volcano",
    "magnet",
    "stopwatch",
    "flag",
    "trophy",
    "disco",
    "rocket",
    "star",
    "crown",
    "robot",
    "ghost",
    "pirate",
    "unicorn",
    "cat",
    "dog",
    "rabbit",
    "heart",
)

# What can be done with a thing, and what can happen to it.
DEEDS = (
    "on",
    "off",
    "toggle",
    "color",
    "start",
    "open",
    "close",
    "stop",
    "press",
)
# The deeds after which a lamp may be on.
LIT = ("on", "toggle", "color")
# Stands for every other change.
CHANGED = "changed"
CHANGES = ("on", "off", CHANGED, "pressed")
TINTS = ("red", "orange", "yellow", "green", "blue", "purple", "pink", "white")

_COLORS = {color.key: color for color in Color}
_TARGETS = {target.key: target for target in Target}


def source_of(signal: Signal) -> str:
    """Return what a row would have to wait for to get this signal."""
    if signal.stone not in Stone:
        return "unknown"
    special: dict[tuple[int, int], str] = {
        (stone, status): key
        for key, (stone, status) in SOURCES.items()
        if stone is not None and status is not None
    }
    return special.get((signal.stone, signal.status), Stone(signal.stone).key)


class ProgramError(ValueError):
    """A program that cannot be used."""


def _choice[T](data: Mapping[str, Any], key: str, choices: Mapping[str, T]) -> T:
    value = data.get(key)
    if not isinstance(value, str) or value not in choices:
        raise ProgramError(f"{key} must be one of {', '.join(choices)}")
    return choices[value]


def _number(data: Mapping[str, Any], key: str, minimum: float, maximum: float) -> float:
    value = data.get(key)
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not minimum <= value <= maximum
    ):
        raise ProgramError(f"{key} must be a number from {minimum} to {maximum}")
    return value


def _whole(data: Mapping[str, Any], key: str, maximum: int) -> int:
    value = _number(data, key, 1, maximum)
    if value != int(value):
        raise ProgramError(f"{key} must be a whole number")
    return int(value)


def _percent(data: Mapping[str, Any], key: str) -> int | None:
    return None if data.get(key) is None else _whole(data, key, MAX_PERCENT)


def _list(data: Mapping[str, Any], key: str, maximum: int) -> list[Any]:
    value = data.get(key)
    if not isinstance(value, list) or len(value) > maximum:
        raise ProgramError(f"{key} must be a list of at most {maximum}")
    return value


def _mapping(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProgramError("Not an object")
    return value


def _one_of(data: Mapping[str, Any], key: str, choices: Iterable[str]) -> str:
    return _choice(data, key, {choice: choice for choice in choices})


def _name(value: Any) -> str:
    if not isinstance(value, str) or not 0 < len(value) <= MAX_THING_LENGTH:
        raise ProgramError("A thing must be a name")
    return value


def _thing(data: Mapping[str, Any]) -> str | None:
    thing = data.get("thing")
    return None if thing is None else _name(thing)


@dataclass(frozen=True, slots=True)
class Change:
    """Something that happens to a thing at home."""

    # None while nobody has chosen one, for example in a program from a file.
    thing: str | None
    change: str

    def matches(self, heard: Heard) -> bool:
        """Return whether this is what happened."""
        return (
            isinstance(heard, Change)
            and heard.thing == self.thing
            and self.change in (heard.change, CHANGED)
        )

    def as_dict(self) -> dict[str, Any]:
        """Return the change for storage."""
        return {"thing": self.thing, "change": self.change}


@dataclass(frozen=True, slots=True)
class Match:
    """Which signals count. No colour means every colour."""

    source: str
    color: Color | None

    def matches(self, signal: Heard) -> bool:
        """Return whether the signal is one of them."""
        stone, status = SOURCES[self.source]
        return (
            isinstance(signal, Signal)
            and (stone is None or signal.stone == stone)
            and (signal.ordinary if status is None else signal.status == status)
            and (self.color is None or signal.color == self.color)
        )

    def as_dict(self) -> dict[str, Any]:
        """Return the match for storage."""
        return {"source": self.source, "color": self.color.key if self.color else ANY}


def _match(data: Any) -> Match | Change:
    data = _mapping(data)
    if "thing" in data:
        return Change(_thing(data), _one_of(data, "change", CHANGES))
    source = _one_of(data, "source", tuple(SOURCES))
    color = _choice(data, "color", {**_COLORS, ANY: None})
    # A silver or gold marble has no colour to choose.
    return Match(source, None if SOURCES[source] in MARBLES else color)


@dataclass(frozen=True, slots=True)
class Tap:
    """Somebody taps a row."""

    def matches(self, heard: Heard) -> bool:
        """Return whether this is what happened."""
        return isinstance(heard, Tap)

    def as_dict(self) -> dict[str, Any]:
        """Return the tap for storage."""
        return {"tap": True}


type Heard = Signal | Change | Tap


def _start(data: Any) -> Match | Change | Tap:
    return Tap() if _mapping(data).get("tap") is True else _match(data)


@dataclass(frozen=True, slots=True)
class Stopwatch:
    """From what to what the time is measured."""

    start: Match | Change
    stop: Match | Change

    def as_dict(self) -> dict[str, Any]:
        """Return the stopwatch for storage and for the page."""
        return {"start": self.start.as_dict(), "stop": self.stop.as_dict()}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Create a stopwatch from storage or from the page. Raises ProgramError."""
        return cls(_match(data.get("start")), _match(data.get("stop")))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Block:
    """What all blocks have in common."""

    # Whether it runs only after a new record. For the rows that are a stopwatch.
    record: bool = False


@dataclass(frozen=True, slots=True)
class Send(_Block):
    """Send a signal."""

    target: Target
    color: Color

    def as_dict(self) -> dict[str, Any]:
        """Return the block for storage."""
        return {"type": "send", "target": self.target.key, "color": self.color.key}


@dataclass(frozen=True, slots=True)
class Wait(_Block):
    """Wait until something happened a number of times."""

    match: Match | Change
    count: int

    def as_dict(self) -> dict[str, Any]:
        """Return the block for storage."""
        return {"type": "wait", **self.match.as_dict(), "count": self.count}


@dataclass(frozen=True, slots=True)
class Pause(_Block):
    """Do nothing for a while."""

    seconds: float

    def as_dict(self) -> dict[str, Any]:
        """Return the block for storage."""
        return {"type": "pause", "seconds": self.seconds}


@dataclass(frozen=True, slots=True)
class Sound(_Block):
    """Play a sound."""

    sound: str
    # What at home plays it.
    speakers: tuple[str, ...] = ()
    # Whether the pages play it that are open. Without a speaker they always do.
    page: bool = True
    # In percent. Without it the volume stays as it is.
    volume: int | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return the block for storage."""
        return {
            "type": "sound",
            "sound": self.sound,
            **({"speakers": [*self.speakers]} if self.speakers else {}),
            **({} if self.page else {"page": False}),
            **({"volume": self.volume} if self.volume else {}),
        }


@dataclass(frozen=True, slots=True)
class Act(_Block):
    """Do something with a thing at home."""

    thing: str | None
    deed: str
    # Only for the deed "color".
    tint: str | None = None
    # In percent, for lamps that are turned on. Without it they are as bright as before.
    brightness: int | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return the block for storage."""
        return {
            "type": "act",
            "thing": self.thing,
            "deed": self.deed,
            **({"tint": self.tint} if self.tint else {}),
            **({"brightness": self.brightness} if self.brightness else {}),
        }


type Block = Send | Wait | Pause | Sound | Act


def _sound(data: Mapping[str, Any]) -> Sound:
    if data.get("speaker") is not None:
        # From before there could be several.
        data = {**data, "speakers": [data["speaker"]], "page": False}
    names = _list(data, "speakers", MAX_SPEAKERS) if "speakers" in data else ()
    speakers = tuple(dict.fromkeys(_name(name) for name in names))
    return Sound(
        _one_of(data, "sound", SOUNDS),
        speakers,
        page=not speakers or data.get("page") is not False,
        volume=_percent(data, "volume"),
    )


def _block(data: Mapping[str, Any]) -> Block:
    match data.get("type"):
        case "send":
            return Send(
                _choice(data, "target", _TARGETS), _choice(data, "color", _COLORS)
            )
        case "wait":
            return Wait(_match(data), _whole(data, "count", MAX_COUNT))
        case "pause":
            return Pause(_number(data, "seconds", MIN_PAUSE, MAX_PAUSE))
        case "sound":
            return _sound(data)
        case "act":
            deed = _one_of(data, "deed", DEEDS)
            tint = _one_of(data, "tint", TINTS) if deed == "color" else None
            brightness = _percent(data, "brightness") if deed in LIT else None
            return Act(_thing(data), deed, tint, brightness)
    raise ProgramError("Unknown type of block")


@dataclass(frozen=True, slots=True)
class Row:
    """Blocks that run one after the other."""

    # Without it the row starts with the program.
    start: Match | Change | Tap | None
    # Only for rows that start with the program. The others always wait again.
    repeat: bool
    blocks: tuple[Block, ...]
    # With it the row is a stopwatch that measures from the start to this.
    stop: Match | Change | None = None

    @property
    def stopwatch(self) -> Stopwatch | None:
        """What the row measures, if it is a stopwatch."""
        if self.stop is None or self.start is None or isinstance(self.start, Tap):
            return None
        return Stopwatch(self.start, self.stop)

    def as_dict(self) -> dict[str, Any]:
        """Return the row for storage."""
        return {
            "start": self.start.as_dict() if self.start else None,
            **({"stop": self.stop.as_dict()} if self.stop else {}),
            "repeat": self.repeat,
            "blocks": [
                {**block.as_dict(), **({"record": True} if block.record else {})}
                for block in self.blocks
            ],
        }

    @classmethod
    def from_dict(cls, data: Any) -> Self:
        """Create a row from storage or from the page."""
        data = _mapping(data)
        start = None if data.get("start") is None else _start(data["start"])
        stop = None if data.get("stop") is None else _match(data["stop"])
        if stop and (start is None or isinstance(start, Tap)):
            raise ProgramError("A stopwatch needs a signal to start")
        blocks = [_mapping(block) for block in _list(data, "blocks", MAX_BLOCKS)]
        return cls(
            start=start,
            stop=stop,
            repeat=data.get("repeat") is True,
            blocks=tuple(
                replace(
                    _block(block),
                    record=stop is not None and block.get("record") is True,
                )
                for block in blocks
            ),
        )


@dataclass(frozen=True, slots=True)
class Program:
    """What a child put together."""

    id: str
    name: str
    icon: str
    # Whether the elements obey only this program while it runs.
    exclusive: bool
    rows: tuple[Row, ...]

    @property
    def acts(self) -> set[Act]:
        """What the program does at home."""
        return {b for row in self.rows for b in row.blocks if isinstance(b, Act)}

    @property
    def speakers(self) -> set[str]:
        """What at home plays the sounds of the program."""
        sounds = [b for r in self.rows for b in r.blocks if isinstance(b, Sound)]
        return {speaker for sound in sounds for speaker in sound.speakers}

    @property
    def changes(self) -> set[Change]:
        """What the program waits for at home."""
        matches = [match for row in self.rows for match in (row.start, row.stop)]
        matches += [b.match for r in self.rows for b in r.blocks if isinstance(b, Wait)]
        return {match for match in matches if isinstance(match, Change)}

    def as_dict(self) -> dict[str, Any]:
        """Return the program for storage."""
        return {
            "id": self.id,
            "name": self.name,
            "icon": self.icon,
            "exclusive": self.exclusive,
            "rows": [row.as_dict() for row in self.rows],
        }

    @classmethod
    def from_dict(cls, data: Any) -> Self:
        """Create a program from storage or from the page. Raises ProgramError."""
        data = _mapping(data)
        for key in ("id", "name"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                raise ProgramError(f"{key} is missing")
        name = data["name"].strip()
        if len(name) > MAX_NAME_LENGTH:
            raise ProgramError(f"name is longer than {MAX_NAME_LENGTH}")
        return cls(
            id=data["id"],
            name=name,
            icon=_one_of(data, "icon", ICONS),
            exclusive=data.get("exclusive") is True,
            rows=tuple(Row.from_dict(row) for row in _list(data, "rows", MAX_ROWS)),
        )


@dataclass(slots=True)
class Position:
    """Where a row is."""

    # The index of the block, -1 before the start, None when finished.
    block: int | None
    # How many signals are still missing. If it is 0 before the start, the row waits for
    # no signal and only runs when somebody taps it.
    left: int = 0


class _RowRunner:
    """Runs one row."""

    def __init__(self, row: Row, runner: ProgramRunner, *, only_tapped: bool) -> None:
        self._row = row
        self._runner = runner
        self._only_tapped = only_tapped
        # Whether nothing happens any more until somebody taps the row.
        self.rests = only_tapped or not row.blocks
        self._listens = row.start is not None and not only_tapped
        if self._listens or only_tapped:
            self.position = Position(-1, int(self._listens))
        else:
            self.position = Position(0 if row.blocks else None)
        self._signals = asyncio.Queue[Heard](MAX_WAITING_SIGNALS)
        self._bounded = (row.start is not None and row.stop is None) or any(
            isinstance(block, Wait) for block in row.blocks
        )

    def receive(self, signal: Signal | Change) -> None:
        """Keep a signal until the row looks for one.

        A marble that arrives while the row is still sending is not lost.
        """
        if self._bounded and not self._signals.full():
            self._signals.put_nowait(signal)

    def tap(self) -> None:
        """Run the row now. Nothing happens while it is running already."""
        ready = self.rests or self.position.block == -1
        if not ready or not self._row.blocks or self._signals.full():
            return
        self.rests = False
        self._signals.put_nowait(Tap())
        # From now on it is running, even if its turn comes a little later.
        self._at(0)

    async def run(self) -> None:
        """Run the row whenever it is its turn. It does not end by itself."""
        waits_for_tap = self.rests or self._only_tapped
        while True:
            began = monotonic()
            if waits_for_tap:
                await self._wait_for_tap()
            elif self._listens and self._row.start:
                await self._wait(-1, self._row.start, 1)
            for index, block in enumerate(self._row.blocks):
                await self._do(index, block)
            if not self._listens and (self._only_tapped or not self._row.repeat):
                waits_for_tap = True
                self._rest()
            elif not self._bounded:
                await asyncio.sleep(max(0, began + MIN_LOOP_TIME - monotonic()))

    def _rest(self) -> None:
        self.rests = True
        self._at(None)
        self._runner.rested()

    async def _wait_for_tap(self) -> None:
        while not isinstance(await self._signals.get(), Tap):
            pass

    def _forget_signals(self) -> None:
        while not self._signals.empty():
            self._signals.get_nowait()

    def _at(self, block: int | None, left: int = 0) -> None:
        self.position = Position(block, left)
        self._runner.progress()

    async def _do(self, index: int, block: Block) -> None:
        await self._runner.may_go_on()
        match block:
            case Wait():
                await self._wait(index, block.match, block.count)
                return
            case _:
                self._at(index)
        match block:
            case Send():
                await self._runner.send(block.target, block.color)
            case Pause():
                await asyncio.sleep(block.seconds)
                # Nobody was listening.
                self._forget_signals()
            case Sound():
                self._runner.play(block)
            case Act():
                await self._runner.act(block)

    async def _wait(self, index: int, wanted: Match | Change | Tap, count: int) -> None:
        """Take signals in the order they arrived. Others are skipped.

        Whatever a row starts with, a tap does it, too.
        """
        for left in range(count, 0, -1):
            self._at(index, left)
            while True:
                heard = await self._signals.get()
                if wanted.matches(heard) or (index == -1 and isinstance(heard, Tap)):
                    break


class _StopwatchRunner(_RowRunner):
    """Runs the blocks of a stopwatch after each time that was measured.

    The clock goes on meanwhile. If the blocks take longer than the marbles, they run
    once more for all the times in between.
    """

    def __init__(self, row: Row, runner: ProgramRunner, *, only_tapped: bool) -> None:
        super().__init__(row, runner, only_tapped=only_tapped)
        # Without blocks it still measures.
        self.rests = only_tapped
        self._measured = asyncio.Event()
        self._record = False

    def measures(self, stopwatch: Stopwatch) -> bool:
        """Return whether this row waits for the times of a stopwatch."""
        return self._row.stopwatch == stopwatch

    def measured(self, record: bool) -> None:
        """Run the blocks as soon as possible."""
        self._record |= record
        self._measured.set()

    @override
    def tap(self) -> None:
        """Do nothing: a time that somebody starts by hand would spoil the record."""

    @override
    async def run(self) -> None:
        """Run the blocks again and again."""
        while not self.rests:
            self._at(-1, 1)
            await self._measured.wait()
            self._measured.clear()
            record, self._record = self._record, False
            # What the blocks wait for comes later.
            self._forget_signals()
            for index, block in enumerate(self._row.blocks):
                if record or not block.record:
                    await self._do(index, block)


class _Clock:
    """A stopwatch while the program is running."""

    def __init__(self, stopwatch: Stopwatch) -> None:
        self.began: float | None = None
        self._stopwatch = stopwatch

    @property
    def elapsed(self) -> float | None:
        """How long it has been running, or None while it stands still."""
        if self.began is None:
            return None
        elapsed = monotonic() - self.began
        return elapsed if elapsed <= MAX_TIME else None

    def receive(self, heard: Signal | Change) -> float | None:
        """Start or stop. Returns the time if there is a new one.

        The same signal can do both, then the clock measures laps. If it starts twice,
        the marble before got lost, or it was the last one of several.
        """
        now = monotonic()
        measured = None
        if self.began is not None and self._stopwatch.stop.matches(heard):
            elapsed = now - self.began
            if elapsed < MIN_TIME:
                return None
            self.began = None
            if elapsed <= MAX_TIME:
                measured = round(elapsed, TIME_DIGITS)
        if self._stopwatch.start.matches(heard):
            self.began = now
        return measured


class ProgramRunner:
    """Runs a program once."""

    def __init__(
        self,
        program: Program,
        *,
        send: Callable[[Target, Color], Awaitable[None]],
        play: Callable[[Sound], None],
        act: Callable[[Act], Awaitable[None]],
        progress: Callable[[], None],
        measured: Callable[[Stopwatch, float], bool],
        only_tapped: bool = False,
    ) -> None:
        """Prepare the program.

        `progress` is called whenever a row or a clock moved on, and `measured` with
        every new time. It returns whether that is a record. With `only_tapped` no row
        starts by itself, and nothing is measured.
        """
        self.program = program
        self.send = send
        self.play = play
        self._act = act
        # When a thing may be switched again.
        self._ready: dict[str | None, float] = {}
        self.progress = progress
        self._going = asyncio.Event()
        self._going.set()
        self._measured = measured
        # Rows that measure the same share a clock, so that a time counts only once.
        self._clocks = {
            row.stopwatch: _Clock(row.stopwatch)
            for row in program.rows
            if row.stopwatch and not only_tapped
        }
        self._rows = [
            (_StopwatchRunner if row.stopwatch else _RowRunner)(
                row, self, only_tapped=only_tapped
            )
            for row in program.rows
        ]
        self._over = asyncio.Event()

    @property
    def positions(self) -> list[Position]:
        """Where the rows are."""
        return [row.position for row in self._rows]

    @property
    def clocks(self) -> list[float | None]:
        """How long the clock of each row has been running."""
        clocks = [
            self._clocks.get(row.stopwatch) if row.stopwatch else None
            for row in self.program.rows
        ]
        return [clock.elapsed if clock else None for clock in clocks]

    def receive(self, signal: Signal | Change) -> None:
        """Pass a signal, or what happened at home, to every row and every clock."""
        if not self._going.is_set():
            return
        for row in self._rows:
            row.receive(signal)
        for stopwatch, clock in self._clocks.items():
            before = clock.began
            seconds = clock.receive(signal)
            if seconds is not None:
                record = self._measured(stopwatch, seconds)
                for row in self._rows:
                    if isinstance(row, _StopwatchRunner) and row.measures(stopwatch):
                        row.measured(record)
            if clock.began != before:
                self.progress()

    def tap(self, row: int) -> bool:
        """Run a row now, unless it is running. Returns False if the program is over."""
        if self._over.is_set():
            return False
        self._rows[row].tap()
        return True

    def rested(self) -> None:
        """End the program as soon as there is nothing left to do."""
        if all(row.rests for row in self._rows):
            self._over.set()

    def pause(self) -> None:
        """Begin nothing new. What happens from now on is not kept for later.

        A marble may arrive meanwhile without anybody noticing, so no clock goes on.
        """
        self._going.clear()
        for clock in self._clocks.values():
            clock.began = None

    def resume(self) -> None:
        """Go on where the rows are."""
        self._going.set()

    async def may_go_on(self) -> None:
        """Wait until the program is not paused."""
        await self._going.wait()

    async def act(self, block: Act) -> None:
        """Do something with a thing, but never let it flicker."""
        now = monotonic()
        ready = max(now, self._ready.get(block.thing, now))
        self._ready[block.thing] = ready + MIN_ACT_TIME
        await asyncio.sleep(ready - now)
        await self._act(block)

    async def run(self) -> None:
        """Run until every row is finished. An error in one row ends them all."""
        self.rested()
        try:
            async with asyncio.TaskGroup() as group:
                rows = [group.create_task(row.run()) for row in self._rows]
                await self._over.wait()
                # A finished row still waits for the next tap.
                for row in rows:
                    row.cancel()
        except ExceptionGroup as err:
            raise err.exceptions[0] from err
