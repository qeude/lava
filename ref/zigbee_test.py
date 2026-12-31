"""Compares Lava with Home Assistant's own ZHA, both driving the same simulated dongle.

python ref/zigbee_test.py [GROUP or CHECK ...]     (needs bellows and zigpy; about 35 seconds)

Each group of ref/zigbee_steps.py runs on a Lava of its own, and what it sent, showed and
fired is held against ref/zigbee_zha.json, which ref/zigbee_record.py wrote with the real ZHA.
The checks at the end are for Lava alone: a damaged line, a dongle that is pulled out or that
holds no network, and other versions of its program.
"""

import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request

import zigbee_steps as steps
from bellows.types import EmberDeviceUpdate, EmberJoinDecision
from zigpy.types import EUI64

from zigbee_sim import BULB, COMMANDS, REMOTE, Remote, Simulator

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), "build", "zigbee_test")
PROGRAM = os.path.join(os.path.dirname(HERE), "build", "lava")
PASSWORD = "a long password"
BULB_NWK, REMOTE_NWK = 0x0B37, 0x1847

EVENTS = {"device_class": "button",
          "event_types": ["press_end", "long_press_start", "long_press_end"]}
FIRMWARE = {"device_class": "firmware", "supported_features": 23}


def number(least, most):
    return {"min": least, "max": most, "step": 1.0, "mode": "auto"}


# role -> (entity, what never changes in it)
BULB_ROLES = {
    "light": ("light.bulb", {
        "effect_list": ["off", "colorloop"], "min_color_temp_kelvin": 2202,
        "max_color_temp_kelvin": 4000, "supported_color_modes": ["color_temp", "xy"],
        "supported_features": 44}),
    "on_off_transition_time": ("number.bulb_transition", number(0, 65535)),
    "on_level": ("number.bulb_on_level", number(0, 255)),
    "start_up_current_level": ("number.bulb_start_level", number(0, 255)),
    "start_up_color_temperature": ("number.bulb_start_warmth", number(250, 454)),
    "start_up_behavior": ("select.bulb_start", {
        "options": ["Off", "On", "Toggle", "PreviousValue"]}),
    "identify": ("button.bulb_identify", {"device_class": "identify"}),
    "firmware": ("update.bulb_firmware", FIRMWARE),
}
REMOTE_ROLES = {
    "identify": ("button.remote_identify", {"device_class": "identify"}),
    "battery": ("sensor.remote_battery", {
        "device_class": "battery", "state_class": "measurement", "unit_of_measurement": "%"}),
    "firmware": ("update.remote_firmware", FIRMWARE),
    "button_on": ("event.remote_on", EVENTS), "button_off": ("event.remote_off", EVENTS),
    "button_left": ("event.remote_left", EVENTS), "button_right": ("event.remote_right", EVENTS),
}
# What the database of ZHA holds of both devices in the recording.
BULB_KNOWN = {
    "6:0": 0, "6:16387": 255, "8:0": 135, "8:16": 5, "8:17": 255, "8:16384": 135, "768:3": 38731,
    "768:4": 25755, "768:7": 285, "768:8": 2, "768:16385": 2, "768:16386": 0, "768:16400": 285,
    "25:2": 16777272,
}
REMOTE_KNOWN = {"1:32": 25, "1:33": 90, "1:49": 4, "1:51": 2, "6:0": 0, "25:2": 65572}


def names():
    """The entities by the names that the recording gives to their roles."""
    found = {(f"bulb_{r}" if r in ("identify", "firmware") else r): e
             for r, (e, _) in BULB_ROLES.items()}
    return found | {(f"remote_{r}" if r in ("identify", "firmware") else r): e
                    for r, (e, _) in REMOTE_ROLES.items()}


