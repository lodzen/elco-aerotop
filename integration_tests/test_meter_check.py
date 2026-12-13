"""Retire the temporary diagnostic control without disturbing normal entities."""

import pytest
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.const import BSB_DISCOVERY_ADDRESSES
from custom_components.elco_aerotop.diagnostics import async_get_config_entry_diagnostics


@pytest.mark.parametrize("legacy", ["fresh", "renamed", "disabled", "foreign"])
async def test_retire_only_own_meter_check(hass, monkeypatch, legacy):
    api, _ = fake_gateway(monkeypatch)
    entry = make_entry(hass)
    registry = er.async_get(hass)
    key = f"{GATEWAY_ID}_check_metering"
    owner = entry
    if legacy == "foreign":
        owner = MockConfigEntry(domain=DOMAIN, unique_id="other")
        owner.add_to_hass(hass)
    if legacy != "fresh":
        registry.async_get_or_create(
            "button",
            DOMAIN,
            key,
            suggested_object_id="custom_name",
            config_entry=owner,
            disabled_by=er.RegistryEntryDisabler.USER if legacy == "disabled" else None,
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    found = registry.async_get_entity_id("button", DOMAIN, key)
    assert found == ("button.custom_name" if legacy == "foreign" else None)
    assert registry.async_get_entity_id("button", DOMAIN, f"{GATEWAY_ID}_refresh")
    assert not registry.async_get_entity_id(
        "sensor", DOMAIN, f"{GATEWAY_ID}_dhw_effective_target_temperature"
    )
    assert entry.runtime_data._dhw_transition_unsub is None
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert "metering_check" not in report and "live_metering_quality" not in report
    assert report["status"] == "snapshot_available"
    retired = {"331912", "332471", "331916", "331917", "331918", "332472"}
    assert retired.isdisjoint(BSB_DISCOVERY_ADDRESSES)
    assert all(
        retired.isdisjoint(call.args[0]) for call in api.async_get_bsb_points.await_args_list
    )
