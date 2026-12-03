"""Read-only BSB operating-status field trial."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .bsb_controls import bsb_point_number
from .const import DOMAIN, SYSTEM_TYPE_BSB
from .diagnostic_utils import sanitize_diagnostics

if TYPE_CHECKING:
    from .coordinator import ElcoDataUpdateCoordinator

INTERVAL = timedelta(minutes=5)
RETENTION = timedelta(days=7)
MAX_SAMPLES = int(RETENTION / INTERVAL)
STATUS_ADDRESS = "333788"  # Line 8006
DHW_ADDRESS = "330147"  # Line 8820, DHW output Q3


def trial_store(hass: HomeAssistant, entry_id: str) -> Store[list[dict[str, Any]]]:
    return Store(hass, 1, f"{DOMAIN}.operating_trial.{entry_id}", private=True)


def _status(point: Any) -> tuple[int | None, str | None]:
    number = bsb_point_number(point)
    if number is None or not number.is_integer():
        return None, None
    code = int(number)
    options = point.get("enumOptions")
    for option in options if isinstance(options, list) else ():
        if isinstance(option, dict) and str(option.get("value")) == str(code):
            label = option.get("text")
            if isinstance(label, str) and label.strip() and len(label) <= 255:
                return code, label.strip()
    return code, None


class OperatingTrial:
    """Keep live sensor values and a bounded, per-entry observation history."""

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, entry_id: str) -> None:
        self.coordinator = coordinator
        self.store = trial_store(coordinator.hass, entry_id)
        self.samples: list[dict[str, Any]] = []
        self._loaded = False
        self._lock = asyncio.Lock()
        self._cancel: Callable[[], None] | None = None
        self.status: str | None = None
        self.output: bool | None = None

    def start(self) -> None:
        if self._cancel is None:
            self._cancel = async_track_time_interval(
                self.coordinator.hass, self.async_sample, INTERVAL, cancel_on_shutdown=True
            )

    async def async_stop(self) -> None:
        if self._cancel is not None:
            self._cancel()
            self._cancel = None
        async with self._lock:
            pass  # Drain any read or save before the entry reloads.

    async def _load(self) -> None:
        if not self._loaded:
            saved = await self.store.async_load()
            if isinstance(saved, list):
                self.samples = [
                    row
                    for row in saved[-MAX_SAMPLES:]
                    if isinstance(row, dict) and type(row.get("time")) is int
                ]
            self._loaded = True

    def _recent(self, now: datetime) -> list[dict[str, Any]]:
        cutoff = (now - RETENTION).timestamp()
        return [s for s in self.samples[-MAX_SAMPLES:] if cutoff < s["time"] <= now.timestamp()]

    async def async_report(self, secrets: set[str]) -> dict[str, Any]:
        async with self._lock:
            await self._load()
            return {
                "interval_seconds": int(INTERVAL.total_seconds()),
                "time_unit": "Unix seconds UTC",
                "samples": [
                    sanitize_diagnostics(row, secrets) for row in self._recent(datetime.now(UTC))
                ],
            }

    async def async_sample(self, now: datetime) -> None:
        coordinator = self.coordinator
        if coordinator.unloading or self._lock.locked():
            return
        data = coordinator.data
        if data is None or data.discovery.system_type != SYSTEM_TYPE_BSB:
            return
        if data.discovery.features.get("hpSys") is not True:
            return
        async with self._lock:
            await self._load()
            points, outcome = await coordinator.async_read_operating_points()
            if coordinator.unloading:
                return
            code, label = _status(points.get(STATUS_ADDRESS))
            q3 = bsb_point_number(points.get(DHW_ADDRESS))
            self.output = bool(q3) if q3 in (0, 1) else None
            self.status = label or (str(code) if code is not None else None)
            for line, value in (("8006", code), ("8820", self.output)):
                if outcome[line] == "ok" and value is None:
                    outcome[line] = "gap"
            data = coordinator.data
            flow = data.discovery.system_item("ChFlowTemp", 0) or {}
            temperature = flow.get("value")
            valid_flow = (
                isinstance(temperature, int | float)
                and not isinstance(temperature, bool)
                and isfinite(temperature)
                and flow.get("available") is not False
                and flow.get("isAvailable") is not False
                and not (flow.get("error") or flow.get("invalid"))
            )
            sample = {
                "time": int(now.timestamp()),
                "read": outcome,
                "8006_code": code,
                "8006_label": label,
                "8820_q3": self.output,
                "core_snapshot_at": data.captured_at.isoformat(),
                "tank_c": data.plant.dhw_current_temperature,
                "flow_c": temperature if valid_flow else None,
                "zone_requests": {
                    str(n): z.heat_or_cool_request for n, z in sorted(data.zones.items())
                },
            }
            self.samples = (self._recent(now) + [sample])[-MAX_SAMPLES:]
            coordinator.async_update_listeners()
            await self.store.async_save(self.samples)
