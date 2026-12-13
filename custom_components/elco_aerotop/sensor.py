"""Sensors for ELCO Aerotop."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, tzinfo
from math import isfinite
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.util import dt as dt_util

from .capabilities import supports_cooling, supports_room_sensor
from .const import (
    BSB_DISCOVERY_GROUPS,
    BSB_ENERGY_HISTORY_ADDRESSES,
    BSB_ENTITY_ADDRESSES,
    BSB_LIVE_POINTS,
    BSB_METERING_GROUPS,
    SYSTEM_TYPE_BSB,
    SYSTEM_TYPE_GALEVO,
)
from .control_mapping import dhw_operation
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .galevo import (
    DHW_SETPOINT_COMFORT,
    DHW_SETPOINT_REDUCED,
    EM20_BACKUP_HEAT_STATES,
    EM20_MODE_STATES,
    dhw_scheduled_period,
    effective_dhw_target_temperature,
    em20_enum_state,
    em20_flow_temperature,
    em20_item_number,
    menu_item_number,
    system_item_number,
)
from .models import (
    ElcoData,
    NumericVariable,
    bsb_energy_value,
    bsb_live_number,
    bsb_point_available,
    bsb_point_date,
    bsb_point_datetime,
    bsb_point_field_value,
    bsb_point_value,
    bsb_runtime_hours,
    galevo_item_available,
    parse_number,
)
from .pressure import heating_circuit_pressure

_BSB_PROBES = {
    address: f"bsb_points:{group}"
    for group, addresses in BSB_DISCOVERY_GROUPS.items()
    for address in addresses
}


class ElcoSensor(ElcoAerotopEntity, SensorEntity):
    """A coordinator-backed ELCO sensor."""

    def __init__(
        self,
        coordinator: ElcoDataUpdateCoordinator,
        key: str,
        value_fn: Callable[[ElcoData], date | datetime | float | int | str | None],
        *,
        address: str | None = None,
        probe: str | None = None,
        temperature: bool = False,
        temperature_delta: bool = False,
        pressure: bool = False,
        entity_category: EntityCategory | None = None,
        measurement: bool = False,
        energy: bool = False,
        energy_total: bool = True,
        date_sensor: bool = False,
        timestamp_sensor: bool = False,
        available_fn: Callable[[ElcoData], bool] | None = None,
        enabled_default: bool = True,
        zone_number: int | None = None,
        translation_key: str | None = None,
        translation_placeholders: dict[str, str] | None = None,
        enum_options: list[str] | None = None,
    ) -> None:
        super().__init__(
            coordinator,
            key,
            zone_number=zone_number,
            translation_key=translation_key,
            translation_placeholders=translation_placeholders,
        )
        self._address = address
        self._probe = probe or (_BSB_PROBES.get(address) if address else None)
        self._value_fn = value_fn
        self._available_fn = available_fn
        self._attr_entity_category = entity_category
        self._attr_entity_registry_enabled_default = enabled_default
        if enum_options is not None:
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = enum_options
        elif temperature:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif temperature_delta:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE_DELTA
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif pressure:
            self._attr_device_class = SensorDeviceClass.PRESSURE
            self._attr_native_unit_of_measurement = UnitOfPressure.BAR
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif measurement:
            self._attr_state_class = SensorStateClass.MEASUREMENT

        if energy:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
            if energy_total:
                self._attr_state_class = SensorStateClass.TOTAL
        elif date_sensor:
            self._attr_device_class = SensorDeviceClass.DATE
        elif timestamp_sensor:
            self._attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> date | datetime | float | int | str | None:
        if self._address and not _bsb_available(self.coordinator.data, self._address):
            return None
        return self._value_fn(self.coordinator.data)

    def is_supported(self) -> bool:
        """For optional sources the decoder itself supplies positive evidence."""
        if self._address is None and self._probe is None:
            return True
        value = self.native_value
        return self.confirmed(
            "sensor",
            value is not None and value != "",
            address=self._address,
            probe=self._probe,
        )

    @property
    def available(self) -> bool:
        """Return dynamic source availability without removing the entity."""
        if self._address and not _bsb_available(self.coordinator.data, self._address):
            return False
        return super().available and (
            self._available_fn(self.coordinator.data) if self._available_fn else True
        )


class ElcoBsbCircuitTemperature(ElcoSensor):
    """Remember a gateway-confirmed circuit reading across polls and restarts."""

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, key: str, item_id: str) -> None:
        self.item_id = item_id
        super().__init__(coordinator, key, self._temperature, temperature=True)

    def _temperature(self, data: ElcoData) -> float | None:
        return system_item_number(data, self.item_id)

    @property
    def capability_attributes(self) -> dict[str, Any]:
        # HA persists these attributes in the registry, including for disabled entities.
        return {**(super().capability_attributes or {}), "elco_circuit_item_confirmed": True}

    def is_supported(self) -> bool:
        data = self.coordinator.data
        item = data.discovery.system_item(self.item_id) or {}
        flags = (item.get("available"), item.get("isAvailable"))
        return self.confirmed(
            "sensor",
            self._temperature(data) is not None
            or (galevo_item_available(item) and any(flag is True for flag in flags)),
            circuit=True,
            probe="system_items",
        )


class ElcoControllerStatusSensor(ElcoAerotopEntity, SensorEntity):
    """Expose the gateway's original status label together with the numeric BSB code."""

    @property
    def native_value(self) -> str | None:
        status = self.coordinator.heat_pump_controller_status
        return status.label if status else None

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.heat_pump_controller_status is not None

    @property
    def extra_state_attributes(self) -> dict[str, int] | None:
        status = self.coordinator.heat_pump_controller_status
        return {"status_code": status.code} if status else None


