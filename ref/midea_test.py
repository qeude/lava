"""Compares Lava's Midea driver with the original: Home Assistant, the midea_ac_lan integration and its library.

Lava talks to one simulator, Home Assistant to another that holds the same state. The same thing is then done to both:
the frames they send must be the same byte for byte (but for the number of the message), and so must the state and the attributes they show.
Run it with .venv/bin/python; it takes less than a minute, and uses the ports 18200 to 18209 of 127.0.0.1.
"""
import asyncio, inspect, json, logging, os, random, shutil, signal, sys, tempfile, time, traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(Path.home() / ".cache/lava/ha/mideapkg"), str(Path.home() / ".cache/lava/ha/custom"), str(ROOT / "ref")]
import aiohttp
from homeassistant import loader
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.components import climate
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.json import json_dumps
from midea_ac_lan.climate import MideaACClimate
from midea_sim import Sim, framed
from midealan.const import ProtocolVersion
from midealan.crc8 import calculate
from midealan.devices.ac import MideaACDevice
from voluptuous import Invalid

logging.disable(logging.CRITICAL)
ENTITY = "climate.test_climate"
# Under a name of its own: whoever stops every "lava" on this machine must not stop these.
BINARY = ROOT / "build/midea-tested"
running, failures, checks = [], [], {"states": 0, "frames": 0, "other": 0}


def check(ok, what, kind="other"):
    checks[kind] += 1
    if not ok:
        failures.append(what)
        print("FAILED:", what, flush=True)


