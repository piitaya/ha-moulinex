"""Base entity for the Moulinex integration."""

from collections.abc import Callable, Iterable
from typing import override

from aiomoulinex import Appliance, ApplianceState

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MoulinexConfigEntry, MoulinexDataUpdateCoordinator


@callback
def async_add_appliance_entities(
    entry: MoulinexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    entities_fn: Callable[[MoulinexDataUpdateCoordinator, Appliance], Iterable[Entity]],
) -> None:
    """Add the entities of every appliance, and of the ones that join the account."""
    coordinator = entry.runtime_data
    known_appliances: set[str] = set()

    @callback
    def _add_appliances() -> None:
        appliances = coordinator.client.appliances
        new_appliances = appliances.keys() - known_appliances
        known_appliances.clear()
        known_appliances.update(appliances)
        if new_appliances:
            async_add_entities(
                entity
                for appliance_id in new_appliances
                for entity in entities_fn(coordinator, appliances[appliance_id])
            )

    entry.async_on_unload(coordinator.async_add_listener(_add_appliances))
    _add_appliances()


class MoulinexEntity(CoordinatorEntity[MoulinexDataUpdateCoordinator]):
    """Base class for the entities of a Moulinex appliance."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MoulinexDataUpdateCoordinator,
        appliance: Appliance,
        key: str,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.appliance = appliance
        self._attr_unique_id = f"{appliance.thing_uuid}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, appliance.thing_uuid)},
            manufacturer=coordinator.manufacturer,
            model=appliance.model,
            model_id=appliance.catalog_id,
            name=appliance.name,
            serial_number=appliance.thing_uuid,
            sw_version=self.appliance_state.shadow.firmware.ui_version,
        )

    @property
    def appliance_state(self) -> ApplianceState:
        """Return the latest state of the appliance."""
        return self.coordinator.data[self.appliance.thing_uuid]

    @property
    def cloud_available(self) -> bool:
        """Return if the cloud tells the state of the appliance."""
        return (
            super().available
            and self.coordinator.client.connected
            and self.appliance.thing_uuid in self.coordinator.data
        )

    @property
    @override
    def available(self) -> bool:
        """Return if the appliance is reachable through the cloud."""
        return self.cloud_available and self.appliance_state.shadow.connected is True
