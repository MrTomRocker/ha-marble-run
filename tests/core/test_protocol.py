"""Tests for building and splitting signals."""

import pytest

from custom_components.marble_run.core.protocol import (
    DUPLICATE_WINDOW,
    Color,
    DuplicateFilter,
    Signal,
    Status,
    Stone,
    Target,
    decode,
    encode,
)

from .fakes import received


@pytest.mark.parametrize("color", Color)
@pytest.mark.parametrize("status", [*Target, Status.LOCK, Status.UNLOCK])
def test_encode(status: int, color: Color) -> None:
    """Every signal has 7 bytes, the bridge as sender and a plain checksum."""
    data = encode(status, color, 250, 251)
    assert len(data) == 7
    assert data[:5] == bytes((0x13, Stone.BRIDGE, status, 250, 251))
    assert data[5] == sum(data[:5]) % 256
    assert data[6] == color


@pytest.mark.parametrize("color", Color)
@pytest.mark.parametrize("stone", Stone)
def test_decode(stone: Stone, color: Color) -> None:
    """A received checksum is higher by colour - 1."""
    data = received(stone, 0, color)
    assert decode(data) == ([Signal(stone, 0, color, data)], [])


def test_decode_unknown_sender_and_status() -> None:
    """Elements we do not know are passed on."""
    signals, rejected = decode(received(11, 99, 1))
    assert (signals[0].stone, signals[0].status) == (11, 99)
    assert rejected == []


def test_decode_several_signals() -> None:
    """A notification can hold several signals, with other bytes between them."""
    first, second = received(1, 0, 1), received(2, 0, 3)
    signals, rejected = decode(b"\x00" + first + b"\xff\xff" + second + b"\x13\x01")
    assert [signal.raw for signal in signals] == [first, second]
    assert rejected == []


@pytest.mark.parametrize("data", [b"", b"\x13", received(1, 0, 1)[:6], b"\x00" * 7])
def test_decode_nothing(data: bytes) -> None:
    """Data without a complete signal yields nothing."""
    assert decode(data) == ([], [])


def test_decode_rejects_wrong_checksum() -> None:
    """A broken signal is reported as rejected, the next one still counts."""
    broken = bytearray(received(2, 0, 1))
    broken[5] ^= 1
    good = received(2, 0, 2)
    signals, rejected = decode(bytes(broken) + good)
    assert [signal.raw for signal in signals] == [good]
    assert rejected == [bytes(broken)]


@pytest.mark.parametrize("color", [0, 4, 255])
def test_decode_rejects_unknown_color(color: int) -> None:
    """There are only three colour channels."""
    data = received(1, 0, color)
    assert decode(data) == ([], [data])


@pytest.mark.parametrize("color", [0, 4, 255])
@pytest.mark.parametrize("status", [Status.SILVER, Status.GOLD])
def test_decode_marble_without_color(status: Status, color: int) -> None:
    """A silver or gold marble counts on any channel, if the Color Detector saw it."""
    data = received(Stone.COLOR_SENSOR, status, color)
    assert decode(data) == ([Signal(Stone.COLOR_SENSOR, status, None, data)], [])


@pytest.mark.parametrize(
    ("stone", "status"),
    [
        (Stone.TRIGGER, Status.SILVER),
        (Stone.CANNON, Status.GOLD),
        (11, Status.GOLD),
        (Stone.COLOR_SENSOR, 0),
        (Stone.COLOR_SENSOR, 205),
    ],
)
def test_decode_rejects_everything_else_without_color(stone: int, status: int) -> None:
    """No other element and no other signal gets away without a colour."""
    data = received(stone, status, 0)
    assert decode(data) == ([], [data])


def test_decode_rejects_marble_with_wrong_checksum() -> None:
    """The checksum counts for these marbles, too."""
    data = bytearray(received(Stone.COLOR_SENSOR, Status.GOLD, 0))
    data[5] ^= 1
    assert decode(bytes(data)) == ([], [bytes(data)])


@pytest.mark.parametrize(
    ("status", "expected"),
    [*((target, True) for target in Target), (222, True)]
    + [(status, False) for status in Status],
)
def test_ordinary(status: int, expected: bool) -> None:
    """A status nobody knows must not hide the colour."""
    assert Signal(1, status, Color.RED, b"").ordinary is expected


def _signal(message_id: int) -> Signal:
    return decode(received(1, 0, 1, message_id=message_id))[0][0]


def test_duplicates() -> None:
    """Repeats are dropped, the same signal with a new number is not."""
    duplicates = DuplicateFilter()
    assert duplicates.is_new(_signal(1))
    assert not duplicates.is_new(_signal(1))
    assert duplicates.is_new(_signal(2))
    assert not duplicates.is_new(_signal(1))


def test_duplicates_are_forgotten() -> None:
    """After enough other signals the same bytes count again."""
    duplicates = DuplicateFilter()
    for message_id in range(DUPLICATE_WINDOW + 1):
        assert duplicates.is_new(_signal(message_id))
    assert duplicates.is_new(_signal(0))
    assert not duplicates.is_new(_signal(DUPLICATE_WINDOW))
