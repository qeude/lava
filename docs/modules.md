# Modules

A module is a program of yours that brings devices to Lava. Write it in any language. Lava starts it, reads what it says, and sends it orders. You do not change Lava, nor build it.

## Try the example

[examples/modules/desk/desk.py](../examples/modules/desk/desk.py) is a pretend desk with a lamp, a thermometer and a button. From a copy of this repository, with Docker and the volume `lava` of the README:

```sh
docker run --rm -v lava:/house -v "$PWD/examples:/examples:ro" --entrypoint cp ghcr.io/qeude/lava -r /examples/modules /examples/modules.json /house/
docker restart lava
```

Reload the page: the desk is there, and its lamp obeys.

The second command replaces a `modules.json` that is already there. Without Docker, copy both into the folder of the house and restart Lava.

## Add yours

`modules.json`, in the folder of the house, lists the modules. Lava reads it when it starts.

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
- After an order, say what became of the device. Until then the page shows the old state.
- When the device does not answer, say `"state": "unavailable"`.
- The kinds are `binary_sensor`, `button`, `climate`, `cover`, `device_tracker`, `fan`, `humidifier`, `light`, `lock`, `media_player`, `number`, `select`, `sensor`, `switch`, `text`, `time`, `update` and `vacuum`. Their states and attributes are those of [Home Assistant](https://developers.home-assistant.io/docs/core/entity).
- A sensor with `"state_class": "measurement"` and a `unit_of_measurement` gets a graph.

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
- When you take a module out of `modules.json`, its entities leave at the next start.
- In a trial (`"mute": true` in `home.json`), no module runs.

A module runs with the rights of Lava, and can read the folder of the house. Install only those you trust.

## Check yours

It needs no Lava. Give it its settings and an order by hand:

```sh
(echo '{"settings": {"name": "Desk"}}'; sleep 1; echo '{"entity": "light.desk", "service": "turn_on", "data": {"brightness": 40}}'; sleep 1) | python3 desk.py
```

## When a module is not enough

Radio dongles, Bluetooth and Matter are in Lava itself, in `src/`. [CONTRIBUTING.md](../CONTRIBUTING.md) says how they are made.
