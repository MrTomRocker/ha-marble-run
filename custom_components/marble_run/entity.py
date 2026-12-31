"""Base classes of the entities. They only show the device and store nothing."""

from typing import override

from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .connection import GravitraxConfigEntry
from .const import DOMAIN


class GravitraxEntity(Entity):
    """An entity that works with or without a connection."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, entry: GravitraxConfigEntry, description: EntityDescription
    ) -> None:
        """Attach the entity to the device, which connection.py registered."""
        self.entity_description = description
        self._connection = entry.runtime_data
        self._device = self._connection.device
        address = entry.data[CONF_ADDRESS]
        self._attr_unique_id = f"{address}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, address)})

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the device."""
        await super().async_added_to_hass()
        self.async_on_remove(self._device.add_listener(self.async_write_ha_state))


class GravitraxConnectedEntity(GravitraxEntity):
    """An entity that needs the connection."""

    @property
    @override
    def available(self) -> bool:
        """Return whether the Connect is connected."""
        return super().available and self._device.state.connected
