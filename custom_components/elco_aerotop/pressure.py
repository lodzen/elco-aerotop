"""Keep candidate RVS61 inputs separate from verified circuit pressure."""

from __future__ import annotations

import re
from typing import Any

from .const import BSB_ENTITY_ADDRESSES, SYSTEM_TYPE_BSB, SYSTEM_TYPE_GALEVO
from .galevo import system_item_number
from .models import ElcoData, bsb_live_number, bsb_point_available, bsb_point_value, parse_number

# Candidate addresses from BSB-LAN. Input assignments are installation-specific.
PRESSURE_INPUTS = {"9005": "329733", "9006": "395269", "9009": "460805"}


def heating_circuit_pressure(data: ElcoData) -> float | None:
    """Prefer the system reading, accepting a genuine zero from either source."""
    primary = system_item_number(data, "HeatingCircuitPressure")
    if primary is not None or data.discovery.system_type == SYSTEM_TYPE_GALEVO:
        return primary
    address = BSB_ENTITY_ADDRESSES["heating_circuit_pressure"]
    point = data.discovery.bsb_points.get(address)
    return parse_number(bsb_point_value(point)) if bsb_point_available(point) else None


def needs_pressure_check(data: ElcoData) -> bool:
    """Wait for normal discovery and require an identified RVS61 heat pump."""
    discovery = data.discovery
    header = discovery.plant_header
    model = header.get("applianceModel") or header.get("ApplianceModel")
    status = discovery.probe_status.get("bsb_points:plant_pressure", "")
    return (
        discovery.system_type == SYSTEM_TYPE_BSB
        and discovery.features.get("hpSys") is True
        and isinstance(model, str)
        and re.fullmatch(r"rvs\s*61(?:\.\d+)?", model.strip(), re.IGNORECASE) is not None
        and status in {"available", "unavailable:http_500", "backoff:http_500"}
        and heating_circuit_pressure(data) is None
    )


def pressure_evidence(point: Any) -> dict[str, Any]:
    """Return only numeric evidence, never arbitrary portal text or identifiers."""
    if point is None:
        return {"status": "missing"}
    if isinstance(point, dict) and point.get("osv") is True:
        return {"status": "out_of_service"}
    if not bsb_point_available(point):
        return {"status": "controller_error"}
    value = bsb_live_number(point, unit="bar")
    if value is None:
        return {"status": "unusable"}
    return {"status": "unverified", "value": value}
