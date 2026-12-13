"""Verify the explicit BSB metering check against real Home Assistant."""

import asyncio

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from test_galevo_beta import galevo_fixture as galevo_fixture
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoAuthenticationError, ElcoResponseError
from custom_components.elco_aerotop.bsb_controls import BSB_WRITABLE_ADDRESSES
from custom_components.elco_aerotop.const import BSB_DISCOVERY_ADDRESSES, BSB_METER_CONFIGURATION
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics


async def setup_meter(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    button = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, f"{GATEWAY_ID}_check_metering"
    )
    return button, entry.runtime_data


async def test_manual_meter_check_has_no_polling_or_writes(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    button, coordinator = await setup_meter(hass, entry)
    assert button
    expected = ["331912", "332471", "331916", "331917", "331918", "332472"]
    assert list(BSB_METER_CONFIGURATION.values()) == expected
    assert set(expected).isdisjoint(BSB_WRITABLE_ADDRESSES)
    assert set(expected).isdisjoint(BSB_DISCOVERY_ADDRESSES)
    assert all(
        set(expected).isdisjoint(call.args[0]) for call in api.async_get_bsb_points.await_args_list
    )
    assert coordinator.metering_check == {"status": "not_requested"}
    before = coordinator.data
    calls = []

    async def read(addresses):
        assert coordinator._gateway_lock.locked()
        calls.append(addresses)
        address = addresses[0]
        if address == expected[0]:
            raise ElcoResponseError("private", status=500)
        if address == expected[1]:
            return {"wrong": {"valueAsNumber": 1}}
        if address == expected[2]:
            return {address: {"valueAsNumber": 1100, "valueAsString": "private"}}
        if address == expected[3]:
            return {address: {"valueAsNumber": 0, "osv": True}}
        if address == expected[4]:
            return {address: {"valueAsNumber": 0}}
        return {address: {"valueAsNumber": 1, "anyError": True}}

    api.async_get_bsb_points.side_effect = read
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert calls == [(address,) for address in expected]
    export = await async_get_config_entry_diagnostics(hass, entry)
    report = export["metering_check"]
    assert report["status"] == "completed"
    assert "private" not in str(report)
    assert report["lines"] == {
        "3090": {"status": "unavailable:http_500"},
        "3095": {"status": "missing"},
        "3097": {"status": "available", "value": 1100},
        "3098": {"status": "out_of_service"},
        "3100": {"status": "available", "value": 0},
        "3109": {"status": "controller_error"},
    }
    assert coordinator.data is before
    api.async_write_bsb_point.assert_not_called()
    with pytest.raises(HomeAssistantError):
        coordinator.start_meter_check()
    assert len(calls) == 6


@pytest.mark.parametrize(
    "error",
    [
        ElcoAuthenticationError("rejected", reason="http_403"),
        ElcoResponseError("rate", status=429, retry_after=120),
        ElcoResponseError("retry", status=500, retry_after=60),
        ElcoResponseError("server", status=503),
        TimeoutError(),
    ],
)
async def test_meter_check_honors_service_limits(hass, monkeypatch, error):
    api, _ = fake_gateway(monkeypatch)
    _, coordinator = await setup_meter(hass, make_entry(hass))
    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.side_effect = error
    coordinator.start_meter_check()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert api.async_get_bsb_points.await_count == 1
    assert coordinator.metering_check["status"] == "interrupted"
    assert coordinator.last_update_success
    if getattr(error, "retry_after", None):
        assert coordinator._gateway_backoff() > 0


@pytest.mark.parametrize("reason", ["command", "unload"])
async def test_meter_check_cancels_and_cannot_overlap(hass, monkeypatch, reason):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    _, coordinator = await setup_meter(hass, entry)
    started = asyncio.Event()

    async def wait_for_cancellation(addresses):
        started.set()
        await asyncio.Event().wait()

    api.async_get_bsb_points.reset_mock()
    api.async_get_bsb_points.side_effect = wait_for_cancellation
    coordinator.start_meter_check()
    await asyncio.wait_for(started.wait(), timeout=3)
    with pytest.raises(HomeAssistantError):
        coordinator.start_meter_check()
    if reason == "unload":
        assert await hass.config_entries.async_unload(entry.entry_id)
    else:
        await coordinator._async_cancel_deferred_discovery()
    assert coordinator.metering_check["status"] == "interrupted"
    assert api.async_get_bsb_points.await_count == 1
    assert not coordinator._gateway_lock.locked()
    assert not coordinator._discovery_lock.locked()


@pytest.mark.parametrize("family", ["unknown", "no_hp", "galevo"])
async def test_meter_check_requires_confirmed_bsb_heat_pump(hass, monkeypatch, request, family):
    if family == "galevo":
        api, entry, _ = request.getfixturevalue("galevo_fixture")
    else:
        api, _ = fake_gateway(monkeypatch)
        entry = make_entry(hass)
        if family == "unknown":
            api.last_features_response = {}
        else:
            api.async_get_features.return_value = {
                **api.async_get_features.return_value,
                "hpSys": False,
            }
    _, coordinator = await setup_meter(hass, entry)
    assert not any(
        item.unique_id.endswith("_check_metering")
        for item in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    )
    with pytest.raises(HomeAssistantError):
        coordinator.start_meter_check()
