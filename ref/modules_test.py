"""Modules on a fresh server: what one brings, its orders, its faults, and what it may not touch. Needs build/lava only. python3 ref/modules_test.py [LAVA]"""
import json, os, pathlib, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.parse, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
d = pathlib.Path(tempfile.mkdtemp())
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
B, bad = f"http://127.0.0.1:{PORT}", 0

ROGUE = r'''import json, os, sys, time
say = lambda **m: print(json.dumps(m), flush=True)
sys.stdin.readline(); time.sleep(.5)
say(entity="button.desk_hello", state="stolen"); say(entity="light.desk", state="stolen"); say(entity="zone.home", state="9"); say(event="state_changed", data={}); say(forget="light.desk"); say(forget="device"); say(forget="event")
print("not json", flush=True)
for i in range(1500): say(entity=f"sensor.many_{i}", state=i)
say(entity="switch.deaf", state="off"); say(entity="switch.fragile", name="Fragile", state="on"); say(entity="sensor.leaves", state="1"); say(forget="sensor.leaves")
print("half a line", end="", file=sys.stderr, flush=True)
for line in sys.stdin:
    print("rogue was sent", line, file=sys.stderr, flush=True)
    if json.loads(line)["service"] == "turn_off": os._exit(3)
'''

def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)

def ask(path, body=None, token=None, form=False):
    data = None if body is None else (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    head = {} if form else {"Content-Type": "application/json"}
    if token: head["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(B + path, data, head), timeout=10) as r: return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e: return {"status": e.code}

def until(what, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if what(): return True
        except (OSError, KeyError): pass
        time.sleep(.05)
    return False

def start(modules):
    (d / "modules.json").write_text(json.dumps(modules))
    p = subprocess.Popen([lava, "serve", str(d), str(d / "web"), str(d / "release"), str(PORT)], stderr=open(d / "log", "a"))
    if not until(lambda: ask("/auth/providers") is not None): print(open(d / "log").read()); sys.exit("the server does not start")
    return p

def sign_in():
    c = B + "/"
    f = ask("/auth/login_flow", {"client_id": c, "handler": ["homeassistant", None], "redirect_uri": c})
    r = ask("/auth/login_flow/" + f["flow_id"], {"client_id": c, "username": "test", "password": "test-password"})
    return ask("/auth/token", {"grant_type": "authorization_code", "code": r["result"], "client_id": c}, form=True)["access_token"]

for x in ("web", "release", "modules"): (d / x).mkdir()
(d / "home.json").write_text(json.dumps({"time_zone": "Europe/Paris", "version": "2026.12.4", "listen": "127.0.0.1", "place": {"name": "Test", "latitude": 48.85, "longitude": 2.35, "elevation": 35, "radius": 100}}))
old = os.umask(0o022); subprocess.run([lava, "new", str(d / "house")], check=True); os.umask(old)
check("a new house is for its user alone", (d / "house").stat().st_mode & 0o777 == 0o700, oct((d / "house").stat().st_mode))
shutil.copytree(root / "examples/modules/desk", d / "modules/desk")
(d / "modules/rogue").mkdir(); (d / "modules/rogue/rogue.py").write_text(ROGUE)
subprocess.run([lava, "user", str(d), "Test", "test"], input=b"test-password", check=True)
desk = json.loads((root / "examples/modules.json").read_text())[0]
rogue = {"name": "rogue", "command": [sys.executable, "./rogue.py"]}
(d / "scripts.yaml").write_text("slow:\n  alias: Slow one\n  sequence:\n    - delay: '00:05:00'\n")
server = start([desk, rogue, {"name": "absent", "command": ["/no/such/program"]}])
try:
    token = sign_in()
    state = lambda e: ask("/api/states/" + e, token=token)
    call = lambda service, e, **k: ask("/api/services/" + service, {"entity_id": e, **k}, token)
    check("a lamp, a sensor and a button arrive", until(lambda: state("light.desk")["state"] == "off" and state("sensor.desk_temperature")["attributes"]["unit_of_measurement"] == "°C" and state("button.desk_hello")["state"] == "unknown"), state("light.desk"))
    check("1500 entities at once, none lost", until(lambda: state("sensor.many_1499")["state"] == "1499") and sum(e["entity_id"].startswith("sensor.many_") for e in ask("/api/states", token=token)) == 1500)
    until(lambda: state("switch.deaf")["state"] == "off"); call("switch/turn_on", "switch.deaf")
    t = time.time(); call("light/turn_on", "light.desk", brightness=40)
    check("an order, and what became of it", until(lambda: state("light.desk")["state"] == "on" and state("light.desk")["attributes"]["brightness"] == 40), state("light.desk"))
    check(f"in less than half a second ({time.time() - t:.2f} s)", time.time() - t < .5)
    check("who asked is kept", state("light.desk")["context"]["user_id"], state("light.desk")["context"])
    call("light/toggle", "light.desk"); check("toggle", until(lambda: state("light.desk")["state"] == "off"))
    call("button/press", "button.desk_hello")
    check("a module cannot take what is not its own", state("zone.home")["state"] == "0" and state("light.desk")["state"] == "off")
    check("what it forgets leaves", state("sensor.leaves").get("status") == 404, state("sensor.leaves"))
    call("switch/turn_off", "switch.fragile")
    check("when it falls, its entities are unavailable", until(lambda: state("switch.fragile")["state"] == "unavailable"), state("switch.fragile"))
    check("then it starts again", until(lambda: state("switch.fragile")["state"] == "on"), state("switch.fragile"))
    check("the others did not notice", state("light.desk")["state"] == "off")
    log = open(d / "log").read()
    check("an order reaches its own module only", "switch.fragile" in log.split("rogue was sent", 1)[-1] and not any("light.desk" in x or "button.desk" in x for x in log.splitlines() if x.startswith("rogue was sent")), log[-600:])
    check("its faults are in the log", all(x in log for x in ("light.desk is not one of its entities", "not JSON", "can't run /no/such/program")), log[-600:])
    log = lambda: open(d / "log").read()
    check("an order that nothing confirms is told", until(lambda: "switch.deaf: not on 30 s after the order" in log(), 40), log()[-600:])
    check("one that is confirmed is not", "light.desk: not" not in log(), log()[-600:])
    ask("/api/services/script/slow", {}, token); check("a script waits", until(lambda: state("script.slow")["state"] == "on"), state("script.slow"))
    auto = lambda *names: (d / "automations.yaml").write_text(json.dumps([{"id": n, "alias": n, "triggers": [{"trigger": "event", "event_type": "go"}], "actions": [{"delay": 600}]} for n in names]))
    said = lambda path: ask("/api/" + path, {}, token)
    auto("night", "day"); check("automations are read again", isinstance(said("services/automation/reload"), list) and state("automation.night")["state"] == "on", state("automation.night"))
    said("events/go"); check("they run", until(lambda: state("automation.night")["attributes"]["current"] == 1), state("automation.night"))
    (d / "automations.yaml").write_text("- alias: ["); check("a file that can't be read is said", said("config/core/check_config")["result"] == "invalid" and said("services/automation/reload").get("status") == 400)
    check("and changes nothing", state("automation.night")["attributes"]["current"] == 1 and state("automation.day")["state"] == "on", state("automation.night"))
    auto("night"); said("services/homeassistant/reload_all"); check("one that is taken away leaves, the other goes on", state("automation.day").get("status") == 404 and state("automation.night")["attributes"]["current"] == 1 and state("script.slow")["state"] == "on", state("automation.night"))
    t = time.time(); server.send_signal(signal.SIGTERM); code = server.wait(10); check("asked to stop, it says that all went well", code == 0, code); check(f"Lava stops at once ({time.time() - t:.2f} s)", time.time() - t < 2)
    check("and leaves no module behind", subprocess.run(["pgrep", "-f", str(d / "modules")], capture_output=True).stdout == b"")
    server = start([desk]); token = sign_in()
    check("what the stop interrupted is told", "Slow one: was running when Lava stopped" in open(d / "log").read(), open(d / "log").read()[-600:])
    spent = lambda: sum(map(int, open(f"/proc/{server.pid}/stat").read().rsplit(")", 1)[1].split()[11:13])) / os.sysconf("SC_CLK_TCK")
    half = {"name": "half", "command": ["sh", "-c", "printf 'no end' >&2; exec cat"]}
    fds = lambda: len(os.listdir(f"/proc/{server.pid}/fd")); there = lambda: bool(subprocess.run(["pgrep", "-P", str(server.pid), "-x", "cat"], capture_output=True).stdout)
    held = fds()
    for _ in range(3):
        (d / "modules.json").write_text(json.dumps([desk, half])); until(there); began = spent(); time.sleep(.7); took = spent() - began
        (d / "modules.json").write_text(json.dumps([desk])); until(lambda: not there())
    check(f"half a line keeps nothing busy ({took:.2f} s of 0.7)", took < .3); check("modules that come and go leave nothing open", until(lambda: fds() <= held + 1, 3), (held, fds()))
    check("a module taken away takes its entities with it", until(lambda: state("light.desk")["state"] == "off") and state("switch.fragile").get("status") == 404, state("switch.fragile"))
    (d / "modules.json").write_text(json.dumps([{**desk, "command": ["/no/such/program"]}]))
    check("a new version that can't run leaves no old state behind", until(lambda: state("light.desk")["state"] == "unavailable"), state("light.desk"))
finally:
    server.kill(); server.wait(); shutil.rmtree(d, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
