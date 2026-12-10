"""Decode Galevo weekly-program schedules for domestic hot water."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

from .models import ElcoData, galevo_item_available, parse_number

# Raw Galevo eDhwMode value of the DhwMode data item: only Time Based mode
# follows the weekly program (0=Disabled heats nothing, 2=Always active has
# its own permanent target).
_DHW_MODE_TIME_BASED = 1

DHW_SETPOINT_COMFORT = "comfort"
DHW_SETPOINT_REDUCED = "reduced"


def _program_payload(payload: Any) -> dict[str, Any] | None:
    """Unwrap one weekly-program response down to the mapping holding plans."""
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("plans"), list):
        return payload
    for value in payload.values():
        if isinstance(value, dict) and isinstance(value.get("plans"), list):
            return value
    return None


def time_program_level(schedules: dict[str, Any], program: str, moment: datetime) -> int | None:
    """Return the temperature level a weekly program schedules at a local moment.

    Weekly programs number their days Sunday=0 through Saturday=6 and begin
    slices in minutes after midnight, plant-local time. When a matching plan
    has no slice at or before the moment, the program's default level applies.
    """
    payload = _program_payload(schedules.get(program))
    if payload is None:
        return None
    # Python Monday=0..Sunday=6 becomes Remocon Sunday=0..Saturday=6.
    day = (moment.weekday() + 1) % 7
    minute = moment.hour * 60 + moment.minute
    for plan in payload["plans"]:
        if not isinstance(plan, dict) or day not in (plan.get("days") or []):
            continue
        starts: list[tuple[float, int]] = []
        for slice in plan.get("slices") or []:
            if not isinstance(slice, dict):
                continue
            start, temp = parse_number(slice.get("from")), parse_number(slice.get("temp"))
            if start is not None and temp is not None:
                starts.append((start, int(temp)))
        active = [temp for start, temp in sorted(starts) if start <= minute]
        if active:
            return active[-1]
        default = parse_number(payload.get("defaultTemp"))
        return int(default) if default is not None else None
    return None


def system_item_number(data: ElcoData, item_id: str, zone: int = 0) -> float | None:
    """Return a finite remote-dataItems reading while the item is usable."""
    item = data.discovery.system_item(item_id, zone)
    if not item or not galevo_item_available(item):
        return None
    return parse_number(item.get("value"))


def next_time_program_transition(
    schedules: dict[str, Any], program: str, moment: datetime
) -> datetime | None:
    """Return the next local moment a weekly program slice begins after moment.

    Every slice start is a potential period flip, so the caller can re-evaluate
    the level exactly at window boundaries without polling the gateway.
    """
    payload = _program_payload(schedules.get(program))
    if payload is None:
        return None
    starts: list[tuple[int, float]] = []
    for plan in payload["plans"]:
        if not isinstance(plan, dict):
            continue
        days = plan.get("days")
        if not isinstance(days, list):
            continue
        for slice in plan.get("slices") or []:
            if not isinstance(slice, dict):
                continue
            start = parse_number(slice.get("from"))
            if start is not None:
                starts.extend((day, start) for day in days if isinstance(day, int))
    upcoming: list[datetime] = []
    for offset in range(8):
        date = moment.date() + timedelta(days=offset)
        day = (date.weekday() + 1) % 7
        for slice_day, start in starts:
            if slice_day != day:
                continue
            candidate = datetime.combine(
                date, time(hour=0, minute=0), tzinfo=moment.tzinfo
            ) + timedelta(minutes=start)
            if candidate > moment:
                upcoming.append(candidate)
    return min(upcoming) if upcoming else None


def dhw_scheduled_period(data: ElcoData, moment: datetime) -> str | None:
    """Return the weekly program's current DHW period: comfort or reduced.

    In Time Based mode the controller heats toward the comfort setpoint inside
    the program's comfort windows and toward the reduced setpoint outside
    them, so the schedule itself is the authoritative source: the reported
    DhwTemp target does not follow the program (observed constant at the
    comfort value through overnight economy windows while the tank was left
    to cool). The sensor mirrors the timetable only: a manual boost keeps
    reporting the scheduled period here and shows on the existing boost
    entity, while Always active mode has no schedule at all. The moment is
    the plant-local evaluation time.
    """
    mode = system_item_number(data, "DhwMode")
    if mode is None or not mode.is_integer() or int(mode) != _DHW_MODE_TIME_BASED:
        return None
    level = time_program_level(data.discovery.schedules, "Dhw", moment)
    if level == 1:
        return DHW_SETPOINT_COMFORT
    if level == 0:
        return DHW_SETPOINT_REDUCED
    return None
