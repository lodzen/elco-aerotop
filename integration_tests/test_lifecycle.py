"""Exercise existing BSB entries and lazy startup against real Home Assistant."""

import asyncio
import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components import elco_aerotop
from custom_components.elco_aerotop.api import ElcoApiClient, ElcoConnectionError, ElcoResponseError
from custom_components.elco_aerotop.const import BSB_DISCOVERY_GROUPS
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics
from custom_components.elco_aerotop.models import ElcoData, PlantState, ZoneState

DOMAIN = "elco_aerotop"
GATEWAY_ID = "TESTGATEWAY"
FIXTURE = json.loads(
    (Path(__file__).parents[1] / "tests/fixtures/aerotop_one_zone.json").read_text()
)


def fake_gateway(monkeypatch, *, gate=None, fail_first=False):
    api = AsyncMock(spec=ElcoApiClient)
    api.gateway_id = GATEWAY_ID
    api.last_features_response = {"data": {"plant": {"systemType": 5}}}
    api.async_get_features.return_value = FIXTURE["features"]
    api.async_read_features.side_effect = lambda: (
        api.last_features_response,
        api.async_get_features.return_value,
    )
    api.async_get_zone_numbers.return_value = [1]
    api.async_get_system_items.return_value = FIXTURE["system_items"]
    api.async_get_plant_metadata.return_value = FIXTURE["plant_metadata"]
    api.async_get_plant_header.return_value = FIXTURE["plant_header"]
    api.async_get_plant_user_data.return_value = FIXTURE["plant_user_data"]
    api.async_get_bsb_boiler_data.return_value = {}
    api.async_get_bus_errors.return_value = FIXTURE["bus_errors"]
    api.async_get_bsb_points.return_value = {}
    api.async_get_schedule.return_value = {}
    api.async_get_maintenance.return_value = {}
    api.async_get_automated_monitoring.return_value = {}
    api.async_get_bsb_plant_data.return_value = {}
    raw = deepcopy(FIXTURE["get_data"])
    first_attempt = asyncio.Event()

    def set_zone_mode(_plant, _zone, *, mode):
        raw["zoneData"]["mode"]["value"] = mode

    api.async_set_zone_mode.side_effect = set_zone_mode

    async def get_data(*args, **kwargs):
        first_attempt.set()
        if gate is not None:
            await gate.wait()
        if fail_first and api.async_get_data.await_count == 1:
            raise ElcoConnectionError("offline for first poll")
        return ElcoData(
            GATEWAY_ID, PlantState.parse(raw["plantData"]), {1: ZoneState.parse(1, raw["zoneData"])}
        )

    api.async_get_data.side_effect = get_data
    monkeypatch.setattr(elco_aerotop, "ElcoApiClient", lambda *args: api)
    return api, first_attempt


def make_entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Existing BSB",
        data={
            "username": "synthetic@example.invalid",
            "password": "synthetic",
            "gateway_id": GATEWAY_ID,
            "base_url": "https://example.invalid",
        },
        unique_id=GATEWAY_ID,
    )
    entry.add_to_hass(hass)
    return entry


def existing_entry(hass):
    entry = make_entry(hass)
    registry = er.async_get(hass)
    climate = registry.async_get_or_create(
        "climate",
        DOMAIN,
        f"{GATEWAY_ID}_zone_1_thermostat",
        suggested_object_id="existing_thermostat",
        config_entry=entry,
    )
    disabled = registry.async_get_or_create(
        "number",
        DOMAIN,
        f"{GATEWAY_ID}_zone_1_comfort_temperature",
        suggested_object_id="existing_comfort_number",
        disabled_by=er.RegistryEntryDisabler.USER,
        config_entry=entry,
    )
    return entry, climate.entity_id, disabled.entity_id