class ElcoBsbLiveSensor(ElcoAerotopEntity, SensorEntity):
    """One optional read-only generator diagnostic in Remocon engineering units."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, key: str, address: str) -> None:
        super().__init__(coordinator, key)
        self._address = address
        if key == "heat_pump_water_flow_rate":
            self._attr_device_class = SensorDeviceClass.VOLUME_FLOW_RATE
            self._attr_native_unit_of_measurement = UnitOfVolumeFlowRate.LITERS_PER_MINUTE
        elif key != "heat_pump_instantaneous_cop":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
        self._attr_suggested_unit_of_measurement = self.native_unit_of_measurement

    @property
    def native_value(self) -> float | None:
        return bsb_live_number(self.coordinator.data.discovery.bsb_live_points.get(self._address))

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None


class ElcoBsbMeteringSensor(ElcoAerotopEntity, SensorEntity):
    """Optional controller counters and metering readings."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, key: str, address: str) -> None:
        super().__init__(coordinator, key)
        self._address = address
        self._is_factor = key == "accumulated_performance_factor"
        self._is_start_count = key.endswith("_starts")
        self._attr_state_class = (
            SensorStateClass.MEASUREMENT if self._is_factor else SensorStateClass.TOTAL_INCREASING
        )
        if key.endswith("_runtime"):
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.HOURS
        elif key.startswith("cumulative_"):
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    @property
    def native_value(self) -> float | int | None:
        point = self.coordinator.data.discovery.bsb_points.get(self._address)
        if self.native_unit_of_measurement == UnitOfTime.HOURS:
            return bsb_runtime_hours(point)
        if self._is_start_count:
            value = bsb_live_number(point)
            return int(value) if value is not None and value >= 0 and value.is_integer() else None
        return bsb_energy_value(point, factor=self._is_factor)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None


class ElcoLastSuccessfulUpdateSensor(ElcoAerotopEntity, SensorEntity):
    """Timestamp the latest successful core Remocon data capture."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "last_successful_update")

    @property
    def native_value(self) -> datetime | None:
        """Return the latest successful capture time."""
        return self.coordinator.last_successful_update

    @property
    def available(self) -> bool:
        """Keep the last good timestamp visible during later update failures."""
        return self.native_value is not None

    async def async_added_to_hass(self) -> None:
        """Listen for captures even when all plant values are unchanged."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_add_successful_update_listener(self.async_write_ha_state)
        )


class ElcoGalevoEstimatedJazSensor(ElcoAerotopEntity, SensorEntity):
    """Estimated yearly performance for space heating and hot water."""

    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "galevo_estimated_jaz")

    @property
    def native_value(self) -> float | None:
        """Return delivered heat divided by electricity for the same year."""
        report = self.coordinator.galevo_annual_metering
        return report.performance_factor if report is not None else None

    @property
    def available(self) -> bool:
        """Require a complete report for the previous calendar year."""
        return super().available and self.coordinator.galevo_annual_metering is not None

    @property
    def extra_state_attributes(self) -> dict[str, int] | None:
        """Expose the calendar year represented by the value."""
        report = self.coordinator.galevo_annual_metering
        return {"year": report.year} if report is not None else None


