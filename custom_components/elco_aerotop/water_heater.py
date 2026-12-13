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
    DHW_MODE_PERFORMANCE,
    dhw_mode_for_operation,
    dhw_operation,
    dhw_operations,
)
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .galevo import (
    DHW_SETPOINT_REDUCED,
    active_dhw_write_setpoint,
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
        if self._galevo:
            # The feature reflects the setpoint the control would write right
            # now: a read-only economy target is not editable in its window
            # just because comfort is writable, and a writable economy target
            # is not hidden because comfort is locked. A combined mode change
            # cannot rescue writability — mode and target are only ever
            # written separately.
            route = active_dhw_write_setpoint(self.coordinator.data, dt_util.now())
            if route == DHW_SETPOINT_REDUCED:
                target_ready = (
                    plant.galevo_dhw_temperature_write_error(comfort=False, reduced=True) is None
                )
            elif route is not None:
                target_ready = plant.galevo_dhw_temperature_write_error(comfort=True) is None
            else:
                target_ready = False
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
        """Return the target the controller currently heats the tank toward.

        In Time Based mode the schedule decides between the comfort and the
        reduced setpoint — and a manual boost always heats toward comfort —
        while the plain reported target stays at the comfort value through
        economy windows. Modes without a schedule keep the static target.
        """
        return effective_dhw_target_temperature(self.coordinator.data, dt_util.now())

    if not hasattr(WaterHeaterEntity, "native_temperature_unit"):
        # Core before 2026.11 reads the original property names.
        _attr_temperature_unit = _attr_native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    def _displayed_setpoint(self) -> NumericVariable:
        """Return the setpoint variable behind the displayed target.

        Bounds and step must belong to the value the user sees and edits: in
        an economy window the control displays and writes the reduced
        setpoint, so the reduced variable supplies the limits — not the
        comfort variable, whose bounds would silently permit edits the write
        validation then rejects. The target property already resolves the
        always-active variable for the modes without a schedule.
        """
        plant = self.coordinator.data.plant
        if (
            self._galevo
            and active_dhw_write_setpoint(self.coordinator.data, dt_util.now())
            == DHW_SETPOINT_REDUCED
        ):
            return plant.dhw_reduced_temperature
        return plant.dhw_target_temperature

    def _companion_limit(self) -> tuple[float | None, float | None]:
        """Return the floor and cap the partner setpoint imposes on edits.

        The comfort/reduced pair is validated together before any write: a
        reduced edit can never exceed the current comfort value and a comfort
        edit can never drop below the current reduced value. Offering those
        values in the UI would invite edits the validation then rejects. The
        always-active setpoint is a single value without a partner, so modes
        without a schedule impose no companion limit.
        """
        plant = self.coordinator.data.plant
        if not self._galevo or plant.dhw_mode.value == DHW_MODE_PERFORMANCE:
            return None, None
        if active_dhw_write_setpoint(self.coordinator.data, dt_util.now()) == DHW_SETPOINT_REDUCED:
            return None, plant.dhw_comfort_temperature.value
        return plant.dhw_reduced_temperature.value, None

    @property
    def min_temp(self) -> float:
        minimum = self._displayed_setpoint().minimum
        floor, _ = self._companion_limit()
        if floor is not None:
            minimum = floor if minimum is None else max(minimum, floor)
        return minimum if minimum is not None else 5.0

    @property
    def max_temp(self) -> float:
        maximum = self._displayed_setpoint().maximum
        _, cap = self._companion_limit()
        if cap is not None:
            maximum = cap if maximum is None else min(maximum, cap)
        return maximum if maximum is not None else 65.0

    @property
    def target_temperature_step(self) -> float | None:
        return self._displayed_setpoint().step or 0.5

    @property
    def current_operation(self) -> str | None:
        """Return a stable Home Assistant operation value."""
        return dhw_operation(self.coordinator.data.plant.dhw_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the displayed target, routed to the setpoint the user sees.

        The control displays the schedule-aware effective target, so the edit
        has to reach the setpoint behind that display: an economy-window edit
        goes to the reduced setpoint and leaves the next comfort period
        untouched, a comfort-window or boost edit goes to the comfort
        setpoint. A supplied operation mode matching the current one is a
        plain temperature edit; a genuine mode change combined with a
        temperature is rejected on Galevo, because the target mode's schedule
        state cannot be known before the mode applies — the caller applies
        the mode first and then edits the target against the settled display.
        The routing itself is re-evaluated by the coordinator under the
        gateway lock against the fresh read, so a boundary crossing in
        flight cannot redirect the edit either. Time Based mode with an
        undecidable period rejects the edit: guessing a setpoint there could
        silently retarget the wrong period. Non-Galevo plants always write
        comfort and still allow combined mode changes.
        """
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
            current = self.coordinator.data.plant.dhw_mode.value
            if current is not None and mode == current:
                # Reiterating the active mode is a plain temperature edit and
                # must not bypass the schedule-aware routing.
                mode = None
            elif self._galevo:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="target_combined_mode_change"
                )
        if mode is None and self._galevo:
            setpoint = active_dhw_write_setpoint(self.coordinator.data, dt_util.now())
            if setpoint is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="target_period_unknown"
                )
            await self.coordinator.async_set_galevo_dhw_routed_target(
                float(temperature), expected_setpoint=setpoint
            )
            return
        await self.coordinator.async_set_dhw(comfort=float(temperature), mode=mode)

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
