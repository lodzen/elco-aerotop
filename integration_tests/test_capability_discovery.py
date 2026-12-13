"""Regression cases for evidence-driven discovery on real HA registries."""

import asyncio
from dataclasses import replace
from unittest.mock import Mock

import pytest
from homeassistant.helpers import entity_registry as er
from test_galevo_beta import galevo_fixture as galevo_fixture
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop import diagnostics
from custom_components.elco_aerotop.api import (
    ElcoAuthenticationError,
    ElcoConnectionError,
    ElcoResponseError,
)

FACTOR = "annual_performance_factor_1"
LEVEL = "automated_monitoring_hydraulic_pressure"
NOTICE = "predictive_maintenance_count"


def row(hass, key, domain="sensor"):
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(domain, DOMAIN, f"{GATEWAY_ID}_{key}")
    return registry.async_get(entity_id) if entity_id else None


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry.runtime_data


async def refresh(hass, coordinator):
    coordinator._polls_until_slow_discovery = 0
    await coordinator.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)


def points_for(api, points):
    api.async_get_bsb_points.side_effect = lambda addresses: {
        address: points[address] for address in addresses if address in points
    }


async def test_partial_bsb_fixture_does_not_create_catalog(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    points = {
        **{str(333490 + slot): {"valueAsNumber": 0, "osv": True} for slot in range(1, 11)},
        "333501": {"valueAsNumber": 0},
        "333522": {"valueAsString": "12,5 kWh"},
        "333481": {"valueAsString": "2024/02/29 *:*:*"},
        "333482": {"valueAsString": "2025/02/29 *:*:*"},
        "334189": {"valueAsNumber": 0, "osv": True},
        "5834170": {"valueAsNumber": 350, "osv": True},
        "5834175": {"valueAsNumber": 31},
        "327836": {"fields": [{"name": "Maintenance priority 1", "valueAsNumber": 0}]},
    }
    points_for(api, points)
    api.async_get_automated_monitoring.side_effect = ElcoAuthenticationError(
        "denied", reason="http_403"
    )
    coordinator = await setup(hass, make_entry(hass))
    for slot in range(1, 11):
        assert not row(hass, f"annual_performance_factor_{slot}")
    for key in (
        "annual_energy_record_2_date",
        "annual_energy_input_heating_1",
        "heat_pump_gas_temperature",
        "source_outlet_temperature",
        "maintenance_code_1",
        "controller_clock",
        "bus_devices",
        LEVEL,
        NOTICE,
    ):
        assert not row(hass, key), key
    assert row(hass, "maintenance_priority_1")
    assert row(hass, "hot_gas_temperature")
    assert row(hass, "annual_energy_record_1_date")
    for key in ("annual_heat_delivered_heating_1", "annual_energy_input_heating_2"):
        assert row(hass, key).disabled_by == er.RegistryEntryDisabler.INTEGRATION
        assert row(hass, key).capabilities["elco_confirmed_family"] == "5"
    assert coordinator.unconfirmed["sensor", FACTOR] == "out_of_service"
    assert coordinator.unconfirmed["sensor", NOTICE] == "restricted"
    assert api.async_get_automated_monitoring.await_count == 1
    assert not api.async_read_features.called
    button = row(hass, "zone_1_cancel_holiday", "button")
    assert hass.states.get(button.entity_id).state == "unavailable"


@pytest.mark.parametrize(
    "point",
    [
        {"osv": True},
        {"osv": 1},
        {"available": True, "isAvailable": False},
        {"anyError": True},
        {"deviceFailure": True},
        {"commErrorCode": 12},
        {"bsbErrorCode": "1"},
        {"valueAsNumber": False},
        {"valueAsNumber": -1},
        {"valueAsNumber": float("inf")},
        {"valueAsString": "NaN"},
        {"valueAsString": "3 W"},
        {"unit": "kW"},
        {"fields": [{"value": 2}]},
    ],
)
async def test_bad_first_value_recovery_and_disabled_reload(hass, monkeypatch, point):
    api, _ = fake_gateway(monkeypatch)
    points = {"333491": {"valueAsNumber": 2, **point}}
    points_for(api, points)
    entry = make_entry(hass)
    coordinator = await setup(hass, entry)
    assert row(hass, FACTOR) is None
    points["333491"] = {"valueAsNumber": 0}
    await refresh(hass, coordinator)
    original = row(hass, FACTOR)
    assert original.disabled_by == er.RegistryEntryDisabler.INTEGRATION
    points.clear()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert row(hass, FACTOR).id == original.id
    assert ("sensor", FACTOR) not in entry.runtime_data.unconfirmed


async def test_monitoring_permissions_partial_response_and_outage(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    request = api.async_get_automated_monitoring
    request.side_effect = ElcoAuthenticationError("denied", reason="http_403")
    entry = make_entry(hass)
    coordinator = await setup(hass, entry)
    await refresh(hass, coordinator)
    await refresh(hass, coordinator)
    assert request.await_count == 2
    assert row(hass, NOTICE) is None
    request.side_effect = None
    request.return_value = {
        "automatedMonitoring": {"hydraulicPressure": 0, "other": False},
        "predictiveMaintenances": [],
    }
    coordinator._probe_failures.clear()
    await refresh(hass, coordinator)
    level, count = row(hass, LEVEL), row(hass, NOTICE)
    assert float(hass.states.get(level.entity_id).state) == 0
    assert hass.states.get(count.entity_id).state == "0"
    assert not row(hass, "automated_monitoring_other")
    assert not row(hass, "automated_monitoring_combustion")
    request.side_effect = ElcoResponseError("outage", status=500)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    for original, key in ((level, LEVEL), (count, NOTICE)):
        assert row(hass, key).id == original.id
        state = hass.states.get(original.entity_id)
        assert state.state == "unavailable" and not state.attributes.get("restored")
    request.side_effect = None
    await refresh(hass, entry.runtime_data)
    assert hass.states.get(count.entity_id).state == "0"


async def test_upgrade_review_is_private_read_only_and_respects_disabled(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    registry = er.async_get(hass)
    original = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{GATEWAY_ID}_{LEVEL}",
        config_entry=entry,
        suggested_object_id="custom_reference",
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    registry.async_update_entity(original.entity_id, name="Custom label")
    monkeypatch.setattr(diagnostics, "automations_with_entity", Mock(return_value=["hidden"]))
    monkeypatch.setattr(diagnostics, "scripts_with_entity", Mock(return_value=[]))
    coordinator = await setup(hass, entry)
    report = (await diagnostics.async_get_config_entry_diagnostics(hass, entry))[
        "capability_review"
    ]
    assert report["unconfirmed_registry_entries"] == [
        {
            "key": LEVEL,
            "domain": "sensor",
            "disabled": True,
            "custom_name": True,
            "reason": "no_evidence",
            "automation_references": 1,
            "script_references": 0,
        }
    ]
    for token in (GATEWAY_ID, "Custom label", "custom_reference", "hidden"):
        assert token not in str(report)
    api.async_get_automated_monitoring.return_value = {
        "automatedMonitoring": {"hydraulicPressure": 1}
    }
    await refresh(hass, coordinator)
    assert ("sensor", LEVEL) not in coordinator.unconfirmed
    updated = row(hass, LEVEL)
    assert updated.disabled_by == er.RegistryEntryDisabler.USER
    assert updated.name == "Custom label" and updated.id == original.id
    assert not hass.states.get(updated.entity_id)


async def test_galevo_empty_inventory_and_short_series(hass, galevo_fixture):
    api, entry, items = galevo_fixture
    items["IsDhwBoost:0"] = {"value": False}
    api.async_get_galevo_bus_devices.return_value = []
    api.async_get_galevo_consumption_sequences.return_value = [{"k": 1, "p": 4, "v": [0]}]
    coordinator = await setup(hass, entry)
    assert not row(hass, "bus_devices")
    assert not row(hass, "energy_heating_last_12_complete_months")
    assert not row(hass, "energy_dhw_last_month")
    assert not row(hass, FACTOR)
    assert row(hass, "energy_heating_last_month")
    assert hass.states.get(row(hass, "dhw_boost", "binary_sensor").entity_id).state == "off"
    api.async_get_galevo_bus_devices.return_value = [{"name": "Module"}]
    api.async_get_galevo_consumption_sequences.return_value = [{"k": 1, "p": 4, "v": [0] * 12}]
    await refresh(hass, coordinator)
    assert row(hass, "bus_devices")
    assert row(hass, "energy_heating_last_12_complete_months")
    api.async_get_bsb_points.assert_not_awaited()


async def test_new_bsb_zone_is_verified_and_added_once(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    original = api.async_get_data.side_effect

    async def read(zones, **kwargs):
        data = await original(zones, **kwargs)
        return replace(
            data, zones={number: replace(data.zones[1], number=number) for number in zones}
        )

    api.async_get_data.side_effect = read
    entry = make_entry(hass)
    coordinator = await setup(hass, entry)
    api.async_get_features.return_value = {"zones": [{"num": 1}, {"num": "2"}]}
    coordinator._inventory_due = 1
    await refresh(hass, coordinator)
    assert coordinator._zone_numbers == [1, 2]
    await refresh(hass, coordinator)
    thermostat = row(hass, "zone_2_thermostat", "climate")
    assert thermostat
    await refresh(hass, coordinator)
    assert row(hass, "zone_2_thermostat", "climate").id == thermostat.id
    assert api.async_read_features.await_count == 1
    assert api.async_get_features.await_count == 1


@pytest.mark.parametrize(
    "inventory,expected",
    [
        ({"zones": []}, "incomplete_inventory"),
        ({"zones": [{"num": n} for n in range(1, 9)]}, "incomplete_inventory"),
        ({"zones": [{"num": 2}]}, "incomplete_inventory"),
        ({"zones": [{"num": 1}, {"num": 2, "isHidden": True}]}, "checked"),
        ({"zones": [{"num": 1}, {"num": 2}]}, "unverified_zones"),
    ],
)
async def test_inventory_never_loses_existing_zone(hass, monkeypatch, inventory, expected):
    api, _ = fake_gateway(monkeypatch)
    coordinator = await setup(hass, make_entry(hass))
    api.async_get_features.return_value = inventory
    coordinator._inventory_due = 1
    await refresh(hass, coordinator)
    assert coordinator.inventory_status == expected
    assert coordinator._zone_numbers == [1]
    assert not row(hass, "zone_2_thermostat", "climate")
    assert coordinator.last_update_success


@pytest.mark.parametrize(
    "error",
    [ElcoConnectionError("offline"), ElcoResponseError("rate", status=429, retry_after=60)],
)
async def test_inventory_timeout_and_rate_limit(hass, monkeypatch, error):
    api, _ = fake_gateway(monkeypatch)
    coordinator = await setup(hass, make_entry(hass))
    api.async_read_features.side_effect = error
    coordinator._inventory_due = 1
    await refresh(hass, coordinator)
    assert coordinator._zone_numbers == [1]
    assert coordinator.last_update_success
    assert coordinator.inventory_status == "unavailable"
    if isinstance(error, ElcoResponseError):
        assert coordinator._gateway_backoff() > 0
    await coordinator.async_refresh_deferred_discovery()
    assert api.async_read_features.await_count == 1


async def test_controller_change_blocks_writes(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    coordinator = await setup(hass, make_entry(hass))
    api.async_read_features.side_effect = None
    api.async_read_features.return_value = ({"plant": {"systemType": 3}}, {"zones": [{"num": 1}]})
    coordinator._inventory_due = 1
    await refresh(hass, coordinator)
    assert coordinator.inventory_status == "controller_changed"
    with pytest.raises(ElcoResponseError, match="family changed"):
        coordinator._check_command_allowed()
    assert api.last_features_response["data"]["plant"]["systemType"] == 5


async def test_unload_during_inventory_cancels_pending_read(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    coordinator = await setup(hass, entry)
    started = asyncio.Event()

    async def blocked():
        started.set()
        await asyncio.Event().wait()

    api.async_read_features.side_effect = blocked
    coordinator._inventory_due = 1
    coordinator._polls_until_slow_discovery = 0
    await coordinator.async_refresh()
    async with asyncio.timeout(3):
        await started.wait()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not coordinator._gateway_lock.locked()
    assert coordinator._zone_numbers == [1]


async def test_feature_only_update_adds_em20_without_crossing_families(hass, galevo_fixture):
    api, entry, _ = galevo_fixture
    api.async_get_menu_items.return_value = {"348": {"value": 32}}
    coordinator = await setup(hass, entry)
    assert not row(hass, "heat_pump_flow_temperature")
    api.async_get_features.return_value = {"hasEm20": True, "unknown": True}
    coordinator._inventory_due = 1
    await refresh(hass, coordinator)
    await refresh(hass, coordinator)
    assert coordinator.inventory_status == "checked"
    assert coordinator._features["hasEm20"] is True
    assert "unknown" not in coordinator._features
    flow = row(hass, "heat_pump_flow_temperature")
    assert float(hass.states.get(flow.entity_id).state) == 32
    api.async_get_bsb_points.assert_not_awaited()


async def test_user_disabled_and_renamed_entity_retains_registry_choice(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    api.async_get_automated_monitoring.return_value = {"predictiveMaintenances": []}
    await setup(hass, entry)
    registry = er.async_get(hass)
    original = row(hass, NOTICE)
    registry.async_update_entity(
        original.entity_id, new_entity_id="sensor.renamed_counter", name="My counter"
    )
    registry.async_update_entity(
        "sensor.renamed_counter", disabled_by=er.RegistryEntryDisabler.USER
    )
    api.async_get_automated_monitoring.return_value = {}
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert row(hass, NOTICE).id == original.id
    assert row(hass, NOTICE).name == "My counter"
    assert row(hass, NOTICE).entity_id == "sensor.renamed_counter"
    assert row(hass, NOTICE).disabled_by == er.RegistryEntryDisabler.USER
    assert ("sensor", NOTICE) not in entry.runtime_data.unconfirmed


async def test_bsb_controls_wait_for_their_own_input(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    points = {"2950646": {"osv": True, "valueAsNumber": 1}}
    points_for(api, points)
    coordinator = await setup(hass, make_entry(hass))
    key = "heating_curve_slope_720"
    assert not row(hass, key, "number")
    assert not row(hass, key)
    points["2950646"] = {"valueAsNumber": 1.2}
    await refresh(hass, coordinator)
    assert row(hass, key, "number").disabled_by == er.RegistryEntryDisabler.INTEGRATION
    assert row(hass, key).disabled_by == er.RegistryEntryDisabler.INTEGRATION
    assert not row(hass, "summer_winter_heating_limit_730", "number")


async def test_missing_field_in_successful_monitoring_response(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_automated_monitoring.return_value = {
        "automatedMonitoring": {"hydraulicPressure": 1, "other": 1}
    }
    coordinator = await setup(hass, make_entry(hass))
    original = row(hass, LEVEL)
    api.async_get_automated_monitoring.return_value = {"automatedMonitoring": {"other": 0}}
    await refresh(hass, coordinator)
    assert hass.states.get(original.entity_id).state == "unknown"
    other = row(hass, "automated_monitoring_other")
    assert float(hass.states.get(other.entity_id).state) == 0
    assert row(hass, LEVEL).id == original.id


@pytest.mark.parametrize(
    "point,expected",
    [
        ({"valueAsString": "0,0 °C"}, 0),
        ({"valueAsNumber": -2, "unit": "°C"}, -2),
        ({"valueAsNumber": 35, "unit": "°F"}, None),
        ({"valueAsNumber": 35, "deviceFailure": True}, None),
    ],
)
async def test_temperature_requires_usable_celsius(hass, monkeypatch, point, expected):
    api, _ = fake_gateway(monkeypatch)
    points_for(api, {"5834029": point})
    await setup(hass, make_entry(hass))
    flow = row(hass, "heat_pump_flow_temperature")
    if expected is None:
        assert flow is None
    else:
        assert float(hass.states.get(flow.entity_id).state) == expected
