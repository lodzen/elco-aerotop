"""Verify the field trial through real HA entities, persistence and diagnostics."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.helpers import entity_registry as er
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoResponseError
from custom_components.elco_aerotop.const import SYSTEM_TYPE_BSB, SYSTEM_TYPE_GALEVO
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics
from custom_components.elco_aerotop.operating_trial import (
    DHW_ADDRESS,
    MAX_SAMPLES,
    STATUS_ADDRESS,
    _status,
    trial_store,
)


async def setup_trial(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return api, entry


async def test_cycle_gaps_reload_and_export(hass, monkeypatch):
    api, entry = await setup_trial(hass, monkeypatch)
    trial = entry.runtime_data.operating_trial
    status_read = {"valueAsNumber": 46, "enumOptions": [{"value": 46, "text": "Compressor on"}]}
    points = {DHW_ADDRESS: {"valueAsNumber": 0}, STATUS_ADDRESS: status_read}

    async def read(addresses):
        return {key: points[key] for key in addresses if key in points}

    api.async_get_bsb_points.side_effect = read
    now = datetime.now(UTC)

    def state(domain, key):
        entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{GATEWAY_ID}_{key}")
        return hass.states.get(entity_id).state

    for minutes, q3 in [(15, 0), (10, 1), (5, 0)]:
        points[DHW_ADDRESS] = {"valueAsNumber": q3}
        await trial.async_sample(now - timedelta(minutes=minutes))
        await hass.async_block_till_done()
        assert state("binary_sensor", "dhw_output_active") == ("on" if q3 else "off")
        assert state("sensor", "heat_pump_controller_status") == "Compressor on"
    points[DHW_ADDRESS] = {"valueAsNumber": 5}
    points[STATUS_ADDRESS] = {"valueAsNumber": 83}
    await trial.async_sample(now)
    assert state("binary_sensor", "dhw_output_active") == "unavailable"
    assert state("sensor", "heat_pump_controller_status") == "83"

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert state("sensor", "heat_pump_controller_status") == "unavailable"
    report = (await async_get_config_entry_diagnostics(hass, entry))["operating_status_trial"]
    assert [s["8820_q3"] for s in report["samples"]] == [False, True, False, None]
    assert all("tank_c" in s and "core_snapshot_at" in s for s in report["samples"])
    assert GATEWAY_ID not in str(report)
    del points[STATUS_ADDRESS]
    points[DHW_ADDRESS] = {"valueAsNumber": 1}
    await entry.runtime_data.operating_trial.async_sample(now)
    assert state("sensor", "heat_pump_controller_status") == "unavailable"
    assert state("binary_sensor", "dhw_output_active") == "on"
    await hass.config_entries.async_remove(entry.entry_id)
    assert await trial_store(hass, entry.entry_id).async_load() is None


async def test_busy_rate_limit_and_partial_timeout(hass, monkeypatch):
    api, entry = await setup_trial(hass, monkeypatch)
    coordinator = entry.runtime_data
    trial = coordinator.operating_trial
    now = datetime.now(UTC)
    api.async_get_bsb_points.reset_mock()
    async with coordinator._gateway_lock:
        await trial.async_sample(now)
    api.async_get_bsb_points.assert_not_awaited()
    assert set(trial.samples[-1]["read"].values()) == {"busy"}
    api.async_get_bsb_points.side_effect = [TimeoutError(), {DHW_ADDRESS: {"valueAsNumber": 0}}]
    await trial.async_sample(now)
    assert trial.status is None and trial.output is False
    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.side_effect = ElcoResponseError(
        "slow down", status=429, retry_after=90
    )
    await trial.async_sample(now)
    api.async_get_bsb_points.assert_awaited_once()
    assert trial.samples[-1]["read"]["8820"] == "deferred"
    assert trial.output is None and coordinator.last_update_success
    assert coordinator._gateway_backoff() > 0


async def test_history_limits_privacy_and_entry_isolation(hass, monkeypatch):
    _, entry = await setup_trial(hass, monkeypatch)
    now = int(datetime.now(UTC).timestamp())
    trial = entry.runtime_data.operating_trial
    rows = [{"time": now - age * 300, "8006_label": GATEWAY_ID} for age in range(2200, 0, -1)]
    await trial.store.async_save(rows)
    report = (await async_get_config_entry_diagnostics(hass, entry))["operating_status_trial"]
    assert 2000 < len(report["samples"]) <= MAX_SAMPLES
    assert report["samples"][-1]["8006_label"] == "<redacted>"
    assert await trial_store(hass, "another-entry").async_load() is None
    assert not trial._recent(datetime.now(UTC) + timedelta(days=8))


async def test_unload_drains_active_sample(hass, monkeypatch):
    api, entry = await setup_trial(hass, monkeypatch)
    started, release = asyncio.Event(), asyncio.Event()

    async def blocked(addresses):
        started.set()
        await release.wait()
        return {}

    api.async_get_bsb_points.side_effect = blocked
    trial = entry.runtime_data.operating_trial
    task = asyncio.create_task(trial.async_sample(datetime.now(UTC)))
    await started.wait()
    unload = asyncio.create_task(hass.config_entries.async_unload(entry.entry_id))
    await asyncio.sleep(0)
    release.set()
    assert await unload
    await task
    assert not trial.samples


@pytest.mark.parametrize(
    ("family", "heat_pump"), [(SYSTEM_TYPE_GALEVO, True), (SYSTEM_TYPE_BSB, False), (None, True)]
)
async def test_trial_skips_unsupported_installations(hass, monkeypatch, family, heat_pump):
    api, entry = await setup_trial(hass, monkeypatch)
    coordinator = entry.runtime_data
    discovery = replace(
        coordinator.data.discovery, system_type=family, features={"hpSys": heat_pump}
    )
    coordinator.data = replace(coordinator.data, discovery=discovery)
    api.async_get_bsb_points.reset_mock()
    await coordinator.operating_trial.async_sample(datetime.now(UTC))
    api.async_get_bsb_points.assert_not_awaited()
    assert not coordinator.operating_trial.samples


@pytest.mark.parametrize(
    "point",
    [None, {"valueAsNumber": True}, {"valueAsNumber": 1.5}, {"valueAsNumber": 0, "osv": True}],
)
def test_invalid_status_is_unknown(point):
    assert _status(point) == (None, None)