class Lava:
    """A Lava on a data folder of its own."""

    def __init__(self, name, port, link, group):
        self.name, self.port, self.address = name, port, f"127.0.0.1:{port}"
        self.folder = os.path.join(WORK, name)
        now = int(time.time())
        placed = [{"entity": e, "name": e, "platform": "zha", "device": device,
                   "attrs": json.dumps(fixed)}
                  for device, roles in (("bulb", BULB_ROLES), ("remote", REMOTE_ROLES))
                  for e, fixed in roles.values()]

        def thing(ieee, device, nwk, age, build, known, roles):
            return {"ieee": str(ieee), "id": device, "nwk": nwk, "seen": now - age, "build": build,
                    "known": known, "entities": {r: e for r, (e, _) in roles.items()}}

        silence = group.get("silence")
        gear = {"names": {}, "placed": placed, "zigbee": {
            "port": link, "check": steps.CHECK,
            "bulb": thing(BULB, "bulb", BULB_NWK, group.get("bulb_age", 5), "", BULB_KNOWN,
                          BULB_ROLES),
            "remote": thing(REMOTE, "remote", REMOTE_NWK, group.get("remote_age", 5), "1.0.024",
                            REMOTE_KNOWN, REMOTE_ROLES),
        } | ({"mains_silence": silence, "battery_silence": silence} if silence else {})}
        self.write("devices.json", gear)
        self.write("home.json", {
            "version": "2026.12.4", "time_zone": "Europe/Paris", "place": {
                "name": "Test", "latitude": 48.0, "longitude": 2.0, "elevation": 0,
                "radius": 100.0}})
        if group.get("blueprint"):
            self.automate()
        subprocess.run([PROGRAM, "user", self.folder, "Test", "test"], input=PASSWORD.encode(),
                       check=True)
        self.start()

    def automate(self):
        """The automation of the house: the community blueprint, for this remote and this bulb."""
        folder = os.path.join(self.folder, "blueprints", "automation")
        os.makedirs(folder)
        shutil.copy(os.path.join(HERE, "zigbee_blueprint.yaml"), folder)
        # JSON is YAML too.
        self.write("automations.yaml", [{
            "id": "1", "alias": "Remote", "description": "", "use_blueprint": {
                "path": "zigbee_blueprint.yaml", "input": {
                    "switch": {"entity_id": "switch.none"}, "remote": "remote",
                    "force_brightness": False, "brightness": 50,
                    "light": {"device_id": "bulb"}}}}])

    def start(self):
        self.log = open(os.path.join(self.folder, "log"), "a")
        self.process = subprocess.Popen(
            [PROGRAM, "serve", self.folder, os.path.join(os.path.dirname(HERE), "page"),
             os.path.join(os.path.dirname(HERE), "release"), str(self.port)],
            stdout=self.log, stderr=self.log)
        self.token = self.login()

    def write(self, name, value):
        with open(os.path.join(self.folder, name), "w") as file:
            json.dump(value, file)

    def post(self, path, body, kind="application/json"):
        request = urllib.request.Request(f"http://{self.address}{path}", body.encode(),
                                         {"Content-Type": kind})
        with urllib.request.urlopen(request, timeout=10) as answer:
            return json.load(answer)

    def login(self):
        client = f"http://{self.address}/"
        for _ in range(100):
            try:
                flow = self.post("/auth/login_flow", json.dumps({
                    "client_id": client, "redirect_uri": client,
                    "handler": ["homeassistant", None]}))
                break
            except OSError:
                time.sleep(0.05)
        done = self.post(f"/auth/login_flow/{flow['flow_id']}", json.dumps({
            "client_id": client, "username": "test", "password": PASSWORD}))
        return self.post("/auth/token", urllib.parse.urlencode({
            "grant_type": "authorization_code", "code": done["result"], "client_id": client}),
            "application/x-www-form-urlencoded")["access_token"]

    def stop(self):
        """True when it stopped in time and without a fault (Lava then returns 1)."""
        self.process.send_signal(signal.SIGTERM)
        try:
            return self.process.wait(8) == 1
        except subprocess.TimeoutExpired:
            self.process.kill()
            return False
        finally:
            self.log.close()


