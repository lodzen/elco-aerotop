"""Exercise BSB thermostat state and edits using Home Assistant's climate entity."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.const import UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from custom_components.elco_aerotop.climate import ElcoZoneClimate
from custom_components.elco_aerotop.models import ElcoData, PlantState, ZoneState


def thermostat(mode, desired, cooling=False):
    zone = ZoneState.parse(
        1,
        {
            "mode": {"value": mode, "allowedOptions": [0, 1, 2, 3]},
            "chComfortTemp": 21,
            "chReducedTemp": 16,
            "coolComfortTemp": 24,
            "coolReducedTemp": 27,
            "desiredRoomTemp": desired,
            "isCoolingActive": cooling,
        },
    )
    coordinator = Mock()
    coordinator.api.gateway_id = "TEST"
    coordinator.data = ElcoData("TEST", PlantState.parse({}), {1: zone})
    coordinator.async_set_zone_temperature = AsyncMock()
    entity = ElcoZoneClimate(coordinator, 1)
    entity.hass = Mock()
    entity.hass.config.units = SimpleNamespace(temperature_unit=UnitOfTemperature.CELSIUS)
    return entity


@pytest.mark.parametrize(("mode", "desired"), [(0, 10), (1, 16), (2, 10), (3, 21), (1, None)])
async def test_saved_mode_dial_uses_controller_value(mode, desired):
    entity = thermostat(mode, desired)
    attributes = {**entity.state_attributes, **entity.extra_state_attributes}
    assert attributes["temperature"] == desired
    editable = bool(entity.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE)
    assert editable == (mode in (2, 3))
    if not editable:
        with pytest.raises(HomeAssistantError) as error:
            await entity.async_set_temperature(temperature=20)
        assert error.value.translation_domain == "elco_aerotop"
        assert error.value.translation_key == "select_direct_mode"
        entity.coordinator.async_set_zone_temperature.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "args", "key", "placeholders"),
    [
        ("async_set_temperature", (), "target_required", None),
        (
            "async_set_hvac_mode",
            (HVACMode.FAN_ONLY,),
            "unsupported_hvac_mode",
            {"mode": "fan_only"},
        ),
        ("async_set_preset_mode", ("away",), "unsupported_preset", {"preset": "away"}),
    ],
)
async def test_invalid_thermostat_action_error(method, args, key, placeholders):
    entity = thermostat(3, 21)
    with pytest.raises(HomeAssistantError) as error:
        await getattr(entity, method)(*args)
    assert error.value.translation_domain == "elco_aerotop"
    assert error.value.translation_key == key
    assert error.value.translation_placeholders == placeholders
    entity.coordinator.async_set_zone_mode.assert_not_called()
    entity.coordinator.async_set_zone_temperature.assert_not_awaited()


@pytest.mark.parametrize(
    ("mode", "cooling", "kind"),
    [
        (2, False, "reduced"),
        (3, False, "comfort"),
        (2, True, "cooling_reduced"),
        (3, True, "cooling_comfort"),
    ],
)
async def test_thermostat_edit_uses_active_preset_and_season(mode, cooling, kind):
    entity = thermostat(mode, 20, cooling)
    await entity.async_set_temperature(temperature=20)
    entity.coordinator.async_set_zone_temperature.assert_awaited_once_with(
        1,
        kind,
        20,
        expected_mode=mode,
    )
