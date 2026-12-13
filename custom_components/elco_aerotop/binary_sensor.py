"""Binary sensors for ELCO Aerotop."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity
from homeassistant.util import dt as dt_util

from .capabilities import supports_cooling, supports_room_sensor
from .const import (
    BSB_LIVE_POINTS,
    CONF_DHW_HYSTERESIS_CHARGING,
    SYSTEM_TYPE_BSB,
    SYSTEM_TYPE_GALEVO,
)
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .galevo import (
    dhw_charging_inputs_available,
    dhw_flow_estimate_inputs_available,
    effective_dhw_target_temperature,
    estimated_dhw_charging,
)
from .models import ElcoData, bsb_live_number, galevo_item_available


def _system_boolean(data: ElcoData, item_id: str, zone: int = 0) -> bool | None:
    item = data.discovery.system_item(item_id, zone)
    if not item or not galevo_item_available(item):
        return None
    value = item.get("value")
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return bool(value)
    return None


def _heat_pump_running(data: ElcoData) -> bool | None:
    return (
        data.plant.heat_pump_on
        if data.plant.heat_pump_on is not None
        else _system_boolean(data, "IsHeatingPumpOn")
    )


def _gateway_online(data: ElcoData) -> bool | None:
    header = data.discovery.plant_header
    value = header.get("gwOnline", header.get("GwOnline", header.get("online")))
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in {"true", "online", "1"}:
            return True
        if normalized in {"false", "offline", "0"}:
            return False
    return None


def _controller_error(data: ElcoData) -> bool | None:
    errors = data.discovery.bus_errors
    return bool(errors) if errors is not None else None


class ElcoBinarySensor(ElcoAerotopEntity, BinarySensorEntity):
    def __init__(
        self,
        coordinator: ElcoDataUpdateCoordinator,
        key: str,
        value_fn: Callable[[ElcoData], bool | None],
        device_class: BinarySensorDeviceClass = BinarySensorDeviceClass.RUNNING,
        entity_category: EntityCategory | None = None,
        enabled_default: bool = True,
        *,
        zone_number: int | None = None,
    ) -> None:
        super().__init__(coordinator, key, zone_number=zone_number)
        self._attr_device_class = device_class
        self._attr_entity_category = entity_category
        self._attr_entity_registry_enabled_default = enabled_default
        self._value_fn = value_fn

    @property
    def is_on(self) -> bool | None:
        return self._value_fn(self.coordinator.data)


class ElcoDhwOutputSensor(ElcoBinarySensor):
    """Report hot-water output activity only while a valid reading is available.

    BSB plants expose the measured Q3 output command; Galevo EM20 plants use the
    integration's charging estimate instead. Both share this availability rule.
    """

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None


# Restored charging states are only comparable across a restart while the
# effective target roughly matches: a target that moved by more than this
# tolerance since the state was published — a schedule or comfort edit, a
# mode change — invalidates the hysteresis position the state was taken from.
_RESTORE_TARGET_TOLERANCE = 2.0


@dataclass
class ChargingRestoreData(ExtraStoredData):
    """The effective target a published charging state was evaluated against."""

    target: float | None

    def as_dict(self) -> dict[str, Any]:
        return {"target": self.target}


class ElcoDhwChargingEstimateSensor(RestoreEntity, ElcoDhwOutputSensor):
    """Report hot-water charging, by flow estimate or by tank hysteresis.

    The default source is the flow excess over the heating-circuit setpoint,
    the integration's long-standing estimate. The flow reading arrives in a
    background menu batch while the setpoint rides the core snapshot, so the
    estimate recomputes only when the coordinator's batch sequence advances
    and holds the last sound pairing in between — recomputing on a core-only
    update would pair a fresh setpoint with a stale carried-over flow, a
    combination the plant never had. The tank-temperature hysteresis — the
    variable the controller itself switches on — takes over when the user
    opts in through the integration options, and only on Galevo systems,
    where the schedule-aware effective target exists at all: the controller
    enters charging when the tank drops about 7 K below that target and stays
    until the target is reached again. The coordinator-owned tracker mirrors
    the hysteresis on every core snapshot regardless of the active source, so
    switching the option never strands the machine mid-episode.

    Restoring is a hysteresis concern alone — the flow estimate is stateless
    — and even there a retained state is memory, not a current measurement:
    it seeds the tracker only once the live effective target is known to
    still match the target the state was recorded against.
    """

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(
            coordinator,
            "dhw_charging",
            lambda _: None,
            enabled_default=False,
        )
        self._pairing: bool | None = None
        self._pairing_sequence = coordinator.em20_status_sequence
        self._pending_restore: tuple[bool, float | None] | None = None

    @property
    def _hysteresis_active(self) -> bool:
        entry = self.coordinator.config_entry
        data = self.coordinator.data
        return (
            entry is not None
            and entry.options.get(CONF_DHW_HYSTERESIS_CHARGING, False)
            and data is not None
            and data.discovery.system_type == SYSTEM_TYPE_GALEVO
        )

    @property
    def is_on(self) -> bool | None:
        if self._hysteresis_active:
            return self.coordinator.dhw_charging_tracker.charging
        return self._pairing

    @property
    def available(self) -> bool:
        data = self.coordinator.data
        if not (super().available and data is not None):
            return False
        if self._hysteresis_active:
            return dhw_charging_inputs_available(data, dt_util.now())
        return dhw_flow_estimate_inputs_available(data)

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        """Carry the effective target the state was evaluated against."""
        data = self.coordinator.data
        target = (
            effective_dhw_target_temperature(data, dt_util.now())
            if data is not None and self._hysteresis_active
            else None
        )
        return ChargingRestoreData(target)

    async def async_added_to_hass(self) -> None:
        """Hold the restored state until the live target can validate it."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None or last.state not in ("on", "off"):
            return
        target: float | None = None
        extra = await self.async_get_last_extra_data()
        if extra is not None:
            raw = extra.as_dict().get("target")
            target = float(raw) if isinstance(raw, int | float) else None
        self._pending_restore = (last.state == "on", target)
        self._try_seed()

    @callback
    def _handle_coordinator_update(self) -> None:
        sequence = self.coordinator.em20_status_sequence
        if sequence != self._pairing_sequence:
            self._pairing_sequence = sequence
            data = self.coordinator.data
            self._pairing = estimated_dhw_charging(data) if data is not None else None
        self._try_seed()
        super()._handle_coordinator_update()

    def _try_seed(self) -> None:
        """Seed the tracker once the live target confirms the restored one.

        The seed waits for the first snapshot with a decidable target: only
        then can the comparison tell a restart that changed nothing from one
        that invalidated the hysteresis position. A restored state without a
        recorded target — written before this mechanism existed — seeds
        unconditionally, matching the long-standing behavior.
        """
        if self._pending_restore is None:
            return
        data = self.coordinator.data
        if data is None or not self._hysteresis_active:
            return
        current = effective_dhw_target_temperature(data, dt_util.now())
        if current is None:
            return
        charging, restored_target = self._pending_restore
        if restored_target is None or abs(current - restored_target) <= _RESTORE_TARGET_TOLERANCE:
            self.coordinator.dhw_charging_tracker.seed(charging)
        self._pending_restore = None