async def until(test, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if await test() if inspect.iscoroutinefunction(test) else test():
            return True
        await asyncio.sleep(0.03)
    return False


class Lava:
    """A Lava of its own, on a data folder with nothing but this air conditioner."""

    def __init__(self, port, sim, attrs):
        self.port, self.sim, self.attrs, self.url = port, sim, attrs, f"http://127.0.0.1:{port}"

    async def start(self):
        self.dir = tempfile.TemporaryDirectory()
        at = Path(self.dir.name)
        (at / "home.json").write_text(json.dumps({"version": "2026.12.4", "time_zone": "Europe/Paris", "place": {"name": "Test", "latitude": 48.0, "longitude": 2.0, "radius": 100, "elevation": 30}}))
        (at / "devices.json").write_text(json.dumps({
            "names": {}, "placed": [{"entity": ENTITY, "name": "Test", "platform": "midea_ac_lan", "device": "d1", "attrs": json.dumps(self.attrs)}],
            "midea": {"host": "127.0.0.1", "port": self.sim.port, "device": self.sim.device, "token": self.sim.token.hex(), "key": self.sim.key.hex(), "model": "00000Q16", "subtype": 0, "entity": ENTITY}}))
        user = await asyncio.create_subprocess_exec(str(BINARY), "user", str(at), "Test", "test", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL)
        await user.communicate(b"a long password\n")
        self.log = open(at / "log", "w+")
        self.process = await asyncio.create_subprocess_exec(str(BINARY), "serve", str(at), str(ROOT / "page"), str(ROOT / "release"), str(self.port), stdout=self.log, stderr=self.log)
        running.append(self)
        self.http = aiohttp.ClientSession()

        async def answers():
            try:
                async with self.http.get(self.url + "/auth/providers"):
                    return True
            except aiohttp.ClientError:
                return False
        assert await until(answers, 10), "Lava does not start: " + (at / "log").read_text()
        me = self.url + "/"
        async with self.http.post(self.url + "/auth/login_flow", json={"client_id": me, "handler": ["homeassistant", None], "redirect_uri": me}) as r:
            flow = (await r.json())["flow_id"]
        async with self.http.post(self.url + "/auth/login_flow/" + flow, json={"client_id": me, "username": "test", "password": "a long password"}) as r:
            code = (await r.json())["result"]
        async with self.http.post(self.url + "/auth/token", data={"grant_type": "authorization_code", "code": code, "client_id": me}) as r:
            self.head = {"Authorization": "Bearer " + (await r.json())["access_token"]}

    async def state(self):
        async with self.http.get(f"{self.url}/api/states/{ENTITY}", headers=self.head) as r:
            return await r.json()

    async def call(self, service, data):
        async with self.http.post(f"{self.url}/api/services/climate/{service}", headers=self.head, json={"entity_id": ENTITY, **data}) as r:
            await r.read()
            return r.status

    def used(self):
        """Processor time so far, in seconds."""
        f = Path(f"/proc/{self.process.pid}/stat").read_text().rsplit(") ", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")

    async def stop(self, name):
        await self.http.close()
        begun = time.monotonic()
        if self.process.returncode is None:
            self.process.send_signal(signal.SIGTERM)
            try:
                await asyncio.wait_for(self.process.wait(), 5)
            except TimeoutError:
                self.process.kill()
                await self.process.wait()
        check(self.process.returncode in (0, 1) and time.monotonic() - begun < 2, f"{name}: Lava stops at once when asked (code {self.process.returncode}, {time.monotonic() - begun:.1f} s)")
        self.log.close()
        self.dir.cleanup()


class Reference:
    """The same air conditioner in Home Assistant."""

    def __init__(self, hass, sim, name):
        self.hass, self.sim, self.entity = hass, sim, f"climate.{name}"
        self.device = MideaACDevice(name=name, device_id=sim.device, ip_address="127.0.0.1", port=sim.port, token=sim.token.hex(), key=sim.key.hex(),
                                    device_protocol=ProtocolVersion.V3, model="00000Q16", subtype=0, customize="")

    async def start(self):
        e = MideaACClimate(self.device, "climate", SimpleNamespace(options={}))
        e.entity_id = self.entity
        await self.hass.data["climate"].async_add_entities([e])
        self.attrs = json.loads(json_dumps(self.hass.states.get(self.entity).attributes))
        await self.device.open()

    def state(self):
        return json.loads(json_dumps(self.hass.states.get(self.entity).as_dict()))

    async def call(self, service, data):
        try:
            await self.hass.services.async_call("climate", service, {"entity_id": self.entity, **data}, blocking=True, context=Context(user_id="someone"))
        except (HomeAssistantError, Invalid, ValueError):
            pass


def shown(s):
    return s["state"], {k: v for k, v in s["attributes"].items() if k != "friendly_name"}, bool(s["context"]["user_id"])


def bare(frame):
    """Without the number of the message, nor what is computed from it."""
    return frame[:-3].hex()


class Pair:
    def __init__(self, hass, name, port, **options):
        self.name, self.ours, self.theirs = name, Sim(port + 1, **options), Sim(port + 2, **options)
        self.reference, self.port = Reference(hass, self.theirs, name), port

    async def start(self):
        await self.ours.start()
        await self.theirs.start()
        await self.reference.start()
        self.lava = Lava(self.port, self.ours, self.reference.attrs)
        await self.lava.start()

        async def up():
            return self.reference.device.available and self.reference.device._message_protocol_version == 3 and (await self.lava.state())["state"] != "unavailable"
        check(await until(up, 15), f"{self.name}: both are connected")
        await asyncio.sleep(1)

    async def same(self, what):
        ours = theirs = None

        async def equal():
            nonlocal ours, theirs
            ours, theirs = shown(await self.lava.state()), shown(self.reference.state())
            return ours == theirs
        ok = await until(equal, 1.5)
        differ = "" if ok else f"\n    Lava {ours[0]} user={ours[2]} { {k: v for k, v in ours[1].items() if theirs[1].get(k, '-') != v} }\n    HA      {theirs[0]} user={theirs[2]} { {k: v for k, v in theirs[1].items() if ours[1].get(k, '-') != v} }"
        check(ok, f"{self.name}: {what}: same state{differ}", "states")

    async def do(self, service, **data):
        n, m = len(self.ours.sets), len(self.theirs.sets)
        await asyncio.gather(self.lava.call(service, data), self.reference.call(service, data))
        await until(lambda: len(self.theirs.sets) > m, 0.15)
        await until(lambda: len(self.ours.sets) - n >= len(self.theirs.sets) - m, 1)
        await asyncio.sleep(0.05)
        ours, theirs = [bare(f) for f in self.ours.sets[n:]], [bare(f) for f in self.theirs.sets[m:]]
        what = f"{service} {data or ''}"
        check(ours == theirs, f"{self.name}: {what}: same frames\n    Lava {ours}\n    library {theirs}", "frames")
        await self.same(what)

    async def tell(self, what, change=None, make=None):
        for sim in (self.ours, self.theirs):
            sim.state.update(change or {})
            sim.push(frame=make(sim) if make else None)
        await asyncio.sleep(0.06)
        await self.same(what)

    async def stop(self):
        await self.lava.stop(self.name)
        await self.reference.device.close()
        for sim in (self.ours, self.theirs):
            check(not sim.wrong, f"{self.name}: the simulator accepted every frame: {sim.wrong[:3]}")
            await sim.stop()


async def everything(p):
    """Every service with every value, then the remote control, then the connection."""
    await p.start()
    await p.same("at the start")
    for t in (22, 21.3, 25.75, 17.5, 17, 16.5, 16, 30, 31, 15.5):
        await p.do("set_temperature", temperature=t)
    await p.do("turn_on")
    await p.do("turn_on")
    for mode in ("auto", "cool", "dry", "heat", "fan_only", "off", "heat", "nonsense"):
        await p.do("set_hvac_mode", hvac_mode=mode)
        await p.do("set_temperature", temperature=20.5)
    for fan in ("silent", "low", "medium", "high", "full", "auto", "nonsense"):
        await p.do("set_fan_mode", fan_mode=fan)
    for preset in ("comfort", "eco", "boost", "sleep", "away", "none", "none", "eco", "none", "boost", "none", "nonsense"):
        await p.do("set_preset_mode", preset_mode=preset)
    for swing in ("vertical", "horizontal", "both", "off", "nonsense"):
        await p.do("set_swing_mode", swing_mode=swing)
    await p.do("set_temperature", temperature=26, hvac_mode="cool")
    await p.do("set_temperature", temperature=19, hvac_mode="off")
    await p.do("set_temperature", temperature=19, hvac_mode="heat")
    for _ in range(3):
        await p.do("toggle")
    await p.do("turn_off")

    await p.tell("the remote control turns it on", dict(power=True, mode=2, target_temperature=23.5, fan_speed=60, swing_vertical=True, smart_eye=True, anion=True, natural_wind=True))
    await p.do("set_temperature", temperature=24)
    await p.tell("the remote control asks for more", dict(boost_mode=True, power_saving=True, aux_heating=True, independent_ptc=True, follow_me=True), lambda s: s.c0(3))
    await p.do("set_fan_mode", fan_mode="low")
    await p.do("set_preset_mode", preset_mode="sleep")
    await p.tell("timers", dict(power_on_timer=0, power_off_timer=95), lambda s: s.c0(3))
    await p.do("set_swing_mode", swing_mode="both")
    await p.do("turn_on")
    await p.do("turn_off")
    await p.tell("another timer", dict(power_on_timer=600, power_off_timer=1), lambda s: s.c0(3))
    await p.do("set_hvac_mode", hvac_mode="heat")
    await p.tell("the drying flag", dict(mode=3, dry=True, power=True), lambda s: s.c0(3))
    await asyncio.sleep(5.1)
    await p.tell("the drying flag, once the order is old", None, lambda s: s.c0(3))
    await p.do("set_temperature", temperature=25)
    await p.do("set_hvac_mode", hvac_mode="cool")
    await p.tell("the compressor runs", dict(compressor=45), lambda s: s.group(1))
    await p.tell("it defrosts", dict(defrosting=True), lambda s: s.group(5))
    await p.tell("it no longer does", dict(defrosting=False), lambda s: s.group(5))
    await p.tell("the compressor stops", dict(compressor=0), lambda s: s.group(1))
    for indoor in (-3.4, 0.0, 31.9, 20.3):
        await p.tell(f"{indoor} degrees in the room", dict(indoor=indoor), lambda s: s.c0(3))
    await p.do("turn_off")
    await fuzz(p, 60)
    await p.tell("back to order", dict(power=True, mode=4, compressor=30), lambda s: s.c0(3))

    p.ours.drop(), p.theirs.drop()
    await asyncio.sleep(1.2)
    await p.same("after the connection was cut")
    await p.ours.stop(), await p.theirs.stop()
    await asyncio.sleep(0.4)
    await p.same("unplugged")
    check(shown(await p.lava.state())[0] == "unavailable", f"{p.name}: unavailable when unplugged")
    await p.do("turn_on")
    for sim in (p.ours, p.theirs):
        sim.state.update(target_temperature=27.5, eco_mode=True)
        await sim.start()

    async def back():
        return (await p.lava.state())["state"] != "unavailable" and p.reference.device.available
    check(await until(back, 12), f"{p.name}: both come back")
    await asyncio.sleep(1)
    await p.same("plugged again")
    await p.do("set_temperature", temperature=18)
    await p.stop()


async def fuzz(p, rounds):
    """Frames of every kind the device sends, filled at random: both must read them alike."""
    dice = random.Random(7)
    for n in range(rounds):
        kind, first, size = dice.choice([(2, 0xC0, 26), (3, 0xC0, 24), (3, 0xC0, 20), (3, 0xC0, 17), (5, 0xA0, 26), (5, 0xA0, 20), (4, 0xA1, 22), (4, 0xA1, 19), (4, 0xA5, 28), (3, 0xC1, 24), (3, 0xC1, 9), (5, 0xB5, 50), (2, 0xB0, 50), (3, 0xB1, 50), (3, 0xB1, 30)])
        b = bytearray([first]) + bytearray(dice.randbytes(size - 1))
        if first == 0xC1:
            b[3] = dice.choice([0x41, 0x45])
        if first == 0xA5:
            b[3] = b[1] if n % 2 else b[3]
        if first in (0xB0, 0xB1, 0xB5):
            b[1] = 1
            b[2:4] = b"\x7e\x00"
            b[4 if first == 0xB5 else 5] = size - (5 if first == 0xB5 else 6) - dice.choice([0, 0, 3])
            if first != 0xB5:
                b[4] = 0
        frame = framed(kind, b + bytes([calculate(b)]))
        await p.tell(f"random frame {frame.hex()}", None, lambda s: frame)


async def alone(attrs, port=18206):
    """What only concerns Lava: orders that arrive together, a device that misbehaves."""
    sim = Sim(port + 1)
    sim.mute_skills = True
    await sim.start()
    box = Lava(port, sim, attrs)
    await box.start()

    async def up():
        return (await box.state())["state"] != "unavailable"

    begun = time.monotonic()
    check(await until(up, 15) and time.monotonic() - begun > 8, "alone: a device that does not say what it can do is asked twice, then used")
    sim.mute_skills = False
    fresh = time.monotonic()

    wanted = dict(target_temperature=19.5, fan_speed=40, swing_vertical=True, swing_horizontal=True, sleep_mode=True, power=True, mode=4)
    orders = [("set_temperature", {"temperature": 19.5}), ("set_fan_mode", {"fan_mode": "low"}), ("set_swing_mode", {"swing_mode": "both"}), ("set_preset_mode", {"preset_mode": "sleep"}), ("set_hvac_mode", {"hvac_mode": "heat"})]
    await asyncio.gather(*[box.call(*o) for o in orders])
    done = lambda: all(sim.state[k] == v for k, v in wanted.items())
    check(await until(done, 3) and len(sim.sets) == 5, f"alone: five orders at once are all carried out ({len(sim.sets)} frames, {sim.state})")

    # The same when it carries out orders without saying so.
    sim.lazy = True
    wanted = dict(target_temperature=28.0, fan_speed=80, swing_vertical=False, sleep_mode=True, mode=4)
    await asyncio.gather(box.call("set_temperature", {"temperature": 28}), box.call("set_fan_mode", {"fan_mode": "high"}), box.call("set_swing_mode", {"swing_mode": "off"}))
    check(await until(done, 9), f"alone: three orders at once are carried out by a device that confirms none ({sim.state})")
    sim.lazy = False

    # Nobody tells it: only its next round of questions can find out.
    sim.state.update(indoor=12.5)

    async def found():
        return (await box.state())["attributes"].get("current_temperature") == 12.5
    check(await until(found, 32 - (time.monotonic() - fresh)), "alone: it asks again within 30 seconds")
    check(sim.beats >= 2, f"alone: it sends heartbeats ({sim.beats})")

    check(box.used() < 3, f"alone: {box.used():.2f} s of processor in all")
    await box.stop("alone")
    check(not sim.wrong, f"alone: the simulator accepted every frame: {sim.wrong[:3]}")
    await sim.stop()


async def noisy(attrs):
    """A device that says anything, hangs up, or refuses the token."""
    sim = Sim(18209)
    await sim.start()
    box = Lava(18208, sim, attrs)
    await box.start()

    async def up():
        return (await box.state())["state"] != "unavailable"

    async def down():
        return not await up()
    check(await until(up, 10), "noisy: connected")

    # Frames cut anywhere, then what is not a frame at all.
    dice = random.Random(3)
    for make in (sim.c0(3), sim.a0(), sim.group(1), sim.group(5)):
        for n in range(1, len(make), 2):
            sim.push(frame=make[:n])
    for _ in range(300):
        sim.push(frame=bytes([0xAA, 0, 0xAC, 0, 0, 0, 0, 0, 3, dice.choice([2, 3, 4, 5, 0xA0])]) + bytes([dice.choice([0xC0, 0xA0, 0xA1, 0xA5, 0xC1, 0xB0, 0xB1, 0xB5])]) + dice.randbytes(dice.randrange(60)))
    await asyncio.sleep(0.3)
    met = sim.meetings
    check(box.process.returncode is None and len(sim.lines) == 1, "noisy: malformed appliance frames do no harm")
    for noise in (os.urandom(200), b"\x83\x70\xff\xff\x20\x03" + os.urandom(20), b"\x83\x70\x00\x40\x20\x03" + os.urandom(66), b"\x83\x70\x00\x05\x20\x0f\x00\x00ERROR"):
        # A connection that lasted less than 5 seconds would count as a failed one, and the next would wait.
        await asyncio.sleep(5.2)
        met = sim.meetings
        sim.push(noise=noise)
        await asyncio.sleep(0.1)
        if noise[2:4] == b"\xff\xff":
            sim.drop()
        check(await until(lambda: sim.meetings == met + 1, 2) and await until(up, 2), f"noisy: it connects again after {noise[:8].hex()}")
    check(box.process.returncode is None, "noisy: Lava still runs")

    # It refuses the token: Lava must not insist.
    good, sim.token = sim.token, os.urandom(64)
    sim.drop()
    check(await until(down, 3), "noisy: unavailable when the token is refused")
    await box.call("turn_on", {})
    before = box.used()
    await asyncio.sleep(3)
    check(box.used() - before < 0.3, f"noisy: it waits without working ({box.used() - before:.2f} s of processor)")
    sim.token = good
    check(box.used() < 3, f"noisy: {box.used():.2f} s of processor in all")
    await box.stop("noisy")
    check(not sim.wrong, f"noisy: the simulator accepted every frame: {sim.wrong[:3]}")
    await sim.stop()


async def anyone(_):
    return SimpleNamespace(is_admin=True)


async def main():
    shutil.copy2(ROOT / "build/lava", BINARY)
    with tempfile.TemporaryDirectory() as folder:
        hass = HomeAssistant(folder)
        loader.async_setup(hass)
        hass.config_entries = ConfigEntries(hass, {})
        hass.auth = SimpleNamespace(async_get_user=anyone)
        assert await async_load_base_functionality(hass) and await climate.async_setup(hass, {})
        plain, less = Pair(hass, "plain", 18200), Pair(hass, "says_what_it_can", 18203, b5=True)
        attrs = {"hvac_modes": ["off", "auto", "cool", "dry", "heat", "fan_only"], "min_temp": 16, "max_temp": 30, "supported_features": 441}
        results = await asyncio.gather(*[run for name, run in [("plain", everything(plain)), ("less", everything(less)), ("alone", alone(attrs)), ("noisy", noisy(attrs))] if len(sys.argv) < 2 or name in sys.argv[1:]], return_exceptions=True)
        for r in results:
            if isinstance(r, BaseException):
                failures.append(repr(r))
                traceback.print_exception(r)
        for box in running:
            if box.process.returncode is None:
                box.process.kill()
            elif box.process.returncode not in (0, 1):
                failures.append(f"port {box.port}: died")
                print(f"FAILED: Lava on port {box.port} died with code {box.process.returncode}:\n{Path(box.log.name).read_text()[-2000:] if not box.log.closed else ''}")
        await hass.async_stop(force=True)
    print(f"{checks['states']} states and {checks['frames']} orders compared with Home Assistant, {checks['other']} other checks: {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    begun = time.monotonic()
    code = asyncio.run(main())
    print(f"{time.monotonic() - begun:.0f} seconds")
    sys.stdout.flush()
    os._exit(code)