def together(name, port, group, job, **simulated):
    """Runs a job with a simulator and a Lava, and says what went wrong."""
    folder = os.path.join(WORK, name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    link = os.path.join(folder, "dongle")
    simulator = Simulator(link, **simulated)
    simulator.bulb.reachable = not group.get("bulb_silent")
    simulator.start()
    lava, wrong = None, []
    try:
        lava = Lava(name, port, link, group)
        wrong = job(simulator, lava)
    except Exception:
        wrong = [traceback.format_exc()]
    if lava is not None:
        if lava.process.poll() is not None:
            wrong.append(f"Lava stopped by itself: {lava.process.returncode}")
        if not lava.stop():
            wrong.append("Lava did not stop well")
    simulator.stop()
    if simulator.forbidden:
        wrong.append(f"forbidden commands: {simulator.forbidden}")
    return wrong


def short(message):
    return (f"{message['kind'][0]} {message['to']:04x} p{message['profile']:04x} "
            f"c{message['cluster']:04x} {message['from']}>{message['endpoint']} "
            f"o{message['options']:04x} {message['data']}")


def ping(message):
    return message["cluster"] == 0 and message["data"] == "00--000400"


def compare(name, ours, theirs):
    """The differences between the steps of Lava and those of ZHA.

    Where devices may only be silent for a few seconds, both ping them, at moments that differ
    from one run to the next. There, how many pings each step has does not count: only that the
    bulb that went silent got some, sent in the same ways.
    """
    chance = "silence" in steps.GROUPS.get(name, {})
    wrong = []
    for at, (mine, real) in enumerate(zip(ours["steps"], theirs["steps"], strict=True)):
        step = mine["step"]
        title = f"{name} {at} {step['do']} {step.get('service', '')} " + json.dumps(
            step.get("data", step.get("arguments")))
        sent, wanted = [[short(m) for m in side["messages"] if not (chance and ping(m))]
                        for side in (mine, real)]
        if step["do"] == "silent":
            pings = [{short(m) for m in side["messages"] if ping(m) and m["to"] == BULB_NWK}
                     for side in (mine, real)]
            if not pings[0] or pings[0] != pings[1]:
                wrong.append(f"{title}\n    pinged {pings[0]}\n    wanted {pings[1]}")
        if step["do"] in UNORDERED:
            sent, wanted = sorted(sent), sorted(wanted)
        if sent != wanted:
            wrong.append(f"{title}\n    sent   {sent}\n    wanted {wanted}")
        if at and mine["events"] != real["events"]:
            wrong.append(f"{title}\n    fired  {mine['events']}\n    wanted {real['events']}")
        for role in sorted(real["states"]):
            pairs = [("is", [mine["states"].get(role)], [real["states"][role]])]
            if at:
                pairs.append(("went", mine["changes"].get(role, []),
                              real["changes"].get(role, [])))
            for word, a, b in pairs:
                if a != b:
                    wrong.append(f"{title}\n    {role} {word}\n" + differences(a, b))
    return wrong


def differences(ours, theirs):
    lines = []
    for at in range(max(len(ours), len(theirs))):
        a = ours[at] if at < len(ours) else None
        b = theirs[at] if at < len(theirs) else None
        if a is None or b is None:
            lines.append(f"      {'missing' if a is None else 'too many'}: {json.dumps(a or b)}")
            continue
        flat = [{"state": s["state"]} | s["attributes"] for s in (a, b)]
        for key in sorted(flat[0].keys() | flat[1].keys()):
            x, y = (f.get(key, "nothing") for f in flat)
            if x != y:
                lines.append(f"      {at} {key}: {x!r}, wanted {y!r}")
    return "\n".join(lines)


# Steps after which several things go on at once, so the order of their messages is chance.
UNORDERED = ("start", "join", "back", "changes", "check_in", "silent")


def group(name, port, recorded, take=None, version=13):
    """One group, or its first steps, with a dongle that runs a version of EZSP."""
    label = name if version == 13 else f"{name}_{version}"
    real = {"steps": recorded[name]["steps"][:take]}

    def job(simulator, lava):
        done = steps.run(name, simulator, lava.address, lava.token, names(), take)
        with open(os.path.join(lava.folder, "done.json"), "w") as file:
            json.dump({name: done}, file, indent=1)
        return compare(name, done, real)

    return together(label, port, steps.GROUPS[name], job, version=version)


# What only Lava goes through


def until(true, patience=10.0):
    """Waits for something, and says whether it came."""
    end = time.monotonic() + patience
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.05)
    return False


