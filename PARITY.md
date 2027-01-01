# How close it is to Home Assistant

"Compared" means against Home Assistant 2026.12.4, and against the one that drove the house for its devices.

## Compared

- Sign-in, tokens, the interface's and the app's protocol
- Templates: 354 cases (`ref/templates.mjs`)
- Automations and scripts: a one-minute scenario, the same actions at the same moments (`ref/automations.mjs`)
- History, logbook, statistics: 152 questions on a copy of real data, 152 identical answers (`tools/history-test.sh`); 1,161 statistics counted again, all
  identical (`tools/count-test.sh`). Home Assistant reads a database that Lava wrote
- The dashboard, to the pixel for the main card, in light and dark (`ref/screen.mjs`); tabs and personal settings (`ref/tabs.mjs`)
- Persons, zones and phones (`ref/where.py`); the HTTP API: 41 questions (`ref/rest.py`)
- The sun, working days in France, the weather and its forecasts
- Every entity of the house, by its state and attributes, before Lava took over (`ref/whole.sh`)
- Apple Home: the same accessories, ids and pairing

## Devices

| Devices | Read on the real one | Orders |
|---|---|---|
| Meross plugs | yes | real lamps |
| Velux shutters | yes | real shutters |
| Fan, vacuum, Sonos, Freebox, mug | yes | not yet recorded as tried on the real ones |
| Govee thermometer | yes | none to give |
| Zigbee bulb and remote | the dongle opens; both were already silent under Home Assistant | simulator: 192 steps against ZHA (`ref/zigbee_test.py`) |
| Midea air conditioner | no, it is unplugged | simulator, against the original integration (`ref/midea_test.py`) |
| Bambu Lab A1 mini | yes: state, spools, camera, book of prints with a film of each (those the printer kept on its card are fetched while it rests), printing again; event `lava_print` when one ends, fails or waits for somebody | real lamp, camera and card; the rest on a simulator (`ref/printer.mjs` and `ref/reprint.mjs` with `ref/bambu_sim.py`) |
| Matter | none in the house yet | 12 virtual devices made with matter.js, against Home Assistant (`ref/matter_test.mjs`); the official sample application |

## With a real phone

The app connects, shows the dashboard, gives orders and sends its sensors. A notification received with the app closed has not been checked yet.

## Left out

- The pages beside the dashboard: energy, map, media, calendars, to-do lists and settings. The windows opened from a card are there
- Automations are changed in their files
- Updates of integrations and firmware
- The voice assistant and speech
- The vacuum's maps, HomeKit cameras
- The printer: its files, drying and spool settings, and orders while it wants them signed by Bambu's own programs (it is then
  read only, but for its lamp)
- Matter: pairing over Bluetooth, updates of the devices, the signature of a device's certification and the list of withdrawn makers (its maker's
  certificate is checked), vacuums, valves, water heaters, chargers, pumps, appliances, closures, sirens, chimes, cameras, lock users and codes, the network map, and entities that
  are off by default. A power strip is one device with numbered entities
