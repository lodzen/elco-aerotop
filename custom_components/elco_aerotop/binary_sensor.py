"""Binary sensors for ELCO Aerotop."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory

from .capabilities import supports_cooling, supports_room_sensor
from .const import BSB_LIVE_POINTS, SYSTEM_TYPE_BSB, SYSTEM_TYPE_GALEVO
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .galevo import dhw_charging_inputs_available, estimated_dhw_charging
from .models import ElcoData, bsb_live_number, galevo_item_available


def _system_boolean(data: ElcoData, item_id: str, zone: int = 0) -> bool | None:
    item = data.discovery.system_item(item_id, zone)
    if not item or not galevo_item_available(item):
        return None
    value = item.get("value")
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float) and value in (0, 1):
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


class ElcoDhwChargingEstimateSensor(ElcoDhwOutputSensor):
    """Publish the estimate only for pairings backed by a completed EM20 batch.

    The flow reading arrives in a background menu batch while the heating
    setpoint rides the core snapshot, and every core snapshot carries the
    last batch's flow forward. Recomputing on a core-only update would pair
    a fresh setpoint with that stale carried-over flow — a combination the
    plant never had — and can emit a transient false transition that fires
    automations before the batch catches up. The sensor therefore recomputes
    only when the coordinator's batch sequence advances and holds the last
    sound pairing in between, at the cost of publishing at most once per
    batch. Adopting the sequence current at creation time defers the first
    computation to the next completed batch, because the data present at
    creation may already pair a newer setpoint with an older flow.
    """

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "dhw_charging", estimated_dhw_charging, enabled_default=False)
        self._pairing: bool | None = None
        self._pairing_sequence = coordinator.em20_status_sequence

    @property
    def is_on(self) -> bool | None:
        if self.coordinator.use_tank_charging:
            return self.coordinator.tank_charging.state
        return self._pairing

    @property
    def available(self) -> bool:
        data = self.coordinator.data
        return (
            super().available
            and data is not None
            and (self.coordinator.use_tank_charging or dhw_charging_inputs_available(data))
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        sequence = self.coordinator.em20_status_sequence
        if sequence != self._pairing_sequence:
            self._pairing_sequence = sequence
            data = self.coordinator.data
            self._pairing = estimated_dhw_charging(data) if data is not None else None
        super()._handle_coordinator_update()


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
            dhw_charging_inputs_available(data)
            or (coordinator.use_tank_charging and data.plant.dhw_current_temperature is not None)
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

    running = ElcoBinarySensor(coordinator, "heat_pump_running", _heat_pump_running)
    if running.confirmed("binary_sensor", running.is_on is not None):
        entities.append(running)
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
        enabled = ElcoBinarySensor(
            coordinator,
            "dhw_enabled",
            lambda state: state.plant.dhw_enabled,
            entity_category=EntityCategory.DIAGNOSTIC,
            enabled_default=False,
        )
        if enabled.confirmed("binary_sensor", enabled.is_on is not None):
            entities.append(enabled)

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
        item_sensor = ElcoBinarySensor(
            coordinator,
            key,
            lambda state, source=item_id: _system_boolean(state, source),
            entity_category=entity_category,
            enabled_default=enabled_default,
        )
        if item_sensor.confirmed(
            "binary_sensor", item_sensor.is_on is not None, probe="system_items"
        ):
            entities.append(item_sensor)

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
        if _system_boolean(data, "IsZonePilotOn", zone_number) is not None:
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
