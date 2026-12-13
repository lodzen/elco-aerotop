"""Constants for the ELCO Aerotop integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "elco_aerotop"
CONFIG_ENTRY_MINOR_VERSION: Final = 3
DEFAULT_BASE_URL: Final = "https://www.remocon-net.remotethermo.com"
DEFAULT_SCAN_INTERVAL: Final = 3600
MIN_SCAN_INTERVAL: Final = 60
REQUEST_TIMEOUT: Final = 70
USER_AGENT: Final = "ELCO-Aerotop-Home-Assistant/0.3.10"

CONF_BASE_URL: Final = "base_url"
CONF_GATEWAY_ID: Final = "gateway_id"
CONF_SCAN_INTERVAL: Final = "scan_interval"

PLATFORMS: Final = [
    "binary_sensor",
    "button",
    "calendar",
    "climate",
    "date",
    "number",
    "select",
    "sensor",
    "switch",
    "water_heater",
]

LOGIN_PATH: Final = "/R2/Account/Login"
MOBILE_LOGIN_PATH: Final = "/api/v2/accounts/login"
FEATURES_PATH: Final = "/R2/Plant/Features/{gateway_id}?eagerMode=true"
GET_DATA_PATH: Final = "/R2/PlantHomeBsb/GetData/{gateway_id}"
SET_TEMPERATURE_PATH: Final = "/R2/PlantTimeProgBsb/SetTemperature/{gateway_id}"
SAVE_DHW_PATH: Final = "/R2/PlantDhwBsb/Save/{gateway_id}"
SET_DATA_PATH: Final = "/R2/PlantHomeBsb/SetData/{gateway_id}"

DATA_ITEMS_PATH: Final = "/api/v2/remote/dataItems/{gateway_id}/get?umsys=si"
BSB_PLANT_DATA_PATH: Final = "/api/v2/remote/bsbPlantData/{gateway_id}"
MENU_ITEMS_PATH: Final = "/api/v2/menuItems/{gateway_id}?menuItems={item_ids}"
PLANTS_LITE_PATH: Final = "/api/v2/remote/plants/lite"
PLANT_HEADER_PATH: Final = "/R2/Plant/PlantHeader/{gateway_id}"

# Controller families reported by Features plant.systemType (APK eGwSystemTypeDto).
SYSTEM_TYPE_GALILEO1: Final = 1
SYSTEM_TYPE_GALILEO2: Final = 2
SYSTEM_TYPE_GALEVO: Final = 3
SYSTEM_TYPE_VELIS: Final = 4
SYSTEM_TYPE_BSB: Final = 5
SYSTEM_TYPE_AC: Final = 10

# Galevo-family mobile reads (APK ZoneService/PlantService/DataItemService).
GALEVO_ZONE_PATH: Final = "/api/v2/remote/zones/{gateway_id}/{zone}"
GALEVO_HOME_DATA_PATH: Final = "/R2/PlantHome/GetData/{gateway_id}"
# R2 PlantHome/SetData: browser-app write path, verified in the HAR capture —
# kept documented (see docs/protocol.md) though plant-mode writes now use the
# mobile plantData/{gw}/mode route verified live on 2026-11-19.
GALEVO_SET_DATA_PATH: Final = "/R2/PlantHome/SetData/{gateway_id}?umsys=si"
# Galevo write paths (mobile API). Contracts verified from the APK proxies:
# ChangeValueDto {new, old} for scalars/enums (wire names from
# ChangeValueDtoSerializer, not the Kotlin property names), TemperaturesDto
# {comf, econ} for temperature pairs, SetDataItemsRequest
# {features, items: [DataItemDto + prevValue + prevExpiresOn]} for
# dataItems/set (DataItemProxy/ZoneProxy/PlantDataProxy).
GALEVO_DATA_ITEMS_SET_PATH: Final = "/api/v2/remote/dataItems/{gateway_id}/set"
GALEVO_ZONE_MODE_PATH: Final = "/api/v2/remote/zones/{gateway_id}/{zone}/mode"
GALEVO_ZONE_TEMPERATURES_PATH: Final = "/api/v2/remote/zones/{gateway_id}/{zone}/temperatures"
GALEVO_PLANT_MODE_PATH: Final = "/api/v2/remote/plantData/{gateway_id}/mode"
GALEVO_DHW_TEMP_PATH: Final = "/api/v2/remote/plantData/{gateway_id}/dhwTemp"
GALEVO_DHW_MODE_PATH: Final = "/api/v2/remote/plantData/{gateway_id}/dhwMode"
GALEVO_DHW_TIME_PROG_TEMPERATURES_PATH: Final = (
    "/api/v2/remote/plantData/{gateway_id}/dhwTimeProgTemperatures"
)
# Holiday scheduling (PlantDataProxy.setHoliday/resetHoliday): ChangeValueDto
# of LocalDateTime — new=start, old=end; reset sends old only.
GALEVO_HOLIDAY_PATH: Final = "/api/v2/remote/plantData/{gateway_id}/holiday"
# Consumption time series (ReportProxy.consKwhSequences): usages are
# comma-joined eEnergyUsageDto names; response items {k, p, v} carry
# kind (eEnergyUsageDto value), period (eSequencePeriod 1-4) and kWh buckets.
GALEVO_CONS_SEQUENCES_PATH: Final = (
    "/api/v2/remote/reports/{gateway_id}/consSequencesApi8?usages=Ch,Dhw,Cooling&hasSlp=false"
)
# Write switches for the supported Galevo controls.
GALEVO_WRITES_ENABLED: Final = True
GALEVO_PLANT_MODE_WRITE_ENABLED: Final = True
GALEVO_DHW_SCHEDULED_COMFORT_WRITE_ENABLED: Final = True
GALEVO_SYSTEM_STATE_PATH: Final = "/api/v2/remote/plantData/{gateway_id}/systemState"
GALEVO_TIME_PROG_PATH: Final = "/api/v2/remote/timeProgs/{gateway_id}/{program_id}"
GALEVO_GATEWAY_INFO_PATH: Final = "/api/v2/remote/plants/{gateway_id}/gatewayInfo"
GALEVO_BUS_DEVICES_PATH: Final = "/api/v2/remote/plants/{gateway_id}/busDevices"
PLANT_USER_DATA_PATH: Final = "/R2/PlantData/GetUserData?id={gateway_id}"
BSB_TIME_PROGRAM_PATH: Final = "/R2/PlantTimeProgBsb/GetData/{gateway_id}"
METERING_PATH: Final = "/R2/PlantMetering/GetData/{gateway_id}"
MAINTENANCE_PATH: Final = "/R2/PlantData/GetMaintenanceData?id={gateway_id}"
AUTOMATED_MONITORING_PATH: Final = "/R2/AutomatedMonitoring/GetDrawerData/{gateway_id}"
BSB_BOILER_DATA_PATH: Final = "/R2/PlantData/GetBsbBoilerData?id={gateway_id}"
BUS_ERRORS_PATH: Final = "/api/v2/busErrors?gatewayId={gateway_id}&blockingOnly=False&culture=en-US"
BSB_READ_PATH: Final = "/R2/PlantMenuBsb/ReadDataPoints/{gateway_id}?addresses={addresses}"
BSB_WRITE_PATH: Final = "/R2/PlantMenuBsb/WriteDataPoints/{gateway_id}"

BSB_TIME_PROGRAM_IDS: Final = {
    **{f"ChZn{zone}": zone for zone in range(1, 7)},
    "Dhw": 7,
    "Extra": 8,
    **{f"CoolZn{zone}": zone + 8 for zone in range(1, 7)},
}

# Annual energy records are controller-backed BSB values. Remocon exposes ten
# fixed-date slots, each with a performance factor and six energy totals. The
# address families and their slot offsets were verified from the authenticated
# structured BSB menu metadata; no displayed-line-number arithmetic is used.
BSB_ENERGY_HISTORY_ADDRESSES: Final = {
    slot: {
        "record_date": str(333480 + slot),
        "performance_factor": str(333490 + slot),
        "heat_delivered_heating": str(333500 + slot),
        "heat_delivered_dhw": str(333510 + slot),
        "refrigeration_delivered": str(334190 + slot),
        "energy_input_heating": str(333520 + slot),
        "energy_input_dhw": str(333530 + slot),
        "energy_input_cooling": str(334200 + slot),
    }
    for slot in range(1, 11)
}
BSB_ENERGY_HISTORY_ADDRESS_LIST: Final = tuple(
    address
    for slot_addresses in BSB_ENERGY_HISTORY_ADDRESSES.values()
    for address in slot_addresses.values()
)

BSB_ENTITY_ADDRESSES: Final = {
    # Verified from the authenticated Remocon BSB menu's structured accordion
    # metadata for line 7000 (Service/special operation > Message).
    "7000_maintenance_message": "327836",
    "700": "2950516",
    "710": "2950542",
    "712": "2950544",
    "714": "2950546",
    "720": "2950646",
    "730": "2950653",
    "heating_circuit_pressure": "340067",
    "heat_pump_flow_temperature": "5834029",
    "heat_pump_return_temperature": "5834039",
    "heat_pump_flow_setpoint": "5834599",
    "heat_pump_gas_temperature": "334189",
    "source_outlet_temperature": "5834170",
    "source_outlet_temperature_minimum": "5838697",  # BSB line 8430, verified on Aquatop S11
    "hot_gas_temperature": "5834175",
    # Diagnostics consumers > 8786/8787, verified from structured BSB
    # accordion metadata. These are queried only for cooling-capable plants.
    "cooling_2_flow_temperature": "6949497",
    "cooling_2_flow_setpoint": "6949405",
}
# RVS generator diagnostics. See docs/protocol.md for line and address provenance.
BSB_LIVE_POINTS: Final = {
    "heat_pump_heat_output": "334296",  # 8395
    "heat_pump_evaporator_heat_absorption": "334298",  # 8396
    "heat_pump_electrical_input_power": "334297",  # 8397
    "heat_pump_instantaneous_cop": "334299",  # 8398
    "heat_pump_water_flow_rate": "332559",  # 8460
}

# Explicit diagnostic request only. Never include these in automatic discovery or writes.
# See docs/protocol.md for the pinned catalogue and the excluded controller variants.
BSB_METER_CONFIGURATION: Final = {
    "3090": "331912",  # 0x053D1088, heat pulse source
    "3095": "332471",  # 0x053D12B7, flow sensor source
    "3097": "331916",  # 0x053D108C, heating flow setting
    "3098": "331917",  # 0x053D108D, DHW flow setting
    "3100": "331918",  # 0x053D108E, energy pulse source
    "3109": "332472",  # 0x053D12B8, backup heater accounting
}

# Candidate Remocon addresses from the audited BSB-LAN catalogue. Keep these
# optional counter groups apart from live diagnostics and from each other.
BSB_METERING_GROUPS: Final = {
    "compressor_1_counters": {
        "compressor_1_runtime": "5834903",  # 8450, 0x590897
        "compressor_1_starts": "5834907",  # 8451, 0x59089B
    },
    "compressor_2_counters": {
        "compressor_2_runtime": "5834904",  # 8452, 0x590898
        "compressor_2_starts": "5834908",  # 8453, 0x59089C
    },
    "backup_heater_counters": {
        "backup_heater_runtime": "5834437",  # 8456, 0x5906C5
        "backup_heater_starts": "5834432",  # 8457, 0x5906C0
    },
    "cumulative_energy": {
        "cumulative_heat_delivered": "331955",  # 3110, 0x0510B3
        "cumulative_energy_input": "331956",  # 3113, 0x0510B4
        "accumulated_performance_factor": "331907",  # 3116, 0x051083
    },
}

BSB_DISCOVERY_ADDRESSES: Final = (
    *BSB_ENTITY_ADDRESSES.values(),
    *BSB_ENERGY_HISTORY_ADDRESS_LIST,
    "2950565",
    "328993",
    "5838456",
    "5838457",
    "327691",
    "329138",
    "460210",
    "329139",
    "2950338",
)
BSB_DISCOVERY_GROUPS: Final = {
    # Read the Flow card's generator and maintenance data first on startup.
    "heat_pump": (
        BSB_ENTITY_ADDRESSES["heat_pump_flow_temperature"],
        BSB_ENTITY_ADDRESSES["heat_pump_return_temperature"],
        BSB_ENTITY_ADDRESSES["heat_pump_flow_setpoint"],
        BSB_ENTITY_ADDRESSES["heat_pump_gas_temperature"],
        BSB_ENTITY_ADDRESSES["source_outlet_temperature"],
        BSB_ENTITY_ADDRESSES["hot_gas_temperature"],
        "5838456",
        "5838457",
    ),
    "maintenance_message": (BSB_ENTITY_ADDRESSES["7000_maintenance_message"],),
    # Preserve the address grouping verified by v0.2.6 diagnostics. Address
    # 2950542 is read separately even though it is now correctly mapped to line 710.
    "heating_circuit": (
        BSB_ENTITY_ADDRESSES["700"],
        BSB_ENTITY_ADDRESSES["712"],
        "2950565",
        BSB_ENTITY_ADDRESSES["714"],
        BSB_ENTITY_ADDRESSES["720"],
        BSB_ENTITY_ADDRESSES["730"],
    ),
    "plant_pressure": (BSB_ENTITY_ADDRESSES["heating_circuit_pressure"],),
    "plant_auxiliary_2950542": (BSB_ENTITY_ADDRESSES["710"],),
    "plant_auxiliary_328993": ("328993",),
    # Some controllers may not expose line 8430. Keep it out of the existing batch.
    "source_outlet_minimum": (BSB_ENTITY_ADDRESSES["source_outlet_temperature_minimum"],),
    "cooling_2": (
        BSB_ENTITY_ADDRESSES["cooling_2_flow_temperature"],
        BSB_ENTITY_ADDRESSES["cooling_2_flow_setpoint"],
    ),
    # Verified safe reads retained in diagnostics. Values already represented
    # by a primary control (holiday level) or one-shot reset actions (schedule
    # defaults) intentionally do not create duplicate entities.
    "other_settings_clock": (
        "327691",  # Time of day and date > Clock time
    ),
    "other_settings_defaults": (
        "329138",  # Heating/cooling program 1 > 516 Default values
        "460210",  # Program 3/HC3 > 556 Default values
        "329139",  # Program 4/DHW > 576 Default values
        "2950338",  # Holidays heating/cooling 1 > 648 Operating level
    ),
    **{group: tuple(points.values()) for group, points in BSB_METERING_GROUPS.items()},
    # One controller-bus request per annual slot is deliberate. A live gateway
    # returned "Communication error" for one 80-address request even though the
    # same points are readable in smaller structured JSON batches.
    **{
        f"energy_history_{slot}": tuple(addresses.values())
        for slot, addresses in BSB_ENERGY_HISTORY_ADDRESSES.items()
    },
}
# Galevo data-item catalog (APK eDataItemId, verified against a live Galevo
# gateway). Requested via POST /api/v2/remote/dataItems/{gw}/get on Galevo —
# the authoritative read surface there. On BSB gateways the same endpoint is
# only tried as an optional discovery probe; items the controller does not
# expose are simply omitted from the response.
GALEVO_GLOBAL_DATA_ITEM_IDS: Final = (
    "HeatingCircuitPressure",
    "ChFlowTemp",
    "ChFlowSetpointTemp",
    "OutsideTemp",
    "Weather",
    "PlantMode",
    "Holiday",
    "IsFlameOn",
    "DhwTemp",
    "DhwMode",
    "DhwStorageTemperature",
    "DhwTimeProgComfortTemp",
    "DhwTimeProgEconomyTemp",
    "IsHeatingPumpOn",
    "AutomaticThermoregulation",
    "AntilegionellaOnOff",
    "AntilegionellaTemp",
    "AntilegionellaFreq",
    "HybridMode",
    "IsResistorOn",
    "IsDhwBoost",
    "BufferControlMode",
    # Advanced-settings page items (quiet mode, eco logic); absent on plants
    # without them, the server omits them.
    "QuietModeStart",
    "QuietModeEnd",
    "Em30QuietOptions",
    "SavingEcologyLogic",
    "BufferTimeProgComfortHeatingTemp",
    "BufferTimeProgEconomyHeatingTemp",
    "BufferTimeProgComfortCoolingTemp",
    "BufferTimeProgEconomyCoolingTemp",
    # This spelling is used by the Remocon API.
    "IsQuite",
)
GALEVO_ZONE_DATA_ITEM_IDS: Final = (
    "ZoneHeatRequest",
    "ZoneMode",
    "ZoneDesiredTemp",
    "ZoneMeasuredTemp",
    "ZoneDeroga",
    "ZoneComfortTemp",
    "ZoneComfortCoolingTemp",
    "ZoneEconomyCoolingTemp",
    "ZoneAntiFreezeTemp",
    "ZoneFireplace",
    "IsZonePilotOn",
    "ZoneEconomyTemp",
    "HeatingFlowTemp",
    "HeatingFlowOffset",
    "CoolingFlowTemp",
    "CoolingFlowOffset",
    "VirtTempOffsetHeat",
    "ZoneName",
    "VirtTempSetpointHeat",
    "VirtTempSetpointCool",
    "VirtComfortTemp",
    "VirtReducedTemp",
    "VirtTempOffsetCool",
)

# Preserve the request shape used by BSB before Galevo support.
BSB_GLOBAL_DATA_ITEM_IDS: Final = tuple(
    item
    for item in GALEVO_GLOBAL_DATA_ITEM_IDS
    if item
    not in {
        "IsResistorOn",
        "IsDhwBoost",
        "QuietModeStart",
        "QuietModeEnd",
        "Em30QuietOptions",
        "SavingEcologyLogic",
    }
)
BSB_ZONE_DATA_ITEM_IDS: Final = tuple(
    item
    for item in GALEVO_ZONE_DATA_ITEM_IDS
    if item
    not in {
        "ZoneComfortCoolingTemp",
        "ZoneEconomyCoolingTemp",
        "ZoneAntiFreezeTemp",
        "ZoneFireplace",
    }
)

# The mobile endpoint returns HTTP 500 when a request contains an item the
# configured gateway does not support. Read documented service/diagnostic IDs
# individually and select optional families from the Features response.
MENU_ITEM_BASE_IDS: Final = tuple(range(119, 131))
MENU_ITEM_VMC_IDS: Final = tuple(range(133, 192))
MENU_ITEM_SLP_IDS: Final = tuple(range(192, 221))
MENU_ITEM_HYBRID_IDS: Final = tuple(range(221, 251))
MENU_ITEM_HP_IDS: Final = tuple(range(251, 270))
MENU_ITEM_CASCADE_IDS: Final = tuple(range(270, 275))

# Read-only live status for Galevo plants with an EM20 energy manager.
MENU_ITEM_HP_STATUS_IDS: Final = (337, 340, 341, 348, 349)

DEFAULT_UPDATE_INTERVAL: Final = timedelta(seconds=DEFAULT_SCAN_INTERVAL)
