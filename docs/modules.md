# Modules

A module is a program of yours that brings devices to Lava. Write it in any language. Lava starts it, reads what it says, and sends it orders. You do not change Lava, nor build it.

To bring a device that Home Assistant knows, or to have an agent do it, follow [port.md](port.md): it finds the device, fetches its integration, and makes a module in Blood, which takes about 1 MB of memory where one in Python takes 12 MB or more.

## Try the example

[examples/modules/desk/desk.py](../examples/modules/desk/desk.py) is a pretend desk with a lamp, a thermometer and a button. From a copy of this repository, with Docker and the volume `lava` of the README:

```sh
docker cp examples/modules/desk lava:/tmp/desk
docker exec lava lava module add /tmp/desk
```

Reload the page: the desk is there, and its lamp obeys. Without Docker, it is `lava module HOUSE add examples/modules/desk`, where `HOUSE` is the folder of the house.

[wled](../examples/modules/wled) and [tasmota](../examples/modules/tasmota) are real devices, in Blood: one is asked over HTTP, the other speaks through an MQTT broker.

## The modules of a house

`lava module HOUSE ...`, or `lava module ...` in the Docker image. Each answer is one JSON object, with `ok` and, when it is false, `problems`. The exit code is 0, 1 when something is wrong, or 2 when the command is not one.

| Command | |
|---|---|
| `list` | Each module: whether it runs, its memory, how often it was started, its entities, and the last 20 lines of its log. Of the settings, only the names: their values may be keys. |
| `check FOLDER` or `check NAME` | Runs the module as Lava would, for 10 seconds at most, and says all that is wrong. The house hears nothing of it. The devices do, when you give an `--order`. |
| `add FOLDER` | Checks the module, copies its files to `modules/NAME/`, and writes it in `modules.json`. One that is already there is replaced and keeps its settings. |
| `remove NAME` | Takes it out of `modules.json`. Its entities leave, its files stay. |

- `--settings FILE` gives the settings, in JSON. `--settings -` reads them from the standard input: a key does not belong in a command, which every user of the machine can read.
- `--order '{"entity": "light.desk", "service": "turn_on", "data": {"brightness": 40}}'` is an order to give during `check`, and can be repeated.
- `--seconds N` gives more time to a slow device.
- `--force` adds a module that `check` finds wrong, such as one whose device is off.

`FOLDER` has a `module.json`: `name`, `command` and `settings` as below, and `files`, the names of other files to copy. `settings` is an example, used when nothing else gives them.

## Add yours

`modules.json`, in the folder of the house, lists the modules. `lava module add` writes it, and you may too. Lava looks at it each second: a module that is added, changed or taken out is started, started anew or stopped, and the others do not notice. A new version of a file that `command` names starts the module anew. A `modules.json` that is not valid changes nothing.

```json
[
  { "name": "desk", "command": ["python3", "./desk.py"], "settings": { "name": "Desk", "every": 30 } }
]
```

| Field | |
|---|---|
| `name` | `a-z`, `0-9` and `_`. Keep it: it says which entities are the module's. |
| `command` | The program and its arguments. An argument that begins with `./` is a file of `modules/NAME/`, in the folder of the house. |
| `settings` | Any JSON, given to the module when it starts. Addresses and keys go here, and not in the code. |

The Docker image has Python 3 with its standard library, `curl` and `openssl`. For more, make an image `FROM ghcr.io/qeude/lava`.

## What is said

One JSON object per line, in UTF-8, 1 MB at most. Send each line at once: in Python, `print(..., flush=True)`.

### Lava to the module, on its standard input

First the settings, once:

```json
{"settings": {"name": "Desk", "every": 30}}
```

Then each order for one of its entities:

```json
{"entity": "light.desk", "service": "turn_on", "data": {"entity_id": "light.desk", "brightness": 40}}
```

`service` and `data` are those of [Home Assistant](https://www.home-assistant.io/integrations/#search/entity). `toggle` arrives as `turn_on` or `turn_off`. An entity that is `unavailable` gets no order.

When its standard input closes, the module must end.

### The module to Lava, on its standard output

**An entity**, when it appears and each time something changes:

```json
{"entity": "light.desk", "name": "Desk lamp", "state": "on", "attributes": {"supported_color_modes": ["brightness"], "color_mode": "brightness", "brightness": 40}}
```

- Only `entity` is needed. What you leave out stays as it was; an attribute that is `null` stays, with no value.
- After an order, say what became of the device. Until then the page shows the old state. An order to turn on or off that is not confirmed within 30 seconds is told to people as one that failed.
- When the device does not answer, say `"state": "unavailable"`.
- `device` is the device it is a part of, as said below.
- The kinds are `alarm_control_panel`, `binary_sensor`, `button`, `climate`, `cover`, `date`, `datetime`, `device_tracker`, `event`, `fan`, `humidifier`, `lawn_mower`, `light`, `lock`, `media_player`, `number`, `remote`, `select`, `sensor`, `siren`, `switch`, `text`, `time`, `update`, `vacuum`, `valve` and `water_heater`. Their states and attributes are those of [Home Assistant](https://developers.home-assistant.io/docs/core/entity).
- A sensor with `"state_class": "measurement"` and a `unit_of_measurement` gets a graph.

**A device**, before the entities that name it. Only `device` is needed, a word of your own in `a-z`, `0-9` and `_`:

```json
{"device": "desk", "name": "Desk", "manufacturer": "Example", "model": "D1", "version": "1.2"}
```

**An entity that leaves:**

```json
{"forget": "light.desk"}
```

**An event**, for your automations. Its name begins with the module's:

```json
{"event": "desk_hello", "data": {"from": "Desk"}}
```

**A notice**, shown in the interface. An empty `message` takes it away:

```json
{"notice": "hello", "title": "Desk", "message": "Hello from a module."}
```

What the module writes on its standard error goes to Lava's log, and so do its mistakes: `docker logs lava`.

## What Lava does for you

- A module that stops is started again, after 2 seconds, then less and less often, up to 5 minutes. Meanwhile its entities are `unavailable`.
- The history says who gave the order that changed a state.
- A module reaches its own entities only. It cannot change those of another module or of Lava.
- When you take a module out of `modules.json`, its entities leave.
- In a trial (`"mute": true` in `home.json`), no module runs.

A module runs with the rights of Lava, and can read the folder of the house. Install only those you trust.

## Check yours

`lava module HOUSE check FOLDER` does it, and knows what Home Assistant refuses: a lamp that is on without a `color_mode`, a state that its kind does not have, text where a number is due. To see the lines themselves, give the settings and an order by hand:

```sh
(echo '{"settings": {"name": "Desk"}}'; sleep 1; echo '{"entity": "light.desk", "service": "turn_on", "data": {"brightness": 40}}'; sleep 1) | python3 desk.py
```

## When a module is not enough

Radio dongles, Bluetooth and Matter are in Lava itself, in `src/`. [CONTRIBUTING.md](../CONTRIBUTING.md) says how they are made.
