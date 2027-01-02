# The house

A house is one folder. With Docker it is the volume `lava`, seen as `/house` in the container. Lava reads it when it starts: restart it after a change to anything but the modules and the [automations and scripts](automations.md#after-a-change), with `docker restart lava` or `systemctl --user restart lava`.

To change a file in the volume, such as `home.json`, take it out, edit it, and put it back:

```sh
docker exec lava cat /house/home.json > home.json
docker exec -i lava sh -c 'cat > /house/home.json' < home.json && docker restart lava
```

## Files

| File | |
|---|---|
| `home.json` | the settings below |
| `modules.json`, `modules/` | [your devices](modules.md) |
| `devices.json` | [the devices and services that Lava knows by itself](devices.md) |
| `automations.yaml`, `scripts.yaml`, `blueprints/` | [automations](automations.md) |
| `state.json` | the accounts, the phones and the last states. Lava writes it: change it only when Lava is stopped |
| `home-assistant_v2.db` | the history of the last ten days, in Home Assistant's format |
| `bridge.json`, `accessories.json` | the pairing with Apple Home |
| `backups/` | the nightly backups, when they are [set up](devices.md#a-backup-each-night) |

Lava spares the disk. An account, a phone, a setting or an automation is written a second after it changes. What devices say is written within a minute in `state.json`, and about every 30 seconds in the history. All of it is written when Lava stops, so only a power cut can lose the last of it.

The folder holds keys. Keep it readable by its user only: what Lava writes there is, and `chmod -R go= DIR` does it for what was there before.

## Settings

`lava new` writes `home.json`:

```json
{
  "version": "2026.12.4",
  "time_zone": "Europe/Paris",
  "place": { "name": "Home", "latitude": 48.85, "longitude": 2.35, "elevation": 0, "radius": 100.0 },
  "listen": "127.0.0.1",
  "announce": false,
  "trial": false,
  "mute": false,
  "language": "en"
}
```

| Field | |
|---|---|
| `version` | The version of Home Assistant that the app is told. Leave it. |
| `time_zone` | A name such as `Europe/Paris`. |
| `place` | For the sun, the weather, and who is at home: `radius` is in metres. |
| `listen` | `127.0.0.1` for this machine only, `0.0.0.0` for the others too. The Docker image sets it. |
| `proxies` | The IPv4 addresses from which a proxy of yours, such as `tailscale serve`, speaks to Lava: `["192.168.1.20"]`. `127.0.0.1` is always one. See [The phone app](#the-phone-app). |
| `announce` | `true` lets the app find the house by itself, through Avahi, which must run on the machine. |
| `language` | `en` or `fr`, for the notifications and the names that Lava gives. The interface follows each person's own choice. |
| `mute` | `true` starts a copy that touches nothing: no order, no module, no notification. Use it to try a copy of a real house. |
| `trial` | Set by the trial of `tools/takeover.sh`. Leave it. |

## People

Stop Lava, add the account, and start it again. The password comes on the standard input and has at least 10 characters.

```sh
docker stop lava
read -rsp 'Password: ' P; printf %s "$P" | docker run -i --rm -v lava:/house ghcr.io/qeude/lava user Bob bob guest
docker start lava
```

With `guest`, the person is not an administrator. The same command with a user name that exists changes the password, and nothing else of the account: a guest stays a guest. It also ends every sign-in of this person, the tokens made to last included, and says how many: sign in again on each phone, and give a new token to each program. `guest` or `admin` at the end changes what the person may do.

Each person sees their own sign-ins in the interface, in their profile, under Security: when each was made, when it served last and from which address. They can end them there. A sign-in that nobody uses for 90 days ends by itself, as in Home Assistant. One that was made before Lava kept these dates is shown as made in 1970, and never ends by itself.

A guest reads every device, and does not hear the calls to services. In the editor of the dashboard, `visible` says who sees a screen: Lava does not send it to the others.

## The phone app

Install the official Home Assistant app, and give it the address of Lava, such as `http://192.168.1.20:8123`. It brings its sensors, its location and its notifications. Notifications go through the same relay as those of Home Assistant.

After five wrong passwords in a row, an address waits for a minute. Behind a proxy, everybody has the address of the proxy, so one person who guesses would keep out all the others. Lava therefore reads the address of each person in the last value of `X-Forwarded-For`, and only when the request comes from this machine at `127.0.0.1` or from an address of `proxies`. If your proxy is on another machine, or reaches Lava by another address than `127.0.0.1`, add the address it comes from to `proxies`. That proxy must add `X-Forwarded-For` itself.

The names that a phone gets in the house do not change when the phone is renamed. When two people give their phones the same name, the second gets `_2`. If two people already shared one before Lava looked at this, they keep it, since automations may use it, and the log says so at each start.

One person has thirty phones at most, and a phone 500 sensors. A phone may fire its own events, and not those by which the house says that something happened, such as `state_changed`.

Away from home, use a private network such as [Tailscale](https://tailscale.com). Do not open the port to the internet.

## Apple Home

Lava keeps the pairing that a Home Assistant already had, on port 21064, when the house was made by `tools/takeover.sh`.