class ElcoDhwScheduleSensor(ElcoAerotopEntity, SensorEntity):
    """Weekly-program hot-water period, flipping locally at window boundaries.

    The cached weekly program is static between discovery refreshes, so the
    period at any moment is computable without gateway traffic. The boundary
    wakeup itself lives in the coordinator: one shared point-in-time tracker
    republishes the unchanged snapshot exactly at the next slice start, so
    every schedule-aware consumer flips together — and the handling keeps
    working when this entity is disabled.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [DHW_SETPOINT_COMFORT, DHW_SETPOINT_REDUCED]

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "dhw_scheduled_period")

    @property
    def native_value(self) -> str | None:
        """Evaluate the cached weekly program at the current local time."""
        data = self.coordinator.data
        if data is None:
            return None
        return dhw_scheduled_period(data, dt_util.now())

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None


def _bsb_value(data: ElcoData, address: str) -> str | float | None:
    value = bsb_point_value(data.discovery.bsb_points.get(address))
    if isinstance(value, str):
        return value.strip() or None
    return parse_number(value)


def _bsb_temperature(data: ElcoData, address: str) -> float | None:
    point = data.discovery.bsb_points.get(address)
    if not isinstance(point, dict) or point.get("unit") not in (None, "", "°C", "C"):
        return None
    value = _bsb_value(data, address)
    if isinstance(value, str):
        value = value.removesuffix("°C")
    return parse_number(value)


def _has_system_item(data: ElcoData, item_id: str, zone: int = 0) -> bool:
    return system_item_number(data, item_id, zone) is not None


def _system_item_label(data: ElcoData, item_id: str, zone: int = 0) -> str | float | None:
    """Return the localized enum label of a data item, else its raw value."""
    item = data.discovery.system_item(item_id, zone)
    if not item or not galevo_item_available(item):
        return None
    value = parse_number(item.get("value"))
    labels = item.get("optTexts")
    options = item.get("options")
    if value is not None and isinstance(labels, list) and isinstance(options, list):
        for index, option in enumerate(options):
            if index < len(labels) and parse_number(option) == value:
                return str(labels[index])
    return value


# eWeather enum from the mobile app (data.local.models.eWeather): day values
# 0-8 plus the +128 night variants; the Weather data item carries no optTexts.
_GALEVO_WEATHER_LABELS = {
    0: "Unavailable",
    1: "Clear",
    2: "Variable",
    3: "Cloudy",
    4: "Rainy",
    5: "Rainstorm",
    6: "Snow",
    7: "Fog",
    8: "Windy",
    128: "Unavailable by night",
    129: "Clear by night",
    130: "Variable by night",
    131: "Cloudy by night",
    132: "Rainy by night",
    133: "Rainstorm by night",
    134: "Snow by night",
    135: "Fog by night",
    136: "Windy by night",
    137: "Invalid",
}


def _galevo_weather_label(data: ElcoData) -> str | float | None:
    """Return the eWeather condition name for the Weather item value."""
    value = _system_item_label(data, "Weather")
    if isinstance(value, str):
        return value
    if value is None:
        return None
    return _GALEVO_WEATHER_LABELS.get(int(value), value)


def _energy_sequence(data: ElcoData, kind: int, period: int) -> list[float | None]:
    """Return one consumption series' kWh buckets (oldest first)."""
    for sequence in data.discovery.energy_sequences:
        if sequence.get("k") == kind and sequence.get("p") == period:
            values = sequence.get("v")
            if isinstance(values, list):
                return [
                    float(v)
                    if isinstance(v, int | float) and not isinstance(v, bool) and isfinite(v)
                    else None
                    for v in values
                ]
    return []


def _energy_sum(values: list[float | None], bucket_count: int) -> float | None:
    present = [value for value in values if value is not None]
    if len(values) != bucket_count or len(present) != bucket_count:
        return None
    return sum(present)


def _energy_value(data: ElcoData, kind: int, period: int, window: str) -> float | None:
    values = _energy_sequence(data, kind, period)
    # The monthly report ends with the latest completed month.
    if window == "last_month":
        return values[-1] if values else None
    if window == "last_12_complete_months":
        return _energy_sum(values[-12:], 12)
    return _energy_sum(values, 24 if period == 1 else 7)


def _annual_value(data: ElcoData, address: str, *, factor: bool = False) -> float | None:
    """Annual records accept zero but never negative totals or unrelated units."""
    point = data.discovery.bsb_points.get(address)
    if not isinstance(point, dict):
        return None
    if point.get("unit") not in (None, "", "-" if factor else "kWh"):
        return None
    if "valueAsNumber" not in point and "valueAsString" not in point:
        point = {**point, "valueAsNumber": bsb_point_value(point)}
    value = bsb_live_number(point, unit=None if factor else "kWh")
    return value if value is not None and value >= 0 else None


def _galevo_circuit_flow(data: ElcoData) -> float | None:
    if data.discovery.features.get("hasEm20") is True:
        return em20_flow_temperature(data)
    return system_item_number(data, "ChFlowTemp")


def _bsb_available(data: ElcoData, address: str) -> bool:
    return bsb_point_available(data.discovery.bsb_points.get(address))


def _controller_clock(data: ElcoData, timezone: tzinfo) -> datetime | None:
    value = bsb_point_datetime(data.discovery.bsb_points.get("327691"))
    return value.replace(tzinfo=timezone) if value is not None else None


def _zone_temperature_value(data: ElcoData, zone_number: int, attribute: str) -> float | None:
    value = getattr(data.zones[zone_number], attribute)
    if isinstance(value, NumericVariable):
        value = value.value
    if attribute.endswith("holiday_temperature") and value == 0:
        return None
    return value


def _plant_location(data: ElcoData) -> str | None:
    location = data.discovery.plant_metadata.get("location")
    if not isinstance(location, dict):
        return None
    locality = " ".join(
        str(value) for value in (location.get("postalCode"), location.get("cityName")) if value
    )
    parts = [location.get("addr"), locality or None, location.get("country")]
    rendered = ", ".join(str(part) for part in parts if part)
    return rendered or None