@pytest.fixture
async def bsb_hot_water(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    raw = FIXTURE["get_data"]
    target = raw["plantData"]["dhwComfortTemp"]["value"]

    def read(_zones, *, use_cache=True):
        plant = PlantState.parse(
            {
                **raw["plantData"],
                "dhwComfortTemp": {**raw["plantData"]["dhwComfortTemp"], "value": target},
            }
        )
        return ElcoData(GATEWAY_ID, plant, {1: ZoneState.parse(1, raw["zoneData"])})

    def write(_plant, *, comfort, reduced, mode):
        nonlocal target
        target = comfort

    api.async_get_data.side_effect = read
    api.async_set_dhw.side_effect = write
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    api.async_get_data.reset_mock()
    api.async_get_system_items.reset_mock()
    heater = er.async_get(hass).async_get_entity_id(
        "water_heater", DOMAIN, f"{GATEWAY_ID}_domestic_hot_water"
    )
    return api, entry, heater


@pytest.mark.parametrize("probe_fails", [False, True], ids=["success", "rate-limited"])
async def test_bsb_hot_water_updates_before_the_optional_read(hass, bsb_hot_water, probe_fails):
    api, entry, heater = bsb_hot_water
    coordinator = entry.runtime_data
    previous = coordinator.data
    started = asyncio.Event()
    release = asyncio.Event()
    new_items = {"SyntheticReading:0": {"value": 17}}

    async def optional_read(*args, **kwargs):
        started.set()
        await release.wait()
        if probe_fails:
            raise ElcoResponseError("rate limited", status=429, retry_after=120)
        return new_items

    api.async_get_system_items.side_effect = optional_read
    try:
        async with asyncio.timeout(2):
            await hass.services.async_call(
                "water_heater",
                "set_temperature",
                {"entity_id": heater, "temperature": 47},
                blocking=True,
            )
            await started.wait()
        api.async_set_dhw.assert_awaited_once()
        assert [(c.args, c.kwargs) for c in api.async_get_data.await_args_list] == [
            (([1],), {"use_cache": False}),
            (([1],), {"use_cache": True}),
        ]
        assert hass.states.get(heater).attributes["temperature"] == 47
        assert coordinator.data.discovery.system_items == previous.discovery.system_items
        core_timestamp = coordinator.last_successful_update
        assert core_timestamp > previous.captured_at
    finally:
        release.set()

    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(heater).attributes["temperature"] == 47
    assert coordinator.last_update_success
    assert coordinator.last_successful_update == core_timestamp
    assert coordinator.data.discovery.system_items == ({} if probe_fails else new_items)
    if probe_fails:
        assert coordinator.data.discovery.probe_status["system_items"] == (
            "unavailable:ElcoResponseError"
        )
        assert coordinator._gateway_backoff() > 0
    else:
        assert coordinator.data.discovery.probe_status["system_items"] == "available"


async def test_bsb_new_write_cancels_old_optional_read_and_unload_cancels_the_next(
    hass, bsb_hot_water
):
    api, entry, heater = bsb_hot_water
    coordinator = entry.runtime_data
    started = [asyncio.Event(), asyncio.Event()]
    cancelled = [asyncio.Event(), asyncio.Event()]

    async def blocked_read(*args, **kwargs):
        index = api.async_get_system_items.await_count - 1
        started[index].set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled[index].set()

    api.async_get_system_items.side_effect = blocked_read
    async with asyncio.timeout(2):
        await coordinator.async_set_dhw(comfort=47)
        await started[0].wait()
        await coordinator.async_set_dhw(comfort=48)
        await started[1].wait()
        assert cancelled[0].is_set()
        assert hass.states.get(heater).attributes["temperature"] == 48
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert cancelled[1].is_set()
    assert api.async_set_dhw.await_count == 2


async def test_bsb_failed_core_read_does_not_start_optional_read(hass, bsb_hot_water):
    api, entry, heater = bsb_hot_water
    coordinator = entry.runtime_data
    previous = coordinator.data
    api.async_get_data.side_effect = [
        previous,
        ElcoConnectionError("core refresh failed", timed_out=True),
    ]

    await coordinator.async_set_dhw(comfort=47)

    assert api.async_set_dhw.await_count == 1
    api.async_get_system_items.assert_not_awaited()
    assert coordinator.data is previous
    assert coordinator.last_successful_update == previous.captured_at
    assert hass.states.get(heater).state == "unavailable"


async def test_fahrenheit_service_writes_use_controller_celsius(hass, monkeypatch):
    hass.config.units = US_CUSTOMARY_SYSTEM
    api, _ = fake_gateway(monkeypatch)
    entry, thermostat, _ = existing_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    heater = er.async_get(hass).async_get_entity_id(
        "water_heater", DOMAIN, f"{GATEWAY_ID}_domestic_hot_water"
    )
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": thermostat, "preset_mode": "comfort"},
        blocking=True,
    )
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": thermostat, "temperature": 77}, blocking=True
    )
    await hass.services.async_call(
        "water_heater", "set_temperature", {"entity_id": heater, "temperature": 122}, blocking=True
    )
    assert api.async_set_zone_temperatures.await_args.kwargs["comfort"] == 25
    assert api.async_set_dhw.await_args.kwargs["comfort"] == 50
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_existing_bsb_entry_on_real_ha(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry, thermostat, disabled = existing_entry(hass)
    registry = er.async_get(hass)
    mode_select = registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{GATEWAY_ID}_dhw_mode",
        suggested_object_id="existing_dhw_mode",
        config_entry=entry,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(thermostat).state in {"auto", "heat", "cool"}
    assert registry.async_get(disabled).disabled_by is er.RegistryEntryDisabler.USER
    assert hass.states.get(disabled) is None
    assert hass.states.get(mode_select.entity_id).state == "On"
    assert er.async_get(hass).async_get_entity_id(
        "water_heater", DOMAIN, f"{GATEWAY_ID}_domestic_hot_water"
    )
    assert er.async_get(hass).async_get_entity_id(
        "calendar", DOMAIN, f"{GATEWAY_ID}_zone_1_holidays"
    )
    assert api.async_get_data.await_count == 1
    await hass.services.async_call(
        "climate",
        "set_preset_mode",
        {"entity_id": thermostat, "preset_mode": "comfort"},
        blocking=True,
    )
    assert hass.states.get(thermostat).attributes["preset_mode"] == "comfort"
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": thermostat, "temperature": 22}, blocking=True
    )
    api.async_set_zone_temperatures.assert_awaited_once()
    assert api.async_set_zone_temperatures.await_args.kwargs["comfort"] == 22
    api.async_get_galevo_data.assert_not_awaited()
    reduced = registry.async_get_entity_id(
        "number", DOMAIN, f"{GATEWAY_ID}_zone_1_reduced_temperature"
    )
    assert hass.states.get(reduced).attributes["mode"] == "box"
    assert (
        registry.async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_gateway_signal_level") is None
    )
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_bsb_selects_expose_additional_controller_modes(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    raw = FIXTURE["get_data"]
    plant = PlantState.parse(
        {**raw["plantData"], "dhwMode": {"value": 1, "allowedOptions": [1, 9]}}
    )
    zone = ZoneState.parse(1, {**raw["zoneData"], "mode": {"value": 1, "allowedOptions": [1, 9]}})
    api.async_get_data.side_effect = None
    api.async_get_data.return_value = ElcoData(GATEWAY_ID, plant, {1: zone})

    def set_additional_zone_mode(_plant, _zone, *, mode):
        changed_zone = ZoneState.parse(
            1, {**zone.raw, "mode": {"value": mode, "allowedOptions": [1, 9]}}
        )
        api.async_get_data.return_value = ElcoData(GATEWAY_ID, plant, {1: changed_zone})

    api.async_set_zone_mode.side_effect = set_additional_zone_mode
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    registry = er.async_get(hass)
    climate = registry.async_get_entity_id("climate", DOMAIN, f"{GATEWAY_ID}_zone_1_thermostat")
    heater = registry.async_get_entity_id(
        "water_heater", DOMAIN, f"{GATEWAY_ID}_domestic_hot_water"
    )
    assert hass.states.get(climate).attributes["hvac_modes"] == ["auto"]
    assert hass.states.get(heater).attributes["operation_list"] == ["heat_pump"]
    for key in ("zone_1_mode", "dhw_mode"):
        select = registry.async_get_entity_id("select", DOMAIN, f"{GATEWAY_ID}_{key}")
        assert "9" in hass.states.get(select).attributes["options"]
        await hass.services.async_call(
            "select", "select_option", {"entity_id": select, "option": "9"}, blocking=True
        )
    assert api.async_set_zone_mode.await_args.kwargs["mode"] == 9
    assert entry.runtime_data.data.zones[1].mode.value == 9
    assert api.async_set_dhw.await_args.kwargs["mode"] == 9


async def test_legacy_bsb_flow_setpoint_waits_for_confirmation(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_system_items.return_value = {
        **FIXTURE["system_items"],
        "ChFlowSetpointTemp:0": {"available": False, "value": 99},
    }
    entry, _, _ = existing_entry(hass)
    registry = er.async_get(hass)
    flow = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{GATEWAY_ID}_heating_circuit_flow_setpoint_temperature",
        suggested_object_id="existing_flow_setpoint",
        config_entry=entry,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert registry.async_get(flow.entity_id).id == flow.id
    before = hass.states.get(flow.entity_id)
    assert before is None or before.attributes.get("restored") is True
    api.async_get_system_items.return_value = {
        **FIXTURE["system_items"],
        "ChFlowSetpointTemp:0": {"value": 41},
    }
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.data.discovery.system_value("ChFlowSetpointTemp") == 41
    assert float(hass.states.get(flow.entity_id).state) == 41


@pytest.mark.parametrize(
    ("measured", "target"),
    [(None, None), (35.0, None), (None, 42.0), (35.0, 42.0)],
)
async def test_bsb_circuit_temperatures_discovered_independently(
    hass, monkeypatch, measured, target
):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    readings = [
        ("ChFlowTemp", "heating_circuit_flow_temperature", measured),
        ("ChFlowSetpointTemp", "heating_circuit_flow_setpoint_temperature", target),
    ]
    api.async_get_system_items.return_value = {
        f"{item_id}:0": {"value": value} for item_id, _, value in readings if value is not None
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    registry = er.async_get(hass)
    for _, key, value in readings:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_{key}")
        if value is None:
            assert entity_id is None
        else:
            assert float(hass.states.get(entity_id).state) == value
            assert registry.async_get(entity_id).capabilities["elco_circuit_item_confirmed"]


async def test_bsb_confirmed_target_survives_bad_data_and_reload(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    items = {"ChFlowSetpointTemp:0": {"available": True, "value": None}}
    api.async_get_system_items.return_value = items
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{GATEWAY_ID}_heating_circuit_flow_setpoint_temperature"
    )
    assert hass.states.get(entity_id).state == "unknown"
    for item in ({"value": 0}, {"invalid": True, "value": 41}, {"value": "NaN"}):
        items["ChFlowSetpointTemp:0"] = item
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
        if item["value"] == 0:
            assert float(hass.states.get(entity_id).state) == 0
        else:
            assert hass.states.get(entity_id).state == "unknown"
    items.clear()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(entity_id)
    assert state.state == "unknown"
    assert state.attributes.get("restored") is not True
    items["ChFlowSetpointTemp:0"] = {"value": 39}
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(hass.states.get(entity_id).state) == 39


async def test_bsb_identical_status_batch_does_not_notify_again(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    listener = Mock()
    unsubscribe = coordinator.async_add_listener(listener)
    try:
        api.async_get_bsb_points.return_value = {"334296": {"valueAsNumber": 5}}
        await coordinator._async_refresh_hp_status()
        listener.assert_called_once_with()
        await coordinator._async_refresh_hp_status()
        listener.assert_called_once_with()
    finally:
        unsubscribe()


async def test_bsb_flow_readings_arrive_before_other_diagnostics(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    pending = asyncio.Event()
    resume = asyncio.Event()

    async def read_points(addresses):
        if addresses == BSB_DISCOVERY_GROUPS["heat_pump"]:
            return {
                "5834029": {"valueAsNumber": 40},
                "5834039": {"valueAsNumber": 35},
                "5834599": {"valueAsNumber": 0, "osv": True},
            }
        if addresses == BSB_DISCOVERY_GROUPS["maintenance_message"]:
            return {"327836": {"valueAsNumber": 0}}
        if addresses == BSB_DISCOVERY_GROUPS["heating_circuit"]:
            pending.set()
            await resume.wait()
        return {}

    api.async_get_bsb_points.side_effect = read_points
    try:
        assert await hass.config_entries.async_setup(entry.entry_id)
        async with asyncio.timeout(5):
            await pending.wait()
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        for key, expected in (
            ("heat_pump_flow_temperature", 40),
            ("heat_pump_return_temperature", 35),
            ("heat_pump_flow_setpoint", None),
        ):
            entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_{key}")
            if expected is None:
                assert entity_id is None  # Out of service on the first sample.
            else:
                assert float(hass.states.get(entity_id).state) == expected
        discovery = entry.runtime_data.data.discovery
        assert discovery.probe_status["bsb_points:maintenance_message"] == "available"
        assert discovery.bsb_points["327836"]["valueAsNumber"] == 0
    finally:
        resume.set()
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_pending_bsb_diagnostics(hass, monkeypatch):
    gate = asyncio.Event()
    _, attempt = fake_gateway(monkeypatch, gate=gate)
    entry, _, _ = existing_entry(hass)
    try:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await attempt.wait()
        assert entry.state is ConfigEntryState.LOADED
        assert entry.runtime_data.data is None
        exported = await async_get_config_entry_diagnostics(hass, entry)
        assert exported["status"] == "waiting_for_first_snapshot"
        assert exported["data"] is None
    finally:
        gate.set()
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_bsb_recovers_entities_and_optional_discovery_on_first_valid_poll(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch, fail_first=True)
    entry, thermostat, _ = existing_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    assert coordinator.data is None
    assert api.async_get_bsb_points.await_count == 0
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(thermostat).state in {"auto", "heat", "cool"}
    assert api.async_get_bsb_points.await_count > 0


async def test_unload_cancels_pending_snapshot_before_platforms(hass, monkeypatch):
    from homeassistant.components import switch

    can_poll = asyncio.Event()
    switch_unloading = asyncio.Event()
    can_unload = asyncio.Event()
    original = switch.async_unload_entry

    async def delayed_unload(hass, entry):
        switch_unloading.set()
        await can_unload.wait()
        return await original(hass, entry)

    monkeypatch.setattr(switch, "async_unload_entry", delayed_unload)
    _, polling = fake_gateway(monkeypatch, gate=can_poll)
    entry, thermostat, _ = existing_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await polling.wait()
    coordinator = entry.runtime_data
    unload = asyncio.create_task(hass.config_entries.async_unload(entry.entry_id))
    try:
        await asyncio.wait_for(switch_unloading.wait(), 5)
        assert coordinator.initial_refresh_task.cancelled()
        can_poll.set()
        assert coordinator.data is None
    finally:
        can_unload.set()
        assert await unload
    state = hass.states.get(thermostat)
    assert state is None or state.state == "unavailable"


async def test_refresh_button_stays_inside_server_backoff(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry, _, _ = existing_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    last_success = coordinator.last_successful_update
    api.async_get_data.side_effect = ElcoResponseError("Rate limited", status=429, retry_after=300)
    await coordinator.async_refresh()
    refresh = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{GATEWAY_ID}_refresh")
    await hass.services.async_call("button", "press", {"entity_id": refresh}, blocking=True)
    assert api.async_get_data.await_count == 2
    assert coordinator.last_successful_update == last_success
