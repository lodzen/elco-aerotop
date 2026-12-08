# ELCO Heat Pump flow card

## Add the Flow card

Install or update ELCO Aerotop, restart Home Assistant, then reload the dashboard.
Choose **Edit dashboard → Add card → ELCO Heat Pump**. Select the ELCO device if
you have multiple gateways and choose the heating circuit if more than one is available.
The editor matches entities for that device and circuit automatically. Under **Display**,
choose the full diagram, heating only or hot water only. **Automatic** follows the Home
Assistant light or dark theme. The card works without a separate dashboard resource or YAML.

## Read the Flow card

![ELCO Heat Pump card showing supply and return temperatures, the heating circuit and the hot-water tank](images/elco-flow-card.png)

The Flow card shows the heat pump, one heating circuit and the hot-water tank together. In the screenshot, the compressor is running and the heating circuit is active. The gray tank branch indicates that the controller reports the hot-water output (Q3) off. The arrows illustrate the expected route. Water flow is not measured by the card.

The room target belongs to the selected heating zone. Supply is the temperature of the water circulating through that zone. A missing supply target appears as **N/A**. The tank reading and its comfort target refer to domestic hot water.

### Colors and operating states

Read the coil inside each symbol first. It shows what that part of the system reports. Then look at the pipes **between** the symbols. They show an expected route only when the operating signals identify one destination.

| What you see | What it means |
|---|---|
| Orange supply and teal return | Orange follows the expected path from the heat pump to the selected destination. Teal follows the return. The supply and return text labels keep these colors even when the pump is idle. Color does not indicate how far a temperature is from its target. |
| Colored coil inside the house | The selected heating circuit reports active. It can remain active while the heat pump is idle. |
| Colored coil inside the tank | The controller has switched on its domestic hot-water output (Q3). This indicates a command to the actuator. Actual valve position, water flow and heat transfer into the tank are not verified. |
| Gray connecting pipes | The card has no single expected route to draw, or route display is disabled. Gray alone does not establish that water has stopped moving. |
| Spinning fan | The controller reports compressor operation, or the heat-pump running signal is on. The symbol does not measure fan speed. |

With current, consistent readings, normal heating operation and **Show expected water path** enabled, the full diagram behaves as follows.

| Heat pump | Heating circuit active | Q3 output | Colored coils | Connecting pipes and arrows |
|---|---|---|---|---|
| Running | Yes | Off | House | Supply to house and return to pump |
| Running | No | On | Tank | Supply to tank and return to pump |
| Running | Yes | On | House and tank | Gray. The two signals do not identify how flow is divided. |
| Running | No | Off | Neither | Gray. Neither destination is indicated. |
| Idle | Yes | Off | House | Gray. The circuit still reports active. |
| Idle | No | On | Tank | Gray. Q3 still reports an actuator command. |

**Status text.** The circuit reads **Active** when its activity signal is on. **Demand** means there is a heat request without confirmed circuit activity. **Standby** requires both activity and demand to be off. Other unresolved combinations read **Unknown**. The tank independently reports **DHW output Q3 on**, **off**, or **Q3 unknown**. An unavailable temperature reads **N/A**.

**Special or missing signals.** Cooling, defrost and fault suppress the expected heating route and the house-coil highlight. Q3 can still highlight the tank coil. The fan can still turn during cooling or defrost if operation is reported. A fault stops it. Conflicting compressor and running signals produce **Unknown** in normal operation. An unrecognized controller state or operating mode, or an unknown destination signal, also suppresses the route.

**Offline or stale data.** A disconnected Home Assistant client or an explicitly offline gateway changes the status labels to **Offline**. If a freshness source is configured, an invalid timestamp or one older than the configured maximum (150 minutes by default) gives **Stale**. Both states clear the coils and routes and stop the fan. Disabling animations or enabling reduced motion freezes movement while preserving the operating colors.

## Adjust heating and hot water

Tap **Heating circuit ›** to open the selected zone’s thermostat, or **Hot water ›** to open the water-heater controls. A chevron appears when the corresponding control is available. Tap an individual reading to inspect its source entity.

Use the four-corner **Enlarge** button to open the live diagram in a larger dialog. Select **×** to return to the dashboard. Under **Edit card → Display**, you can hide the enlarge button or choose whether to show the outdoor temperature, last update and refresh button. Enlarge is on by default.
