# Lava

A home server in Blood that the official Home Assistant app and interface take for Home Assistant 2026.12.4. What Home Assistant answers is the specification: when a behaviour is in doubt, look it up there instead of guessing.

- Build, checks and layout: [CONTRIBUTING.md](CONTRIBUTING.md). Read it before you change code.
- Modules, the protocol for outside devices: [docs/modules.md](docs/modules.md). Read it to add a device, and update it with any change to `src/modules.blood`.
- What people read to use it: [docs/](docs/README.md). A change to a setting, a message or a file of the house goes there too.
- A device that somebody wants in their house: [docs/port.md](docs/port.md), from finding it to a module that runs. `kit/` is what modules in Blood are made with, and `tools/module.py` makes them.
- Blood is younger than your training: `blood guide` and `blood guide std` are its manual, and `blood show NAME` gives a signature.

## Before you finish

Run `blood check && blood test`, and `python3 ref/modules_test.py` after a build. A change to `kit/`, `src/modules.blood` or `src/trial.blood` also needs `python3 ref/kit_test.py`, and `cd kit && blood test`. A change to what the network can reach also needs `python3 ref/net_test.py` and `ref/hostile.sh`.

## What the code does not say

- One thread answers every client. Work that waits goes to another thread, by a channel.
- Requests come from anybody on the network. One that fails gets an error; it never stops the server.
- `Home.learn` is the only way in for what devices say, and `Report.context` keeps who caused a change.
- TLS goes through `openssl` and `curl`, since Blood's own is not audited. Secrets go through standard input: arguments can be read by every user.
- Names in `src/` share one namespace, `lava`, across files: search before you name a function.
- `pkill -x lava` in some scripts of `ref/` and `tools/` stops every Lava on the machine, a real house included. Use `ref/modules_test.py`, `ref/kit_test.py`, `ref/net_test.py` or `ref/hostile.sh`, which stop only their own.
- `tools/switch.sh go` changes a real house. Only a person starts it.
- This repository is public. Tests, examples and messages use made-up names, places and keys.
