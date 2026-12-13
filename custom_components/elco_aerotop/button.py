"""Read-only diagnostic requests and holiday buttons for ELCO Aerotop."""

from __future__ import annotations

from typing import override

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory

from .coordinator import ElcoDataUpdateCoordinator
from .entity import ElcoAerotopEntity, async_setup_platform_entities
from .holiday import current_holiday, has_holiday_source


class ElcoRefreshButton(ElcoAerotopEntity, ButtonEntity):
    """Request a core refresh subject to the server's polling backoff."""

    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "refresh")

    @override
    async def async_press(self) -> None:
        """Fetch fresh data from the gateway right now."""
        await self.coordinator.async_request_refresh()


class ElcoMeterCheckButton(ElcoAerotopEntity, ButtonEntity):
    """Request a read-only check for the next diagnostics download."""

    _attr_icon = "mdi:meter-electric-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ElcoDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "check_metering")

    @override
    async def async_press(self) -> None:
        self.coordinator.start_meter_check()


class ElcoCancelHolidayButton(ElcoAerotopEntity, ButtonEntity):
    """Cancel Remocon's current holiday for one zone."""

    _attr_icon = "mdi:calendar-remove"

    def __init__(self, coordinator: ElcoDataUpdateCoordinator, zone_number: int) -> None:
        super().__init__(coordinator, "cancel_holiday", zone_number=zone_number)
        self._zone_number = zone_number

    @property
    @override
    def available(self) -> bool:
        """Make cancellation available only while a usable holiday exists."""
        zone = self.coordinator.data.zones.get(self._zone_number)
        return super().available and zone is not None and current_holiday(zone) is not None

    @override
    async def async_press(self) -> None:
        """Cancel the current holiday without changing the zone's resulting mode."""
        await self.coordinator.async_cancel_zone_holiday(self._zone_number)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities,
) -> None:
    """Set up one cancel button for each capable BSB zone."""
    async_setup_platform_entities(entry, async_add_entities, _create_entities)


def _create_entities(
    coordinator: ElcoDataUpdateCoordinator,
    async_add_entities,
) -> None:
    async_add_entities(
        [
            ElcoRefreshButton(coordinator),
            *([ElcoMeterCheckButton(coordinator)] if coordinator.supports_meter_check else []),
            *(
                ElcoCancelHolidayButton(coordinator, zone_number)
                for zone_number, zone in coordinator.data.zones.items()
                if has_holiday_source(zone)
            ),
        ]
    )
