# How it works

```mermaid
flowchart LR
    app[Phone app and browser] -- HTTP and WebSocket --> main
    apple[Apple Home] --> main
    subgraph lava[Lava]
        main[One thread<br>clients, states, automations]
        main -- orders --> drivers[One thread for each<br>kind of device]
        drivers -- reports --> main
        main --> book[History]
    end
    drivers --> devices[Devices]
    drivers <-- lines of JSON --> modules[Your modules]
```

## One thread answers everybody

One thread holds the house: the states, the people, the automations and the connections. It never waits for a device or a disk. Each kind of device has a thread of its own, and so do the history and the notifications. They talk by channels.

So a device that does not answer slows nobody, and no two threads change the house at once.

## An order, from end to end

1. You press a lamp in the app, which sends `light.turn_on` on its WebSocket.
2. The main thread checks who you are and what you may do. It sends an order to the thread of this device, with a context that says who asked.
3. That thread talks to the device, then reports what became of it.
4. The main thread changes the state, and tells the clients that watch it.
5. The automations that wait for this change start. The history writes it down.

The state changes when the device has answered, and not when you press. An entity is `unavailable` until its device has spoken.

When the device says that it could not do it, a notification of the interface names it, and the log says why. So does an order to turn on or off a light, a switch, a fan, a humidifier or a siren that nothing has confirmed after 30 seconds. The notification leaves when an order to this device succeeds.

## Modules

A module is a process of its own, which exchanges lines of JSON with Lava. If it stops, its entities become unavailable, and Lava starts it again. A module that is added, changed or taken out needs no restart. [Modules](modules.md) has the whole protocol.

## Why the app believes it

The app and the interface speak to Home Assistant by a protocol, with the same names, the same answers and the same mistakes. Lava gives those of version 2026.12.4. The interface itself is the official one, built from its sources with small additions: the files that the browser gets are those of Home Assistant.

[PARITY.md](../PARITY.md) says how this was compared, and what is left out.

## What protects what

| What | How |
|---|---|
| Passwords | kept as a slow hash only |
| Sign-in | a minute of rest after 5 wrong passwords from one address, or 10 for one name. Addresses that never signed in share 30 checks each minute. An address that signed in to an account is held up only by its own mistakes. One account signs in 10 times a minute at most |
| Places | 256 connections, 64 for one address and 192 for a proxy. When all are taken, the address that holds the most without having signed in loses its quietest one. One account keeps 40 open connections of the interface or the app, and 20 tokens for each sign-in: the oldest go |
| Covers of a Sonos speaker | fetched from the speaker or from the internet, never from another address of the house, and kept only if they are JPEG, PNG, GIF or WebP |
| Keys of the devices | in the folder of the house, never in the log, and given to other programs on their standard input |
| Secure connections to the outside | made by `openssl` and `curl`, since Blood's own code for this has not been audited |
| The time of the one thread | a template stops after about a tenth of a second of work, and the templates of one account share an allowance that fills again with time. A question names at most a thousand entities more than the house has. What one account asks is answered for a twentieth of a second at a time, with the others in between, and for a quarter of the time in the long run: its questions are never refused for that, they wait |
| What an account or a phone writes | limited: the history (without what an event above 32 KB or attributes above 16 KB hold, as in Home Assistant), the phones and sensors, the notifications, and the log, where each message is one line |
| The name of an entity | small letters, digits and `_` on each side of one dot, so that it is never a path |
| What the network sends | read with limits. A request that fails gets an error, and does not stop the server. `ref/hostile.sh` and `ref/net_test.py` try it on each change |

Lava speaks plain HTTP. Somebody who listens to your network can read what you send: use a network you trust, or a private one such as Tailscale. A module runs as the same user as Lava and can read the whole house: install only those you trust.
