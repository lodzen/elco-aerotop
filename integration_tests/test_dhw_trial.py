"""Verify the hot-water trial with real HA entities and a simulated gateway."""

import asyncio

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import async_fire_time_changed
from test_em20_status import (
    _binary_state,
    _enable_dhw_charging,
    _refresh,
    _setup,
)
from test_em20_status import (
    em20_fixture as em20_fixture,
)
from test_galevo_beta import _DHW_TIME_PROGRAM, _scheduled_dhw_items
from test_galevo_beta import galevo_fixture as galevo_fixture
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoResponseError
from custom_components.elco_aerotop.const import CONF_SCHEDULE_AWARE_DHW, CONF_TANK_CHARGING
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics
from custom_components.elco_aerotop.pressure import PRESSURE_INPUTS


@pytest.mark.parametrize("old,new,requested", [(1, 2, 54), (2, 1, 49), (1, 0, 51), (1, None, 51)])
async def test_changed_dhw_destination_aborts_and_refreshes(
    hass, galevo_fixture, old, new, requested
):
    api, entry, items = galevo_fixture
    items.update(_scheduled_dhw_items(old))
    items["DhwTemp:0"] = {"value": 48, "min": 35, "max": 60, "readOnly": False}
    coordinator = await _setup(hass, entry)
    heater = er.async_get(hass).async_get_entity_id(
        "water_heater", DOMAIN, f"{GATEWAY_ID}_domestic_hot_water"
    )
    items["DhwMode:0"]["value"] = new
    with pytest.raises(HomeAssistantError, match="mode changed or is unknown"):
        await hass.services.async_call(
            "water_heater",
            "set_temperature",
            {"entity_id": heater, "temperature": requested},
            blocking=True,
        )
    api.async_set_galevo_dhw_settings.assert_not_awaited()
    assert coordinator.data.plant.dhw_mode.value == (3 if new == 2 else new)
    if new in (1, 2):
        assert hass.states.get(heater).attributes["temperature"] == (48 if new == 2 else 53)


async def _trial(hass, fixture, tank, flow=28):
    api, entry, core, menu = fixture
    await hass.config.async_set_time_zone("Europe/Berlin")
    api.async_get_galevo_time_prog.side_effect = lambda name: (
        _DHW_TIME_PROGRAM if name == "Dhw" else {}
    )
    core.update(_scheduled_dhw_items())
    core["DhwStorageTemperature:0"] = {"value": tank}
    core["ChFlowSetpointTemp:0"] = {"value": 28}
    menu["348"]["value"] = flow
    _enable_dhw_charging(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_TANK_CHARGING: True})
    return await _setup(hass, entry)


def _charging(hass):
    return _binary_state(hass, "dhw_charging").state


@pytest.mark.freeze_time("2026-12-07T11:00:00Z", real_asyncio=True)
@pytest.mark.parametrize(
    "values,expected",
    [
        ([45, 52, 51, 50], ["on", "on", "on", "off"]),
        ([53, 44, 49, 48, 47], ["off", "on", "on", "on", "on"]),
        ([45, 52, 51, 51.5, 51.4], ["on"] * 5),
        ([46, 47, 39, 38, 51, 53], ["on"] * 5 + ["off"]),
        ([50, 52, 53, 49], ["unavailable", "unavailable", "off", "off"]),
    ],
)
async def test_tank_history_is_scoped_to_one_charge(hass, em20_fixture, values, expected):
    _, _, core, _ = em20_fixture
    coordinator = await _trial(hass, em20_fixture, values[0])
    states = [_charging(hass)]
    for tank in values[1:]:
        core["DhwStorageTemperature:0"]["value"] = tank
        await _refresh(hass, coordinator)
        states.append(_charging(hass))
    assert states == expected


@pytest.mark.freeze_time("2026-12-07T11:00:00Z", real_asyncio=True)
async def test_fresh_flow_can_start_but_never_end_charge(hass, em20_fixture):
    _, entry, core, menu = em20_fixture
    coordinator = await _trial(hass, em20_fixture, 50, 60)
    assert _charging(hass) == "on"
    menu["348"]["value"] = 28
    menu["340"]["value"] = 9
    await _refresh(hass, coordinator)
    assert _charging(hass) == "on"
    core["DhwStorageTemperature:0"]["error"] = True
    await _refresh(hass, coordinator)
    assert _charging(hass) == "unavailable"
    core["DhwStorageTemperature:0"]["error"] = False
    await _refresh(hass, coordinator)
    assert _charging(hass) == "unavailable"
    core["DhwStorageTemperature:0"]["value"] = 45
    await _refresh(hass, coordinator)
    assert _charging(hass) == "on"
    core["DhwStorageTemperature:0"]["value"] = 50
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _charging(hass) == "unavailable"


@pytest.mark.freeze_time("2026-12-07T11:00:00Z", real_asyncio=True)
async def test_old_flow_batch_cannot_start_new_tank_cycle(hass, em20_fixture):
    _, _, core, menu = em20_fixture
    coordinator = await _trial(hass, em20_fixture, 53)
    old = coordinator._core_sequence
    core["DhwStorageTemperature:0"]["value"] = 50
    await _refresh(hass, coordinator)
    assert _charging(hass) == "off"
    menu["348"]["value"] = 59
    await coordinator._async_refresh_hp_status(old)
    assert _charging(hass) == "off"
    await _refresh(hass, coordinator)
    assert _charging(hass) == "on"


