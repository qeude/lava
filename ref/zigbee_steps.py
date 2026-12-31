"""The steps that Home Assistant and Lava both go through with the simulated dongle, and how
what they did is written down: the messages sent to the devices, the states, the events.

Both are driven through the same API, so the same code runs them.
"""

import base64
import json
import os
import random
import socket
import struct
import threading
import time
import urllib.error
import urllib.request

# How often the availability of the devices is checked in the tests, in seconds.
CHECK = 2


def call(service, role, wait=0.5, **data):
    return {"do": "call", "service": service, "role": role, "data": data, "wait": wait}


def act(what, *arguments, wait=0.5, **named):
    return {"do": what, "arguments": list(arguments), "named": named, "wait": wait}


def light(wait, **data):
    return call("light.turn_on", "light", wait, **data)


def off(wait, **data):
    return call("light.turn_off", "light", wait, **data)


def colors():
    """Many colours, to compare what is computed rather than how it goes."""
    chance = random.Random(7)
    kinds = [
        lambda: {"hs_color": [chance.randint(0, 360), chance.randint(0, 100)]},
        lambda: {"rgb_color": [chance.randint(0, 255) for _ in range(3)]},
        lambda: {"xy_color": [round(chance.uniform(0.1, 0.7), 3), round(chance.uniform(0.05, 0.6), 3)]},
        lambda: {"color_temp_kelvin": chance.randint(2000, 4300)},
        lambda: {"brightness_pct": chance.randint(1, 100)},
        lambda: {"brightness_step_pct": chance.randint(-60, 60)},
        lambda: {"hs_color": [round(chance.uniform(0, 360), 2), round(chance.uniform(0, 100), 2)],
                 "brightness": chance.randint(1, 255)},
    ]
    return [light(0.3, **kinds[at % len(kinds)]()) for at in range(63)]


