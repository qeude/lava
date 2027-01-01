#!/usr/bin/env python3
"""A module for Lava, to copy and change: a pretend desk with a lamp, a thermometer and a button. docs/modules.md explains it."""
import json, random, sys, threading, time


def say(**message):
    print(json.dumps(message), flush=True)


settings = json.loads(sys.stdin.readline())["settings"] or {}
name = settings.get("name", "Desk")
lamp = {"state": "off", "brightness": 255}


def show_lamp():
    # Here a real module asks its device how it is.
    on = lamp["state"] == "on"
    say(entity="light.desk", name=f"{name} lamp", state=lamp["state"], attributes={
        "supported_color_modes": ["brightness"],
        "color_mode": "brightness" if on else None,
        "brightness": lamp["brightness"] if on else None,
    })


def measure():
    while True:
        say(entity="sensor.desk_temperature", name=f"{name} temperature", state=round(random.uniform(19, 22), 1), attributes={
            "device_class": "temperature", "state_class": "measurement", "unit_of_measurement": "°C"})
        time.sleep(settings.get("every", 30))


show_lamp()
say(entity="button.desk_hello", name=f"{name} hello", state=None)
threading.Thread(target=measure, daemon=True).start()

# One order per line, until Lava stops.
for line in sys.stdin:
    order = json.loads(line)
    data = order["data"] or {}
    if order["entity"] == "light.desk":
        # Here a real module talks to its device, then says what became of it.
        lamp["state"] = "on" if order["service"] == "turn_on" else "off"
        if "brightness_pct" in data:
            lamp["brightness"] = round(data["brightness_pct"] * 2.55)
        lamp["brightness"] = data.get("brightness", lamp["brightness"])
        show_lamp()
    elif order["entity"] == "button.desk_hello":
        say(event="desk_hello", data={"from": name})
        say(notice="hello", title=name, message="Hello from a module.")
