"""Optional Galevo EM20 hot-water estimate based on #42 and #44."""

from __future__ import annotations

from datetime import datetime, timedelta

from .galevo import effective_dhw_target_temperature, estimated_dhw_charging
from .models import ElcoData

_TRIGGER_DROP = 7.0
_PEAK_MARGIN = 2.0
_SETTLE_DROP = 0.5
_MAX_HOLD = timedelta(hours=3)


class TankCharging:
    """Keep only the current cycle in memory. An ambiguous restart has no seed."""

    def __init__(self) -> None:
        self.clear()

    def clear(self) -> None:
        """Invalidate a cycle after an outage, schedule change or missing input."""
        self.state: bool | None = None
        self.target: float | None = None
        self._previous: float | None = None
        self._peak: float | None = None
        self._drops = 0
        self._progress: datetime | None = None
        self._finished = False

    def _start(self, tank: float, when: datetime) -> None:
        self.state = True
        self._peak = tank
        self._drops = 0
        self._progress = when

    def observe(self, data: ElcoData, moment: datetime) -> None:
        """Consume one core measurement. Never count a listener notification as a poll."""
        plant = data.plant
        target = effective_dhw_target_temperature(data, moment)
        tank = plant.dhw_current_temperature
        when = data.captured_at
        if target != self.target or (
            self._progress is not None
            and (when < self._progress or when - self._progress >= _MAX_HOLD)
        ):
            self.clear()
        if plant.dhw_enabled is False:
            self.clear()
            self.state = False
            return
        if (
            target is None
            or tank is None
            or plant.has_dhw_temperature_probe is False
            or plant.dhw_temperature_error is True
        ):
            self.clear()
            return
        self.target = target
        self._finished = False
        if tank >= target:
            self.state = False
            self._progress = None
        elif tank <= target - _TRIGGER_DROP:
            self._start(tank, when)
        elif self.state is True and self._previous is not None:
            if tank > self._previous:
                # Recovery breaks the decline. A previous peak cannot finish a new rise.
                self._start(tank, when)
            elif tank < self._previous:
                self._drops += 1
                if (
                    self._drops >= 2
                    and self._peak is not None
                    and self._peak >= target - _PEAK_MARGIN
                    and self._peak - tank >= _SETTLE_DROP
                ):
                    self.state = False
                    self._finished = True
                    self._progress = None
        self._previous = tank

    def assist(self, data: ElcoData, moment: datetime) -> None:
        """Only a matching, completed flow batch may assist a missed start."""
        tank = data.plant.dhw_current_temperature
        if (
            self.state is not True
            and not self._finished
            and self.target is not None
            and self.target == effective_dhw_target_temperature(data, moment)
            and tank is not None
            and tank < self.target
            and estimated_dhw_charging(data) is True
        ):
            self._start(tank, data.captured_at)
