# Contributing

Thank you. For a device, start with a [module](docs/modules.md): it needs no change here. For a large change, open an [issue](https://github.com/qeude/lava/issues) first, so that nobody works for nothing.

## Build

You need Linux, [Blood](https://blood-lang.org) 0.0.30, clang, lld and git. Then, for the program:

```sh
blood pkg fetch && blood build --opt s -o build/lava
```

For the official interface you need Docker and Node 24. This makes `web/` and `release/`, which git ignores:

```sh
tools/interface.sh
```

Then run it: `build/lava new data`, `build/lava user data Me me`, `build/lava serve data web release`. Without any of these tools, `docker build --target files -o build .` makes the program.

## Check

| Command | What it checks |
|---|---|
| `blood check && blood test` | types, and the unit tests |
| `python3 ref/modules_test.py` | modules, on a fresh server |
| `python3 ref/replay_test.py` | `lava replay`, on a history that is made up |
| `python3 ref/kit_test.py` | the kit of the modules in Blood, `lava module`, and modules added and removed while Lava runs |
| `python3 ref/net_test.py` | the sign-in, the Apple bridge, the covers and the connections against somebody of the network, on a fresh server |
| `python3 ref/accounts_test.py` | what one account may do to the others, and to Lava, on a fresh server |
| `python3 ref/backup_test.py` | what a backup holds, how it opens, and one that somebody changed |
| `ref/hostile.sh` | what no honest client would send; needs the interface |
| `docker build --target test .` | all but `ref/hostile.sh`, as GitHub does |

The other scripts of `ref/` compare Lava with a Home Assistant or a simulated device. Each says at its top what it needs. Some stop every `lava` that runs on the machine.

## Where things are

- `src/`: the server. `main.blood` starts everything, `home.blood` is the house, `socket.blood` and `rest.blood` answer the clients, `hands.blood` links the devices, `modules.blood` runs the modules, and `trial.blood` is `lava module`.
- `page/`: what is added to the official interface, the backup script, and lists that come from elsewhere.
- `ref/`: the checks, and what Home Assistant answered.
- `tools/`: to build, to take over a Home Assistant, and to refresh the lists.
- `docs/`: what people read to use it. A change to what they see goes there too.
- `kit/`: what modules in Blood are made with. `tools/module.py` copies it into each.
- `examples/`: modules to copy. `deploy/`: the service, and the start of the Docker image.

A device in `src/` has a structure read from `devices.json` and a thread started in `main.blood`. It takes each `Order` that is for it and gives a `Report` of what changed. `fans.blood` is a short one.

## Pull requests

- One subject each. The title says what changes for the person who uses Lava: it becomes a line of the release notes. A new feature gets the label `enhancement`.
- A fix comes with a check that failed before.
- Messages that people read exist in English and French: `h.says("English", "Français")`.
- Nothing of a real house: no address, key, serial number, name or title. Make them up.
- Code that follows another project goes with a line in [NOTICE.md](NOTICE.md). Its licence must go with the GPL.

Your contribution is under the licence of the project, GPL-3.0-or-later.

## Publish a version

Each night, if something that people install has changed on `main` and its checks passed, a version is published. Documentation, tests and workflows alone do not make one. The number goes up by a patch, or by a minor when a pull request has the label `enhancement`.

For the maintainer: `gh workflow run release` does it at once, and `-f bump=major` is for a change that breaks something.
