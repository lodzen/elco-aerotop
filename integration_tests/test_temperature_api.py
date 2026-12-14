"""Verify the ELCO temperature contract across Home Assistant's API transition."""

import subprocess
import sys
from unittest.mock import Mock

import pytest
from homeassistant.components.climate import ClimateEntity
from homeassistant.components.water_heater import WaterHeaterEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.elco_aerotop.climate import ElcoZoneClimate
from custom_components.elco_aerotop.models import ElcoData, PlantState, ZoneState
from custom_components.elco_aerotop.water_heater import ElcoWaterHeater


def test_platforms_import_without_deprecated_temperature_definitions():
    # Core emits definition warnings once, when an entity class is first imported.
    result = subprocess.run(
        [sys.executable, "-c", "from custom_components.elco_aerotop import climate, water_heater"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "provides the deprecated" not in result.stderr


@pytest.mark.parametrize(
    ("entity", "base"),
    [
        (ElcoZoneClimate, ClimateEntity),
        (ElcoWaterHeater, WaterHeaterEntity),
    ],
)
def test_legacy_properties_only_on_cores_that_require_them(entity, base):
    legacy = not hasattr(base, "native_temperature_unit")
    for member in ("current_temperature", "target_temperature", "_attr_temperature_unit"):
        assert (member in vars(entity)) == legacy


@pytest.mark.parametrize("mode", [0, 1, 2, 3])
@pytest.mark.parametrize(
    ("units", "room", "dial", "tank", "hot_target", "minimum"),
    [
        (METRIC_SYSTEM, 0, 20, 45, 50, 5),
        (US_CUSTOMARY_SYSTEM, 32, 68, 113, 122, 41),
    ],
)
def test_temperatures_in_display_units(mode, units, room, dial, tank, hot_target, minimum, caplog):
    zone = ZoneState.parse(
        1,
        {
            "mode": {"value": mode, "allowedOptions": [0, 1, 2, 3]},
            "chComfortTemp": 22,
            "chReducedTemp": 17,
            "desiredRoomTemp": 20,
            "roomTemp": 0,
            "hasRoomSensor": True,
        },
    )
    plant = PlantState.parse(
        {
            "dhwStorageTemp": 45,
            "dhwComfortTemp": 50,
            "dhwReducedTemp": 40,
            "dhwMode": {"value": 1, "allowedOptions": [0, 1]},
        }
    )
    coordinator = Mock()
    coordinator.api.gateway_id = "TEST"
    coordinator.use_schedule_aware_dhw = False
    coordinator.data = ElcoData("TEST", plant, {1: zone})
    for entity, current, target in (
        (ElcoZoneClimate(coordinator, 1), room, dial),
        (ElcoWaterHeater(coordinator), tank, hot_target),
    ):
        entity.hass = Mock()
        entity.hass.config.units = units
        attrs = {**entity.state_attributes, **(entity.extra_state_attributes or {})}
        assert attrs["current_temperature"] == current
        assert attrs["temperature"] == target
        assert entity.capability_attributes["min_temp"] == minimum
        assert entity._attr_native_temperature_unit == UnitOfTemperature.CELSIUS
        if hasattr(entity, "native_temperature_unit"):
            assert entity.native_temperature_unit == UnitOfTemperature.CELSIUS
    assert "reads the deprecated" not in caplog.text


@pytest.mark.parametrize(("probe", "fault"), [(False, False), (True, True)])
def test_missing_targets_and_unusable_probes_stay_unknown(probe, fault):
    coordinator = Mock()
    coordinator.api.gateway_id = "TEST"
    coordinator.use_schedule_aware_dhw = False
    zone = ZoneState.parse(
        1,
        {
            "mode": {"value": 1},
            "roomTemp": 19,
            "hasRoomSensor": probe,
            "roomTempError": fault,
        },
    )
    plant = PlantState.parse(
        {
            "dhwStorageTemp": 48,
            "hasDhwStorageProbe": probe,
            "dhwStorageTempError": fault,
        }
    )
    coordinator.data = ElcoData("TEST", plant, {1: zone})
    for entity in (ElcoZoneClimate(coordinator, 1), ElcoWaterHeater(coordinator)):
        entity.hass = Mock()
        entity.hass.config.units = US_CUSTOMARY_SYSTEM
        attrs = {**entity.state_attributes, **(entity.extra_state_attributes or {})}
        assert attrs["current_temperature"] is None
        assert attrs["temperature"] is None