class ElcoControllerErrorBinarySensor(ElcoBinarySensor):
    """Expose the controller error state and its current error records."""

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.discovery.bus_errors is not None

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        errors = self.coordinator.data.discovery.bus_errors
        return {"errors": errors[:10]} if errors is not None else {}


class ElcoBsbGeneratorReadingProblem(ElcoAerotopEntity, BinarySensorEntity):
    """Flag suspect generator samples while preserving the original readings."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def _issues(self) -> list[str] | None:
        points = self.coordinator.data.discovery.bsb_live_points
        power = bsb_live_number(points.get(BSB_LIVE_POINTS["heat_pump_electrical_input_power"]))
        cop = bsb_live_number(points.get(BSB_LIVE_POINTS["heat_pump_instantaneous_cop"]))
        issues: list[str] = []
        if power is not None and power < 0:
            issues.append("negative_electrical_input_power")
        # RVS61 lists a 0–20 range for 8398, independent of the range for 3116.
        if cop is not None and not 0 <= cop <= 20:
            issues.append("instantaneous_cop_out_of_range")
        if issues or (power is not None and cop is not None):
            return issues
        return None

    @property
    def is_on(self) -> bool | None:
        issues = self._issues
        return bool(issues) if issues is not None else None

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    @property
    def extra_state_attributes(self) -> dict[str, list[str]] | None:
        issues = self._issues
        return {"issues": issues} if issues is not None else None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    async_setup_platform_entities(entry, async_add_entities, _create_entities)


def _create_entities(
    coordinator: ElcoDataUpdateCoordinator,
    async_add_entities,
) -> None:
    data = coordinator.data
    features = data.discovery.features
    entities: list[BinarySensorEntity] = []
    if data.discovery.system_type == SYSTEM_TYPE_BSB and features.get("hpSys") is True:
        output = ElcoDhwOutputSensor(
            coordinator, "dhw_output_active", lambda _: coordinator.dhw_output_active
        )
        if coordinator.dhw_output_active is not None or output.has_registry_entry("binary_sensor"):
            entities.append(output)
        quality = ElcoBsbGeneratorReadingProblem(coordinator, "generator_reading_problem")
        if quality.is_on is not None or quality.has_registry_entry("binary_sensor"):
            entities.append(quality)

    if data.discovery.system_type == SYSTEM_TYPE_GALEVO and features.get("hasEm20") is True:
        # The estimate is opt-in while its accuracy is evaluated upstream.
        charging = ElcoDhwChargingEstimateSensor(coordinator)
        if (
            dhw_flow_estimate_inputs_available(data)
            or dhw_charging_inputs_available(data, dt_util.now())
            or charging.has_registry_entry("binary_sensor")
        ):
            entities.append(charging)

    if _gateway_online(data) is not None:
        entities.append(
            ElcoBinarySensor(
                coordinator,
                "gateway_online",
                _gateway_online,
                device_class=BinarySensorDeviceClass.CONNECTIVITY,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

    controller_error = ElcoControllerErrorBinarySensor(
        coordinator,
        "controller_error",
        _controller_error,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    )
    if data.discovery.bus_errors is not None or controller_error.has_registry_entry(
        "binary_sensor"
    ):
        entities.append(controller_error)

    if features.get("hpSys") or _heat_pump_running(data) is not None:
        entities.append(
            ElcoBinarySensor(
                coordinator,
                "heat_pump_running",
                _heat_pump_running,
            )
        )
    has_boiler = bool(
        features.get("hasBoiler")
        or features.get("convBoiler")
        or features.get("commBoiler")
        or data.plant.flame_on is True
    )
    if has_boiler:
        entities.append(
            ElcoBinarySensor(
                coordinator,
                "flame_on",
                lambda state: state.plant.flame_on,
            )
        )
    if not features.get("dhwHidden", False):
        entities.append(
            ElcoBinarySensor(
                coordinator,
                "dhw_enabled",
                lambda state: state.plant.dhw_enabled,
                entity_category=EntityCategory.DIAGNOSTIC,
                enabled_default=False,
            )
        )

    for item_id, key, entity_category, enabled_default in (
        (
            "AutomaticThermoregulation",
            "automatic_thermoregulation",
            EntityCategory.DIAGNOSTIC,
            True,
        ),
        ("IsQuite", "quiet_mode", EntityCategory.DIAGNOSTIC, True),
        ("IsDhwBoost", "dhw_boost", None, True),
        (
            "IsResistorOn",
            "resistor_on",
            EntityCategory.DIAGNOSTIC,
            True,
        ),
        ("Holiday", "holiday_active", EntityCategory.DIAGNOSTIC, True),
    ):
        if data.discovery.system_item(item_id) is None:
            continue
        entities.append(
            ElcoBinarySensor(
                coordinator,
                key,
                lambda state, source=item_id: _system_boolean(state, source),
                entity_category=entity_category,
                enabled_default=enabled_default,
            )
        )

    plant_error_specs = (
        (
            "outside_temperature_error",
            data.plant.outside_temperature_error,
            "outside_temperature_error",
        ),
        (
            "dhw_temperature_error",
            data.plant.dhw_temperature_error,
            "dhw_temperature_error",
        ),
    )
    for key, current_value, attribute in plant_error_specs:
        probe_present = (
            data.plant.has_outside_temperature_probe is True
            if key == "outside_temperature_error"
            else data.plant.has_dhw_temperature_probe is True
        )
        if current_value is None and not probe_present:
            continue
        if key == "outside_temperature_error" and data.plant.has_outside_temperature_probe is False:
            continue
        if key == "dhw_temperature_error" and data.plant.has_dhw_temperature_probe is False:
            continue
        entities.append(
            ElcoBinarySensor(
                coordinator,
                key,
                lambda state, field=attribute: getattr(state.plant, field),
                BinarySensorDeviceClass.PROBLEM,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

    for zone_number, zone in data.zones.items():
        has_cooling = supports_cooling(features, zone)
        zone_specs = (
            (
                "heat_request",
                zone.heat_or_cool_request,
                "heat_or_cool_request",
                None,
                True,
            ),
            (
                "heating_active",
                zone.heating_active,
                "heating_active",
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "cooling_active",
                zone.cooling_active,
                "cooling_active",
                EntityCategory.DIAGNOSTIC,
                False,
            ),
        )
        for (
            key_suffix,
            current_value,
            attribute,
            entity_category,
            enabled_default,
        ) in zone_specs:
            if current_value is None:
                continue
            if key_suffix == "cooling_active" and not has_cooling:
                continue
            entities.append(
                ElcoBinarySensor(
                    coordinator,
                    key_suffix,
                    lambda state, zone_id=zone_number, field=attribute: getattr(
                        state.zones[zone_id], field
                    ),
                    entity_category=entity_category,
                    enabled_default=enabled_default,
                    zone_number=zone_number,
                )
            )
        if data.discovery.system_item("IsZonePilotOn", zone_number) is not None:
            entities.append(
                ElcoBinarySensor(
                    coordinator,
                    "pilot",
                    lambda state, zone_id=zone_number: _system_boolean(
                        state, "IsZonePilotOn", zone_id
                    ),
                    entity_category=EntityCategory.DIAGNOSTIC,
                    enabled_default=False,
                    zone_number=zone_number,
                )
            )
        if supports_room_sensor(zone) and zone.room_temperature_error is not None:
            entities.append(
                ElcoBinarySensor(
                    coordinator,
                    "room_temperature_error",
                    lambda state, zone_id=zone_number: state.zones[zone_id].room_temperature_error,
                    BinarySensorDeviceClass.PROBLEM,
                    entity_category=EntityCategory.DIAGNOSTIC,
                    zone_number=zone_number,
                )
            )
    async_add_entities(entities)
