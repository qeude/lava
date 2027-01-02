# Install

The README starts Lava with Docker. This page has the rest.

## Without Docker

Each [release](https://github.com/qeude/lava/releases) has an archive for `amd64` and `arm64`, for Debian 12 and later, or Ubuntu 24.04 and later. Lava also needs `curl`, `openssl`, `bash` and `python3`.

```sh
tar xzf lava-*-linux-*.tar.gz && mv lava-*-linux-*/ ~/lava && cd ~/lava
./lava new house Europe/Paris 48.85 2.35
read -rsp 'Password: ' P; printf %s "$P" | ./lava user house Alice alice
```

To reach it from other machines, put `"listen": "0.0.0.0"` in `house/home.json`. [The house](house.md) has the other settings. Then run it as a service:

```sh
mkdir -p ~/.config/systemd/user && cp deploy/lava.service ~/.config/systemd/user/
systemctl --user enable --now lava && loginctl enable-linger
```

### Locked in

The service sees little of the machine: `~/lava`, where it writes to `~/lava/house` only, the system itself, which it cannot change, and the network. The rest of your home, such as your SSH keys, does not exist for it. It reaches neither Docker nor the programs that you run, and the same is true of its modules.

A module that needs something else of your home, such as Python packages in `~/.local`, gets it from `systemctl --user edit lava`:

```ini
[Service]
BindReadOnlyPaths=%h/.local
```

A module that speaks to Bluetooth without the Bluetooth service of the system needs `RestrictAddressFamilies=AF_BLUETOOTH` there too.

To check who built an archive: `gh attestation verify lava-*.tar.gz -R qeude/lava`.

## Update

```sh
docker pull ghcr.io/qeude/lava && docker rm -f lava
```

Then run the third command of the README again. The house is in the volume and stays.

## Back up

Lava can make an encrypted backup [each night](devices.md#a-backup-each-night). To copy the house by hand, stop Lava and copy the folder of the house. It holds keys: keep the copy in a safe place. With Docker:

```sh
docker stop lava
docker run --rm -v lava:/house:ro --entrypoint tar ghcr.io/qeude/lava -C /house -cz . > house.tar.gz
docker start lava
```

## From a Home Assistant that runs

This works for the devices listed in the README, and for a Home Assistant in Docker on a machine you reach by SSH. It reads the accounts, the dashboards, the automations, the history and the keys of the devices. You need a copy of this repository, built as [CONTRIBUTING.md](../CONTRIBUTING.md) says.

1. Copy `tools/house.env.example` to `tools/house.env` and fill it.
2. `tools/takeover.sh build/trial --trial` reads the house into a folder. A trial gives no order to any device.
3. `ref/whole.sh build/trial` runs the trial, and compares every entity with the real one.
4. `tools/build.sh` builds for the Raspberry Pi, then `tools/switch.sh go` stops Home Assistant and starts Lava in its place, on a 64-bit Raspberry Pi. If a step fails, Home Assistant starts again. Nothing of it is removed, and the script says how to go back.
