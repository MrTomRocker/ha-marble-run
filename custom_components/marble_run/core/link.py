"""What the device logic needs from a connection."""

from collections.abc import Callable
from typing import Protocol


class LinkError(Exception):
    """The connection failed or could not be used."""


class NotConnectedError(LinkError):
    """There is no connection to the Connect."""


class Link(Protocol):
    """One connection to a Connect. Used once, then thrown away.

    Every method raises LinkError when it fails.
    """

    async def connect(
        self,
        on_data: Callable[[bytes], None],
        on_disconnect: Callable[[], None],
    ) -> None:
        """Connect and start to receive notifications."""

    async def disconnect(self) -> None:
        """Close the connection."""

    async def write(self, data: bytes) -> None:
        """Send one signal."""

    async def read_info(self) -> bytes:
        """Read the block that contains firmware and hardware version."""

    async def read_battery(self) -> bytes:
        """Read the battery step."""