class Checks:
    """Keeps the names of the checks that failed."""

    def __init__(self, lava):
        self.wrong, self.home = [], steps.Home(lava.address, lava.token, names())
        self.lava = lava

    def __call__(self, name, good):
        if not good:
            self.wrong.append(f"not so: {name}")

    def light(self):
        return self.home.states()["light"]

    def turn(self, service, **data):
        return self.home.ask(f"/api/services/light/{service}", data | {"entity_id": "light.bulb"})

    def away(self):
        return all(s["state"] == "unavailable" for s in self.home.states().values())

    def effort(self):
        """The processor time spent so far, in seconds."""
        with open(f"/proc/{self.lava.process.pid}/stat") as file:
            fields = file.read().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def line(simulator, lava):
    """Damaged frames, then a dongle that is pulled out and put back."""
    check = Checks(lava)
    check("the light answers", until(lambda: check.light()["state"] == "off"))
    simulator.do(lambda: simulator.corrupt(3))
    check.turn("turn_on", brightness=120)
    check("an order passes a damaged line",
          until(lambda: check.light()["attributes"].get("brightness") == 120 and
                simulator.bulb.value(8, 0) == 120))
    check("damaged frames were refused", simulator.line["naks"] > 0)
    levels = [m for m in simulator.sent if m["cluster"] == 8 and m["data"].startswith("01")]
    check("the order was sent once", len(levels) == 1)
    simulator.do(simulator.unplug)
    check("everything is unavailable without the dongle", until(check.away, 3))
    before, sent = check.effort(), len(simulator.sent)
    check.turn("turn_on")
    time.sleep(2)
    check(f"waiting costs little ({check.effort() - before:.2f} s)",
          check.effort() - before < 0.2)
    check("nothing is said meanwhile", len(simulator.sent) == sent)
    simulator.do(simulator.plug)
    check("the light is back", until(lambda: check.light()["state"] == "on", 15))
    check.turn("turn_off")
    check("and obeys", until(lambda: simulator.bulb.value(6, 0) == 0))
    return check.wrong


def again(simulator, lava):
    """Lava stops and starts: what it knew is still there, and the bulb is asked."""
    check = Checks(lava)
    check("the light answers", until(lambda: check.light()["state"] == "off"))
    check.turn("turn_on", brightness=77)
    simulator.do(lambda: simulator.remote.press("left"))
    time.sleep(1.5)
    before = check.home.states()
    check("it stops well", lava.stop())
    simulator.do(lambda: simulator.bulb.put(8, 0, 99))
    lava.start()
    check = Checks(lava)
    check("the bulb is asked again",
          until(lambda: check.light()["attributes"].get("brightness") == 99))
    after = check.home.states()
    before["light"]["attributes"]["brightness"] = 99
    for role in before:
        check(f"{role} is as before: {after[role]}, was {before[role]}",
              after[role] == before[role])
    return check.wrong


def blueprint(simulator, lava):
    """The buttons of the remote drive the bulb through the blueprint."""
    check, bulb = Checks(lava), simulator.bulb
    check("the light answers", until(lambda: check.light()["state"] == "off"))

    def press(*what, **how):
        simulator.do(lambda: simulator.remote.press(*what, **how))

    press("on")
    check("on", until(lambda: bulb.value(6, 0) == 1 and check.light()["state"] == "on", 3))
    time.sleep(1)
    before = bulb.value(8, 0)
    press("on", long=True, held=2.0)
    check("a long press brightens", until(lambda: bulb.value(8, 0) > before + 60, 8))
    # Letting go starts the automation over, which ends the steps.
    time.sleep(1.5)
    check("and stops when let go", bulb.value(8, 0) < 254)
    press("off")
    check("off", until(lambda: bulb.value(6, 0) == 0 and check.light()["state"] == "off", 3))
    time.sleep(2)
    check("and it stays off", bulb.value(6, 0) == 0)
    return check.wrong


def mute(simulator, lava):
    """A dongle that no longer answers at all, then does."""
    check = Checks(lava)
    check("the light answers", until(lambda: check.light()["state"] == "off"))
    simulator.mute = True
    check.turn("turn_on")
    check("a mute dongle is found out", until(check.away, 20))
    simulator.mute = False
    check("the light is back", until(lambda: check.light()["state"] in ("on", "off"), 20))
    return check.wrong