GROUPS = {
    # The bulb was seen a moment ago: it is asked for its state at the start.
    "light": {"steps": [
        act("start", wait=1.5),
        light(2.0),
        light(1.0, brightness=200),
        light(1.0, brightness_pct=30),
        light(1.0, color_temp_kelvin=3000),
        light(1.0, xy_color=[0.5, 0.4]),
        light(1.0, hs_color=[240, 100]),
        light(1.0, rgb_color=[255, 120, 10]),
        light(2.8, brightness=50, transition=2),
        light(1.8, brightness_step_pct=10, transition=1),
        light(1.8, brightness_step_pct=-10, transition=1),
        light(1.0, brightness_step=20),
        off(1.8, transition=1),
        light(1.0),
        off(1.8),
        call("light.toggle", "light", 2.0),
        call("light.toggle", "light", 1.8),
        light(2.0, brightness=0),
    ]},
    "light_more": {"steps": [
        act("start", wait=1.5),
        light(1.8, brightness=120, color_temp_kelvin=2500, transition=1),
        light(1.0, color_temp_kelvin=6500),
        light(1.0, color_temp_kelvin=1000),
        light(1.0, effect="colorloop"),
        light(1.0, effect="off"),
        light(1.0, effect="colorloop", transition=1),
        light(1.0, color_temp_kelvin=2700),
        light(1.0, flash="short"),
        light(1.0, flash="long"),
        light(0.3, brightness=80, transition=1),
        light(2.0, brightness=160),
        off(2.0, transition=2),
        call("light.toggle", "light", 2.0, brightness=90),
        off(1.0, flash="short"),
        off(2.0),
        off(1.0),
        light(1.0, hs_color=[30, 60], brightness=10),
        light(1.0, brightness=255),
        call("light.toggle", "light", 1.8, transition=1),
    ]},
    "colors": {"steps": [act("start", wait=1.5), light(1.5), *colors()]},
    # Answers that refuse, messages that get lost, and changes that come from elsewhere.
    "trouble": {"steps": [
        act("start", wait=1.5),
        act("fail", 6, 1, wait=0),
        light(1.8),
        act("fail", 6, 1, 0, wait=0),
        act("fail", 8, 4, wait=0),
        light(1.5, brightness=50, color_temp_kelvin=3000),
        act("fail", 8, 4, 0, wait=0),
        act("fail", 0x300, 10, wait=0),
        light(1.5, brightness=60, color_temp_kelvin=3500),
        act("fail", 0x300, 10, 0, wait=0),
        act("fail", 6, 0, wait=0),
        off(1.5),
        act("fail", 6, 0, 0, wait=0),
        act("lose", "bulb", 1, wait=0),
        light(2.0, brightness=70),
        act("lose", "bulb", 3, wait=0),
        light(2.5, brightness=90),
        act("changes", {"8:0": 33}),
        act("changes", {"6:0": 0}),
        act("changes", {"6:0": 1}),
        act("changes", {"8:0": 255}),
        act("changes", {"768:3": 20000, "768:4": 21000}),
        act("changes", {"768:7": 400}),
    ]},
    "settings": {"steps": [
        act("start", wait=1.5),
        call("number.set_value", "on_off_transition_time", value=10),
        call("number.set_value", "on_level", value=100),
        call("number.set_value", "start_up_current_level", value=77),
        call("number.set_value", "start_up_color_temperature", value=300),
        call("select.select_option", "start_up_behavior", option="On"),
        call("select.select_option", "start_up_behavior", option="PreviousValue"),
        call("select.select_option", "start_up_behavior", option="Toggle"),
        call("select.select_option", "start_up_behavior", option="Off"),
        act("fail", 8, "write", wait=0),
        call("number.set_value", "on_level", value=50),
        act("changes", {"8:17": 200}),
        call("button.press", "bulb_identify"),
        call("button.press", "remote_identify"),
        act("changes", {"1:33": 160}, "remote"),
        act("changes", {"1:32": 28}, "remote"),
        act("changes", {"1:33": 255}, "remote"),
        act("firmware", 65573, wait=1),
        act("check_in"),
    ]},
    "remote": {"steps": [
        act("start", wait=1.5),
        act("press", "on"), act("press", "off"), act("press", "left"), act("press", "right"),
        act("press", "on", long=True, wait=1.2), act("press", "off", long=True, wait=1.2),
        act("press", "left", long=True, wait=1.6), act("press", "right", long=True, wait=1.6),
        act("press", "left", long=True, late=True, wait=2.2),
        act("press", "on", wait=0.9),
        act("raw", 8, 5, "00530000", wait=0.3), act("raw", 8, 7, "0000", wait=0.3),
        act("raw", 8, 7, "", wait=0.3), act("raw", 6, 2, "", wait=0.3),
        act("raw", 8, 6, "002b0500", wait=0.3), act("raw", 5, 5, "000001", wait=0.3),
        act("raw", 5, 9, "2003", 0x117C, wait=0.3), act("raw", 6, 1, "", wait=0.3),
        act("raw", 6, 0, "", wait=0.3), act("twice", 6, 1, wait=0.3),
        act("raw", 6, 1, "", None, True, wait=0.3),
        # What a device asks of the coordinator: who takes commands, and its addresses.
        act("asks", 0x0006, "00000401010600 0000"), act("asks", 0x0006, "00000401011900 00"),
        act("asks", 0x0006, "0000040100020600 0800"),
        act("asks", 0x0001, "00000000"), act("asks", 0x0000, "030000feffbf06e40000"),
    ]},
    # A device that is out of reach, then comes back. Seen long ago at the start.
    "away": {"silence": 3, "bulb_age": 60, "remote_age": 60, "bulb_silent": True, "steps": [
        act("start", wait=1.0),
        call("light.turn_on", "light", 0.5),
        act("back", "bulb", wait=0),
        act("changes", {"6:0": 1}, wait=1.5),
        act("check_in", wait=1.5),
        act("join", "bulb", wait=2.0),
    ]},
    "moved": {"steps": [
        act("start", wait=1.5),
        act("join", "bulb", 0x2222, wait=2.5),
        act("changes", {"6:0": 1}, wait=1.5),
        act("join", "remote", 0x3333, wait=2.0),
        act("press", "on", wait=1.5),
        light(1.0, brightness=40),
        act("leave", "bulb", wait=1.0),
        act("join", "bulb", wait=2.0),
    ]},
    # The checks of ZHA with a bulb that stops answering.
    "silent": {"silence": 5, "bulb_age": 60, "remote_age": 60, "steps": [
        act("start", wait=1.0),
        act("changes", {"6:0": 0}, wait=1.5),
        act("check_in", wait=1.0),
        act("silent", "bulb", wait=17.0),
        act("back", "bulb", wait=0),
        act("changes", {"8:0": 44}, wait=1.5),
    ]},
}


class Listener:
    """The states and the events of one home, over its WebSocket."""

    def __init__(self, address, token):
        host, port = address.split(":")
        self.socket = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall(
            f"GET /api/websocket HTTP/1.1\r\nHost: {address}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n".encode())
        self.file = self.socket.makefile("rb")
        while self.file.readline().strip():
            pass
        self.events, self.numbers = [], 0
        self.receive()
        self.send({"type": "auth", "access_token": token})
        assert self.receive()["type"] == "auth_ok"
        for kind in ("state_changed", "zha_event"):
            self.numbers += 1
            self.send({"id": self.numbers, "type": "subscribe_events", "event_type": kind})
            while (answer := self.receive())["type"] != "result":
                self.events.append(answer["event"])
            assert answer["success"]
        threading.Thread(target=self.listen, daemon=True).start()

    def send(self, message):
        data = json.dumps(message).encode()
        head = bytes([0x81, 0x80 | len(data)]) if len(data) < 126 else (
            b"\x81\xfe" + struct.pack(">H", len(data)))
        self.socket.sendall(head + b"\0\0\0\0" + data)

    def receive(self):
        while True:
            first, size = self.file.read(2)
            size &= 0x7F
            if size == 126:
                size = struct.unpack(">H", self.file.read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self.file.read(8))[0]
            data = self.file.read(size)
            if first & 0x0F == 1:
                return json.loads(data)

    def listen(self):
        try:
            while True:
                message = self.receive()
                for one in message if isinstance(message, list) else [message]:
                    if one.get("type") == "event":
                        self.events.append(one["event"])
        except (OSError, ValueError, TypeError):
            pass