@pytest.mark.freeze_time("2026-12-07T11:00:00Z", real_asyncio=True)
async def test_unknown_schedule_and_invalid_boost_cannot_start(hass, em20_fixture):
    _, _, core, _ = em20_fixture
    core["IsDhwBoost:0"] = {"error": True, "value": True}
    coordinator = await _trial(hass, em20_fixture, 44, 60)
    assert _charging(hass) == "unavailable"
    core["IsDhwBoost:0"] = {"value": 2}
    await _refresh(hass, coordinator)
    assert _charging(hass) == "unavailable"
    core["IsDhwBoost:0"] = {"value": False}
    core["DhwMode:0"]["invalid"] = True
    await _refresh(hass, coordinator)
    assert _charging(hass) == "unavailable"
    core["DhwMode:0"]["invalid"] = False
    await _refresh(hass, coordinator)
    assert _charging(hass) == "on"


@pytest.mark.freeze_time("2026-12-07T17:59:55Z", real_asyncio=True)
async def test_boundary_reobserves_without_reusing_memory_or_polling(hass, em20_fixture, freezer):
    api, _, _, _ = em20_fixture
    coordinator = await _trial(hass, em20_fixture, 45)
    assert _charging(hass) == "on"
    api.async_get_galevo_data.reset_mock()
    freezer.move_to("2026-12-07T18:00:02Z")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    api.async_get_galevo_data.assert_not_awaited()
    # The boundary clears the hysteresis memory, but the last tank sample is
    # still physically valid: 45 degrees against the new reduced target 40 is
    # immediate evidence against charging, so the estimate never blinds itself.
    assert _charging(hass) == "off"
    await _refresh(hass, coordinator)
    assert _charging(hass) == "off"


@pytest.mark.freeze_time("2026-12-07T09:00:00Z", real_asyncio=True)
async def test_flat_midband_expires(hass, em20_fixture, freezer):
    _, _, core, _ = em20_fixture
    coordinator = await _trial(hass, em20_fixture, 45)
    core["DhwStorageTemperature:0"]["value"] = 50
    await _refresh(hass, coordinator)
    assert _charging(hass) == "on"
    freezer.move_to("2026-12-07T12:01:00Z")
    await _refresh(hass, coordinator)
    assert _charging(hass) == "unavailable"


@pytest.mark.parametrize("family", ["bsb", "galevo", "em20"])
async def test_charging_option_is_limited_to_em20(hass, monkeypatch, family, galevo_fixture):
    api, entry, _ = galevo_fixture
    if family == "bsb":
        fake_gateway(monkeypatch)
    if family == "em20":
        api.async_get_features.return_value = {
            **api.async_get_features.return_value,
            "hasEm20": True,
        }
    coordinator = await _setup(hass, entry)
    assert not coordinator.use_tank_charging
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert (CONF_TANK_CHARGING in form["data_schema"].schema) == (family == "em20")
    assert not coordinator.use_schedule_aware_dhw
    assert (CONF_SCHEDULE_AWARE_DHW in form["data_schema"].schema) == (family != "bsb")


@pytest.mark.parametrize("model", ["Rvs 61", "RVS61.843", "RVS610", "unknown"])
async def test_pressure_inputs_are_isolated_and_diagnostics_only(hass, monkeypatch, model):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_plant_header.return_value = {"applianceModel": model}
    api.async_get_system_items.return_value = {}
    entry = make_entry(hass)
    coordinator = await _setup(hass, entry)
    assert not er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{GATEWAY_ID}_heating_circuit_pressure"
    )
    calls = []

    async def read(addresses):
        calls.append(addresses)
        if addresses == ("329733",):
            raise ElcoResponseError("rejected", status=500)
        return {
            "329733": {"valueAsNumber": 99},
            "395269": {"osv": True, "valueAsNumber": 0},
            "460805": {"valueAsString": "0 bar", "text": "PRIVATE"},
        }

    api.async_get_bsb_points.side_effect = read
    first, second = await asyncio.gather(
        *(async_get_config_entry_diagnostics(hass, entry) for _ in range(2))
    )
    if model in ("RVS610", "unknown"):
        assert calls == [] and "pressure_inputs" not in first
        return
    assert calls == [(address,) for address in PRESSURE_INPUTS.values()]
    assert first["pressure_inputs"] == second["pressure_inputs"]
    assert first["pressure_inputs"] == {
        "9005": {"status": "unavailable:http_500"},
        "9006": {"status": "out_of_service"},
        "9009": {"status": "unverified", "value": 0},
    }
    assert set(PRESSURE_INPUTS.values()).isdisjoint(coordinator.data.discovery.bsb_points)
    assert "PRIVATE" not in str(first)


@pytest.mark.parametrize("working", [True, False])
async def test_pressure_respects_zero_and_throttling(hass, monkeypatch, working):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_plant_header.return_value = {"applianceModel": "RVS61"}
    api.async_get_system_items.return_value = (
        {"HeatingCircuitPressure:0": {"value": 0}} if working else {}
    )
    entry = make_entry(hass)
    coordinator = await _setup(hass, entry)
    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.side_effect = ElcoResponseError("limit", status=429)
    await async_get_config_entry_diagnostics(hass, entry)
    assert api.async_get_bsb_points.await_count == (0 if working else 1)
    assert bool(coordinator._gateway_backoff()) is not working
