"""Binary sensor platform for the Moulinex integration."""

from typing import override

from aiomoulinex import Appliance

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MoulinexConfigEntry, MoulinexDataUpdateCoordinator
from .entity import MoulinexEntity, async_add_appliance_entities

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoulinexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Moulinex binary sensor platform."""
    async_add_appliance_entities(
        entry,
        async_add_entities,
        lambda coordinator, appliance: [
            MoulinexConnectivityBinarySensor(coordinator, appliance)
        ],
    )


class MoulinexConnectivityBinarySensor(MoulinexEntity, BinarySensorEntity):
    """Tells if the cloud reaches a Moulinex appliance."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, coordinator: MoulinexDataUpdateCoordinator, appliance: Appliance
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, appliance, "connected")

    @property
    @override
    def available(self) -> bool:
        """Return if the cloud tells whether the appliance is connected."""
        return self.cloud_available

    @property
    @override
    def is_on(self) -> bool | None:
        """Return if the appliance is connected to the cloud."""
        return self.appliance_state.shadow.connected
