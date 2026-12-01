"""Sensor platform for the Moulinex integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import override

from aiomoulinex import Appliance, CookingMode, CookingState, CookingStatus

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import MoulinexConfigEntry, MoulinexDataUpdateCoordinator
from .entity import MoulinexEntity, async_add_appliance_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MoulinexSensorEntityDescription(SensorEntityDescription):
    """Describes a Moulinex sensor entity."""

    value_fn: Callable[[Appliance, CookingStatus], StateType | datetime]
    options_fn: Callable[[Appliance], list[str]] | None = None


def _end_time(status: CookingStatus) -> datetime | None:
    """Return when the running operation ends."""
    if status.operation_start is None or status.duration is None:
        return None
    return status.operation_start + timedelta(seconds=status.duration)


SENSORS: tuple[MoulinexSensorEntityDescription, ...] = (
    MoulinexSensorEntityDescription(
        key="state",
        translation_key="state",
        name=None,
        device_class=SensorDeviceClass.ENUM,
        options=[state.value for state in CookingState],
        value_fn=lambda _, status: status.state,
    ),
    MoulinexSensorEntityDescription(
        key="program",
        translation_key="program",
        device_class=SensorDeviceClass.ENUM,
        options_fn=lambda appliance: list(appliance.programs),
        value_fn=lambda appliance, status: appliance.program(status),
    ),
    MoulinexSensorEntityDescription(
        key="progress",
        translation_key="progress",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda _, status: status.phase_progress,
    ),
    MoulinexSensorEntityDescription(
        key="mode",
        translation_key="mode",
        device_class=SensorDeviceClass.ENUM,
        options=[mode.value for mode in CookingMode],
        value_fn=lambda _, status: status.mode,
    ),
    MoulinexSensorEntityDescription(
        key="operation_start",
        translation_key="operation_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda _, status: status.operation_start,
    ),
    MoulinexSensorEntityDescription(
        key="end_time",
        translation_key="end_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda _, status: _end_time(status),
    ),
    MoulinexSensorEntityDescription(
        key="target_temperature",
        translation_key="target_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda _, status: status.temperature,
    ),
    MoulinexSensorEntityDescription(
        key="recipe",
        translation_key="recipe",
        value_fn=lambda _, status: status.recipe.title if status.recipe else None,
    ),
    MoulinexSensorEntityDescription(
        key="recipe_step",
        translation_key="recipe_step",
        value_fn=lambda _, status: status.step.index if status.step else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MoulinexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Moulinex sensor platform."""
    async_add_appliance_entities(
        entry,
        async_add_entities,
        lambda coordinator, appliance: (
            MoulinexSensor(coordinator, appliance, description)
            for description in SENSORS
        ),
    )


class MoulinexSensor(MoulinexEntity, SensorEntity):
    """Representation of a Moulinex sensor."""

    entity_description: MoulinexSensorEntityDescription

    def __init__(
        self,
        coordinator: MoulinexDataUpdateCoordinator,
        appliance: Appliance,
        description: MoulinexSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, appliance, description.key)
        self.entity_description = description
        if description.options_fn is not None:
            self._attr_options = description.options_fn(appliance)

    @property
    @override
    def native_value(self) -> StateType | datetime:
        """Return the sensor value."""
        if (status := self.appliance_state.status) is None:
            return None
        return self.entity_description.value_fn(self.appliance, status)
