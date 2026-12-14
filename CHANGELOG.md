# Changelog

All notable changes to ELCO Aerotop for Home Assistant are documented here.

## 0.5.16b9

- Give Galevo gateways more time to confirm a hot-water temperature or boost change.
  If the first reading still differs, check again after one second and once more
  after another four seconds. Only the final reading is published. A delayed or
  ambiguous result never causes the integration to repeat the write.
- Keep the opt-in water heater target read-only while boost is active or unknown.
  The cause of the reported boost switch error is still under investigation.

### Also included from the local beta 8 preview

- Let Galevo users opt in to displaying and editing the active hot-water target. Existing automations keep their default comfort target. Thanks to @lodzen for the field traces and the implementation in [#47](https://github.com/thomasgregg/elco-aerotop/pull/47).
- Reject edits if the destination changes, the scheduled program cannot be confirmed or boost is active or unknown. Verify both scheduled values after a write. The charging estimates and polling interval stay unchanged.
- Keep the pump and coil indications visible while withholding route arrows when an estimated hot-water source has no confirmed heating mode. Controllers with a direct Q3 output keep their existing behavior.
- Retry incomplete Home Assistant entity lookups after upgrades. The card and editor share the retry, and unrelated edits preserve a temporarily hidden hot-water priority setting.

## 0.5.16b7

- Discover optional readings individually on BSB and Galevo. A valid zero counts. Missing data, out-of-service points and restricted endpoints no longer populate whole groups of new sensors.
- Remember confirmed readings across outages and restarts. Keep existing IDs and user settings. Download integration diagnostics to review unconfirmed older entries and known automation or script references.
- Check for added zones and supported modules in the background at most once a day. Verify new BSB zones before adding them to regular polling. A controller family change requires a reload.
- Keep the Flow card, polling interval, conditional holiday action and charging estimates unchanged.

This is a prerelease for [#46](https://github.com/thomasgregg/elco-aerotop/issues/46). Existing health warnings can remain. No automatic cleanup is performed. See [discovery and upgrades](docs/entities.md#discovery-and-upgrades).

## 0.5.16b6

- Stop a Galevo hot-water temperature edit if the gateway mode has changed or become unknown during the command. Refresh the displayed target and ask for a retry. Time Based edits still change scheduled comfort.
- Add an experimental option for Galevo EM20 systems. Tank temperature and the effective schedule can hold a reheat through a short defrost. A fresh flow sample can help detect a missed start. The existing flow estimate stays the default.
- Check three candidate RVS61 pressure inputs when diagnostics are downloaded on eligible heat pumps with missing pressure. Keep results separate from the circuit sensor and wait for a valid measurement before creating new pressure entities.
- Keep the polling interval, Flow card, direct Q3 output and heating and cooling reports unchanged.

Thanks to @lodzen for the field recording in #42, the schedule work in #43, the charging and trend analysis in #44 and the hydraulic layout discussion in #45. See [field testing](docs/entities.md#estimated-charging-trial) for setup and limitations.

## 0.5.16b5

The Flow card removes the external power and electricity counter rows and their editor settings. Independent meter readings and Remocon updates can represent different moments in a heating cycle. The heat pump panel keeps its temperature difference and maintenance rows.

**Upgrading from b2–b4**

If you assigned an external meter, clear both selections before upgrading or remove `meterPower` and `meterEnergy` from the card’s `entities` mapping in YAML. The card rejects those keys in this build. The meter sensors, their history and Home Assistant Energy statistics are unaffected.

This beta keeps the Galevo hot-water target, optional priority arrows and BSB API recovery. Polling, controller writes and charging detection are unchanged.

## 0.5.16b4

- Show the current Galevo hot-water target on the Flow card. A read-only sensor follows the weekly comfort and economy periods locally, even when the period sensor is disabled. The water-heater control still edits comfort in Time Based mode.
- Add an optional tank arrow for Galevo EM20 systems with a confirmed hot-water priority valve. Enable **Estimated DHW charging** on the device, then **Prefer hot water during estimated charging** under **Diagram appearance**. The switch defaults to off. Direct Q3, zone states and charging detection are unchanged.
- Retire the temporary BSB meter-check button and its reports, remove duplicate debug messages and keep the external meter rows and optional API recovery from earlier betas.

Thanks to @lodzen for the schedule and timer work in #43 and the field observations in #42 and #45. This beta leaves the proposed changes to target writes, charging detection (#44) and zone activity open for further validation.

## 0.5.16b3

- Move optional electricity readings into the heat pump panel alongside ΔT and maintenance. Each selected sensor adds one row. Existing meter selections carry over.
- Keep the panel size and symbol diameter fixed. Move the symbol and temperatures up only when more than two detail rows are visible.
- Match meter text to the other detail rows and improve secondary text contrast in Light mode. Active maintenance warnings retain their emphasis.

## 0.5.16b2

- Identify restricted optional services and retry repeated HTTP 403 responses after seven days. Report out-of-service meter readings separately from valid zeroes.
- Add a one-time, read-only meter configuration check for confirmed BSB heat pumps. Results appear in integration diagnostics.
- Add optional external power and electricity readings to the Flow card editor. Existing cards keep their layout until a source is selected.

## 0.5.16b1

- Retry BSB lines 3110, 3113 and 3116 individually when Remocon rejects the combined read with HTTP 500. Keep usable readings independent and periodically retry the batch.
- Distinguish HTTP 401, HTTP 403, login pages and unexpected owner response types in diagnostics. Remove a duplicate BSB boiler request and pause repeatedly failing optional reads.
- Keep core polling, controller writes, annual energy history and Galevo charging detection unchanged.

## 0.5.15

- Add optional BSB compressor and backup-heater runtime and start counters. Convert raw runtime seconds to hours and keep values already labelled in hours.
- Add optional cumulative delivered heat, energy input, and accumulated performance factor on BSB gateways that return usable readings.
- Add an optional diagnostic for negative electrical input power and instantaneous COP outside the documented RVS61 range. The existing readings preserve the original Remocon values.

## 0.5.14

- Holiday edits and cancellations use the period shown in Home Assistant. The integration rejects ambiguous slots and verifies cancellation against a complete response. The holiday operating-level select recognizes English, German and French controller labels.
- Failed or absent temperature probes stop reporting placeholder zeroes. A valid 0 °C reading is preserved. Circuit pressure switches between available sources automatically.
- BSB polling rejects incomplete multi-zone responses. After a gateway outage, heat-pump status and hot-water output wait for fresh readings. Control requests respect the gateway’s retry delay.
- The Flow card uses measured supply temperature for the primary heating circuit, recognizes gateway IDs containing underscores, and can display a read-only tank target. A measured supply sensor for another circuit can be selected in the card editor.
- Diagnostics redact the gateway identifier returned in the vendor’s `gw` field.

## 0.5.13

- The Flow card can show Galevo EM20 hot-water charging on the existing tank diagram. Enable **Estimated DHW charging** on the device to use it automatically. The tank subtitle and editor identify the estimate in English, German and French.
- Manual source selections take priority, followed by the controller’s Q3 output and then the enabled estimate. A temporary outage shows the selected source as unknown and clears the connecting pipes.

## 0.5.12

- Add **Estimated DHW charging** as an opt-in binary sensor for Galevo gateways with EM20. It compares a fresh heat-pump supply reading with the heating-circuit target and turns on at a difference of 11 K or more.
- Document how to validate the estimate using tank-temperature history and how the polling interval affects detection of short reheats.

## 0.5.11

- Add **Domestic hot water scheduled period** for Galevo gateways. In Time Based mode it shows **Comfort** or **Reduced** from the weekly program, including during a manual boost.
- The sensor switches locally at schedule boundaries, including midnight and daylight-saving changes. Disabled hot water, Always active mode and unusable schedules make it unavailable. A valid schedule restores the reading automatically.

## 0.5.10

- The Flow card now shows **Running** or **Idle** under **Heat pump**. Under **Hot water**, it shows **Output on (Q3)**, **Output off (Q3)**, or **Output unknown (Q3)**. English, German, and French use the shorter subtitles.

## 0.5.9

- Show BSB heat-pump temperatures and maintenance as soon as their gateway requests finish. Slower background diagnostics can continue while the readings are visible.
- The Flow card leaves space for readings the gateway does not expose. Confirmed readings show **N/A** during a temporary outage and return automatically when the sensor recovers.
- BSB gateways discover measured heating-circuit supply and its target independently. Existing entity IDs and manual card selections are preserved on upgrade. Clearing a temperature source in the editor restores automatic matching.
- See the [Flow card guide](https://github.com/thomasgregg/elco-aerotop/blob/v0.5.9/docs/flow-card.md#when-a-reading-appears) for examples and the effect of **Show target temperatures**.

## 0.5.8

- Show six thermostat, hot-water and setpoint error messages in German and French. Other languages fall back to English. Messages for unsupported modes and presets include the requested value.

## 0.5.7

- Add French translations for setup, options, default entity names, holiday calendar events and the bundled Flow card. The card and its editor follow each viewer’s Home Assistant language, including French regional profiles. English is the fallback.
- Use the numeric BSB heat pump status to identify compressor operation, cooling and defrost across languages. The sensor keeps the original controller label and exposes the number as `status_code`. Unknown codes leave the expected flow route hidden.
- Existing entity IDs and custom names are preserved.

## 0.5.6

- Difference ΔT uses the same text color and weight as Room target. Tap Supply or Return to inspect the two measurements used in the calculation.
- The Maintenance row uses the same chevron as Heating circuit and Hot water. Active maintenance messages appear in bold amber, and the row opens its details even when it shows “None required.”

## 0.5.5

- Show BSB maintenance messages below **Difference ΔT** in the Flow card. Tap **Maintenance** to see both codes and their priorities in a Home Assistant dialog, including in fullscreen.
- Group the card editor’s controls under **Diagram appearance**, **Header and controls**, and **Readings and maintenance**. Maintenance and ΔT have independent switches. Existing card settings carry over.
- Show source details alongside their selectors. The device selector prompts when it needs attention and omits the overall match count.

## 0.5.4

- Add **Ground heat** to the Flow card’s **Display → Heat pump symbol** selector for ground-source installations. **Fan** is the default.
- Ground heat shows pump operation with a soft highlight rising along three fixed curves. It follows the card’s colors, animation setting and reduced-motion preference.

## 0.5.3

- Show the selected thermostat’s Comfort, Reduced, Automatic or Protection mode beside the room target. The card uses the existing thermostat reading and font sizes.
- Show the hot-water output as on, off or unknown with Q3 in parentheses. The measured water temperature appears directly above its comfort target.
- Fix gray bends in active heating and hot-water coils and give the room target and mode more space in the diagram.

## 0.5.2

- Align the Flow card’s four-blade fan with the integration icon, preserving its size and rotation speed.
- Smooth the orange-to-turquoise transition inside both coils. Active pipes and arrows use consistent colors in all four schemes, with deeper text accents in Light.
- Apply the same supply label color to the heat pump and heating circuit.

## 0.5.1

- Refresh the integration and README icon with a larger centered fan and evenly spaced grille.
- Add a dedicated Flow card guide explaining pipe colors and operating states, and keep the optional dashboard examples in their own guide.

## 0.5.0

- Bundle the optional ELCO Heat Pump dashboard card. Select a gateway and circuit,
  open native controls from the diagram, enlarge the view and customize the header and colors.
- Add a Flow card setup guide and screenshot. The native dashboard YAML examples
  remain available for history, diagnostics and individual controls.

## 0.4.14

- Recognize all 20 reported Galevo EM20 heat-pump mode codes, including booster
  heating and cooling. Both defrost codes continue to share the same state.
  Thanks to @lodzen for the mapping and English and German labels in [#19](https://github.com/thomasgregg/elco-aerotop/pull/19).

## 0.4.13

- Retire the separate seven-day BSB operating-status recording and its diagnostics
  export. Upgrading removes the old cache for each entry.
- Heat pump controller status (8006) and domestic hot-water output Q3 (8820)
  keep their existing entity IDs, normal polling and manual Refresh. Home Assistant
  Recorder continues to provide history for entities it records.

## 0.4.12

- Show the BSB heat pump controller status (8006) and domestic hot-water output
  Q3 (8820) when the gateway supplies them. Both use the normal polling interval
  and manual Refresh. Entry diagnostics include up to seven days of observations.
- After a successful first-circuit mode, Comfort, or Reduced setpoint change in
  Home Assistant, reread the matching diagnostic (700, 710, or 712).
- Use the new transparent light-blue heat pump icon in Home Assistant and the README.
  The [entity guide](docs/entities.md#bsb-operating-status) explains how to interpret
  the two operating signals and their sample history.

## 0.4.12b2

- Read BSB heat pump status (8006) and DHW output Q3 (8820) with the normal
  integration refresh. Remove the independent five-minute trial timer and retain
  existing observations across the upgrade. Short cycles can fall between polls.
- After a successful first-circuit heating command, reread the matching BSB
  diagnostic (700, 710, or 712) and display the controller's returned value.

## 0.4.12b1

- Add read-only BSB heat pump controller status (8006) and DHW output Q3 (8820).
- Sample both points every five minutes on BSB heat-pump installations. Keep seven
  days of local observations across restarts and include them in entry diagnostics.
  See the [operating-status field trial](docs/entities.md#bsb-operating-status-field-trial).

## 0.4.11

- Refresh plant warnings, gateway connectivity and controller errors on scheduled polls and
  when the Refresh button is pressed. New and cleared warnings now appear without a reload.
- Keep health readings independent when one endpoint fails, and prevent slower background
  discovery from restoring old warnings or error records.

## 0.4.10

- Add read-only BSB heat-pump sensors for heat output, evaporator heat absorption,
  electrical input power, instantaneous COP, and water flow when Remocon returns
  usable values. Supported readings refresh after regular polling. Missing or
  out-of-service values become unavailable independently.
- Document the difference between current power, accumulated performance, and stored
  annual records. Add a dashboard example and the AQUATOP S thermostat verification.

## 0.4.9

- Migrate the thermostat and domestic hot water entities to Home Assistant's native
  temperature properties, including the read-only thermostat target in Automatic and
  Protection. This resolves the temperature API deprecation warnings on Core 2026.11
  and newer and preserves temperature reporting on earlier Core versions.

## 0.4.8

- Switch BSB Zone 1 operating modes through controller line 700, preserving the saved
  temperatures. Confirm mode changes with a fresh controller read. Other BSB zones use
  their own Remocon dashboard request and require complete temperature data.
- Show the controller's desired room temperature on the BSB thermostat. Direct edits in
  Comfort and Reduced update the matching seasonal setpoint. Automatic and Protection
  show the controller target read-only.

## 0.4.7

- Fix controller error sensors when Remocon fails to return an error list. Both sensors show
  unavailable and recover under their existing entity IDs when a valid list returns.

## 0.4.6

- Accept pasted Remocon plant dashboard URLs in the gateway ID field and correct legacy
  saved IDs with navigation parameters. Preserve registered Home Assistant devices and
  entities when correcting an existing entry.

## 0.4.5

- Fix the BSB dashboard example's reduced hot-water target to use
  `number.<device>_dhw_reduced_temperature` on fresh installations.
- Document the default IDs for all five Galevo EM20 readings, add a native dashboard
  example, and explain gateway support, polling limits, and missing readings.
- Align the entity catalogue with the current BSB and Galevo defaults and clarify
  that the SPF display suggests two decimals while automations use the full value.

## 0.4.4

- Add read-only operating mode, electric backup heater status, heat pump flow temperature,
  outside air temperature, and a heating circuit flow temperature fallback for Galevo plants
  with an EM20 energy manager. Thanks to @lodzen for contributing the EM20 readings.
- Generate language-independent default entity IDs on BSB and Galevo. Keep localized
  display names and preserve registered IDs, custom names, and enabled settings.

## 0.4.3

- Fix Galevo electricity consumption for the last complete month and last 12 complete months.
  Both windows now include the latest completed month returned by Remocon.

## 0.4.2

- Use **Estimated SPF – previous calendar year** for the English Galevo sensor name.
  Refine German setup and entity labels. Existing entity IDs are preserved.
- Add an anonymized YAML example based on the live BSB Heating dashboard, including its
  three-series hot-water graph, activity timelines, and diagnostic tiles.

## 0.4.1

- Add a Galevo estimated Jahresarbeitszahl for the previous calendar year when Remocon returns
  complete, matching heat and electricity data for heating and hot water.
- Add a [dashboard setup guide and copyable YAML](docs/dashboard.md) with thermostat controls,
  hot-water and activity history, refresh status, and optional energy and maintenance cards.
- Keep fresh Galevo plant readings and healthy zones available when a zone read fails. Schedule an
  early recovery poll and restore recovered entities under their existing IDs.
- Add German display names for BSB and Galevo entities through Home Assistant translations.
- Publish the verified Galevo plant snapshot directly after a command. Check once more when
  Remocon still shows the old value so a late confirmation can succeed.
- Publish the BSB core refresh after a command while optional system readings load in the
  background.

## 0.4.0

- Add Galevo controller support alongside BSB. Set up one integration entry per gateway and run
  both families in the same Home Assistant instance with shared or separate Remocon accounts.
- Add Galevo monitoring, a native thermostat and water heater, plant mode, plant-wide holidays,
  quiet mode, hot-water boost, automatic thermoregulation, and supported zone and flow settings.
  Add Galevo consumption reports and controller diagnostics.
- Use the selected plant mode for Galevo heating and cooling targets and the reported activity for
  the thermostat's actual state. Accept comfort and reduced writes only for the active season.
  Previously registered off-season comfort controls keep their IDs and stay unavailable.
- Honor read-only hot-water targets. Check the destination target on combined mode and temperature
  changes, and report a partial result when only the mode change is confirmed.
- Upgrade existing BSB entries in place, preserving entity IDs, registry settings, and typed
  temperature numbers. Existing controls recover under their entity IDs after incomplete polls.
- Load the first gateway snapshot in the background. Improve startup recovery, session renewal,
  diagnostic redaction, and server-backoff handling.
- Document [BSB and Galevo capabilities](README.md#what-you-can-do), including setup, entities,
  discovery, holidays, and the hardware findings behind the active-season restriction.

## 0.3.17

- Add a read-only source outlet temperature minimum sensor (BSB line 8430), verified on the
  Aquatop S11. Enable it under Diagnostics to record the controller's stored minimum.

## 0.3.16

- Fix config-flow cleanup to detach the temporary validation session without closing Home
  Assistant's shared HTTP connector. This removes the `Integration elco_aerotop closes the Home
  Assistant aiohttp session` warning introduced in 0.3.15.

## 0.3.15

- Close the validation HTTP session and connector after setup and reauthentication, including
  failed or cancelled validation attempts, preventing leaked connections.
- Update installation instructions for inclusion in the HACS default repository list.

- Add a dedicated holiday guide covering the read-only calendar design, current-holiday controls,
  Reduced/Frost-protection behavior, eight-slot boundary, availability, and a native Home
  Assistant dashboard example.

## 0.3.14

- Add per-zone **Holiday until** date entities and **Cancel holiday** buttons matching Remocon's
  immediate current-holiday workflow, with complete fresh snapshot preservation, Automatic-mode
  side effects, serialized single-write handling, ambiguous-response reconciliation, and an
  explicit boundary excluding unverified future-start/eight-slot planning.

## 0.3.13

- Fix the integration icon in HACS by using an absolute image URL in the rendered README.

## 0.3.12

- Add a writable holiday operating-level select for Reduced/Frost protection and disabled-by-
  default number controls for BSB lines 714 (frost setpoint), 720 (heating-curve slope), and 730
  (summer/winter heating limit), with an exact address allowlist, compare-and-set payloads, limits,
  mandatory controller readback, and command-specific bounded read/authentication resilience.
- Add cooling comfort/reduced number controls and expose `HVACMode.COOL` while Remocon reports
  cooling active, reusing the verified paired-temperature contract without attempting to switch
  the controller's heating/cooling season.

## 0.3.11

- Replace the single message-specific read retry with bounded resilience for complete `GetData`
  snapshots: one immediate retry for fast transport interruptions, controller communication
  errors, and transient HTTP failures, all within a shared multi-zone operation deadline.
- Add phased connection/read/total timeouts, structured HTTP status and bounded `Retry-After`
  handling, and Home Assistant recovery refreshes at 1, 5, and 15 minutes before returning to the
  configured polling interval.
- Scope pre-write reads to the affected zone or one plant-bearing zone. Never replay ambiguous
  writes; reconcile them through an uncached read when allowed, and report an unknown outcome when
  verification fails or the service requests a cooldown.
- Stop deferred optional discovery early on global connection/timeouts, rate limits, and repeated
  gateway failures so unsupported or unavailable endpoints cannot produce a long request queue.
- Expand API and coordinator coverage for authentication replay boundaries, transient and
  permanent responses, multi-zone atomicity, backoff reset/capping, optional circuits, write
  reconciliation, and malformed or excessive server delays.

## 0.3.10

- Classify all read-only controller-configuration sensors as Diagnostics so Home Assistant accepts
  them while preserving their entity IDs and enabled/disabled registry choices.
- Retry one transient Remocon `Communication error` during ordinary core polling as well as the
  existing uncached pre-write read, without retrying authentication, connection, optional-probe,
  or write failures.
- Refresh the README overview with a current Home Assistant dashboard screenshot and remove the
  outdated early-development and tester-warning callouts.

## 0.3.9

- Serialize polling, optional discovery, and all heating/DHW writes at the gateway boundary so
  back-to-back control changes cannot collide with background controller requests.
- Cancel in-flight optional discovery before a user command, keep write-triggered refreshes focused
  on core state, and retry one transient `Communication error` during the safe pre-write read.

## 0.3.8

- Classify all writable comfort and reduced setpoints as Home Assistant temperature numbers while
  preserving their existing entity IDs and writable `number` domain.
- Classify heating and cooling flow offsets as temperature differences instead of absolute
  temperatures.

## 0.3.7

- Add an enabled diagnostic **Last successful update** timestamp that advances after every
  successful core Remocon data capture, even when all returned operating values are unchanged,
  and remains visible if a later refresh fails.

## 0.3.6

- Prepare the validated release required for submission to the default HACS store and clarify that
  the custom-repository installation path remains available while the listing is under review.

## 0.3.5

- Group every fixed day, yearly performance factor, and annual energy value under a consistent
  `Annual energy record <slot> –` display-name prefix for all ten controller history records while
  preserving their existing unique IDs and availability behavior.
- Document the Remocon parent/child hierarchy, independent per-field OFF/`osv` flags, slot order,
  annual-interval semantics, and performance-factor requirements.

## 0.3.4

- Expose Remocon's read-only **Time of day and date → Clock time** BSB value as a diagnostic
  Controller clock timestamp entity.

## 0.3.3

- Add API-only diagnostic entities for Remocon gateway connectivity, plant status, appliance
  model/serial, owner name, account language, and optional owner phone numbers.
- Use the JSON `PlantHeader` and `GetUserData` endpoints already used by Remocon rather than
  parsing website HTML, and identify the Home Assistant device with the returned controller model.
- Allow up to 70 seconds for a Remocon request and run setup metadata calls concurrently so slow
  but valid responses near one minute can complete without multiplying setup delay.
- Extend diagnostic redaction to owner names, phone numbers, and plant-address fields.
- Document that Remocon's Connectivity Gateway software value and the existing Gateway firmware
  entity are one `gwFwVer` value, so no duplicate version entity is created.

## 0.3.2

- Remove historical add-on comparisons from the README and make the separate complete entity
  catalogue prominent through HACS-compatible absolute links at the top, contents, and Entities
  section.
- Package `elco_aerotop.zip` as a release asset for direct HACS installation and updates.

## 0.3.1

- Apply a consistent Home Assistant entity policy: primary native controls and everyday
  measurements remain enabled, controller settings move to Configuration, and faults, metadata,
  maintenance, internal temperatures, and low-level BSB values move to Diagnostics as appropriate.
- Disable exact comfort/mode duplicates by default for new registrations while keeping the
  independent zone and DHW reduced-temperature controls enabled.
- Disable all 80 annual energy-history entities by default, including the eight fields in slot 1.
- Preserve every existing entity ID and Home Assistant's current enabled/disabled choices during
  upgrades; the new defaults only apply when an entity is first registered.
- Add a dedicated complete entity reference covering categories, defaults, conditional creation,
  native/compatibility overlap, write access, holidays, maintenance, energy semantics, and entity
  registry behavior, with a concise link from the main README.
- Clearly mark write controls, holiday calendars, and read-only schedule discovery as needing
  broader real-system testing, and document how contributors can submit safe, redacted reports.

## 0.3.0

- Change the default polling interval from five minutes to 60 minutes. Existing explicitly saved
  polling options remain unchanged, and slow discovery remains approximately hourly at every
  selectable polling interval rather than being delayed to every 12 hours at the new default.
- Add a native Home Assistant `climate` entity for each safely controllable heating zone, with
  Automatic/Heat HVAC modes, verified Comfort/Reduced/Protection preset mappings, comfort-target
  writing, real room temperature when available, and controller-backed HVAC activity.
- Add a native `water_heater` entity for domestic hot water, with storage and comfort
  temperatures, conditional Off/On/Eco operations, and Home Assistant on/off services only when
  the gateway supports both commands.
- Map controller modes by their verified numeric values rather than translated Remocon labels.
- Retain every existing number/select unique ID and write path, while classifying those raw
  controls as advanced Configuration entities to reduce duplication in the primary Controls card.
- Document the native-to-ELCO mappings, preserved values, conditional availability, room-sensor
  behavior, frost-protection semantics, cooling limitation, and relationship between native and
  advanced controls.

## 0.2.20

- Align all energy-history display names with the authenticated ELCO Remocon Energy meter page:
  **Fixed day**, **Yearly perf factor**, **Heat delivered**, **Refrigeration delivered**, and
  **Energy brought in**.
- Preserve existing entity IDs and unique IDs so the naming correction does not break entity
  history, dashboards, or automations.

## 0.2.19

- Add model-conditional sensors for BSB diagnostics lines **8786 – Flow temp cooling 2** and
  **8787 – Flow temp setp cooling 2**, using their verified structured JSON addresses.
- Query those datapoints only when the gateway advertises cooling; non-cooling plants record the
  family as `unsupported:feature` and do not create misleading zero-value entities.

## 0.2.18

- Parse the live annual-record date shape returned by `ReadDataPoints`
  (`YYYY/MM/DD *:*:*` with `fields: null`) while retaining the compound-field fallback for other
  firmware versions.
- Update the anonymized schedule and energy fixtures to the exact live BSB response envelopes
  observed after v0.2.17 installation.

## 0.2.17

- Split annual BSB energy history into ten independent eight-address reads after live v0.2.16
  validation proved that one 80-address request is rejected with a controller communication error.
- Read schedules, maintenance, monitoring, and native BSB plant data before annual history so an
  optional slow energy slot cannot suppress otherwise supported discovery families.
- Isolate the compound clock value from the schedule-default/holiday values for more precise
  capability diagnostics.

## 0.2.16

- Replace the non-responsive mobile schedule route with Remocon's verified BSB-native
  `PlantTimeProgBsb/GetData` JSON contract and its real heating, cooling, and DHW program IDs.
- Add ten annual energy-history records discovered from structured BSB menu metadata: fixed date,
  yearly performance factor, delivered heating/DHW/cooling energy, and input heating/DHW/cooling
  energy. Slot 1 is enabled by default; older slots are disabled by default but remain available.
- Add five automated-monitoring health sensors and a predictive-maintenance notice count from the
  structured monitoring drawer endpoint.
- Capture structured BSB boiler/appliance data, verified schedule-default values, clock time, and
  holiday operating level in redacted diagnostics.
- Keep all runtime reads JSON-only; no Remocon page content is parsed for entity state.

## 0.2.15

- Supersede 0.2.14 with the same BSB line 7000 maintenance support and a formatting-only test-file
  correction required by the repository validation workflow.

## 0.2.14

- Add four read-only diagnostic sensors for BSB line **7000 – Message**: maintenance code 1,
  priority 1, maintenance code 2, and priority 2.
- Use controller-internal address `327836`, verified from the authenticated Remocon BSB menu's
  structured metadata, and parse the returned multi-field JSON response by field name with a
  verified positional fallback.
- Isolate the maintenance datapoint in its own BSB discovery request so a controller timeout does
  not affect other heating-circuit or heat-pump values. Runtime polling remains JSON-only and does
  not scrape the website.

## 0.2.13

- Stop querying the Galevo-only `menuItems` API when `Features` reports controller system type 5
  (BSB). Live v0.2.12 diagnostics and the upstream client architecture confirmed that valid,
  individually token-authenticated menu IDs are not implemented for BSB plants.
- Report `unsupported:bsb_system` explicitly while retaining the complete native BSB plant
  snapshot, allowlisted BSB datapoints, system items, and error history.

## 0.2.12

- Read mobile menu items one at a time after live token-authenticated requests proved that one
  unsupported ID causes Remocon to reject an otherwise valid batch.
- Select model-specific catalog families from `Features`: VMC 133–191, SLP 192–220, hybrid
  221–250, heat pump 251–269, and cascade/BMS 270–274. All systems also probe the compact
  service/diagnostic range 119–130.
- Preserve every successful item and mark the aggregate `partially_available` when other IDs are
  unsupported by that gateway.

## 0.2.11

- Authenticate mobile-only menu-item reads with Remocon's separate JSON token flow. Live v0.2.10
  diagnostics proved that the valid batched endpoint still returns HTTP 500 when called with only
  the R2 browser cookie.
- Submit mobile credentials in a POST JSON body, retain the returned token only in memory, and send
  it only in the `ar.authToken` request header. Credentials and tokens are never placed in URLs,
  logs, or diagnostics.

## 0.2.10

- Read the documented mobile menu-item catalog in serialized batches of 15. Live v0.2.9
  diagnostics proved that Remocon returns HTTP 500 when all IDs are placed in one request.
- Exclude the undocumented gap at ID 132 and preserve successful batches if another catalog family
  is rejected, reporting `partially_available` instead of discarding all returned values.

## 0.2.9

- Move controller-bus, schedule, metering, maintenance, and broad mobile-API discovery into a
  managed background task after platform setup. Optional endpoint timeouts no longer hold the
  config entry in Home Assistant's startup path.
- Capture the complete structured `bsbPlantData` mobile response in redacted diagnostics.
- Query the bounded Remocon menu-item catalog (IDs 1–274) read-only and retain every item the
  configured gateway actually returns. This includes model-dependent signal, runtime, cycle,
  resistor, defrost, cooling, flow, return, compressor, and anti-legionella values.
- Expand `dataItems` discovery to the complete known plant and zone property lists, including
  automatic thermoregulation, anti-legionella, hybrid/buffer, quiet-mode, and virtual-zone fields.
- Keep all newly discovered fields diagnostic-only until a real gateway response establishes
  availability, type, unit, and semantics; existing write endpoints remain unchanged.

## 0.2.8

- Mark the backward-compatible read-only zone-mode sensor as diagnostic and disable it by default
  for new installations. The writable zone-mode select remains the primary state and control.

## 0.2.7

- Add a read-only Home Assistant calendar for each zone's controller-backed BSB holiday periods,
  including tolerant parsing of current and older Remocon date fields.
- Expose the per-zone holiday operating level and convert ELCO's inclusive final holiday day to
  Home Assistant's exclusive calendar end.
- Keep known BSB and capability-backed heat-pump entities registered while their current datapoint
  is out of service, marking them unavailable until a later successful read.
- Keep holiday-temperature entities registered when Remocon returns its inactive zero placeholder;
  their state remains unknown until the controller supplies an effective holiday temperature.
- Treat a returned datapoint without a value as unknown rather than unsupported.
- Correct the internal BSB mapping for heating-circuit lines 710 and 712 using the gateway values
  and ELCO controller documentation.
- Preserve the complete fresh plant and zone payload, including holiday fields, when changing a
  zone mode. Holiday create/update/delete writes remain disabled pending real round-trip fixtures.
- Disable overlapping low-level BSB 700–730 diagnostic sensors by default for new installations;
  normal number/select controls remain the primary entities.

## 0.2.6

- Treat BSB datapoints marked `osv` (out of service), failed, or carrying a bus/communication
  error as unavailable instead of exposing their placeholder zero as an entity.
- Render BSB enum values using the labels returned by Remocon, such as `Automatic`, rather than
  their numeric codes.
- Isolate the three plant BSB addresses individually after v0.2.5 diagnostics showed that the
  gateway rejects their combined request.

## 0.2.5

- Split read-only BSB discovery into independent heating-circuit, plant, and heat-pump JSON API
  requests. A controller rejecting one address group no longer hides values returned by another.
- Report per-group BSB availability in diagnostics and retain a combined `bsb_points` status.
- Confirm that discovery and entities remain JSON API based; no rendered device pages are scraped.

## 0.2.4

- Explicitly clear the legacy device-registry `configuration_url`, removing the **Visit** button
  from devices that were originally created by an earlier release.
- Allow up to 30 seconds for the controller-backed BSB discovery request; real gateway diagnostics
  showed that the previous 15-second optional-probe limit cancelled this request prematurely.

## 0.2.3

- Remove the device `configuration_url`. Home Assistant rendered it as a generic **Visit** button,
  which was unnecessary and unclear for this integration.

## 0.2.2

- Add the native plant-list endpoint for gateway serial, plant name, structured location, firmware,
  system type, link type, and MQTT API version.
- Show gateway serial and firmware in Home Assistant device information and add diagnostic sensors
  for gateway serial, plant name, plant location, and firmware when returned.
- Add controller-error count and problem entities from the verified bus-errors endpoint; current
  error records are available as bounded state attributes.
- Replace BSB display line numbers with the controller's internal read addresses and query known
  Aerotop flow, return, setpoint, gas, source, hot-gas, and pressure values.
- Serialize controller-bus probes to prevent overlapping BSB and schedule reads from timing out.
- Do not query metering when the gateway explicitly reports that metering is unsupported.
- Suppress zero-filled cooling, holiday, flame, and room-temperature placeholders using the real
  gateway capability flags captured in the anonymized one-zone fixture.
- Expand diagnostic redaction for plant names, locations, addresses, and every serial-like field.

## 0.2.1

- Prevent an authorization response from an optional discovery endpoint from incorrectly starting
  Home Assistant's reauthentication repair flow after core plant polling already succeeded.
- Disable authentication retries for optional probes. A genuine expired session is still detected
  and renewed by the next core plant request.

## 0.2.0

- Capture the complete `Features` and per-zone `PlantHomeBsb/GetData` response structures for
  redacted diagnostics and schema discovery.
- Add isolated, read-only probes for system data, heating/cooling/DHW schedules, metering,
  maintenance, controller errors, and allowlisted BSB parameters 700–730.
- Add per-endpoint availability reporting, 15-second optional-probe timeouts, and low-frequency
  refreshes so optional API differences cannot take core plant polling offline.
- Create new sensor and binary-sensor entities only when their source values are returned by the
  configured gateway.
- Add recursive identifier redaction, complete key-path/type inventory, bounded diagnostic lists,
  and an anonymized discovery fixture.
- Keep all newly discovered endpoint families read-only; existing writes remain isolated and
  unchanged.

## 0.1.1

- Identify integration requests with a dedicated user agent. Remocon rejects Home Assistant's
  default HTTP user agent with `403 Forbidden`, which previously appeared as “Unable to connect to
  Remocon.net” during setup.
- Add more useful debug logging for setup connection and unexpected-response failures.

## 0.1.0

- Initial native Home Assistant integration.
- Add Remocon authentication, coordinated polling, zone discovery, sensors, setpoint controls,
  operating-mode controls, diagnostics, and HACS packaging.
