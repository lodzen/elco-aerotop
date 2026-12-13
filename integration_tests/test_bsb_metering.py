"""Verify optional BSB counters and generator data quality in Home Assistant."""

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from test_galevo_beta import galevo_fixture as galevo_fixture
from test_lifecycle import DOMAIN, GATEWAY_ID, fake_gateway, make_entry

from custom_components.elco_aerotop.api import ElcoAuthenticationError, ElcoResponseError
from custom_components.elco_aerotop.const import BSB_LIVE_POINTS, BSB_METERING_GROUPS

POINTS = {key: address for group in BSB_METERING_GROUPS.values() for key, address in group.items()}
METERING_READS = tuple(tuple(group.values()) for group in BSB_METERING_GROUPS.values())


def _entity_id(hass, key, domain="sensor"):
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{GATEWAY_ID}_{key}")


async def _start(hass, entry, *, reload=False):
    setup = hass.config_entries.async_reload if reload else hass.config_entries.async_setup
    assert await setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry.runtime_data


def _enable(hass, entity_id):
    registry = er.async_get(hass)
    assert registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(entity_id) is None
    registry.async_update_entity(entity_id, disabled_by=None)


async def test_rejected_batch_isolated_and_rechecked_without_stale_readings(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    batch = tuple(BSB_METERING_GROUPS["cumulative_energy"].values())
    heat, energy, factor = batch
    reads = []
    restored = False
    heat_value = 0

    async def read(addresses):
        if not set(addresses).intersection(batch):
            return {}
        reads.append(addresses)
        if restored:
            return {key: {"valueAsNumber": 3} for key in addresses}
        if addresses == batch or addresses == (energy,):
            raise ElcoResponseError("unavailable", status=500)
        if addresses == (heat,):
            return {heat: {"valueAsNumber": heat_value}, energy: {"valueAsNumber": 123}}
        return {factor: {"valueAsNumber": 21}}

    api.async_get_bsb_points.side_effect = read
    api.async_get_bsb_boiler_data.return_value = {"model": "example"}
    coordinator = await _start(hass, make_entry(hass))
    assert reads == [batch, (heat,), (energy,), (factor,)]
    api.async_get_bsb_boiler_data.assert_awaited_once()
    discovery = coordinator.data.discovery
    assert discovery.bsb_boiler_data == {"model": "example"}
    assert discovery.probe_status["bsb_points:cumulative_energy:3113"] == "unavailable:http_500"
    assert (
        discovery.probe_status["bsb_points:cumulative_energy"] == "partially_available:individual"
    )
    assert discovery.bsb_points[heat]["valueAsNumber"] == 0
    assert _entity_id(hass, "cumulative_heat_delivered")
    assert energy not in discovery.bsb_points
    assert not _entity_id(hass, "accumulated_performance_factor")
    assert not _entity_id(hass, "cumulative_energy_input")

    reads.clear()
    heat_value = 42
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert reads == [(heat,), (factor,)]
    assert coordinator.data.discovery.bsb_points[heat]["valueAsNumber"] == 42
    assert api.async_get_bsb_boiler_data.await_count == 2
    reads.clear()
    restored = True
    coordinator._energy_retry_at = 0
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert reads == [batch]
    assert _entity_id(hass, "cumulative_energy_input")
    assert _entity_id(hass, "accumulated_performance_factor")
    assert (
        coordinator.data.discovery.probe_status["bsb_points:cumulative_energy:3113"] == "available"
    )


async def test_rejected_reads_cool_down_independently(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    batch = tuple(BSB_METERING_GROUPS["cumulative_energy"].values())
    pressure = ("340067",)
    reads = []

    async def read(addresses):
        if addresses == pressure or set(addresses).intersection(batch):
            reads.append(addresses)
            raise ElcoResponseError("unsupported", status=500)
        return {}

    api.async_get_bsb_points.side_effect = read
    api.async_get_bsb_boiler_data.side_effect = ElcoAuthenticationError("denied", reason="http_403")
    coordinator = await _start(hass, make_entry(hass))
    assert reads == [pressure, batch, *((key,) for key in batch)]
    reads.clear()
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert reads == [pressure]
    reads.clear()
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert reads == []
    assert api.async_get_bsb_boiler_data.await_count == 2
    status = coordinator.data.discovery.probe_status
    assert status["bsb_boiler_data"] == "backoff:restricted:http_403"
    assert status["bsb_points:plant_pressure"] == "backoff:http_500"
    assert status["bsb_points:cumulative_energy"] == "backoff:http_500"
    assert status["maintenance"] == "available"
    assert coordinator.last_update_success


async def test_empty_energy_readings_do_not_count_as_recovered(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    heat, energy, factor = BSB_METERING_GROUPS["cumulative_energy"].values()
    reads = []

    async def read(addresses):
        if not set(addresses).intersection((heat, energy, factor)):
            return {}
        reads.append(addresses)
        if addresses == (factor,):
            return {factor: {"valueAsNumber": 0, "osv": True}}
        raise ElcoResponseError("rejected", status=500)

    api.async_get_bsb_points.side_effect = read
    coordinator = await _start(hass, make_entry(hass))
    prefix = "bsb_points:cumulative_energy"
    status = coordinator.data.discovery.probe_status
    assert status[prefix] == "unavailable:no_usable_points"
    assert status[f"{prefix}:3116"] == "unavailable:out_of_service"
    assert coordinator.data.discovery.bsb_points[factor]["osv"]
    assert _entity_id(hass, "accumulated_performance_factor") is None
    reads.clear()
    await coordinator.async_refresh_deferred_discovery(refresh_core=True)
    assert not reads
    assert coordinator.data.discovery.probe_status[f"{prefix}:3116"] == "backoff:out_of_service"
    assert factor not in coordinator.data.discovery.bsb_points


async def test_metering_is_opt_in_and_recovers_individual_readings(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    samples = {
        POINTS["compressor_1_runtime"]: {"valueAsString": "12,5 h"},
        POINTS["compressor_1_starts"]: {"valueAsNumber": 7_200},
        POINTS["compressor_2_runtime"]: {"valueAsString": "--", "valueAsNumber": 0},
        POINTS["backup_heater_runtime"]: {"valueAsNumber": 1_620_000},
        POINTS["backup_heater_starts"]: {"valueAsNumber": 1.5},
        POINTS["cumulative_heat_delivered"]: {"valueAsString": "120,5 kWh"},
        POINTS["cumulative_energy_input"]: {"valueAsNumber": 40},
        POINTS["accumulated_performance_factor"]: {"valueAsNumber": 3.01},
    }
    timed_out = set()

    async def read(addresses):
        if addresses in timed_out:
            raise TimeoutError
        return {address: samples[address] for address in addresses if address in samples}

    api.async_get_bsb_points.side_effect = read
    entry = make_entry(hass)
    await _start(hass, entry)
    ids = {key: _entity_id(hass, key) for key in POINTS}
    for key in ("compressor_2_runtime", "compressor_2_starts", "backup_heater_starts"):
        assert ids.pop(key) is None
    for entity_id in ids.values():
        _enable(hass, entity_id)
    coordinator = await _start(hass, entry, reload=True)

    for key, value, unit, device_class, state_class in (
        ("compressor_1_runtime", 12.5, "h", "duration", "total_increasing"),
        ("compressor_1_starts", 7_200, None, None, "total_increasing"),
        ("backup_heater_runtime", 450, "h", "duration", "total_increasing"),
        ("cumulative_heat_delivered", 120.5, "kWh", "energy", "total_increasing"),
        ("cumulative_energy_input", 40, "kWh", "energy", "total_increasing"),
        ("accumulated_performance_factor", 3.01, None, None, "measurement"),
    ):
        state = hass.states.get(ids[key])
        assert float(state.state) == value
        assert state.attributes.get("unit_of_measurement") == unit
        assert state.attributes.get("device_class") == device_class
        assert state.attributes["state_class"] == state_class

    timed_out.add(METERING_READS[0])
    samples[POINTS["cumulative_energy_input"]] = {"valueAsNumber": 0, "osv": True}
    samples[POINTS["accumulated_performance_factor"]] = {"valueAsString": "23"}
    samples[POINTS["backup_heater_runtime"]] = {"valueAsNumber": -2}
    samples[POINTS["compressor_2_starts"]] = {"valueAsNumber": 7}
    await coordinator.async_refresh_deferred_discovery()
    await hass.async_block_till_done(wait_background_tasks=True)
    for key in (
        "compressor_1_runtime",
        "compressor_1_starts",
        "backup_heater_runtime",
        "cumulative_energy_input",
        "accumulated_performance_factor",
    ):
        assert hass.states.get(ids[key]).state == STATE_UNAVAILABLE
    assert float(hass.states.get(ids["cumulative_heat_delivered"]).state) == 120.5
    assert _entity_id(hass, "compressor_2_starts") is not None
    assert coordinator.last_update_success
    discovery = coordinator.data.discovery
    assert discovery.probe_status["bsb_points:compressor_1_counters"] == "unavailable:TimeoutError"
    assert discovery.bsb_points[POINTS["accumulated_performance_factor"]]["valueAsString"] == "23"

    timed_out.clear()
    # A reset is a new controller reading, even after a gap.
    samples[POINTS["compressor_1_runtime"]] = {"valueAsNumber": 46_800}
    samples[POINTS["cumulative_energy_input"]] = {"valueAsNumber": 1}
    samples[POINTS["accumulated_performance_factor"]] = {"valueAsString": "3,0"}
    await coordinator.async_refresh_deferred_discovery()
    assert float(hass.states.get(ids["compressor_1_runtime"]).state) == 13
    assert coordinator.data.discovery.bsb_points[POINTS["compressor_1_runtime"]] == {
        "valueAsNumber": 46_800,
    }
    assert float(hass.states.get(ids["cumulative_energy_input"]).state) == 1
    assert float(hass.states.get(ids["accumulated_performance_factor"]).state) == 3.0
    assert _entity_id(hass, "cumulative_energy_input") == ids["cumulative_energy_input"]


@pytest.mark.parametrize("family", ["bsb_without_heat_pump", "galevo"])
async def test_metering_reads_are_scoped_to_bsb_heat_pumps(hass, monkeypatch, request, family):
    if family == "galevo":
        api, entry, _ = request.getfixturevalue("galevo_fixture")
        # A heat-pump flag is not sufficient on a different controller family.
        api.async_get_features.return_value = {**api.async_get_features.return_value, "hpSys": True}
    else:
        api, _ = fake_gateway(monkeypatch)
        api.async_get_features.return_value = {
            **api.async_get_features.return_value,
            "hpSys": False,
        }
        entry = make_entry(hass)
    await _start(hass, entry)
    assert all(
        call.args[0] not in METERING_READS for call in api.async_get_bsb_points.await_args_list
    )
    assert all(_entity_id(hass, key) is None for key in POINTS)


async def test_generator_reading_problem_preserves_the_raw_samples(hass, monkeypatch):
    api, _ = fake_gateway(monkeypatch)
    power = BSB_LIVE_POINTS["heat_pump_electrical_input_power"]
    cop = BSB_LIVE_POINTS["heat_pump_instantaneous_cop"]
    samples = {power: {"valueAsNumber": -0.04}, cop: {"valueAsNumber": 10}}

    async def read(addresses):
        if addresses == tuple(BSB_LIVE_POINTS.values()):
            return dict(samples)
        return {}

    api.async_get_bsb_points.side_effect = read
    entry = make_entry(hass)
    await _start(hass, entry)
    problem_id = _entity_id(hass, "generator_reading_problem", "binary_sensor")
    _enable(hass, problem_id)
    coordinator = await _start(hass, entry, reload=True)
    assert hass.states.get(problem_id).state == "on"
    assert hass.states.get(problem_id).attributes["issues"] == ["negative_electrical_input_power"]
    power_id = _entity_id(hass, "heat_pump_electrical_input_power")
    cop_id = _entity_id(hass, "heat_pump_instantaneous_cop")
    assert float(hass.states.get(power_id).state) == -0.04
    assert float(hass.states.get(cop_id).state) == 10

    for input_kw, efficiency, expected_state, expected_issues in (
        (None, 21, "on", ["instantaneous_cop_out_of_range"]),
        (None, 20, STATE_UNAVAILABLE, None),
        (0, 20, "off", []),
        (2, -1, "on", ["instantaneous_cop_out_of_range"]),
        (-0.04, 25, "on", ["negative_electrical_input_power", "instantaneous_cop_out_of_range"]),
        (None, None, STATE_UNAVAILABLE, None),
        (2, 4, "off", []),
    ):
        samples.clear()
        if input_kw is not None:
            samples[power] = {"valueAsNumber": input_kw}
        if efficiency is not None:
            samples[cop] = {"valueAsNumber": efficiency}
        await coordinator.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
        state = hass.states.get(problem_id)
        assert state.state == expected_state
        assert state.attributes.get("issues") == expected_issues