class Home:
    def __init__(self, address, token, names):
        self.address, self.token, self.names = address, token, names
        self.roles = {entity: role for role, entity in names.items()}
        self.listener = Listener(address, token)

    def ask(self, path, body=None):
        request = urllib.request.Request(
            f"http://{self.address}{path}", None if body is None else json.dumps(body).encode(),
            {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=40) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            return {"error": error.code}

    def states(self):
        return {self.roles[s["entity_id"]]: tidy(s) for s in self.ask("/api/states")
                if s["entity_id"] in self.roles}

    def changes(self, since):
        """The states and the events that came since an index, without what differs by nature."""
        states, fired = {}, []
        for event in self.listener.events[since:]:
            data = event["data"]
            if event["event_type"] == "zha_event":
                # Each home has its own identifiers of devices.
                assert data["device_id"], data
                data = {k: v for k, v in data.items() if k != "device_id"}
                fired.append(data)
            elif data["entity_id"] in self.roles and data["new_state"]:
                role, state = self.roles[data["entity_id"]], tidy(data["new_state"])
                if not states.get(role) or states[role][-1] != state:
                    states.setdefault(role, []).append(state)
        return states, fired


def tidy(state):
    attributes = {k: v for k, v in state["attributes"].items()
                  if k not in ("friendly_name", "restored", "entity_picture", "icon")}
    value = state["state"]
    if state["entity_id"].split(".")[0] in ("button", "event") and value[:2] == "20":
        value = "a time"
    return {"state": value, "attributes": attributes}


def plain(message):
    """A message without its sequence numbers."""
    data = message["data"]
    if message["endpoint"] == 0:
        data = "--" + data[2:]
    else:
        at = 6 if int(data[:2], 16) & 4 else 2
        data = data[:at] + "--" + data[at + 2 :]
    return {k: message[k] for k in ("kind", "to", "profile", "cluster", "from", "endpoint",
                                    "options")} | {"data": data}


def perform(simulator, step):
    bulb, remote = simulator.bulb, simulator.remote
    what, a, named = step["do"], step["arguments"], step["named"]

    def changes():
        device = simulator.device(a[1]) if len(a) > 1 else bulb
        clusters = {}
        for place, value in a[0].items():
            cluster, attribute = map(int, place.split(":"))
            device.put(cluster, attribute, value)
            clusters.setdefault(cluster, []).append(attribute)
        for cluster, attributes in clusters.items():
            device.report(cluster, *attributes)

    def fail():
        bulb.failing[a[0], a[1]] = a[2] if len(a) > 2 else 0x87

    def lose():
        simulator.device(a[0]).unreliable = a[1]

    def raw():
        remote.command(a[0], a[1], bytes.fromhex(a[2]), a[3] if len(a) > 3 else None,
                       quiet=len(a) > 4)

    def twice():
        for _ in range(2):
            remote.zcl(a[0], a[1], server=False, tsn=0x99)

    def asks():
        remote.say(a[0], bytes([remote.next_sequence()]) + bytes.fromhex(a[1]), endpoint=0,
                   profile=0)

    jobs = {
        "asks": asks, "start": lambda: None, "changes": changes, "fail": fail, "lose": lose, "raw": raw,
        "twice": twice, "press": lambda: remote.press(*a, **named), "check_in": remote.check_in,
        "firmware": lambda: remote.ask_firmware(*a),
    }
    simulator.do(jobs.get(what) or (lambda: getattr(simulator, what)(*a, **named)))


def run(name, simulator, address, token, names, take=None):
    home = Home(address, token, names)
    time.sleep(GROUPS[name].get("settle", 0))
    results, sent, heard = [], 0, 0
    for step in GROUPS[name]["steps"][:take]:
        if step["do"] == "call":
            domain, service = step["service"].split(".")
            data = step["data"] | {"entity_id": names[step["role"]]}
            home.ask(f"/api/services/{domain}/{service}", data)
        else:
            perform(simulator, step)
        time.sleep(step["wait"])
        until, told = len(simulator.sent), len(home.listener.events)
        states, fired = home.changes(heard)
        results.append({
            "step": {k: v for k, v in step.items() if k != "wait"},
            "messages": [plain(m) for m in simulator.sent[sent:until] if m["to"]],
            "changes": states, "events": fired, "states": home.states(),
        })
        sent, heard = until, told
    return {"steps": results, "forbidden": simulator.forbidden,
            "commands": [{"name": n, "arguments": {k: str(v) for k, v in a.items()}}
                         for _, n, a in simulator.asked if not n.startswith("send")][:200]}
