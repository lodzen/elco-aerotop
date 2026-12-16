"""Regression tests: the trial must not blind itself at program boundaries."""

import pytest
from pytest_homeassistant.common import async_fire_time_changed
from test_dhw_trial import _charging, _trial
from test_em20_status import (
    _refresh,
)
from test_em20_status import (
    em20_fixture as em20_fixture,
)
from test_galevo_beta import galevo_fixture as galevo_fixture


@pytest.mark.freeze_time("2026-12-07T17:59:55Z", real_asyncio=True)
async def test_evening_boundary_reobserves_immediately(hass, em20_fixture, freezer):
    """Tank 52 with the new reduced target 40 is clear evidence: not charging."""
    _, _, core, _ = em20_fixture
    coordinator = await _trial(hass, em20_fixture, 45)
    assert _charging(hass) == "on"
    core["DhwStorageTemperature:0"]["value"] = 52
    await _refresh(hass, coordinator)
    freezer.move_to("2026-12-07T18:00:02Z")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _charging(hass) != "unavailable"
    assert _charging(hass) == "off"


@pytest.mark.freeze_time("2026-12-07T04:44:55Z", real_asyncio=True)
async def test_morning_boundary_reobserves_immediately(hass, em20_fixture, freezer):
    """Tank 43 sits below the new comfort trigger 46: charging must show at once."""
    await _trial(hass, em20_fixture, 43)
    freezer.move_to("2026-12-07T04:45:02Z")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _charging(hass) != "unavailable"
    assert _charging(hass) == "on"
