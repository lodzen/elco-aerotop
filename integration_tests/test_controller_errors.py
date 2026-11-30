"""Exercise the Remocon controller error sensors through coordinator refreshes."""

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

CONTROLLER_ERRORS = (("sensor", "controller_error_count"), ("binary_sensor", "controller_error"))


def _error_entity_ids(hass):
    registry = er.async_get(hass)
    return tuple(
        registry.async_get_entity_id(domain, DOMAIN, f"{GATEWAY_ID}_{key}")
        for domain, key in CONTROLLER_ERRORS
    )


@pytest.mark.parametrize(
    ("payload", "failure", "probe_status"),
    [
        (None, TimeoutError, "unavailable:TimeoutError"),
        (None, None, "unavailable:invalid_payload"),
        ({"error": "unexpected response"}, None, "unavailable:invalid_payload"),
        ("", None, "unavailable:invalid_payload"),
        (False, None, "unavailable:invalid_payload"),
    ],
    ids=["timeout", "null", "object", "string", "boolean"],
)
async def test_controller_error_sensors_recover_after_failed_read(
    hass, monkeypatch, caplog, payload, failure, probe_status
):
    api, _ = fake_gateway(monkeypatch)
    errors = [{"code": code} for code in range(1, 13)]
    api.async_get_bus_errors.return_value = errors
    entry = make_entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    count_id, problem_id = _error_entity_ids(hass)
    assert hass.states.get(count_id).state == "12"
    assert hass.states.get(problem_id).state == STATE_ON
    assert hass.states.get(problem_id).attributes["errors"] == errors[:10]

    api.async_get_bus_errors.return_value = payload
    api.async_get_bus_errors.side_effect = failure
    coordinator = entry.runtime_data
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert coordinator.last_update_success
    assert coordinator.data.discovery.probe_status["bus_errors"] == probe_status
    assert hass.states.get(count_id).state == STATE_UNAVAILABLE
    assert hass.states.get(problem_id).state == STATE_UNAVAILABLE
    assert "errors" not in hass.states.get(problem_id).attributes
    assert "Unexpected error updating listener" not in caplog.text

    api.async_get_bus_errors.side_effect = None
    api.async_get_bus_errors.return_value = []
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert _error_entity_ids(hass) == (count_id, problem_id)
    assert coordinator.data.discovery.probe_status["bus_errors"] == "available"
    assert hass.states.get(count_id).state == "0"
    assert hass.states.get(problem_id).state == STATE_OFF
    assert hass.states.get(problem_id).attributes["errors"] == []

    api.async_get_bus_errors.return_value = errors[-1:]
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert hass.states.get(count_id).state == "1"
    assert hass.states.get(problem_id).state == STATE_ON
    assert hass.states.get(problem_id).attributes["errors"] == errors[-1:]


@pytest.mark.parametrize("existing_entities", [False, True], ids=["new", "existing"])
async def test_controller_error_discovery_after_missing_startup_read(
    hass, monkeypatch, existing_entities
):
    api, _ = fake_gateway(monkeypatch)
    api.async_get_bus_errors.return_value = None
    entry = make_entry(hass)
    registry = er.async_get(hass)
    if existing_entities:
        for domain, key in CONTROLLER_ERRORS:
            registry.async_get_or_create(
                domain,
                DOMAIN,
                f"{GATEWAY_ID}_{key}",
                config_entry=entry,
                suggested_object_id=f"existing_{key}",
            )
    previous_ids = _error_entity_ids(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    if existing_entities:
        for entity_id in previous_ids:
            assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    else:
        assert _error_entity_ids(hass) == (None, None)

    api.async_get_bus_errors.return_value = []
    await entry.runtime_data.async_refresh_deferred_discovery(refresh_core=True)
    await hass.async_block_till_done()
    count_id, problem_id = _error_entity_ids(hass)
    if existing_entities:
        assert (count_id, problem_id) == previous_ids
    assert hass.states.get(count_id).state == "0"
    assert hass.states.get(problem_id).state == STATE_OFF
