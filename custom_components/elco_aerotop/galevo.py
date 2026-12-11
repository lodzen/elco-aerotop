"""Decode Galevo weekly-program schedules for domestic hot water."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .models import ElcoData, galevo_item_available, parse_number

# Raw Galevo eDhwMode value of the DhwMode data item: only Time Based mode
# follows the weekly program (0=Disabled heats nothing, 2=Always active has
# its own permanent target).
_DHW_MODE_TIME_BASED = 1

DHW_SETPOINT_COMFORT = "comfort"
DHW_SETPOINT_REDUCED = "reduced"

# Slice starts are minute-of-day values, so one day brackets every legal
# start; a weekly program repeats every seven days, making an eight-day scan
# horizon enough to reach the next boundary of any valid program.
_MINUTES_PER_DAY = 24 * 60
_TRANSITION_SCAN_HORIZON = timedelta(days=8)

# Evaluation table value for moments no plan covers.
_UNCOVERED = -1


@dataclass(frozen=True)
class _WeeklyProgram:
    """Validated weekly program as a per-minute level table.

    ``levels[day][minute]`` holds the scheduled level for each minute of the
    week (days numbered Sunday=0 like the gateway sends them) or _UNCOVERED
    where no plan covers the day. Precomputing the table keeps evaluation a
    plain lookup, which matters because the transition search probes one
    minute per step.
    """

    levels: tuple[tuple[int, ...], ...]


def _program_payload(payload: Any, program: str) -> dict[str, Any] | None:
    """Read the requested program from a named envelope or a flat response."""
    if not isinstance(payload, dict):
        return None
    body = payload.get(program, payload)
    if isinstance(body, dict) and isinstance(body.get("plans"), list):
        return body
    return None


def _integer(value: Any) -> int | None:
    """Return integer-valued numbers as int, rejecting fractions like 1.9."""
    number = parse_number(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def _parse_weekly_program(schedules: dict[str, Any], program: str) -> _WeeklyProgram | None:
    """Validate one weekly-program payload into an evaluation table.

    The gateway occasionally serves degraded structures — scalar ``days``,
    fractional levels, slice starts beyond the day. Any single violation
    makes the whole program unusable rather than partially trustworthy: a
    partially valid program would evaluate windows that were never written.
    """
    body = _program_payload(schedules.get(program), program)
    if body is None:
        return None
    allowed: set[int] | None = None
    if "allowedTemp" in body:
        raw_allowed = body["allowedTemp"]
        if not isinstance(raw_allowed, list):
            return None
        allowed = set()
        for item in raw_allowed:
            level = _integer(item)
            if level is None:
                return None
            allowed.add(level)

    def level(value: Any) -> int | None:
        parsed = _integer(value)
        if parsed is None or (allowed is not None and parsed not in allowed):
            return None
        return parsed

    default = level(body.get("defaultTemp"))
    if default is None:
        return None
    # First plan covering a day wins, matching the portal's plan ordering.
    day_plans: dict[int, tuple[tuple[int, int], ...]] = {}
    for plan in body["plans"]:
        if not isinstance(plan, dict):
            return None
        days = plan.get("days")
        if not isinstance(days, list) or not days:
            return None
        day_numbers: set[int] = set()
        for day in days:
            number = _integer(day)
            if number is None or not 0 <= number <= 6:
                return None
            day_numbers.add(number)
        raw_slices = plan.get("slices")
        if not isinstance(raw_slices, list):
            return None
        slices: list[tuple[int, int]] = []
        for slice_ in raw_slices:
            if not isinstance(slice_, dict):
                return None
            start = _integer(slice_.get("from"))
            temp = level(slice_.get("temp"))
            if start is None or temp is None or not 0 <= start < _MINUTES_PER_DAY:
                return None
            slices.append((start, temp))
        ordered = tuple(sorted(slices))
        for number in day_numbers:
            if number not in day_plans:
                day_plans[number] = ordered

    table: list[tuple[int, ...]] = []
    for day in range(7):
        day_slices = day_plans.get(day)
        if day_slices is None:
            table.append(tuple([_UNCOVERED] * _MINUTES_PER_DAY))
            continue
        minutes: list[int] = []
        for minute in range(_MINUTES_PER_DAY):
            active = [temp for start, temp in day_slices if start <= minute]
            minutes.append(active[-1] if active else default)
        table.append(tuple(minutes))
    return _WeeklyProgram(tuple(table))


def _program_level(program: _WeeklyProgram, moment: datetime) -> int | None:
    """Look up the level a validated program schedules at a local moment."""
    # Python Monday=0..Sunday=6 becomes Remocon Sunday=0..Saturday=6.
    level = program.levels[(moment.weekday() + 1) % 7][moment.hour * 60 + moment.minute]
    return None if level == _UNCOVERED else level


def time_program_level(schedules: dict[str, Any], program: str, moment: datetime) -> int | None:
    """Return the temperature level a weekly program schedules at a local moment.

    Weekly programs number their days Sunday=0 through Saturday=6 and begin
    slices in minutes after midnight, plant-local time. When a matching plan
    has no slice at or before the moment, the program's default level applies.
    Structurally unusable programs report no level at all.
    """
    program_table = _parse_weekly_program(schedules, program)
    if program_table is None:
        return None
    return _program_level(program_table, moment)


def system_item_number(data: ElcoData, item_id: str, zone: int = 0) -> float | None:
    """Return a finite remote-dataItems reading while the item is usable."""
    item = data.discovery.system_item(item_id, zone)
    if not item or not galevo_item_available(item):
        return None
    return parse_number(item.get("value"))


def next_time_program_transition(
    schedules: dict[str, Any], program: str, moment: datetime
) -> datetime | None:
    """Return the next real instant the program's level changes after moment.

    The search walks the actual timeline minute by minute instead of
    arithmetic on wall-clock slice starts. Wall-clock arithmetic cannot
    express what daylight-saving transitions do to the schedule: a slice
    inside the spring-forward gap never exists as a local time yet the level
    is already active once the clock lands past it, and the autumn rollback
    repeats an hour so the level can flip back and forth within it. Stepping
    real minutes in UTC — all time zone offsets are whole minutes, so UTC
    minute boundaries are the plant's minute boundaries — evaluates exactly
    the wall clock the controller's clock shows, midnight crossings included.
    """
    program_table = _parse_weekly_program(schedules, program)
    if program_table is None:
        return None
    timezone = moment.tzinfo
    current = _program_level(program_table, moment)
    probe = moment.astimezone(UTC).replace(second=0, microsecond=0) + timedelta(minutes=1)
    limit = probe + _TRANSITION_SCAN_HORIZON
    while probe < limit:
        local = probe.astimezone(timezone)
        if _program_level(program_table, local) != current:
            return local
        probe += timedelta(minutes=1)
    return None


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