def stranger(simulator, lava):
    """A device that nobody knows is left alone."""
    check = Checks(lava)
    check("the light answers", until(lambda: check.light()["state"] == "off"))
    other = Remote(simulator)
    other.ieee, other.nwk = EUI64.convert("00:11:22:33:44:55:66:77"), 0x4444
    before = check.home.ask("/api/states")

    def arrive():
        simulator.devices.append(other)
        simulator.callback(
            "trustCenterJoinHandler", newNodeId=other.nwk, newNodeEui64=other.ieee,
            status=EmberDeviceUpdate.STANDARD_SECURITY_UNSECURED_JOIN,
            policyDecision=EmberJoinDecision.USE_PRECONFIGURED_KEY, parentOfNewNodeId=0)
        other.announce()
        other.press("on")
        other.press("left")

    simulator.do(arrive)
    time.sleep(3)
    check("nothing is sent to it", not [m for m in simulator.sent if m["to"] == other.nwk])
    check("no event comes of it", not [e for e in check.home.listener.events
                                       if e["event_type"] == "zha_event"])
    check("no entity is added", len(check.home.ask("/api/states")) == len(before))
    permits = [m["data"] for m in simulator.sent if m["cluster"] == 0x36]
    check("the network stays closed", permits and all(p[2:4] == "00" for p in permits))
    return check.wrong


def no_network(simulator, lava):
    """A dongle without a network: said once, and left as it is."""
    check = Checks(lava)
    check("the dongle is asked", until(
        lambda: any(n == "networkInit" for _, n, _ in simulator.asked)))
    time.sleep(1)
    asked = len(simulator.asked)
    time.sleep(8)
    with open(os.path.join(lava.folder, "log")) as file:
        check("it is said once", file.read().count("the dongle holds no network") == 1)
    check("then the dongle is left alone", len(simulator.asked) == asked)
    check("nothing is sent", not simulator.sent)
    check("everything stays unavailable", check.away())
    return check.wrong


def main():
    began = time.monotonic()
    with open(os.path.join(HERE, "zigbee_zha.json")) as file:
        recorded = json.load(file)
    jobs = {name: (lambda port, name=name: group(name, port, recorded)) for name in steps.GROUPS}
    jobs |= {name: (lambda port, name=name, job=job, more=more: together(
        name, port, {"blueprint": name == "blueprint"}, job, **more)) for name, job, more in (
            ("mute", mute, {}), ("again", again, {}),
            ("blueprint", blueprint, {}), ("line", line, {}),
            ("no_network", no_network, {"network": False}),
            ("stranger", stranger, {}))}
    for version in COMMANDS:
        if version != 13:
            jobs[f"light_{version}"] = lambda port, v=version: group("light", port, recorded, 7, v)
            jobs[f"remote_{version}"] = (
                lambda port, v=version: group("remote", port, recorded, 6, v))
    if not os.path.exists(os.path.join(HERE, "zigbee_blueprint.yaml")):
        print("not tried: blueprint. Its file is not ours to share: download it as ref/zigbee_blueprint.yaml from")
        print("  https://community.home-assistant.io/t/zha-ikea-four-button-remote-styrbar-for-lights-and-switches/395248")
        del jobs["blueprint"]
    wanted, results, ports = sys.argv[1:] or list(jobs), {}, queue.Queue()
    for port in range(18210, 18220):
        ports.put(port)

    def work(name):
        port = ports.get()
        try:
            results[name] = jobs[name](port)
        finally:
            ports.put(port)

    threads = [threading.Thread(target=work, args=(name,)) for name in wanted]
    for thread in threads:
        thread.start()
        time.sleep(0.2)
    for thread in threads:
        thread.join()
    for name in wanted:
        wrong = results.get(name, ["did not finish"])
        for problem in wrong:
            print(problem)
        print(f"{name}: {len(wrong)} differences" if wrong else f"{name}: good")
    print(f"{time.monotonic() - began:.0f} seconds")
    return 1 if any(results.get(n, [1]) for n in wanted) else 0


if __name__ == "__main__":
    sys.exit(main())
