"""Diagnostics for ELCO Aerotop."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from homeassistant.components.automation import automations_with_entity
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.components.script import scripts_with_entity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_GATEWAY_ID, DOMAIN
from .diagnostic_utils import sanitize_diagnostics, schema_inventory


def _capability_review(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    """List only existing unconfirmed entries, using integration keys, never user IDs."""
    coordinator = entry.runtime_data
    registry = er.async_get(hass)
    review = []
    for (domain, key), reason in sorted(coordinator.unconfirmed.items()):
        unique_id = f"{coordinator.api.gateway_id}_{key}"
        entity_id = registry.async_get_entity_id(domain, DOMAIN, unique_id)
        row = registry.async_get(entity_id) if entity_id else None
        if row is None or row.config_entry_id != entry.entry_id:
            continue
        review.append(
            {
                "domain": domain,
                "key": key,
                "reason": reason,
                "disabled": row.disabled_by is not None,
                "custom_name": row.name is not None,
                "automation_references": len(automations_with_entity(hass, row.entity_id)),
                "script_references": len(scripts_with_entity(hass, row.entity_id)),
            }
        )
    return {
        "inventory": coordinator.inventory_status,
        "waiting_by_reason": dict(Counter(coordinator.unconfirmed.values())),
        "unconfirmed_registry_entries": review,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict:
    """Return redacted diagnostics."""
    coordinator = entry.runtime_data
    pressure = await coordinator.async_pressure_inputs()
    raw_data = asdict(coordinator.data) if coordinator.data is not None else None
    secrets = {
        str(entry.data.get(CONF_USERNAME, "")),
        str(entry.data.get(CONF_PASSWORD, "")),
        str(entry.data.get(CONF_GATEWAY_ID, "")),
    }
    return {
        **({"pressure_inputs": pressure} if pressure else {}),
        "config": async_redact_data(
            entry.data,
            {CONF_USERNAME, CONF_PASSWORD, CONF_GATEWAY_ID},
        ),
        "capability_review": _capability_review(hass, entry),
        "status": "waiting_for_first_snapshot" if raw_data is None else "snapshot_available",
        "response_schema": schema_inventory(raw_data, secrets),
        "data": sanitize_diagnostics(raw_data, secrets),
    }
