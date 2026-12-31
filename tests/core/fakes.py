"""A stand-in for the connection and signals as elements would send them."""

from collections.abc import Callable

from custom_components.marble_run.core.link import LinkError, NotConnectedError


def received(
    stone: int, status: int, color: int, nonce: int = 7, message_id: int = 9
) -> bytes:
    """Build a signal the way the Connect passes it on."""
    body = bytes((0x13, stone, status, nonce, message_id))
    return body + bytes(((sum(body) + color - 1) % 256, color))


class FakeLink:
    """A Link that records writes and can fail on demand."""

    def __init__(self) -> None:
        """Create a link that works."""
        self.written: list[bytes] = []
        self.connected = False
        self.fail_connect = False
        self.fail_write = False
        self.info = bytes((0, 17, 3))
        self.battery = bytes((160,))
        self.on_write: Callable[[bytes], None] | None = None
        self.on_data: Callable[[bytes], None]
        self.on_disconnect: Callable[[], None]

    @property
    def sent(self) -> list[tuple[int, int]]:
        """Return status and colour of everything written."""
        return [(data[2], data[6]) for data in self.written]

    async def connect(
        self, on_data: Callable[[bytes], None], on_disconnect: Callable[[], None]
    ) -> None:
        """Connect, or fail."""
        if self.fail_connect:
            raise LinkError("no")
        self.on_data = on_data
        self.on_disconnect = on_disconnect
        self.connected = True

    async def disconnect(self) -> None:
        """Disconnect like bleak does, including the callback."""
        if self.connected:
            self.drop()

    def drop(self) -> None:
        """Lose the connection."""
        self.connected = False
        self.on_disconnect()

    async def write(self, data: bytes) -> None:
        """Record a write, or fail."""
        if not self.connected:
            raise NotConnectedError("no")
        if self.fail_write:
            raise LinkError("no")
        self.written.append(data)
        if self.on_write:
            self.on_write(data)

    async def read_info(self) -> bytes:
        """Return the version block."""
        return self.info

    async def read_battery(self) -> bytes:
        """Return the battery step."""
        return self.battery
