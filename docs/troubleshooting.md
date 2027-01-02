# When something is wrong

Look at the log first: `docker logs lava`, or `journalctl --user -u lava`.

| What you see | What to do |
|---|---|
| Another machine does not reach Lava | Without Docker, put `"listen": "0.0.0.0"` in `home.json`. Then look at the firewall of the machine |
| `can't start: home.json, state.json or the port` | One of the two is not valid JSON, or something else has the port 8123, such as a Home Assistant. `python3 -m json.tool home.json` says where a mistake is |
| The service stops at once, with `226/NAMESPACE` or `217/USER` | The system does not let your programs make namespaces, which [lock Lava in](install.md#locked-in). `sysctl kernel.apparmor_restrict_unprivileged_userns` says so on Ubuntu when it is 1. Allow them, or take the lines from `PrivateUsers` to `InaccessiblePaths` out of `lava.service` |
| `a password needs 10 characters` | Choose a longer one |
| The right password is refused | After five wrong ones, wait for a minute. If this happens to everybody behind a proxy, give Lava [the address of the proxy](house.md#the-phone-app) |
| A cover of Sonos does not appear | Lava takes covers from the speaker and from the internet only, not from a music server at a private address |
| I lost my password | Stop Lava and run `lava user` again with the same user name. You keep your role, and sign in again [everywhere](house.md#people) |
| `two people have a phone called ...` | Each gets the notifications of the other. Stop Lava, take one of the two out of `phones` in `state.json`, start Lava, and sign in again on that phone |
| `... and their phones write too much` | The history of a guest or a phone has a limit: 16 MB at once, then 2 MB an hour. Turn off the sensors of the phone that change all the time |
| `it may not fire the event ...` | A phone fires its own events only. Give yours another name |
| The house is empty | That is how it starts. [Add a device](port.md) |
| An entity is `unavailable` | Its device has not answered, or its module stopped: [`lava module HOUSE list`](modules.md#the-modules-of-a-house) says which |
| `The device did not carry out the last order, or did not confirm it` | Look for the name of the entity in the log: it says what the device answered, or that nothing came for 30 seconds. The device may have done it all the same |
| `module X: can't run ...` | The program is not there. The Docker image has Python 3, `curl` and `openssl`, and for more you make an image `FROM ghcr.io/qeude/lava` |
| `module X stopped, and starts again` | `lava module HOUSE check X` runs it and says what is wrong |
| An automation does not appear | It has something that Lava does not know. The log and the notifications of the interface [say what](automations.md#what-is-not) |
| `Too many templates at once` | The templates of one account ask for more than its share of the machine. Wait a moment; if it comes back, look for a card that reads every state of the house again and again |
| `Too many names followed at once` | One connection follows the same entities again and again. Close what does not stop what it follows, often a card or a program |
| `Template rendered too long` | One template does too much. Name the entities it needs instead of going through them all |
| A change in a file does nothing | Lava reads its files when it starts, except `modules.json`: restart it. For automations and scripts, [reload them](automations.md#after-a-change) |
| `mute, not done` | `mute` is `true` in `home.json` |
| The app does not find the house by itself | Type its address, or set [`announce`](house.md#settings) |
| A Matter device does not pair | It must be on the same network and ready to pair, and Lava started with `--network host` |

Something else? Ask in the [discussions](https://github.com/qeude/lava/discussions), with the version and the lines of the log. Do not paste `home.json`, `devices.json` or `state.json`: they say where you live and hold keys.
