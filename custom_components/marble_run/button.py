"""Buttons that send a signal to one kind of element, or to all."""

from dataclasses import dataclass
from typing import override

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .connection import GravitraxConfigEntry
from .core.protocol import Color, Target
from .entity import GravitraxConnectedEntity

# The device sends one signal after the other.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GravitraxButtonDescription(ButtonEntityDescription):
    """Describes the signal a button sends."""

    target: Target
    color: Color


BUTTONS = [
    GravitraxButtonDescription(
        key=f"{target.key}_{color.key}",
        translation_key=f"{target.key}_{color.key}",
        target=target,
        color=color,
    )
    for target in Target
    for color in Color
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GravitraxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons."""
    async_add_entities(GravitraxButton(entry, description) for description in BUTTONS)


class GravitraxButton(GravitraxConnectedEntity, ButtonEntity):
    """Sends a signal."""

    entity_description: GravitraxButtonDescription

    @override
    async def async_press(self) -> None:
        """Send the signal once."""
        await self._connection.async_send(
            self.entity_description.target, self.entity_description.color
        )
