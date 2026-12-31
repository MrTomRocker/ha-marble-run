"""Data model: what the Connect reports and what the user wants."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Self

from .protocol import Color


@dataclass(slots=True)
class ConnectState:
    """What is known about the Connect. Never stored."""

    connected: bool = False
    battery: int | None = None
    firmware: int | None = None
    hardware: int | None = None


@dataclass(slots=True)
class ConnectSettings:
    """What has to survive a restart."""

    connection_enabled: bool = True
    # The colours whose elements should obey only the Connect.
    bridge_colors: set[Color] = field(default_factory=set)
    # A colour is added before its elements are locked and removed once they were
    # unlocked. What is left on the next connection may still be locked.
    unlock_colors: set[Color] = field(default_factory=set)

    def as_dict(self) -> dict[str, Any]:
        """Return the settings for storage."""
        return {
            "connection_enabled": self.connection_enabled,
            "bridge_colors": [color.key for color in sorted(self.bridge_colors)],
            "unlock_colors": [color.key for color in sorted(self.unlock_colors)],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Create settings from storage. What is missing gets its default."""

        def _colors(key: str) -> set[Color]:
            return {color for color in Color if color.key in data.get(key, ())}

        return cls(
            connection_enabled=data.get("connection_enabled", True),
            bridge_colors=_colors("bridge_colors"),
            unlock_colors=_colors("unlock_colors"),
        )
