# Atrea Modbus for Home Assistant

A Home Assistant integration for Atrea DUPLEX ventilation units with **RD5**
control, over Modbus TCP. It is set up from the user interface.

It uses the Modbus support that Home Assistant 2026.11 introduced: the
integration asks the built-in `modbus` integration for a shared connection, and
the register map lives in the
[atrea-modbus](https://github.com/mstefany/atrea-modbus) library.

This is a community project. It is not made, endorsed or supported by
ATREA s.r.o. See [Trademarks](#trademarks).

## How it differs from other Atrea integrations

- `atrea` (JurajNyiri/HomeAssistant-Atrea) uses the web interface of the unit
  (HTTP/XML, with the web password). Atrea has deprecated that interface.
- `atrea_rd5_modbus` (thozza) uses Modbus TCP, but does not control the mode,
  the power, or the temperature.
- Units with **aMotion** control are not supported: their register map differs.

This integration uses the domain `atrea_modbus`, so it can be installed next to
the others. Let only one of them control the unit.

## Supported units

- **Supported:** DUPLEX units with **RD5** control and Modbus TCP.
- **Tested:** one DUPLEX RB5 with a heat pump and an integrated heat storage
  tank, firmware 2.03.41. Reports about other units are welcome in the
  [issues](https://github.com/mstefany/ha-atrea/issues).
- **Not supported:** units with aMotion control.

[Known limitations](#known-limitations) lists what nobody could try yet.

## Install

You need Home Assistant 2026.11 or newer, and a network connection from
Home Assistant to the unit.

1. On the unit, enable service parameter **3.15.1 Modbus TCP**.
2. Open the repository in the Marketplace and install it:

   [![Open this repository in the Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mstefany&repository=ha-atrea&category=integration)

   Without the Marketplace, copy `custom_components/atrea_modbus` into the
   `custom_components` folder of your configuration, and restart
   Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and choose
   **Atrea Modbus**.

| Field | What to enter |
| --- | --- |
| Host | The hostname or IP address of the unit |
| Port | The Modbus TCP port of the unit, 502 by default |

When the unit gets a new address, choose **Reconfigure** in the menu of the
integration. The entities and their history stay.

## Options

Choose **Configure** on the integration.

| Option | What it does |
| --- | --- |
| Room temperature sensor | The sensor whose value goes to the unit as the room temperature. Empty: nothing is sent |
| Outdoor temperature sensor | The same for the outdoor temperature |
| Climate entity can change the season | Off (default): the climate entity only switches the unit off and on. On: heat, cool and heat/cool also set the season |

[Send temperatures to the unit](#send-temperatures-to-the-unit) explains the
two sensors.

## Remove

1. Go to **Settings > Devices & services > Atrea Modbus**.
2. Open the menu of the unit and choose **Delete**.
3. Remove the integration in the Marketplace, and restart Home Assistant.

If the unit takes a temperature from Home Assistant, first set the temperature
source on the unit back to its own sensor. Otherwise it raises a sensor fault.

## Entities

| Entity | What it does |
| --- | --- |
| Climate | Target and room temperature. HVAC mode is off, or the season (heat = heating season, cool = non-heating season, heat/cool = automatic). By default the climate entity only switches the unit off and on, and the season changes through the season select; the option **Climate entity can change the season** lets heat, cool and heat/cool set it. Preset is the operating mode. Fan mode is the power level (R_5 units with two-zone operation). |
| Select: operating mode, power level, season | The same settings as single entities, for automations |
| Number: power | The power of units without fixed power levels. An R_5 unit without two-zone operation gets levels 1 to 9 (untested) |
| Switch: weekly program | Hands control to the weekly program of the unit, or takes it back. Disabled by default: switching it on applies the schedule stored in the unit, which Home Assistant cannot show |
| Switch: heat storage electric heater 1 and 2 | Asks the unit to run a heating rod, for example to use photovoltaic surplus. See [Electric heaters](#electric-heaters-of-the-heat-storage) |
| Number: heat storage targets, season changeover temperature | |
| Sensors | Air temperatures, air flows, heat storage temperatures, current operating mode (what the unit runs now; it can differ from the operating mode select, for example under automatic), current season, forced state |
| Binary sensors | Fault (with the list of faults as an attribute), filter change, filter clogged, heat pump heating / cooling / defrosting, heat exchanger frozen / defrosting, outputs of the heat storage electric heaters |
| Buttons | Reset the filter change interval, reset alarms |

Entities for parts that the unit does not have are not created.

### How the data is updated

The integration polls the unit. It reads temperatures, air flows, modes and
alarms every 30 seconds, and settings every 5 minutes. After a change from
Home Assistant it reads the unit again at once. A change on the control panel
of the unit shows up at the next poll.

### Electric heaters of the heat storage

The two switches are requests. "On" does not mean that a heating rod draws
power: the unit decides, by its service settings. The binary sensors
**Heat storage electric heater 1 output** and **2 output** show whether the unit
closed the output. If a relay after the output controls the power, for example
for photovoltaic surplus, the rod may still draw nothing.

- The unit switches a rod off when the top of the tank reaches the limit in
  service parameter 9.1.2. The rod can run again after the temperature drops by
  the value of 9.4.10. On the test unit these are 70 °C and 5 °C.
- On the test unit, the output for heater 2 follows its switch within a second.
  The input of that heater (9.1.22) is set up for photovoltaic power.
- On the same unit, the output for heater 1 stayed open for the 55 seconds of
  the test, although the unit took the request. The input of that heater
  (9.1.21) has the function "block SP1", and nothing blocked it at that time:
  the input was closed and the low tariff was on. So the switch seems to work
  only for a heater whose input is set up for photovoltaic power. Another
  possible reason is that the tank was warm enough (46.8 °C, target 47 °C).

### Changes under the weekly program

When the weekly program is on, a change of mode, power or temperature is
temporary. It holds until the next interval of the weekly program. This is how
the unit works, and its own control panel behaves the same way.

## Send temperatures to the unit

The unit can take the room temperature or the outdoor temperature from
Home Assistant. This needs the matching service setting on the unit
(temperature source "BMS"). Choose the sensors under **Configure** on the
integration. The integration then sends their values with every poll, every
30 seconds. When a sensor gets a value again (for example after a restart of
Home Assistant), the value goes out at once, without waiting for the poll.

If a sensor has no value, nothing is sent. About 90 seconds after the last
value, the unit raises its own sensor fault (room sensor fault and T-ETA/T-IDA
sensor fault), and shows 127 °C as the room temperature. The fault clears by
itself within seconds of the next value; no reset is needed. A restart of the
test Home Assistant left a gap of about 40 seconds, well under the limit. A
Home Assistant that needs more than 90 seconds to start makes the unit show
the fault for that time.

The same happens with the outdoor temperature: after about 90 seconds the unit
raises the outdoor sensor fault, and the outdoor temperature has no value. In
a test of two minutes with this fault, the fans of the unit ran on unchanged.
The fault cleared 3 seconds after the next value.

- The integration never changes the service setting itself. It reads the
  setting when it starts; after you change it on the unit, reload the
  integration.
- To send the median or the mean of several room sensors, make one sensor of
  them with the **Combine the state of several sensors** helper, and choose
  that sensor.

## Example: use photovoltaic surplus

This automation heats the storage tank while the house exports power. Replace
the entity IDs with yours, and check first that your unit follows the switch
(see [Electric heaters](#electric-heaters-of-the-heat-storage)).

```yaml
alias: Heat the storage tank with surplus
triggers:
  - trigger: numeric_state
    entity_id: sensor.grid_export_power
    above: 2500
    for: "00:05:00"
    id: surplus
  - trigger: numeric_state
    entity_id: sensor.grid_export_power
    below: 100
    for: "00:05:00"
    id: no_surplus
actions:
  - action: "switch.turn_{{ 'on' if trigger.id == 'surplus' else 'off' }}"
    target:
      entity_id: switch.atrea_duplex_r_5_heat_storage_electric_heater_2
mode: single
```

## Troubleshooting

- **Failed to connect:** check that service parameter 3.15.1 is on, and that
  Home Assistant reaches the unit on port 502.
- **The device answers, but not like an Atrea unit with RD5 control:** the
  address belongs to another device, or the unit has aMotion control.
- **The unit does not take the temperature you send:** its temperature source
  must be "BMS". Reload the integration after you change it.
- **The unit shows 127 °C and a sensor fault:** the sensor you send has no
  value. The fault clears by itself when the value returns.

For an issue, add the diagnostics: open the menu of the integration and choose
**Download diagnostics**. The file has the registers of the unit, and leaves
out its production number and its address.

## Known limitations

- Zones (zone 1, zone 2, both) are not in the integration yet. The library can
  request a zone, but the test unit has one zone, so nobody could test it.
- Tried on the test unit: the modes and power levels, the season, the target
  temperature, the heat storage targets, both reset buttons, the weekly program
  switch (on, and back to manual), the switch of heat storage heater 2, sending
  the room temperature (30 minutes as the only sender), sending the outdoor
  temperature (10 minutes; the unit followed each change within 30 seconds),
  and the unit's fault when the outdoor value stops.
- The switch of heat storage heater 1 had no effect on the test unit, see
  [Electric heaters](#electric-heaters-of-the-heat-storage).
- Not tried on a real unit: units other than an R_5 with two-zone operation.

## Languages

English, Czech, Slovak, and the other languages of the unit's own control
panel: Bulgarian, Croatian, Danish, French, German, Hungarian, Italian,
Latvian, Polish, Romanian, Russian and Spanish. The mode names follow the
panel where its wording is correct. A native speaker checked Czech and
Slovak. Native speakers have not reviewed the other languages yet;
corrections are welcome. Edit `script/i18n/<language>.json`
and run `python script/gen_translations.py`.

## Develop

The register map of the unit lives in the
[atrea-modbus](https://github.com/mstefany/atrea-modbus) library, on PyPI. To
change it, release the library, then raise its version in `manifest.json` and
`requirements_test.txt`.

```bash
python script/gen_translations.py  # write translations/*.json from script/i18n
sh script/test.sh                  # lint and test in a Python container
```

GitHub runs the tests, ruff, the HACS check and hassfest on every push. The
[quality scale](https://contributors.home-assistant.io/core/quality-scale/) of
Home Assistant has no tiers for custom integrations, but this one follows its
rules; `custom_components/atrea_modbus/quality_scale.yaml` tracks them.

A separate Home Assistant for development, which shares nothing with your real
one:

```bash
podman run -d --name atrea-ha-dev -p 127.0.0.1:8124:8123 \
  -v ./dev-config:/config \
  -v ./custom_components:/config/custom_components:ro \
  ghcr.io/home-assistant/home-assistant:stable
```

Then open http://localhost:8124. After a code change: `podman restart atrea-ha-dev`.

## Trademarks

Atrea, DUPLEX, RD5, aMotion and the logo of Atrea are trademarks or
registered trademarks of ATREA s.r.o. This project uses the names only to say
which units it works with. It is a community project, and it is not
affiliated with, endorsed by or supported by ATREA s.r.o. Ask for help with
this integration in the issues of this repository, not at Atrea.

The icon of this integration was drawn for this project
(`script/brand/icon.svg`). It is not a logo of ATREA s.r.o.
All other trademarks belong to their owners.
