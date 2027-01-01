# Devices and services

For a device of yours, write a [module](modules.md). This page is about what Lava knows without one. It is set in `devices.json`, in the folder of the house, which Lava reads when it starts.

## Weather, groups and switches

This `devices.json` works as it is with the desk of [Modules](modules.md#try-the-example) and the scripts of [Automations](automations.md#an-example):

```json
{
  "names": { "weather.home": "Home", "sensor.outside": "Outside", "light.all": "All lights", "switch.evening": "Evening" },
  "weather": "weather.home",
  "readings": [
    {
      "entity": "sensor.outside",
      "url": "https://api.open-meteo.com/v1/forecast?latitude=48.85&longitude=2.35&current=temperature_2m",
      "value": "{{ value_json.current.temperature_2m }}",
      "unit": "°C",
      "every": 900
    }
  ],
  "groups": [{ "entity": "light.all", "members": ["light.desk"], "all": false }],
  "scripted": [
    { "entity": "switch.evening", "state": "{{ is_state('light.all', 'on') }}", "on": "evening", "off": "good_night" }
  ]
}
```

| Field | |
|---|---|
| `names` | The name that each entity of this file shows. It must be there, even as `{}`. |
| `weather` | The entity of the weather, from met.no, for the `place` of `home.json`. |
| `readings` | Sensors read from a web address. `value` is a template that gets the answer as `value_json`, and `every` is in seconds. |
| `groups` | Entities that act as one. With `all`, the group is on when all its members are. |
| `scripted` | A switch that is on when its template says so, and that runs a script of `scripts.yaml` for each side. |

## A backup each night

```json
{
  "names": {},
  "placed": [{ "entity": "sensor.backup_state", "name": "Backup", "platform": "backup" }],
  "vault": { "password": "a long password", "entities": { "state": "sensor.backup_state" } }
}
```

Each night, around five, Lava writes the whole house to `backups/`, encrypted with this password, and keeps the last three. `folder`, beside `password`, puts them elsewhere: another disk is better, since this one can fail. The action `backup.create_automatic` makes one at once.

Keep the password outside of the house too. To open a backup in an empty folder, which asks for the password:

```sh
bash release/backup.sh open Lava_2026-12-31_04.50.*.tar.gz.enc restored
```

With Docker, `release/` is `/opt/lava/release/` in the image. The name of a backup ends with a mark that only the password can make. The command checks it first: a file that was changed, or that got another date, is not opened. A backup made before there were marks opens with the word `unmarked` at the end of the command.

Without this script, `openssl` and `tar` open every backup, and check nothing:

```sh
mkdir restored && openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in Lava_2026-12-31_04.50.*.tar.gz.enc | tar -xz -C restored
```

Then `restored` is a house. Lava needs at least `state` in `entities` to make backups.

## Matter

```json
{ "names": {}, "matter": { "on": true } }
```

Lava must be on the network of the devices: with Docker, start it with `--network host`, and without `-p`. Then, from a copy of this repository, on the machine where Lava runs:

```sh
LAVA_HOUSE=~/lava/house tools/matter.sh pair 12345678901
LAVA_HOUSE=~/lava/house tools/matter.sh list
LAVA_HOUSE=~/lava/house tools/matter.sh remove 1
```

The code is the one on the device, of 11 or 21 digits, or the text `MT:...` of its QR code. `"any_maker": true`, beside `on`, accepts a device that is not certified.

Matter was checked on virtual devices only: [PARITY.md](../PARITY.md) has the detail.

## Bambu Lab A1 mini

With Lava stopped, give the address of the printer, its serial number, and the access code that its screen shows in Settings, LAN Only Mode:

```sh
read -rp 'Access code: ' C; echo "$C" | tools/printer.py ~/lava/house 192.168.1.30 SERIAL
```

The names of its entities are in French for now. Its history needs `unzip`, and its films `ffmpeg`.

## The others

Meross plugs, a Xiaomi fan, a Dreame vacuum, Sonos, a Freebox, Velux shutters, Bluetooth, a Midea air conditioner and Zigbee have their place in `devices.json` too. They need keys that only their maker's app or a Home Assistant holds, and `tools/takeover.sh` reads them [from a Home Assistant that runs](install.md#from-a-home-assistant-that-runs). Nobody has written these by hand yet. Each structure is at the top of its file in `src/`, such as `fans.blood`.
