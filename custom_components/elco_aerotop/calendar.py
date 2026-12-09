"""Read-only BSB holiday calendars for ELCO Aerotop."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import override

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_cached_translations, async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .holiday import has_holiday_source
from .models import BsbHoliday, ElcoData


def _usable_holidays(data: ElcoData, zone_number: int) -> list[BsbHoliday]:
    """Return valid controller periods in chronological order."""
    zone = data.zones.get(zone_number)
    if zone is None:
        return []
    return sorted(
        (
            holiday
            for holiday in zone.holidays
            if not holiday.deleted and not holiday.out_of_service
        ),
        key=lambda holiday: (holiday.start, holiday.end, holiday.index or -1),
    )


def _event(holiday: BsbHoliday, *, summary: str, description: str) -> CalendarEvent:
    """Convert ELCO's inclusive final day to HA's exclusive calendar end."""
    return CalendarEvent(
        start=holiday.start,
        end=holiday.end + timedelta(days=1),
        summary=summary,
        description=description,
        uid=str(holiday.index) if holiday.index is not None else None,
    )


class ElcoHolidayCalendar(ElcoAerotopEntity, CalendarEntity):
    """A read-only calendar backed by the zone's BSB holiday periods."""

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, zone_number: int) -> None:
        super().__init__(coordinator, "holidays", zone_number=zone_number)
        self._zone_number = zone_number

    def _events(self) -> list[CalendarEvent]:
        zone = self.coordinator.data.zones[self._zone_number]
        translations = async_get_cached_translations(
            self.hass, self.hass.config.language, "common", DOMAIN
        ) or async_get_cached_translations(self.hass, "en", "common", DOMAIN)
        prefix = f"component.{DOMAIN}.common."
        key = {True: "holiday_reduced", False: "holiday_protection", None: "holiday"}[
            zone.use_reduced_operation_mode_on_holiday
        ]
        return [
            _event(
                holiday,
                summary=translations[prefix + key],
                description=translations[prefix + "holiday_description"],
            )
            for holiday in _usable_holidays(self.coordinator.data, self._zone_number)
        ]

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Return the active or next holiday period."""
        now = dt_util.now()
        for event in self._events():
            start = datetime.combine(event.start, time.min, tzinfo=now.tzinfo)
            end = datetime.combine(event.end, time.min, tzinfo=now.tzinfo)
            if start <= now < end or start > now:
                return event
        return None

    @override
    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return holiday periods overlapping a requested interval."""
        events: list[CalendarEvent] = []
        for event in self._events():
            event_start = datetime.combine(event.start, time.min, tzinfo=start_date.tzinfo)
            event_end = datetime.combine(event.end, time.min, tzinfo=start_date.tzinfo)
            if event_end > start_date and event_start < end_date:
                events.append(event)
        return events


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up one read-only holiday calendar for each BSB zone."""
    await async_get_translations(hass, hass.config.language, "common", [DOMAIN])
    async_setup_platform_entities(entry, async_add_entities, _create_entities)


def _create_entities(
    coordinator: ElcoDataUpdateCoordinator,
    async_add_entities,
) -> None:
    async_add_entities(
        ElcoHolidayCalendar(coordinator, zone_number)
        for zone_number, zone in coordinator.data.zones.items()
        if has_holiday_source(zone)
    )
