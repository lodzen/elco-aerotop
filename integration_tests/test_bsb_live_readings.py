"""Discover and refresh supported generator measurements on a real HA instance."""

import pytest
from homeassistant.helpers import entity_registry as er
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoResponseError
from custom_components.elco_aerotop.const import BSB_LIVE_POINTS

ADDRESSES = tuple(BSB_LIVE_POINTS.values())


def entity_id(hass, key):
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_{key}")


async def test_live_measurements_partial_data_failure_and_recovery(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    samples = {
        "334296": {"valueAsNumber": 12.5},
        "334298": {"valueAsNumber": 9.0},
        "334297": {"valueAsNumber": 3.5},
        "334299": {"valueAsNumber": 0, "osv": True},
        "332559": {"valueAsNumber": 32.5},
    }

    async def read(addresses):
        if addresses != ADDRESSES:
            return {}
        if not samples:
            raise ElcoResponseError("Communication error")
        return dict(samples)

    api.async_get_bsb_points.side_effect = read
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    for key, value, unit, device_class in (
        ("heat_pump_heat_output", 12.5, "kW", "power"),
        ("heat_pump_evaporator_heat_absorption", 9, "kW", "power"),
        ("heat_pump_electrical_input_power", 3.5, "kW", "power"),
        ("heat_pump_water_flow_rate", 32.5, "L/min", "volume_flow_rate"),
    ):
        state = hass.states.get(entity_id(hass, key))
        assert float(state.state) == value
        assert state.attributes["unit_of_measurement"] == unit
        assert state.attributes["device_class"] == device_class
        assert state.attributes["state_class"] == "measurement"
    cop_key = "heat_pump_instantaneous_cop"
    assert coordinator.live_metering_quality()[cop_key] == "out_of_service"
    assert coordinator.live_metering_quality()["heat_pump_heat_output"] == "available"
    assert entity_id(hass, cop_key) is None
    output_id = entity_id(hass, "heat_pump_heat_output")
    samples.pop("334296")
    samples["334299"] = {"valueAsString": "3,7"}
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(output_id).state == "unavailable"
    cop_id = entity_id(hass, cop_key)
    assert float(hass.states.get(cop_id).state) == 3.7
    assert coordinator.live_metering_quality()[cop_key] == "available"
    assert coordinator.live_metering_quality()["heat_pump_heat_output"] == "missing"
    assert "unit_of_measurement" not in hass.states.get(cop_id).attributes
    await coordinator.async_refresh_deferred_discovery()
    assert float(hass.states.get(cop_id).state) == 3.7
    samples.clear()
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator.last_update_success
    assert hass.states.get(cop_id).state == "unavailable"
    samples["334296"] = {"valueAsNumber": 0}
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(hass.states.get(output_id).state) == 0

    async def rate_limited(addresses):
        if addresses == ADDRESSES:
            raise ElcoResponseError("rate limited", status=429, retry_after=180)
        return {}

    api.async_get_bsb_points.side_effect = rate_limited
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator.last_update_success
    assert hass.states.get(output_id).state == "unavailable"
    assert 175 < coordinator._gateway_backoff() <= 180


@pytest.mark.parametrize("heat_pump", [True, False])
async def test_unsupported_gateways_skip_routine_batch(hass, monkeypatch, heat_pump):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_features.return_value = {
        **api.async_get_features.return_value,
        "hpSys": heat_pump,
    }
    entry = make_entry(hass)
    hass.config_entries.async_update_entry(entry, options={"scan_interval": 300})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    calls = [c for c in api.async_get_bsb_points.await_args_list if c.args == (ADDRESSES,)]
    assert len(calls) == int(heat_pump)
    assert all(entity_id(hass, key) is None for key in BSB_LIVE_POINTS)
    if heat_pump:
        coordinator._polls_until_slow_discovery = 0
        api.async_get_bsb_points.return_value = {"334296": {"valueAsNumber": 1}}
        await coordinator.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entity_id(hass, "heat_pump_heat_output") is not None
