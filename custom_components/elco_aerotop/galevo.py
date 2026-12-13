"""Decode Galevo EM20 energy-manager readings and weekly-program schedules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .const import SYSTEM_TYPE_GALEVO
from .models import ElcoData, galevo_item_available, galevo_item_switch_value, parse_number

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


def _galevo_dhw_mode(data: ElcoData) -> int | None:
    """Return the canonical Galevo DHW mode, None when it cannot be decided.

    A missing or non-integer mode must not silently fall through to the
    schedule-less behavior: with a valid comfort setpoint that fallback would
    confirm a target the controller may not be using at all, arming the
    charging hysteresis against a guessed value.
    """
    if data.discovery.system_type != SYSTEM_TYPE_GALEVO:
        return None
    mode = data.plant.dhw_mode.value
    if mode is None or not float(mode).is_integer():
        return None
    return int(mode)


def active_dhw_write_setpoint(data: ElcoData, moment: datetime) -> str | None:
    """Return which setpoint a target edit must write at this moment.

    A schedule-aware display shows the reduced setpoint through economy
    windows, so the edit belonging to that display has to reach the reduced
    setpoint — writing comfort there would silently retarget a different
    period than the one the user sees. The answer is the write parameter name
    of :meth:`ElcoDataUpdateCoordinator.async_set_dhw`: ``comfort`` or
    ``reduced``. In Time Based mode with an unknown period there is no honest
    answer, so the edit has to be rejected instead of guessing a setpoint.
    Modes without a schedule write comfort, which the write path routes to
    the always-active setpoint where applicable — so in those modes a boost
    cannot reroute the edit either: the always-active setpoint is the only
    destination regardless of the boost switch. The moment is the plant-local
    evaluation time.
    """
    if data.discovery.system_type != SYSTEM_TYPE_GALEVO:
        return DHW_SETPOINT_COMFORT
    mode = _galevo_dhw_mode(data)
    if mode is None:
        return None
    if mode != _DHW_MODE_TIME_BASED:
        return DHW_SETPOINT_COMFORT
    if galevo_item_switch_value(data.discovery.system_item("IsDhwBoost")) is True:
        return DHW_SETPOINT_COMFORT
    return dhw_scheduled_period(data, moment)


def effective_dhw_target_temperature(data: ElcoData, moment: datetime) -> float | None:
    """Return the setpoint the controller currently heats the tank toward.

    In Time Based mode the reported target does not follow the weekly program:
    it stays at the comfort value through economy windows while the tank is
    left to cool. The effective target is the comfort setpoint inside the
    program's comfort windows — and whenever a manual boost runs, since boost
    heats toward comfort regardless of the timetable — and the reduced
    setpoint otherwise. A Time Based period the cached program cannot decide
    is reported as unknown rather than silently treating comfort as
    confirmed: the tracking consumers in the coordinator must not arm their
    hysteresis against a guessed setpoint. Modes without a schedule keep the
    static target behavior — Always active heats toward its own permanent
    setpoint, which is also the only setpoint edits can reach there, so the
    boost switch does not retarget the display away from it — and non-Galevo
    plants keep their reported target. The moment is the plant-local
    evaluation time.
    """
    plant = data.plant
    if data.discovery.system_type != SYSTEM_TYPE_GALEVO:
        return plant.dhw_target_temperature.value
    mode = _galevo_dhw_mode(data)
    if mode is None:
        return None
    if mode != _DHW_MODE_TIME_BASED:
        return plant.dhw_target_temperature.value
    if galevo_item_switch_value(data.discovery.system_item("IsDhwBoost")) is True:
        return plant.dhw_comfort_temperature.value
    period = dhw_scheduled_period(data, moment)
    if period == DHW_SETPOINT_COMFORT:
        return plant.dhw_comfort_temperature.value
    if period == DHW_SETPOINT_REDUCED:
        return plant.dhw_reduced_temperature.value
    return None


EM20_MODE_STATES = {
    0: "off",
    1: "standby",
    2: "cooling",
    3: "heating",
    4: "booster_heating",
    5: "booster_cooling",
    6: "rating_heating_mode",
    7: "rating_cooling_mode",
    8: "freeze_protection",
    9: "defrost",
    10: "high_temperature_protection",
    11: "timeguard",
    12: "system_fail",
    13: "hard_system_fail",
    14: "pump_down",
    15: "soft_fail_mode",
    16: "rating_only_fan",
    17: "defrost",
    18: "cascade_heating",
    19: "cascade_cooling",
}
EM20_BACKUP_HEAT_STATES = {0: "off", 1: "on"}


def menu_item_number(data: ElcoData, item_id: str) -> float | None:
    """Return a finite numeric gateway-menu reading."""
    item = data.discovery.menu_items.get(item_id)
    if not isinstance(item, dict) or item.get("error") is True:
        return None
    return parse_number(item.get("value"))


def em20_item_number(data: ElcoData, item_id: str) -> float | None:
    """Return a finite EM20 energy-manager reading while the item is usable."""
    item = data.discovery.menu_items.get(item_id)
    if not isinstance(item, dict) or not galevo_item_available(item):
        return None
    return menu_item_number(data, item_id)


def em20_enum_state(data: ElcoData, item_id: str, states: dict[int, str]) -> str | None:
    """Map an EM20 numeric menu value onto its translation key."""
    value = em20_item_number(data, item_id)
    return states.get(int(value)) if value is not None and value.is_integer() else None


def em20_flow_temperature(data: ElcoData) -> float | None:
    """Return the heating-circuit flow temperature with the EM20 fallback chain."""
    value = system_item_number(data, "ChFlowTemp")
    if value is not None:
        return value
    return em20_item_number(data, "349")


def dhw_tank_temperature(data: ElcoData) -> float | None:
    """Return the measured storage temperature while its probe is healthy."""
    plant = data.plant
    if plant.has_dhw_temperature_probe is False or plant.dhw_temperature_error is True:
        return None
    return plant.dhw_current_temperature


# Hot-water charging drives the heat-pump flow far above the weather-compensated
# heating-circuit setpoint. Multi-day live-plant validation found space heating
# within +5 K, transient compressor-startup spikes up to +10 K and genuine
# charging episodes at +18 K or more, so the threshold sits between the spikes
# and the charges rather than just above the space-heating band.
DHW_CHARGING_FLOW_EXCESS = 11.0


def estimated_dhw_charging(data: ElcoData) -> bool | None:
    """Estimate hot-water charging from the flow excess over the heating setpoint."""
    flow = em20_item_number(data, "348")
    setpoint = system_item_number(data, "ChFlowSetpointTemp")
    if flow is None or setpoint is None:
        return None
    return flow - setpoint >= DHW_CHARGING_FLOW_EXCESS


def dhw_flow_estimate_inputs_available(data: ElcoData) -> bool:
    """Return whether both flow-estimate inputs are currently usable.

    The estimate pairs the EM20 flow reading with the heating-circuit
    setpoint; when either input drops out — a failed menu batch empties the
    flow readings, or the system items degrade — the estimate itself has no
    sound basis regardless of what it last published.
    """
    return (
        em20_item_number(data, "348") is not None
        and system_item_number(data, "ChFlowSetpointTemp") is not None
    )


def dhw_charging_inputs_available(data: ElcoData, moment: datetime) -> bool:
    """Return whether both charging-hysteresis inputs are currently usable.

    The hysteresis pairs the tank temperature with the effective target; when
    either input drops out — the storage probe errors or the setpoints and
    schedule degrade — the state machine has no sound basis regardless of
    what it last published.
    """
    return (
        dhw_tank_temperature(data) is not None
        and effective_dhw_target_temperature(data, moment) is not None
    )


# The controller enters hot-water charging when the tank drops this far below
# the effective target and stays in charging until the target is reached
# again. Multi-day live-plant validation on a Galevo EM20 system — target 53,
# reduced 40 — observed every recharge starting within minutes of the tank
# crossing target − 7 K downward and ending within one recorder step of the
# tank reaching the target, including a full reheat from a near-empty tank.
DHW_CHARGING_TRIGGER_DROP = 7.0

# Completion inference for charges whose peak fell between two polls. A pure
# hysteresis sticks on in that case — the tank never again presents a sample
# at the target — so the tracker replays its recent samples instead: a peak
# that came within this tolerance of the target, followed by a measurable,
# sustained decline, is the signature of a finished charge settling back.
# The tolerances are deliberately tight: the validated plant stopped within
# one recorder step of the target in every observed charge, and the settling
# rate after the valve switches back is fast compared to standby cooling.
DHW_CHARGING_PEAK_TOLERANCE = 2.0
DHW_CHARGING_SETTLE_DROP = 0.5
DHW_CHARGING_DECLINE_SAMPLES = 3

# Samples are evaluated against the current target, so history only needs to
# reach back far enough to contain the most recent peak; a generous window
# also covers coarse polling intervals without making stale evidence decisive.
DHW_CHARGING_HISTORY_WINDOW = timedelta(hours=3)
DHW_CHARGING_HISTORY_MAX_SAMPLES = 30

# Consecutive unusable inputs tolerated before the machine forgets its state.
# Below the bound a brief probe or schedule dropout freezes the machine — the
# physical process continues whether or not the integration can watch it —
# but beyond it the retained state is no longer a honest current reading, so
# the machine resets to unresolved instead of resurfacing as a stale "on".
DHW_CHARGING_MAX_MISSES = 3


@dataclass
class _TankSample:
    """One valid tank observation with the target it was evaluated against."""

    moment: datetime
    tank: float
    target: float


class DhwChargingTracker:
    """Hysteresis state machine mirroring the plant's hot-water charging control.

    Flow-temperature heuristics cannot observe this state reliably: the
    excess over the heating-circuit setpoint builds slowly after the physical
    start and collapses intermittently when the compressor modulates down on
    a long reheat, so the estimate flutters exactly when automations care.
    The tank temperature is the signal the controller itself switches on, and
    the hysteresis holds the charging state steady through the whole episode:
    entered at or below target − trigger drop, left at or above target, held
    anywhere in between — including draws mid-charge that briefly cool the
    tank again. The initial state stays unknown inside the hysteresis band
    until the first boundary crossing or a restored state seeds it, because a
    mid-band reading alone cannot tell a rising charge from a cooling tank.

    Two history-aware rules keep the machine honest where the bare hysteresis
    cannot. First, a charge whose peak fell between two polls is still
    recognized as finished: when the recent samples show a peak close to the
    target followed by a sustained decline, the machine releases instead of
    sticking on for hours — while a mid-charge draw cannot trigger the
    inference, because a tank that is merely being drawn down neither peaks
    near the target nor declines sustainedly while the burner is still
    driving it back up. Second, inputs that stay unusable beyond a short
    grace reset the machine to unresolved: a retained state is memory, not a
    current measurement, and must never resurface as one after an outage.
    """

    def __init__(self) -> None:
        self._charging: bool | None = None
        self._samples: list[_TankSample] = []
        self._misses = 0

    @property
    def charging(self) -> bool | None:
        """Return the tracked charging state, None while unresolved."""
        return self._charging

    def seed(self, charging: bool) -> None:
        """Adopt a restored state while the machine is still unresolved."""
        if self._charging is None:
            self._charging = charging

    def _reset(self) -> None:
        """Forget state and history after a prolonged loss of usable inputs."""
        self._charging = None
        self._samples.clear()

    def _charge_completed(self, target: float) -> bool:
        """Infer a finished charge from the peak-and-decline shape of history."""
        if len(self._samples) < DHW_CHARGING_DECLINE_SAMPLES + 1:
            return False
        peak = max(sample.tank for sample in self._samples)
        if peak < target - DHW_CHARGING_PEAK_TOLERANCE:
            # The tank never came near the target — whatever ended the rise,
            # it was not a completed charge.
            return False
        recent = self._samples[-DHW_CHARGING_DECLINE_SAMPLES:]
        if recent[-1].tank > peak - DHW_CHARGING_SETTLE_DROP:
            # No measurable settling yet; the rise may simply continue.
            return False
        return all(
            later.tank <= earlier.tank for earlier, later in zip(recent, recent[1:], strict=False)
        )

    def update(self, data: ElcoData, moment: datetime) -> bool | None:
        """Evaluate the current tank and target against the hysteresis."""
        if data.plant.dhw_enabled is False:
            # Disabled hot water never charges, however cold the tank sits.
            self._charging = False
            return self._charging
        tank = dhw_tank_temperature(data)
        target = effective_dhw_target_temperature(data, moment)
        if tank is None or target is None:
            self._misses += 1
            if self._misses > DHW_CHARGING_MAX_MISSES:
                self._reset()
            return self._charging
        self._misses = 0
        # One poll can evaluate the machine more than once — the core snapshot
        # and a trailing schedule republish carry the same readings — and a
        # repeated identical sample adds no evidence either way. Folding the
        # duplicates keeps the decline run counted in genuine readings, so
        # three sustained samples mean three distinct observations.
        last = self._samples[-1] if self._samples else None
        if last is None or (last.tank, last.target) != (tank, target):
            self._samples.append(_TankSample(moment, tank, target))
        cutoff = moment - DHW_CHARGING_HISTORY_WINDOW
        self._samples = [sample for sample in self._samples if sample.moment >= cutoff][
            -DHW_CHARGING_HISTORY_MAX_SAMPLES:
        ]
        if tank <= target - DHW_CHARGING_TRIGGER_DROP:
            self._charging = True
        elif tank >= target or self._charging is True and self._charge_completed(target):
            self._charging = False
        return self._charging
