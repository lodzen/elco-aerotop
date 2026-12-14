"""Native domestic-hot-water entity for ELCO Aerotop."""

from __future__ import annotations

from typing import Any

from homeassistant.components.water_heater import (
    STATE_HEAT_PUMP,
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .capabilities import supports_native_water_heater
from .const import DOMAIN, GALEVO_WRITES_ENABLED, SYSTEM_TYPE_GALEVO
from .control_mapping import (
    DHW_MODE_ON,
    DHW_MODE_PERFORMANCE,
    dhw_mode_for_operation,
    dhw_operation,
    dhw_operations,
)
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .galevo import (
    DHW_SETPOINT_COMFORT,
    DHW_SETPOINT_REDUCED,
    active_dhw_target_route,
    editable_dhw_target_route,
    effective_dhw_target_temperature,
)
from .models import NumericVariable


class ElcoWaterHeater(ElcoAerotopEntity, WaterHeaterEntity):
    """Represent ELCO domestic hot water using Home Assistant's native model."""

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "domestic_hot_water")
        self._galevo = coordinator.data.discovery.system_type == SYSTEM_TYPE_GALEVO

    @property
    def available(self) -> bool:
        return super().available and bool(self.supported_features)

    @property
    def operation_list(self) -> list[str]:
        return list(dhw_operations(self.coordinator.data.plant.dhw_mode))

    @property
    def supported_features(self) -> WaterHeaterEntityFeature:
        plant = self.coordinator.data.plant
        features = WaterHeaterEntityFeature(0)
        scheduled_ready = (
            plant.dhw_comfort_temperature.value is not None
            and plant.dhw_reduced_temperature.value is not None
        )
        if plant.dhw_mode.value is None or (not self._galevo and not scheduled_ready):
            return features

        operations = self.operation_list
        target_ready = scheduled_ready
        if self.coordinator.use_schedule_aware_dhw:
            target_ready = (
                editable_dhw_target_route(self.coordinator.data, dt_util.now()) is not None
            )
        elif self._galevo:
            target_ready = plant.galevo_dhw_temperature_write_error(comfort=True) is None
            if not target_ready and not plant.dhw_target_temperature.read_only:
                # A combined command can switch to a mode with a usable setpoint.
                target_ready = any(
                    operation in operations
                    and plant.galevo_dhw_temperature_write_error(comfort=True, mode=mode) is None
                    for operation, mode in (
                        (STATE_HEAT_PUMP, DHW_MODE_ON),
                        ("performance", DHW_MODE_PERFORMANCE),
                    )
                )
        if target_ready:
            features |= WaterHeaterEntityFeature.TARGET_TEMPERATURE
        if operations:
            features |= WaterHeaterEntityFeature.OPERATION_MODE
        if STATE_OFF in operations and (
            STATE_HEAT_PUMP in operations or self._galevo and "performance" in operations
        ):
            features |= WaterHeaterEntityFeature.ON_OFF
        return features

    def _mode_for_operation(self, operation: str) -> int:
        variable = self.coordinator.data.plant.dhw_mode
        return dhw_mode_for_operation(variable, operation)

    @property
    def native_current_temperature(self) -> float | None:
        """Return the measured DHW storage temperature when its probe is healthy."""
        plant = self.coordinator.data.plant
        if plant.has_dhw_temperature_probe is False or plant.dhw_temperature_error is True:
            return None
        return plant.dhw_current_temperature

    @property
    def native_target_temperature(self) -> float | None:
        """Return the DHW target, following the weekly program when opted in."""
        if self.coordinator.use_schedule_aware_dhw:
            # Show the target the plant actually heats toward: reduced inside
            # economy windows, the permanent setpoint when Always active,
            # comfort otherwise. An unresolvable schedule or mode is shown as
            # unknown rather than falling back to a misleading static comfort.
            return effective_dhw_target_temperature(self.coordinator.data, dt_util.now())
        return self.coordinator.data.plant.dhw_target_temperature.value

    if not hasattr(WaterHeaterEntity, "native_temperature_unit"):
        # Core before 2026.11 reads the original property names.
        _attr_temperature_unit = _attr_native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    def _bounds_variable(self) -> NumericVariable:
        """Return the setpoint variable the displayed target belongs to."""
        plant = self.coordinator.data.plant
        if self.coordinator.use_schedule_aware_dhw:
            route = active_dhw_target_route(self.coordinator.data, dt_util.now())
            if route == DHW_SETPOINT_REDUCED:
                return plant.dhw_reduced_temperature
            if route == DHW_SETPOINT_COMFORT:
                return plant.dhw_comfort_temperature
        return plant.dhw_target_temperature

    @property
    def min_temp(self) -> float:
        plant = self.coordinator.data.plant
        variable = self._bounds_variable()
        minimum = variable.minimum if variable.minimum is not None else 5.0
        if self.coordinator.use_schedule_aware_dhw and variable is plant.dhw_comfort_temperature:
            # Comfort must stay at or above reduced; the pair write is rejected
            # otherwise, so reflect the companion limit in the editor bounds.
            reduced = plant.dhw_reduced_temperature.value
            if reduced is not None:
                minimum = max(minimum, reduced)
        return minimum

    @property
    def max_temp(self) -> float:
        plant = self.coordinator.data.plant
        variable = self._bounds_variable()
        maximum = variable.maximum if variable.maximum is not None else 65.0
        if self.coordinator.use_schedule_aware_dhw and variable is plant.dhw_reduced_temperature:
            # Reduced must stay at or below comfort; mirror that companion
            # limit so the editor cannot offer values the plant would reject.
            comfort = plant.dhw_comfort_temperature.value
            if comfort is not None:
                maximum = min(maximum, comfort)
        return maximum

    @property
    def target_temperature_step(self) -> float | None:
        return self._bounds_variable().step or 0.5

    @property
    def current_operation(self) -> str | None:
        """Return a stable Home Assistant operation value."""
        return dhw_operation(self.coordinator.data.plant.dhw_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the native target, preserving the default comfort behavior."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="target_required")
        operation = kwargs.get("operation_mode")
        mode = None
        if operation is not None:
            try:
                mode = self._mode_for_operation(str(operation))
            except ValueError as err:
                raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_set_dhw(
            comfort=float(temperature), mode=mode, native_target=True
        )

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Set a verified ELCO DHW operating mode."""
        try:
            mode = self._mode_for_operation(operation_mode)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_set_dhw(mode=mode)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn DHW on using the controller's normal On mode."""
        if self._galevo:
            await self.async_set_operation_mode(
                STATE_HEAT_PUMP if STATE_HEAT_PUMP in self.operation_list else "performance"
            )
            return
        await self.async_set_operation_mode(STATE_HEAT_PUMP)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn DHW off using the controller's Off mode."""
        await self.async_set_operation_mode(STATE_OFF)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up the native domestic-hot-water entity as capabilities are discovered."""
    async_setup_platform_entities(entry, async_add_entities, _create_entities)


def _create_entities(
    coordinator: ElcoDataUpdateCoordinator,
    async_add_entities,
) -> None:
    if not GALEVO_WRITES_ENABLED and coordinator.data.discovery.system_type == SYSTEM_TYPE_GALEVO:
        return
    heater = ElcoWaterHeater(coordinator)
    if supports_native_water_heater(coordinator.data.plant) or heater.has_registry_entry(
        "water_heater"
    ):
        async_add_entities([heater])
