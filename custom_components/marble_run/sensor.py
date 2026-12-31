"""Shows the battery, the firmware, and what the stopwatches of programs measure."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .connection import GravitraxConfigEntry
from .const import SIGNAL_PROGRAMS_CHANGED
from .core.model import ConnectState
from .core.program import TIME_DIGITS
from .entity import GravitraxConnectedEntity, GravitraxEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GravitraxSensorDescription(SensorEntityDescription):
    """Describes where a value comes from."""

    value_fn: Callable[[ConnectState], int | None]


SENSORS = [
    GravitraxSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda state: state.battery,
    ),
    GravitraxSensorDescription(
        key="firmware",
        translation_key="firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.firmware,
    ),
]

STOPWATCH = SensorEntityDescription(
    key="stopwatch",
    translation_key="stopwatch",
    device_class=SensorDeviceClass.DURATION,
    native_unit_of_measurement=UnitOfTime.SECONDS,
    suggested_display_precision=TIME_DIGITS,
    state_class=SensorStateClass.MEASUREMENT,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GravitraxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        [
            *(GravitraxSensor(entry, description) for description in SENSORS),
            StopwatchSensor(entry, STOPWATCH),
        ]
    )


class GravitraxSensor(GravitraxConnectedEntity, SensorEntity):
    """Shows a value."""

    entity_description: GravitraxSensorDescription

    @property
    @override
    def native_value(self) -> int | None:
        """Return the value."""
        return self.entity_description.value_fn(self._device.state)


class StopwatchSensor(GravitraxEntity, SensorEntity):
    """Shows the time that a program has measured last.

    It stays true without a connection.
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
    def native_value(self) -> float | None:
        """Return the time."""
        measurement = self._connection.programs.measurement
        return measurement.seconds if measurement else None

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return which stopwatch it was, and how good the time is."""
        measurement = self._connection.programs.measurement
        if measurement is None:
            return None
        return {
            "program": measurement.program,
            "row": measurement.row,
            "record": measurement.record,
            "best": measurement.best,
            "count": measurement.count,
        }
