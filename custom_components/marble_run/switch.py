"""Switches for the connection and the bridge mode."""

from dataclasses import dataclass
from typing import Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .connection import GravitraxConfigEntry
from .core.protocol import Color
from .entity import GravitraxConnectedEntity, GravitraxEntity

PARALLEL_UPDATES = 0

CONNECTION = SwitchEntityDescription(key="connection", translation_key="connection")


@dataclass(frozen=True, kw_only=True)
class GravitraxBridgeModeDescription(SwitchEntityDescription):
    """Describes the colours a switch is for."""

    colors: frozenset[Color]


BRIDGE_MODES = [
    GravitraxBridgeModeDescription(
        key="bridge_mode", translation_key="bridge_mode", colors=frozenset(Color)
    ),
    *(
        GravitraxBridgeModeDescription(
            key=f"bridge_mode_{color.key}",
            translation_key=f"bridge_mode_{color.key}",
            colors=frozenset({color}),
        )
        for color in Color
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GravitraxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switches."""
    async_add_entities(
        [
            ConnectionSwitch(entry, CONNECTION),
            *(BridgeModeSwitch(entry, description) for description in BRIDGE_MODES),
        ]
    )


class ConnectionSwitch(GravitraxEntity, SwitchEntity):
    """Shows and changes whether a connection is wanted."""

    @property
    @override
    def is_on(self) -> bool:
        """Return what the user wants, even if the Connect is out of range."""
        return self._device.settings.connection_enabled

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Connect as soon as possible."""
        await self._connection.async_set_enabled(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disconnect and free the proxy."""
        await self._connection.async_set_enabled(False)


class BridgeModeSwitch(GravitraxConnectedEntity, SwitchEntity):
    """Makes the elements of one colour, or of all, obey only Home Assistant.

    The elements do not tell which mode they are in, so it shows the wish. That
    outlasts a lost connection.
    """

    entity_description: GravitraxBridgeModeDescription

    @property
    @override
    def is_on(self) -> bool:
        """Return whether it is wanted for every colour of this switch."""
        return self.entity_description.colors <= self._device.settings.bridge_colors

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Lock the elements."""
        await self._connection.async_set_bridge_mode(
            self.entity_description.colors, True
        )

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Unlock the elements."""
        await self._connection.async_set_bridge_mode(
            self.entity_description.colors, False
        )
