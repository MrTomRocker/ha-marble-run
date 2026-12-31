"""Shows whether the Connect is connected, and whether a program runs."""

from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .connection import GravitraxConfigEntry
from .const import SIGNAL_PROGRAMS_CHANGED
from .entity import GravitraxEntity

PARALLEL_UPDATES = 0

CONNECTED = BinarySensorEntityDescription(
    key="connected",
    translation_key="connected",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)

PROGRAM = BinarySensorEntityDescription(
    key="program",
    translation_key="program",
    device_class=BinarySensorDeviceClass.RUNNING,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GravitraxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        [ConnectedSensor(entry, CONNECTED), ProgramSensor(entry, PROGRAM)]
    )


class ConnectedSensor(GravitraxEntity, BinarySensorEntity):
    """Shows the connection as it is, unlike the switch, which shows the wish."""

    @property
    @override
    def is_on(self) -> bool:
        """Return whether the Connect is connected."""
        return self._device.state.connected


class ProgramSensor(GravitraxEntity, BinarySensorEntity):
    """Shows whether a program runs, and which one.

    A program gets over a short interruption, so this does not need the connection.
    """

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the programs."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_PROGRAMS_CHANGED, self.async_write_ha_state
            )
        )

    @property
    @override
    def is_on(self) -> bool:
        """Return whether a program runs."""
        return self._connection.programs.running is not None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the name of the program, for conditions and for people."""
        running = self._connection.programs.running
        return {"program": running.name if running else None}
