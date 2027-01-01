"""Events for the signals the elements send."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import override

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .connection import GravitraxConfigEntry
from .core.protocol import Color, Signal, Status, Stone
from .entity import GravitraxConnectedEntity

PARALLEL_UPDATES = 0

ATTR_COLOR = "color"
ATTR_STONE = "stone"

COLORS = [color.key for color in Color]


@dataclass(frozen=True, kw_only=True)
class GravitraxEventDescription(EventEntityDescription):
    """Describes the signals of one kind of element."""

    stone: Stone
    # Events besides the colours, by the status that announces them.
    special: Mapping[int, str] = field(default_factory=dict)


ANY = EventEntityDescription(key="any", translation_key="any", event_types=COLORS)


def _stone(
    stone: Stone, special: Mapping[int, str] | None = None
) -> GravitraxEventDescription:
    special = special or {}
    return GravitraxEventDescription(
        key=stone.key,
        translation_key=stone.key,
        event_types=[*COLORS, *special.values()],
        stone=stone,
        special=special,
    )


STONES = [
    _stone(Stone.TRIGGER),
    _stone(Stone.FINISH),
    _stone(Stone.REMOTE),
    _stone(Stone.STARTER, {Status.STARTER_PRESSED: "pressed"}),
    _stone(Stone.COLOR_SENSOR, {Status.SILVER: "silver", Status.GOLD: "gold"}),
    _stone(Stone.CANNON),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GravitraxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the events."""
    async_add_entities(
        [
            AnyStoneEvent(entry, ANY),
            *(StoneEvent(entry, description) for description in STONES),
        ]
    )


class GravitraxEvent(GravitraxConnectedEntity, EventEntity):
    """Listens to the signals."""

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the signals, too."""
        await super().async_added_to_hass()
        self.async_on_remove(self._device.add_signal_listener(self._received))

    @callback
    def _received(self, signal: Signal) -> None:
        """Handle a signal."""
        raise NotImplementedError


class AnyStoneEvent(GravitraxEvent):
    """Reports every signal, also of elements that are not known yet."""

    @callback
    @override
    def _received(self, signal: Signal) -> None:
        """Report the colour and name the kind of element."""
        if signal.color is None:
            # A silver or gold marble. Only the Color Detector has events for these.
            return
        stone = Stone(signal.stone).key if signal.stone in Stone else "unknown"
        self._trigger_event(signal.color.key, {ATTR_STONE: stone})
        self.async_write_ha_state()


class StoneEvent(GravitraxEvent):
    """Reports the signals of one kind of element."""

    entity_description: GravitraxEventDescription

    @callback
    @override
    def _received(self, signal: Signal) -> None:
        """Report the colour, or a special event with the colour as an attribute."""
        if signal.stone != self.entity_description.stone:
            return
        color = signal.color.key if signal.color else None
        if signal.ordinary and color:
            self._trigger_event(color)
        elif special := self.entity_description.special.get(signal.status):
            self._trigger_event(special, {ATTR_COLOR: color})
        else:
            return
        self.async_write_ha_state()
