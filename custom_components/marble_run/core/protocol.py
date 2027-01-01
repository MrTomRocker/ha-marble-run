"""The 7-byte signals of the GraviTrax Connect.

An independent implementation. The facts about the protocol come from Ravensburger's
GraviTrax-Connect library, MIT License, Copyright (c) 2023 Ravensburger Verlag GmbH,
https://github.com/Ravensburger-Verlag-GmbH/GraviTrax-Connect

A signal consists of:

    0  header, always 0x13
    1  sender, the kind of element (see Stone)
    2  status, either a target (see Target) or an event (see Status)
    3  random
    4  message ID; repeats of a signal keep it
    5  checksum
    6  colour channel
"""

from collections import deque
from dataclasses import dataclass
from enum import IntEnum

HEADER = 0x13
SIGNAL_LENGTH = 7

# The Connect drops a signal that equals one of the last 12 different ones, and
# so do we: elements repeat every signal to make up for radio losses.
DUPLICATE_WINDOW = 12


class _KeyedEnum(IntEnum):
    """A number of the protocol with a name for the outside."""

    @property
    def key(self) -> str:
        """Return the name automations use. It must never change."""
        return self.name.lower()


class Color(_KeyedEnum):
    """Colour channels."""

    RED = 1
    GREEN = 2
    BLUE = 3


class Stone(_KeyedEnum):
    """Kinds of elements that send signals."""

    TRIGGER = 1
    FINISH = 2
    STARTER = 4
    REMOTE = 5
    BRIDGE = 6
    COLOR_SENSOR = 8
    CANNON = 10


class Target(_KeyedEnum):
    """Whom a signal can be meant for, and what it asks for."""

    ALL = 0
    STARTER = 1
    SWITCH = 2
    SOUND = 4
    LEVER = 6
    CANNON = 7
    # The same element, but another order: a shot with less power. A Cannon never
    # reports it, its own button always shoots with full power.
    CANNON_LOW_SHOT = 208


class Status(IntEnum):
    """Status codes that say more than whom a signal is meant for."""

    UNLOCK = 200
    LOCK = 201
    STARTER_PRESSED = 202
    SILVER = 209
    GOLD = 210


# What the Color Detector says about a marble that has none of the three colours. Nobody
# knows yet which channel it uses for that, so these count on any channel.
MARBLES = {(Stone.COLOR_SENSOR, Status.SILVER), (Stone.COLOR_SENSOR, Status.GOLD)}

# The battery characteristic reports one of five steps, not a percentage.
BATTERY_LEVELS = {64: 0, 96: 25, 128: 50, 160: 75, 100: 100}


@dataclass(frozen=True, slots=True)
class Signal:
    """A signal received from an element.

    Sender and status stay plain integers: elements we do not know yet must not
    cause an error.
    """

    stone: int
    status: int
    # None only for a silver or gold marble, see MARBLES.
    color: Color | None
    raw: bytes

    @property
    def ordinary(self) -> bool:
        """Return whether it says nothing but its colour, as far as we know."""
        return self.status not in Status


def encode(status: int, color: Color, nonce: int, message_id: int) -> bytes:
    """Build a signal sent by the Connect.

    The sender is always the bridge. Signals sent under any other name are
    echoed back by the Connect.
    """
    body = bytes((HEADER, Stone.BRIDGE, status, nonce, message_id))
    return body + bytes((sum(body) % 256, color))


def _received_checksum(block: bytes) -> int:
    """Return the checksum a received signal must carry.

    It is higher than the one of a sent signal, by colour - 1.
    """
    return (sum(block[:5]) + block[6] - 1) % 256


def decode(data: bytes) -> tuple[list[Signal], list[bytes]]:
    """Split a notification into its signals.

    Returns the valid signals and the blocks that had to be rejected.
    """
    signals: list[Signal] = []
    rejected: list[bytes] = []
    position = 0
    while position + SIGNAL_LENGTH <= len(data):
        if data[position] != HEADER:
            position += 1
            continue
        block = bytes(data[position : position + SIGNAL_LENGTH])
        position += SIGNAL_LENGTH
        stone, status = block[1], block[2]
        color = Color(block[6]) if block[6] in Color else None
        if block[5] != _received_checksum(block) or (
            color is None and (stone, status) not in MARBLES
        ):
            rejected.append(block)
            continue
        signals.append(Signal(stone, status, color, block))
    return signals, rejected


class DuplicateFilter:
    """Recognise the repeats of a signal."""

    def __init__(self) -> None:
        """Start without any known signal."""
        self._recent: deque[bytes] = deque(maxlen=DUPLICATE_WINDOW)

    def is_new(self, signal: Signal) -> bool:
        """Return whether this signal is not a repeat, and remember it."""
        if signal.raw in self._recent:
            return False
        self._recent.append(signal.raw)
        return True
