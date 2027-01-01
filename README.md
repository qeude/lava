<img src="page/icon/icon-192.png" width="96" alt="">

# Lava

A small home server that takes the place of Home Assistant in one house, written in [Blood](https://blood-lang.org).
The official Home Assistant phone app and dashboard connect to it as if nothing had changed.

![The dashboard of a demonstration house, light and dark](docs/dashboard.png)

On the Raspberry Pi of that house, Home Assistant used about 410 MB of memory. Lava uses about 16 MB, plus about 6 MB for the `openssl`
process that listens to the shutters' service. It took over on 31 December 2026.

**This is a personal project, shown as it is.** It drives the devices of one house, and it starts from an existing Home Assistant, whose settings it
reads. There is no settings page, no support, and no promise that it will work for you. If you want a home server, use
[Home Assistant](https://www.home-assistant.io): Lava exists thanks to it. Lava is not affiliated with Home Assistant, the Open Home Foundation,
or any maker of the devices below.

## What it does

- Sign-in, dashboards, history, logbook, statistics, automations, scripts, blueprints and templates, as Home Assistant 2026.12.4 does.
- A screen kept for some people (`visible` in the official editor) is not sent to the others, where Home Assistant only hides its tab. The entities it
  shows stay readable through the API.
- The official app: registration, sensors, location and notifications.
- Apple Home, with the pairing the house already had.
- Devices: Meross plugs, a Xiaomi fan, a Dreame vacuum, Sonos, a Freebox, Velux shutters, an Ember mug, a Govee thermometer, a Midea air
  conditioner, a Bambu Lab A1 mini printer, an IKEA bulb and remote over Zigbee, and the usual Matter devices.
- The history stays in Home Assistant's own database format, so it can go back.
- An encrypted backup each night.

[PARITY.md](PARITY.md) says what was compared with Home Assistant, what was only tried on simulators, and what is left out.

## How it was checked

Each part was compared with Home Assistant 2026.12.4, used as a reference: the same questions, the same scenario or the same simulated device on both
sides, then a list of the differences. `ref/` holds these checks and what the reference answered.

`ref/hostile.sh` starts a throwaway server and sends it what no honest client would: broken requests and frames, wrong passwords, and thousands of
random commands and templates each minute. It must still answer at the end.

## Where things are

- `src/`: the server. `src/main.blood` says how to run it.
- `page/`: what is added to the official interface (with its icon), and the backup script.
- `tools/build.sh`: tests, then builds for x86-64 and for a Raspberry Pi. It needs Blood 0.0.25, clang and lld.
- `tools/release.mjs`: takes the official interface (`web/`) and its texts and icons (`release/`) from a Home Assistant of the version followed. They are
  not in this repository.
- `tools/try.sh`: runs a fresh server and drives it.
- `tools/takeover.sh DIR [--trial]`: reads a house from Home Assistant into a private folder. It knows the devices listed above. A trial gives no order.
- `ref/whole.sh DIR`: runs that trial and compares every entity with the real one.
- `tools/switch.sh go|state`: gives the house to Lava. Home Assistant is stopped, not removed.
- `tools/matter.sh pair CODE | list | remove NODE`: Matter devices, on the machine where Lava runs. Lava speaks to them itself, with no other server.
  A device must already be on the network: pairing over Bluetooth is not there.
- `tools/printer.py HOUSE HOST SERIAL`: adds a Bambu Lab A1 mini to a house; it reads the access code from its standard input.
- `tools/prints.py HOUSE`: fills the book of prints with the files still on the printer's card.
- `tools/bambu.py`: refreshes who vouches for these printers and the words of their faults, `page/bambu.pem` and `page/bambu.txt`.
- `tools/makers.py`: refreshes the list of makers Matter recognises, `page/makers.txt`.
- `tools/house.env.example`: the settings of these scripts.
- `deploy/lava.service`: the service, on Home Assistant's own port.

Some messages are in French, the language of the house.

## Security

Lava speaks plain HTTP and is meant for a local network or a private one such as Tailscale. Do not open its port to the internet. The folder it runs on holds
the keys of the house: keep it readable by its user only. An independent reading of the code found several ways to stop the server with one request; they
are fixed, and `ref/hostile.sh` tries them again. That is no audit.

## Licence

[GPL-3.0-or-later](LICENSE). Lava follows the behaviour of other projects, some under the GPL: [NOTICE.md](NOTICE.md) names them.
