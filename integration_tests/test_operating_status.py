"""Verify live BSB operating signals and retirement of the trial cache."""

import asyncio

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoResponseError
from custom_components.elco_aerotop.const import BSB_ENTITY_ADDRESSES, CONFIG_ENTRY_MINOR_VERSION
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics
from custom_components.elco_aerotop.operating_status import (
    DHW_ADDRESS,
    STATUS_ADDRESS,
    controller_status,
)


def old_store(hass, entry_id):
    return Store(hass, 1, f"{DOMAIN}.operating_trial.{entry_id}", private=True)


async def setup_status(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return api, entry


async def test_upgrade_preserves_entities_and_removes_only_own_trial_cache(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    hass.config_entries.async_update_entry(entry, minor_version=2)
    samples = [{"time": 100, "8820_q3": True}]
    await old_store(hass, entry.entry_id).async_save(samples)
    await old_store(hass, "another-entry").async_save(samples)
    registry = er.async_get(hass)
    status = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{GATEWAY_ID}_heat_pump_controller_status",
        config_entry=entry,
        suggested_object_id="existing_controller_status",
    )
    output = registry.async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{GATEWAY_ID}_dhw_output_active",
        config_entry=entry,
        suggested_object_id="existing_q3",
    )
    points = {
        STATUS_ADDRESS: {
            "valueAsNumber": 46,
            "enumOptions": [{"value": 46, "text": "Compressor on"}],
        },
        DHW_ADDRESS: {"valueAsNumber": 0},
    }

    async def read(addresses):
        return {key: points[key] for key in addresses if key in points}

    api.async_get_bsb_points.side_effect = read
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.minor_version == CONFIG_ENTRY_MINOR_VERSION
    assert hass.states.get(status.entity_id).state == "Compressor on"
    assert hass.states.get(status.entity_id).attributes["status_code"] == 46
    assert hass.states.get(output.entity_id).state == "off"

    points[STATUS_ADDRESS] = {"valueAsNumber": 83}
    points[DHW_ADDRESS] = {"valueAsNumber": 5}
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(status.entity_id).state == "83"
    assert hass.states.get(status.entity_id).attributes["status_code"] == 83
    assert hass.states.get(output.entity_id).state == "unavailable"

    del points[STATUS_ADDRESS]
    points[DHW_ADDRESS] = {"valueAsNumber": 1}
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(status.entity_id).state == "unavailable"
    assert "status_code" not in hass.states.get(status.entity_id).attributes
    assert hass.states.get(output.entity_id).state == "on"
    assert "operating_status_trial" not in await async_get_config_entry_diagnostics(hass, entry)
    assert await old_store(hass, entry.entry_id).async_load() is None
    assert await old_store(hass, "another-entry").async_load() == samples


async def test_busy_rate_limit_and_partial_timeout(hass, monkeypatch):
    api, entry = await setup_status(hass, monkeypatch)
    coordinator = entry.runtime_data
    api.async_get_bsb_points.reset_mock()
    async with coordinator._command_lock:
        await coordinator._async_refresh_operating_status()
    api.async_get_bsb_points.assert_not_awaited()
    api.async_get_bsb_points.side_effect = [TimeoutError(), {DHW_ADDRESS: {"valueAsNumber": 0}}]
    await coordinator._async_refresh_operating_status()
    assert coordinator.heat_pump_controller_status is None
    assert coordinator.dhw_output_active is False
    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.side_effect = ElcoResponseError(
        "slow down", status=429, retry_after=90
    )
    await coordinator._async_refresh_operating_status()
    api.async_get_bsb_points.assert_awaited_once()
    assert coordinator.dhw_output_active is None and coordinator.last_update_success
    assert coordinator._gateway_backoff() > 0


async def test_unload_drains_active_read(hass, monkeypatch):
    api, entry = await setup_status(hass, monkeypatch)
    started, release = asyncio.Event(), asyncio.Event()

    async def blocked(addresses):
        started.set()
        await release.wait()
        return {STATUS_ADDRESS: {"valueAsNumber": 17}}

    coordinator = entry.runtime_data
    api.async_get_bsb_points.side_effect = blocked
    await coordinator.async_refresh()
    await started.wait()
    unload = asyncio.create_task(hass.config_entries.async_unload(entry.entry_id))
    await asyncio.sleep(0)
    release.set()
    assert await unload
    assert coordinator.heat_pump_controller_status is None


@pytest.mark.parametrize(("family", "heat_pump"), [(3, True), (5, False), (None, True)])
async def test_operating_reads_skip_unsupported_installations(hass, monkeypatch, family, heat_pump):
    api, entry = await setup_status(hass, monkeypatch)
    coordinator = entry.runtime_data
    api.last_features_response = {"data": {"plant": {"systemType": family}}}
    coordinator._features = {"hpSys": heat_pump}
    api.async_get_bsb_points.reset_mock()
    await coordinator._async_poll_heat_pump(False)
    api.async_get_bsb_points.assert_not_awaited()


@pytest.mark.parametrize(
    "point",
    [None, {"valueAsNumber": True}, {"valueAsNumber": 1.5}, {"valueAsNumber": 0, "osv": True}],
)
def test_invalid_status_is_unknown(point):
    assert controller_status(point) is None


@pytest.mark.parametrize("interval", [300, 3600])
async def test_operating_reads_follow_entry_refresh(hass, monkeypatch, interval):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    hass.config_entries.async_update_entry(entry, options={"scan_interval": interval})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    for _ in range(2):
        requests = [c.args for c in api.async_get_bsb_points.await_args_list]
        assert requests.count(((STATUS_ADDRESS,),)) == requests.count(((DHW_ADDRESS,),)) == 1
        api.async_get_bsb_points.reset_mock()
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert await old_store(hass, entry.entry_id).async_load() is None


@pytest.mark.parametrize(
    ("setting", "line", "value"),
    [("mode", "700", 3), ("comfort", "710", 23.5), ("reduced", "712", 21)],
)
@pytest.mark.parametrize("missing", [False, True])
async def test_one_diagnostic_reread_after_command(
    hass, monkeypatch, setting, line, value, missing
):
    api, entry = await setup_status(hass, monkeypatch)
    coordinator = entry.runtime_data
    address = BSB_ENTITY_ADDRESSES[line]
    # A lagging controller may still report its old value. Never echo the command.
    point = {"valueAsNumber": value - 1}
    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.return_value = {} if missing else {address: point}
    if setting == "mode":
        await coordinator.async_set_zone_mode(1, value)
    else:
        await coordinator.async_set_zone_temperature(1, setting, value)
    await hass.async_block_till_done(wait_background_tasks=True)
    api.async_get_bsb_points.assert_awaited_once_with((address,))
    assert coordinator.data.discovery.bsb_points[address] == (None if missing else point)
    assert coordinator.last_update_success
