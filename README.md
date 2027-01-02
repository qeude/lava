<img src="page/icon/icon.svg" width="96" alt="">

# Lava

[![check](https://github.com/qeude/lava/actions/workflows/check.yml/badge.svg)](https://github.com/qeude/lava/actions/workflows/check.yml)

A small home server that takes the place of Home Assistant, written in [Blood](https://blood-lang.org).
The official Home Assistant phone app and dashboard connect to it as they would to Home Assistant. Some pages beside the dashboard, such as energy and
settings, are [left out](PARITY.md#left-out).

![The dashboard of a demonstration house, light and dark](docs/dashboard.png)

In the house it was made for, on a Raspberry Pi, Home Assistant used about 410 MB of memory. Lava uses about 18 MB, plus about 3 MB for each of the
two `openssl` processes that listen to the shutters' service and to the printer.

**This is a young personal project.** It knows the devices of one house; you bring yours with a [module](docs/modules.md). There is no settings page:
settings are files. If you want a home server that knows everything, use [Home Assistant](https://www.home-assistant.io): Lava exists thanks to it. Lava
is not affiliated with Home Assistant, the Open Home Foundation, or any maker of the devices below.

## Start

With Docker, on a PC or a Raspberry Pi (64 bits). First a house, with your time zone and where you are, for the sun and the weather:

```sh
docker run --rm -v lava:/house ghcr.io/qeude/lava new Europe/Paris 48.85 2.35
```

Then an account, whose password has at least 10 characters:

```sh
read -rsp 'Password: ' P; printf %s "$P" | docker run -i --rm -v lava:/house ghcr.io/qeude/lava user Alice alice
```

Then the server:

```sh
docker run -d --name lava --restart unless-stopped -p 8123:8123 -v lava:/house ghcr.io/qeude/lava
```

Open `http://localhost:8123`, or give the address of the machine to the Home Assistant app. The house is empty: [add a device](docs/port.md), or have an agent do it.

## Documentation

| | |
|---|---|
| [Install](docs/install.md) | without Docker, updates, backups, and how to move from a Home Assistant that runs |
| [The house](docs/house.md) | its files and settings, people, the phone app |
| [Modules](docs/modules.md) | bring your own devices |
| [Automations](docs/automations.md) | automations, scripts and templates, with examples |
| [Devices and services](docs/devices.md) | weather, groups, nightly backup, Matter, printer |
| [How it works](docs/how-it-works.md) | the threads, and an order from end to end |
| [When something is wrong](docs/troubleshooting.md) | what you see, and what to do |

## What it does

- **Modules**: bring your own devices, in any language, without changing Lava. [The guide](docs/modules.md) starts from an example that works as it is.
- Sign-in, dashboards, history, logbook, statistics, automations, scripts, blueprints and templates, which follow Home Assistant 2026.12.4. [A few triggers and
  functions](docs/automations.md#what-is-not) are missing.
- A screen kept for some people (`visible` in the official editor) is not sent to the others, where Home Assistant only hides its tab. The entities it
  shows stay readable through the API.
- The official app: registration, sensors, location and notifications. A notification received with the app closed has not been
  checked yet.
- Apple Home, with the pairing the house already had.
- Devices: Meross plugs, a Xiaomi fan, a Dreame vacuum, Sonos, a Freebox, Velux shutters, an Ember mug, a Govee thermometer, a Midea air
  conditioner, a Bambu Lab A1 mini printer, an IKEA bulb and remote over Zigbee, and the usual Matter devices.
- The history stays in Home Assistant's own database format, so it can go back.
- An encrypted backup each night, [once it has a password](docs/devices.md#a-backup-each-night).

[PARITY.md](PARITY.md) says what was compared with Home Assistant, what was only tried on simulators, and what is left out.

## How it was checked

Most of what Lava shares with Home Assistant was compared with version 2026.12.4, used as a reference: the same questions, the same scenario or the same
simulated device on both sides, then a list of the differences. `ref/` holds most of these checks and what the reference answered.

`ref/hostile.sh` starts a throwaway server and sends it what no honest client would: broken requests and frames, wrong passwords, and thousands of
random commands and templates each minute. It must still answer at the end.

## Security

Lava speaks plain HTTP and is meant for a local network or a private one such as Tailscale. Do not open its port to the internet. The folder of the house
holds its keys: keep it readable by its user only. An independent reading of the code found several ways to stop the server with one request; they
are fixed, and `ref/hostile.sh` and `ref/net_test.py` try them again on each change. That is no audit. [SECURITY.md](SECURITY.md) says how to report a problem.

## Take part

[CONTRIBUTING.md](CONTRIBUTING.md) says how to build and check it, and where things are. Questions go to the
[discussions](https://github.com/qeude/lava/discussions).

## Licence

[GPL-3.0-or-later](LICENSE). Lava follows the behaviour of other projects, some under the GPL: [NOTICE.md](NOTICE.md) names them.