def _mapping_value(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if mapping.get(key) not in (None, ""):
            return mapping[key]
    return None


def _plant_header_value(data: ElcoData, *keys: str) -> Any:
    return _mapping_value(data.discovery.plant_header, *keys)


def _plant_user_value(data: ElcoData, *keys: str) -> Any:
    return _mapping_value(data.discovery.plant_user_data, *keys)


def _plant_owner(data: ElcoData) -> str | None:
    first_name = _plant_user_value(data, "firstName", "FirstName")
    last_name = _plant_user_value(data, "lastName", "LastName")
    rendered = " ".join(str(value).strip() for value in (first_name, last_name) if value)
    return rendered or None


def _plant_status(data: ElcoData) -> str | None:
    status = _plant_header_value(data, "errorText", "ErrorText", "status", "Status")
    if isinstance(status, str):
        label, separator, value = status.partition(":")
        if separator and label.strip().casefold() == "status":
            return value.strip() or None
        return status.strip() or None
    error_type = _plant_header_value(data, "errorType", "ErrorType")
    if isinstance(error_type, bool) or not isinstance(error_type, int | str):
        return None
    if error_type == 0:
        return "OK"
    return str(error_type)


def _appliance_serial(data: ElcoData) -> str | None:
    header_value = _plant_header_value(
        data,
        "applianceSerial",
        "ApplianceSerial",
        "productSerialNumber",
        "ProductSerialNumber",
    )
    if header_value is not None:
        return str(header_value)
    boiler_data = data.discovery.bsb_boiler_data
    if not isinstance(boiler_data, dict):
        return None
    value = _mapping_value(
        boiler_data,
        "applianceSerial",
        "serialNumber",
        "productSerialNumber",
        "serial",
    )
    return str(value) if value is not None else None


def _monitoring_section(data: ElcoData) -> dict[str, Any]:
    payload = data.discovery.automated_monitoring
    if not isinstance(payload, dict):
        return {}
    section = payload.get("automatedMonitoring")
    return section if isinstance(section, dict) else {}


def _predictive_maintenances(data: ElcoData) -> list[Any] | None:
    payload = data.discovery.automated_monitoring
    if not isinstance(payload, dict):
        return None
    notices = payload.get("predictiveMaintenances")
    return notices if isinstance(notices, list) else None


def _controller_error_count(data: ElcoData) -> int | None:
    errors = data.discovery.bus_errors
    return len(errors) if errors is not None else None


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
    entities: list[SensorEntity] = [ElcoLastSuccessfulUpdateSensor(coordinator)]
    controller_timezone = dt_util.get_time_zone(coordinator.hass.config.time_zone) or UTC
    # Entities backed by BSB data-point addresses (controller clock, heating-
    # circuit parameters, heat-pump temperatures, energy history) have no
    # equivalent on Galevo; register them only on BSB/unknown families.
    bsb_family = data.discovery.system_type != SYSTEM_TYPE_GALEVO

    if data.discovery.system_type == SYSTEM_TYPE_BSB and features.get("hpSys") is True:
        status = ElcoControllerStatusSensor(coordinator, "heat_pump_controller_status")
        if status.native_value is not None or status.has_registry_entry("sensor"):
            entities.append(status)
        for key, address in BSB_LIVE_POINTS.items():
            live_sensor = ElcoBsbLiveSensor(coordinator, key, address)
            if live_sensor.native_value is not None or live_sensor.has_registry_entry("sensor"):
                entities.append(live_sensor)
        for points in BSB_METERING_GROUPS.values():
            for key, address in points.items():
                meter = ElcoBsbMeteringSensor(coordinator, key, address)
                if meter.native_value is not None or meter.has_registry_entry("sensor"):
                    entities.append(meter)

    metadata_specs = (
        ("gateway_serial", "gwSerial"),
        ("plant_name", "plantName"),
        ("gateway_firmware", "gwFwVer"),
    )
    for key, field in metadata_specs:
        if not data.discovery.plant_metadata.get(field):
            continue
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, attribute=field: state.discovery.plant_metadata.get(attribute),
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

    if bsb_family:
        entities.append(
            ElcoSensor(
                coordinator,
                "controller_clock",
                lambda state: _controller_clock(state, controller_timezone),
                address="327691",
                timestamp_sensor=True,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

    header_sensor_specs = (
        (
            "appliance_model",
            lambda state: _plant_header_value(
                state, "applianceModel", "ApplianceModel", "model", "Model"
            ),
            True,
        ),
        ("plant_status", _plant_status, True),
        ("plant_owner", _plant_owner, True),
        (
            "account_language",
            lambda state: _plant_user_value(
                state, "emailLanguage", "EmailLanguage", "language", "Language"
            ),
            True,
        ),
        (
            "owner_phone",
            lambda state: _plant_user_value(state, "phone", "Phone"),
            False,
        ),
        (
            "owner_mobile_phone",
            lambda state: _plant_user_value(state, "mobilePhone", "MobilePhone"),
            False,
        ),
        ("appliance_serial", _appliance_serial, True),
    )
    for key, value_fn, enabled_default in header_sensor_specs:
        if value_fn(data) is None:
            continue
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                value_fn,
                entity_category=EntityCategory.DIAGNOSTIC,
                enabled_default=enabled_default,
            )
        )
    if _plant_location(data) is not None:
        entities.append(
            ElcoSensor(
                coordinator,
                "plant_location",
                _plant_location,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )
    controller_error_count = ElcoSensor(
        coordinator,
        "controller_error_count",
        _controller_error_count,
        entity_category=EntityCategory.DIAGNOSTIC,
        measurement=True,
        available_fn=lambda state: state.discovery.bus_errors is not None,
    )
    if data.discovery.bus_errors is not None or controller_error_count.has_registry_entry("sensor"):
        entities.append(controller_error_count)

    if (
        data.plant.outside_temperature is not None
        or data.plant.has_outside_temperature_probe is True
    ):
        entities.append(
            ElcoSensor(
                coordinator,
                "outside_temperature",
                lambda state: state.plant.outside_temperature,
                temperature=True,
            )
        )
    if (
        data.plant.dhw_current_temperature is not None
        or data.plant.has_dhw_temperature_probe is True
    ):
        entities.append(
            ElcoSensor(
                coordinator,
                "dhw_current_temperature",
                lambda state: state.plant.dhw_current_temperature,
                temperature=True,
            )
        )

    system_sensor_specs = (
        ("ChFlowTemp", "heating_circuit_flow_temperature"),
        ("ChFlowSetpointTemp", "heating_circuit_flow_setpoint_temperature"),
    )
    em20 = not bsb_family and features.get("hasEm20") is True
    for item_id, key in system_sensor_specs:
        if bsb_family:
            circuit_sensor = ElcoBsbCircuitTemperature(coordinator, key, item_id)
            entities.append(circuit_sensor)
            continue
        if item_id == "ChFlowTemp":
            entities.append(
                ElcoSensor(
                    coordinator,
                    key,
                    _galevo_circuit_flow,
                    temperature=True,
                    probe="system_items",
                    available_fn=lambda state: (
                        state.discovery.features.get("hasEm20") is not True
                        or _galevo_circuit_flow(state) is not None
                    ),
                )
            )
            continue
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, source=item_id: system_item_number(state, source),
                temperature=True,
                probe="system_items",
            )
        )

    if _has_system_item(data, "Weather"):
        entities.append(
            ElcoSensor(
                coordinator,
                "weather",
                _galevo_weather_label,
                entity_category=EntityCategory.DIAGNOSTIC,
            )
        )

    for item_id, key, entity_category, enabled_default in (
        (
            "BufferControlMode",
            "buffer_control_mode",
            EntityCategory.DIAGNOSTIC,
            False,
        ),
    ):
        if not _has_system_item(data, item_id):
            continue
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, source=item_id: _system_item_label(state, source),
                entity_category=entity_category,
                enabled_default=enabled_default,
            )
        )

    for item_id, key in (
        (
            "BufferTimeProgComfortHeatingTemp",
            "buffer_comfort_heating_temperature",
        ),
        (
            "BufferTimeProgEconomyHeatingTemp",
            "buffer_economy_heating_temperature",
        ),
        (
            "BufferTimeProgComfortCoolingTemp",
            "buffer_comfort_cooling_temperature",
        ),
        (
            "BufferTimeProgEconomyCoolingTemp",
            "buffer_economy_cooling_temperature",
        ),
    ):
        if not _has_system_item(data, item_id):
            continue
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, source=item_id: system_item_number(state, source),
                temperature=True,
                entity_category=EntityCategory.DIAGNOSTIC,
                enabled_default=False,
            )
        )

    # Bus-device inventory (Galevo remote/plants/{gw}/busDevices) arrives via
    # deferred discovery; availability follows the item list.
    if not bsb_family:
        entities.append(
            ElcoSensor(
                coordinator,
                "bus_devices",
                lambda state: (
                    ", ".join(
                        str(device.get("name"))
                        for device in state.discovery.bus_devices
                        if device.get("name")
                    )
                    or None
                ),
                entity_category=EntityCategory.DIAGNOSTIC,
                probe="bus_devices",
                available_fn=lambda state: bool(state.discovery.bus_devices),
            )
        )

    if not bsb_family:
        estimated_jaz = ElcoGalevoEstimatedJazSensor(coordinator)
        if coordinator.galevo_annual_metering is not None or estimated_jaz.has_registry_entry(
            "sensor"
        ):
            entities.append(estimated_jaz)

        for kind, slug in ((1, "heating"), (2, "dhw"), (3, "cooling")):
            for window, period in (
                ("last_24_hours", 1),
                ("last_7_days", 2),
                ("last_month", 4),
                ("last_12_complete_months", 4),
            ):
                entities.append(
                    ElcoSensor(
                        coordinator,
                        f"energy_{slug}_{window}",
                        lambda state, kind=kind, period=period, window=window: _energy_value(
                            state, kind, period, window
                        ),
                        energy=True,
                        energy_total=False,
                        probe="energy_sequences",
                        available_fn=lambda state, kind=kind, period=period, window=window: (
                            _energy_value(state, kind, period, window) is not None
                        ),
                    )
                )

        for item_id, key, is_temperature, enabled_default in (
            ("119", "gateway_signal_level", False, True),
            ("130", "online_outdoor_temperature", True, False),
        ):
            entities.append(
                ElcoSensor(
                    coordinator,
                    key,
                    lambda state, source=item_id: menu_item_number(state, source),
                    temperature=is_temperature,
                    measurement=not is_temperature,
                    probe="menu_items",
                    entity_category=EntityCategory.DIAGNOSTIC,
                    available_fn=lambda state, source=item_id: (
                        menu_item_number(state, source) is not None
                    ),
                    enabled_default=enabled_default,
                )
            )

        if em20:
            for item_id, key in (
                ("348", "heat_pump_flow_temperature"),
                ("341", "heat_pump_outside_air_temperature"),
            ):
                entities.append(
                    ElcoSensor(
                        coordinator,
                        key,
                        lambda state, source=item_id: em20_item_number(state, source),
                        temperature=True,
                        probe="menu_items",
                        available_fn=lambda state, source=item_id: (
                            em20_item_number(state, source) is not None
                        ),
                    )
                )

            for item_id, key, states in (
                ("340", "heat_pump_mode", EM20_MODE_STATES),
                ("337", "ch_backup_resistance", EM20_BACKUP_HEAT_STATES),
            ):
                entities.append(
                    ElcoSensor(
                        coordinator,
                        key,
                        lambda state, source=item_id, options=states: em20_enum_state(
                            state, source, options
                        ),
                        enum_options=list(dict.fromkeys(states.values())),
                        probe="menu_items",
                        available_fn=lambda state, source=item_id, options=states: (
                            em20_enum_state(state, source, options) is not None
                        ),
                    )
                )

        if _has_system_item(data, "PlantMode"):
            entities.append(
                ElcoSensor(
                    coordinator,
                    "plant_mode_status",
                    lambda state: _system_item_label(state, "PlantMode"),
                )
            )
        if data.plant.dhw_mode.value is not None:
            entities.append(
                ElcoSensor(
                    coordinator,
                    "dhw_operation",
                    lambda state: dhw_operation(state.plant.dhw_mode),
                )
            )
        if data.plant.dhw_target_temperature.value is not None:
            entities.append(
                ElcoSensor(
                    coordinator,
                    "dhw_target_temperature",
                    lambda state: state.plant.dhw_target_temperature.value,
                    temperature=True,
                )
            )
        # Always active can report a target even without a weekly program.
        if data.discovery.system_type == SYSTEM_TYPE_GALEVO:
            effective_target = ElcoSensor(
                coordinator,
                "dhw_effective_target_temperature",
                lambda state: effective_dhw_target_temperature(state, dt_util.now()),
                temperature=True,
                available_fn=lambda state: (
                    effective_dhw_target_temperature(state, dt_util.now()) is not None
                ),
            )
            targets = ("DhwTemp", "DhwTimeProgComfortTemp", "DhwTimeProgEconomyTemp")
            if (
                _has_system_item(data, "DhwMode")
                and any(_has_system_item(data, item) for item in targets)
            ) or effective_target.has_registry_entry("sensor"):
                entities.append(effective_target)
        # Existence follows static capability — the mode item and a fetched
        # program response — never the current evaluation: an unusable or
        # degraded program must yield an unavailable entity that can recover
        # when a valid revision arrives, not a missing one.
        scheduled_period = ElcoDhwScheduleSensor(coordinator)
        if (
            _has_system_item(data, "DhwMode") and "Dhw" in data.discovery.schedules
        ) or scheduled_period.has_registry_entry("sensor"):
            entities.append(scheduled_period)

    for zone_number, zone in data.zones.items():
        has_cooling = supports_cooling(features, zone)
        if zone.desired_temperature is not None:
            entities.append(
                ElcoSensor(
                    coordinator,
                    "desired_temperature",
                    lambda state, zone_id=zone_number: state.zones[zone_id].desired_temperature,
                    temperature=True,
                    zone_number=zone_number,
                )
            )
        if supports_room_sensor(zone):
            entities.append(
                ElcoSensor(
                    coordinator,
                    "room_temperature",
                    lambda state, zone_id=zone_number: state.zones[zone_id].room_temperature,
                    temperature=True,
                    zone_number=zone_number,
                )
            )
        if _has_system_item(data, "ZoneName", zone_number):
            entities.append(
                ElcoSensor(
                    coordinator,
                    "name",
                    lambda state, zone_id=zone_number: _system_item_label(
                        state, "ZoneName", zone_id
                    ),
                    entity_category=EntityCategory.DIAGNOSTIC,
                    zone_number=zone_number,
                )
            )
        if zone.mode.value is not None:
            entities.append(
                ElcoSensor(
                    coordinator,
                    "mode",
                    lambda state, zone_id=zone_number: (
                        state.zones[zone_id].mode.current_label or state.zones[zone_id].mode.value
                    ),
                    entity_category=EntityCategory.DIAGNOSTIC,
                    enabled_default=False,
                    zone_number=zone_number,
                )
            )

        zone_temperature_specs = (
            (
                "cooling_comfort_temperature",
                zone.cooling_comfort_temperature.value,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "cooling_reduced_temperature",
                zone.cooling_reduced_temperature.value,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "heating_protection_temperature",
                zone.heating_protection_temperature,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "cooling_protection_temperature",
                zone.cooling_protection_temperature,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "heating_holiday_temperature",
                zone.heating_holiday_temperature,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "cooling_holiday_temperature",
                zone.cooling_holiday_temperature,
                EntityCategory.DIAGNOSTIC,
                False,
            ),
        )
        for field, current_value, entity_category, enabled_default in zone_temperature_specs:
            if current_value is None:
                continue
            if field.startswith("cooling_") and not has_cooling:
                continue
            entities.append(
                ElcoSensor(
                    coordinator,
                    field,
                    lambda state, zone_id=zone_number, attribute=field: _zone_temperature_value(
                        state, zone_id, attribute
                    ),
                    temperature=True,
                    entity_category=entity_category,
                    enabled_default=enabled_default,
                    zone_number=zone_number,
                )
            )

        if zone.use_reduced_operation_mode_on_holiday is not None:
            entities.append(
                ElcoSensor(
                    coordinator,
                    "holiday_operating_level",
                    lambda state, zone_id=zone_number: (
                        "Reduced"
                        if state.zones[zone_id].use_reduced_operation_mode_on_holiday
                        else "Frost protection"
                    ),
                    entity_category=EntityCategory.DIAGNOSTIC,
                    zone_number=zone_number,
                )
            )

        for item_id, key_suffix, entity_category, enabled_default in (
            (
                "HeatingFlowTemp",
                "heating_flow_temperature",
                None,
                True,
            ),
            (
                "HeatingFlowOffset",
                "heating_flow_offset",
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            (
                "CoolingFlowTemp",
                "cooling_flow_temperature",
                None,
                True,
            ),
            (
                "CoolingFlowOffset",
                "cooling_flow_offset",
                EntityCategory.DIAGNOSTIC,
                False,
            ),
            ("ZoneDeroga", "derogation_temperature", None, True),
        ):
            if not _has_system_item(data, item_id, zone_number):
                continue
            is_temperature_delta = key_suffix.endswith("_offset")
            entities.append(
                ElcoSensor(
                    coordinator,
                    key_suffix,
                    lambda state, source=item_id, zone_id=zone_number: system_item_number(
                        state, source, zone_id
                    ),
                    temperature=not is_temperature_delta,
                    temperature_delta=is_temperature_delta,
                    entity_category=entity_category,
                    enabled_default=enabled_default,
                    zone_number=zone_number,
                )
            )

    # --- BSB-only entities (data-point addresses; no Galevo equivalent) ---
    bsb_specs = (
        (
            BSB_ENTITY_ADDRESSES["700"],
            "heating_circuit_operating_mode_700",
            False,
        ),
        (
            BSB_ENTITY_ADDRESSES["710"],
            "heating_circuit_comfort_setpoint_710",
            True,
        ),
        (
            BSB_ENTITY_ADDRESSES["712"],
            "heating_circuit_reduced_setpoint_712",
            True,
        ),
        (
            BSB_ENTITY_ADDRESSES["714"],
            "heating_circuit_frost_protection_setpoint_714",
            True,
        ),
        (
            BSB_ENTITY_ADDRESSES["720"],
            "heating_curve_slope_720",
            False,
        ),
        (
            BSB_ENTITY_ADDRESSES["730"],
            "summer_winter_heating_limit_730",
            True,
        ),
    )
    for address, key, temperature in bsb_specs if bsb_family else ():
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, bsb_address=address, numeric=temperature: (
                    _bsb_temperature(state, bsb_address)
                    if numeric
                    else _bsb_value(state, bsb_address)
                ),
                temperature=temperature,
                entity_category=EntityCategory.DIAGNOSTIC,
                address=address,
                enabled_default=False,
            )
        )

    maintenance_address = BSB_ENTITY_ADDRESSES["7000_maintenance_message"]
    for field_index, (key_suffix, field_name) in enumerate(
        (
            ("code_1", "Maintenance code 1"),
            ("priority_1", "Maintenance priority 1"),
            ("code_2", "Maintenance code 2"),
            ("priority_2", "Maintenance priority 2"),
        )
        if bsb_family
        else ()
    ):
        entities.append(
            ElcoSensor(
                coordinator,
                f"maintenance_{key_suffix}",
                lambda state, label=field_name, index=field_index: bsb_point_field_value(
                    state.discovery.bsb_points.get(maintenance_address), label, index
                ),
                entity_category=EntityCategory.DIAGNOSTIC,
                address=maintenance_address,
            )
        )

    pressure = ElcoSensor(
        coordinator,
        "heating_circuit_pressure",
        heating_circuit_pressure,
        pressure=True,
        probe="bsb_points:plant_pressure" if bsb_family else "system_items",
        available_fn=lambda state: heating_circuit_pressure(state) is not None,
    )
    entities.append(pressure)

    for source, key, diagnostic in (
        (
            (
                "heat_pump_flow_temperature",
                "heat_pump_flow_temperature",
                False,
            ),
            (
                "heat_pump_return_temperature",
                "heat_pump_return_temperature",
                False,
            ),
            (
                "heat_pump_flow_setpoint",
                "heat_pump_flow_setpoint",
                False,
            ),
            (
                "heat_pump_gas_temperature",
                "heat_pump_gas_temperature",
                True,
            ),
            (
                "source_outlet_temperature",
                "source_outlet_temperature",
                True,
            ),
            (
                "source_outlet_temperature_minimum",
                "source_outlet_temperature_minimum",
                True,
            ),
            ("hot_gas_temperature", "hot_gas_temperature", True),
        )
        if bsb_family
        else ()
    ):
        address = BSB_ENTITY_ADDRESSES[source]
        entities.append(
            ElcoSensor(
                coordinator,
                key,
                lambda state, bsb_address=address: _bsb_temperature(state, bsb_address),
                temperature=True,
                entity_category=EntityCategory.DIAGNOSTIC if diagnostic else None,
                address=address,
                enabled_default=not diagnostic,
            )
        )

    if bsb_family and any(supports_cooling(features, zone) for zone in data.zones.values()):
        for source, key in (
            (
                "cooling_2_flow_temperature",
                "cooling_2_flow_temperature",
            ),
            (
                "cooling_2_flow_setpoint",
                "cooling_2_flow_setpoint",
            ),
        ):
            address = BSB_ENTITY_ADDRESSES[source]
            entities.append(
                ElcoSensor(
                    coordinator,
                    key,
                    lambda state, bsb_address=address: _bsb_temperature(state, bsb_address),
                    temperature=True,
                    entity_category=EntityCategory.DIAGNOSTIC,
                    address=address,
                    enabled_default=False,
                )
            )

    energy_fields = (
        "heat_delivered_heating",
        "heat_delivered_dhw",
        "refrigeration_delivered",
        "energy_input_heating",
        "energy_input_dhw",
        "energy_input_cooling",
    )
    for slot, addresses in BSB_ENERGY_HISTORY_ADDRESSES.items() if bsb_family else ():
        date_address = addresses["record_date"]
        entities.append(
            ElcoSensor(
                coordinator,
                f"annual_energy_record_{slot}_date",
                lambda state, bsb_address=date_address: bsb_point_date(
                    state.discovery.bsb_points.get(bsb_address)
                ),
                date_sensor=True,
                entity_category=EntityCategory.DIAGNOSTIC,
                address=date_address,
                enabled_default=False,
                translation_key="annual_energy_record_date",
                translation_placeholders={"slot": str(slot)},
            )
        )
        factor_address = addresses["performance_factor"]
        entities.append(
            ElcoSensor(
                coordinator,
                f"annual_performance_factor_{slot}",
                lambda state, bsb_address=factor_address: _annual_value(
                    state, bsb_address, factor=True
                ),
                measurement=True,
                entity_category=EntityCategory.DIAGNOSTIC,
                address=factor_address,
                enabled_default=False,
                translation_key="annual_performance_factor",
                translation_placeholders={"slot": str(slot)},
            )
        )
        for field in energy_fields:
            address = addresses[field]
            entities.append(
                ElcoSensor(
                    coordinator,
                    f"annual_{field}_{slot}",
                    lambda state, bsb_address=address: _annual_value(state, bsb_address),
                    energy=True,
                    entity_category=EntityCategory.DIAGNOSTIC,
                    address=address,
                    enabled_default=False,
                    translation_key=f"annual_{field}",
                    translation_placeholders={"slot": str(slot)},
                )
            )

    monitoring_specs = (
        ("hydraulicPressure", "hydraulic_pressure"),
        ("refrigerantCircuit", "refrigerant_circuit"),
        ("circulation", "circulation"),
        ("combustion", "combustion"),
        ("other", "other"),
    )
    for field, key_suffix in monitoring_specs if bsb_family else ():
        entities.append(
            ElcoSensor(
                coordinator,
                f"automated_monitoring_{key_suffix}",
                lambda state, attribute=field: parse_number(
                    _monitoring_section(state).get(attribute)
                ),
                entity_category=EntityCategory.DIAGNOSTIC,
                measurement=True,
                probe="automated_monitoring",
                available_fn=lambda state: isinstance(state.discovery.automated_monitoring, dict),
            )
        )

    if bsb_family:
        entities.append(
            ElcoSensor(
                coordinator,
                "predictive_maintenance_count",
                lambda state: (
                    len(notices)
                    if (notices := _predictive_maintenances(state)) is not None
                    else None
                ),
                entity_category=EntityCategory.DIAGNOSTIC,
                measurement=True,
                probe="automated_monitoring",
                available_fn=lambda state: isinstance(state.discovery.automated_monitoring, dict),
            )
        )
    async_add_entities(
        [
            entity
            for entity in entities
            if not isinstance(entity, ElcoSensor) or entity.is_supported()
        ]
    )
