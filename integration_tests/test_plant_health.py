"""Verify plant health on ordinary polls and the Home Assistant refresh button."""

import asyncio

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry


async def test_warning_appears_and_clears_during_slow_discovery(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    warning = "Warning active:127: Legionella temp"
    healthy = {"errorText": "Status: OK", "gwOnline": True}
    api.async_get_plant_header.return_value = healthy
    entry = make_entry(hass)
    hass.config_entries.async_update_entry(entry, options={"scan_interval": 300})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    registry = er.async_get(hass)
    status = registry.async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_plant_status")
    online = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{GATEWAY_ID}_gateway_online")
    assert hass.states.get(status).state == "OK"
    assert hass.states.get(online).state == STATE_ON

    # Pause an hourly discovery after it has captured its base snapshot, in
    # between gateway reads so a normal poll can still acquire the lock.
    entered, resume = asyncio.Event(), asyncio.Event()
    probe = coordinator._async_serialized_optional_probe

    async def delayed(*args, **kwargs):
        entered.set()
        await resume.wait()
        return await probe(*args, **kwargs)

    monkeypatch.setattr(coordinator, "_async_serialized_optional_probe", delayed)
    slow = asyncio.create_task(coordinator.async_refresh_deferred_discovery(refresh_core=True))
    await asyncio.wait_for(entered.wait(), 2)
    api.async_get_plant_header.return_value = {"errorText": warning, "gwOnline": False}
    api.async_get_bus_errors.return_value = [{"code": 127}]
    await coordinator.async_refresh()
    assert hass.states.get(status).state == warning
    assert hass.states.get(online).state == STATE_OFF
    resume.set()
    await slow
    assert hass.states.get(status).state == warning
    assert hass.states.get(online).state == STATE_OFF
    assert coordinator.data.discovery.bus_errors == [{"code": 127}]

    api.async_get_plant_header.return_value = healthy
    api.async_get_bus_errors.return_value = []
    button = registry.async_get_entity_id("button", DOMAIN, f"{GATEWAY_ID}_refresh")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(status).state == "OK"
    assert hass.states.get(online).state == STATE_ON
    assert coordinator.data.discovery.bus_errors == []
    assert api.async_get_plant_header.await_count == api.async_get_bus_errors.await_count == 3
    assert api.async_get_plant_metadata.await_count == 2  # Setup and explicit slow discovery only.


@pytest.mark.parametrize("header", [None, {}, {"errorType": False}, TimeoutError()])
async def test_missing_plant_status_recovers_independently(hass, monkeypatch, header):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    hass.config_entries.async_update_entry(entry, options={"scan_interval": 300})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator = entry.runtime_data
    entity = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{GATEWAY_ID}_plant_status")
    api.async_get_plant_header.side_effect = [header, {"ErrorType": 0}]
    api.async_get_bus_errors.return_value = [{"code": 1}]
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert hass.states.get(entity).state == STATE_UNKNOWN
    assert coordinator.data.discovery.bus_errors == [{"code": 1}]
    await coordinator.async_refresh()
    assert hass.states.get(entity).state == "OK"
