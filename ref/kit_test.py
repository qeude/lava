"""The modules in Blood of examples/, made with the kit, on a fresh server with made-up devices: a strip that speaks WLED, a plug that speaks Tasmota through a broker of this file.
Then what `lava module` does to a house that runs. Needs build/lava and Blood. python3 ref/kit_test.py [LAVA]"""
import http.server, json, os, pathlib, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
d = pathlib.Path(tempfile.mkdtemp()); house = d / "house"; bad = 0


def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:600], flush=True)


def until(what, seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if what(): return True
        except (OSError, KeyError, IndexError): pass
        time.sleep(.05)
    return False


# ---- the made-up devices ----

class Strip(http.server.BaseHTTPRequestHandler):
    state = {"on": True, "bri": 128, "seg": [{"id": 0, "on": True, "bri": 255, "col": [[10, 20, 30], [0, 0, 0], [0, 0, 0]], "fx": 0}]}
    info = {"ver": "0.15.0", "name": "Shelf", "brand": "WLED", "product": "FOSS", "leds": {"count": 30, "pwr": 515, "seglc": [1, 1]}, "wifi": {"signal": 80}}
    chunked = True   # as it does for a long answer
    said = []

    def do_GET(self):
        b = json.dumps({"state": self.state, "info": self.info, "effects": ["Solid", "Blink", "Été"]}, ensure_ascii=False).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        if self.chunked:
            self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
            for i in range(0, len(b), 100): self.wfile.write(b"%x\r\n%s\r\n" % (len(b[i:i + 100]), b[i:i + 100]))
            self.wfile.write(b"0\r\n\r\n")
        else: self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        v = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); self.said.append(v)
        for s in v.pop("seg", []): next(x for x in self.state["seg"] if x["id"] == s["id"]).update(s)
        self.state.update({k: x for k, x in v.items() if k in ("on", "bri")})
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")

    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass


class Broker:
    """MQTT 3.1.1 enough for one client, which must give the right password; and the plug `desk` behind it."""
    def __init__(self):
        self.s = socket.create_server(("127.0.0.1", 0)); self.port = self.s.getsockname()[1]; self.c = None; self.on = False; self.topics = []; self.came = 0
        threading.Thread(target=self.serve, daemon=True).start()

    @staticmethod
    def packet(head, body):
        n, size = len(body), b""
        while True:
            n, x = n >> 7, n & 127
            size += bytes([x | (128 if n else 0)])
            if not n: return bytes([head]) + size + body

    def say(self, topic, body, kept=False): self.c.sendall(self.packet(0x31 if kept else 0x30, struct.pack("!H", len(topic)) + topic.encode() + body.encode()))

    def serve(self):
        while True:
            self.c, _ = self.s.accept(); self.came += 1; self.topics = []; f = self.c.makefile("rb")
            try:
                while head := f.read(1):
                    size = shift = 0
                    while True:
                        x = f.read(1)[0]; size |= (x & 127) << shift; shift += 7
                        if x < 128: break
                    b = f.read(size); kind = head[0] >> 4
                    if kind == 1:
                        ok = b"house" in b and b.endswith(b"\0\6secret"); self.c.sendall(bytes([0x20, 2, 0, 0 if ok else 5]))
                    elif kind == 8:
                        t = b[4:-1].decode(); self.topics.append(t); self.c.sendall(bytes([0x90, 3]) + b[:2] + b"\0")
                        if t == "tele/desk/LWT": self.say(t, "Online", True)
                    elif kind == 12: self.c.sendall(b"\xd0\0")
                    elif kind == 3:
                        n = struct.unpack("!H", b[:2])[0]; topic, word = b[2:2 + n].decode(), b[2 + n:].decode()
                        if topic == "cmnd/desk/POWER":
                            if word: self.on = word == "ON"
                            self.say("stat/desk/POWER", "ON" if self.on else "OFF")
                        if topic == "cmnd/desk/STATUS": self.say("stat/desk/STATUS8", json.dumps({"StatusSNS": {"ENERGY": {"Power": 41.26}}}))
            except (OSError, IndexError): pass


# ---- the house ----

with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
B, token = f"http://127.0.0.1:{PORT}", None


def ask(path, body=None, form=False):
    data = None if body is None else (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    head = ({} if form else {"Content-Type": "application/json"}) | ({"Authorization": "Bearer " + token} if token else {})
    try:
        with urllib.request.urlopen(urllib.request.Request(B + path, data, head), timeout=10) as r: return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e: return {"status": e.code}


def module(*args, settings=None):
    r = subprocess.run([lava, "module", str(house), *map(str, args)], input=None if settings is None else json.dumps(settings), capture_output=True, text=True, timeout=60)
    return r.returncode, json.loads(r.stdout) if r.stdout else r.stderr


def state(e): return ask("/api/states/" + e)
def call(service, e, **k): return ask("/api/services/" + service, {"entity_id": e, **k})
def order(entity, service, **data): return ["--order", json.dumps({"entity": entity, "service": service, "data": data})]


# A copy of the examples: what is built in them is not for the repository. Both at once.
for m in ("wled", "tasmota"): shutil.copytree(root / "examples/modules" / m, d / m)
built = {m: subprocess.Popen([sys.executable, root / "tools/module.py", "build", d / m], stdout=subprocess.PIPE, text=True) for m in ("wled", "tasmota")}
for m, p in built.items(): out = p.communicate()[0]; check(f"{m} builds, and its own tests pass", p.returncode == 0, out)
if bad: sys.exit(1)
strip = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Strip); threading.Thread(target=strip.serve_forever, daemon=True).start()
broker = Broker()
WLED = {"host": f"127.0.0.1:{strip.server_port}"}
TASMOTA = {"host": "127.0.0.1", "port": broker.port, "user": "house", "password": "secret", "plugs": {"desk": "Desk plug"}}

subprocess.run([lava, "new", str(house)], check=True)
subprocess.run([lava, "user", str(house), "Test", "test"], input=b"test-password", check=True)
for x in ("web", "release"): (d / x).mkdir()

# Before any server runs: a module is checked without the house.
code, r = module("check", d / "wled", "--settings", "-", *order("light.wled", "turn_on", brightness=40, rgb_color=[1, 2, 3], effect="Été"), *order("light.wled", "turn_off"), *order("light.wled", "turn_off"), settings=WLED)
check("its device is shown as it was described", [(x["name"], x["version"]) for x in r["devices"]] == [("Shelf", "0.15.0")], r["devices"])
check("check: a good module, its orders and what came of them", code == 0 and r["ok"] and [o["state"] for o in r["orders"]] == ["on", "off", "off"], r)
check("the strip got the words it knows", Strip.said[0]["bri"] == 40 and Strip.state["seg"][0]["col"] == [[1, 2, 3]] and Strip.state["seg"][0]["fx"] == 2, (Strip.said, Strip.state))
check(f"a module in Blood takes little memory ({r.get('memory_peak_kb')} kB at most)", 0 < r.get("memory_peak_kb", 0) < 3000, r.get("memory_peak_kb"))
check("check leaves the house as it was", not (house / "modules.json").exists() and not (house / "modules").exists())
code, r = module("check", d / "wled", "--settings", "-", "--seconds", 5, settings={"host": "127.0.0.1:1"})
check("check: a device that does not answer", code == 1 and any("no device answered" in x for x in r["problems"]) and "does not answer" in "".join(r["log"]), r)
code, r = module("add", d / "wled", "--settings", "-", "--seconds", 5, settings={"host": "127.0.0.1:1"})
check("add refuses what check refuses", code == 1 and not (house / "modules.json").exists(), r)
(d / "liar").mkdir(); (d / "liar/module.json").write_text(json.dumps({"name": "liar", "command": ["python3", "./liar.py"]}))
(d / "liar/liar.py").write_text("import sys, time\nprint('{\"entity\": \"light.a\", \"state\": \"lit\"}\\n{\"entity\": \"sensor.b\", \"state\": \"warm\", \"attributes\": {\"unit_of_measurement\": \"°C\"}, \"device\": \"ghost\"}\\nnot json', flush=True)\ntime.sleep(30)")
code, r = module("check", d / "liar", "--seconds", 3); said = "\n".join(r["problems"])
check("check says all that is wrong", code == 1 and all(x in said for x in ("\"lit\"", "supported_color_modes", "is a number", "ghost", "not JSON", "goes on when")), said)
(d / "sly").mkdir(); (d / "sly/module.json").write_text(json.dumps({"name": "sly", "command": ["./sly"], "files": ["../../home.json"]})); (d / "sly/sly").write_text("")
check("a module's files stay in its folder", module("add", d / "sly")[0] == 1 and not (house / "modules").exists())

log = open(d / "log", "a")
server = subprocess.Popen([lava, "serve", str(house), str(d / "web"), str(d / "release"), str(PORT)], stderr=log)
try:
    until(lambda: ask("/auth/providers") is not None); c = B + "/"
    f = ask("/auth/login_flow", {"client_id": c, "handler": ["homeassistant", None], "redirect_uri": c})
    r = ask("/auth/login_flow/" + f["flow_id"], {"client_id": c, "username": "test", "password": "test-password"})
    token = ask("/auth/token", {"grant_type": "authorization_code", "code": r["result"], "client_id": c}, form=True)["access_token"]
    # ---- added while it runs ----
    code, r = module("add", d / "wled", "--settings", "-", settings=WLED)
    check("add, while Lava runs", code == 0 and until(lambda: state("light.wled").get("state") == "off"), (r, state("light.wled")))
    call("light/turn_on", "light.wled", brightness=77)
    check("its lamp obeys", until(lambda: state("light.wled")["state"] == "on" and state("light.wled")["attributes"]["brightness"] == 77), state("light.wled"))
    code, r = module("add", d / "tasmota", "--settings", "-", settings=TASMOTA)
    check("a second one, by MQTT, without stopping the first", code == 0 and until(lambda: state("switch.desk").get("state") == "off" and state("sensor.desk_power")["state"] == "41.3") and state("light.wled")["state"] == "on", (r, state("switch.desk")))
    call("switch/turn_on", "switch.desk")
    check("the plug obeys", until(lambda: state("switch.desk")["state"] == "on") and broker.on)
    broker.on = False; broker.say("stat/desk/POWER", "OFF")
    check("what the plug does by itself is seen at once", until(lambda: state("switch.desk")["state"] == "off", 1), state("switch.desk"))
    broker.say("tele/desk/LWT", "Offline"); check("a plug that is lost is unavailable", until(lambda: state("switch.desk")["state"] == "unavailable"))
    n = broker.came; broker.c.shutdown(socket.SHUT_RDWR)
    check("a line that is cut comes back", until(lambda: broker.came > n and state("switch.desk")["state"] == "off"), state("switch.desk"))
    code, r = module("list"); by = {m["name"]: m for m in r["modules"]}
    check("list: what runs, its memory, and no secret", set(by) == {"wled", "tasmota"} and all(m["running"] and m["starts"] == 1 and 0 < m["memory_kb"] < 3000 for m in by.values()) and "secret" not in json.dumps(r) and "password" in by["tasmota"]["settings"], r)
    print("     memory:", {k: f"{m['memory_kb']} kB" for k, m in by.items()})
    # ---- changed while it runs ----
    pid = by["tasmota"]["pid"]
    Strip.state["seg"].append({"id": 1, "on": True, "bri": 90, "col": [[9, 9, 9]], "fx": 1})
    code, r = module("add", d / "wled")
    check("added again, it starts anew with the settings it had", code == 0 and until(lambda: state("light.wled_segment_1").get("state") == "on" and state("light.wled_main")["state"] == "on"), (r, state("light.wled_segment_1")))
    check("the other one went on", {m["name"]: m["pid"] for m in module("list")[1]["modules"]}["tasmota"] == pid)
    keep = (house / "modules.json").read_text()
    (house / "modules.json").write_text("[{"); time.sleep(2.5)
    check("a modules.json that can't be read stops nothing", pathlib.Path(f"/proc/{pid}").exists() and state("light.wled")["state"] == "on")
    (house / "modules.json").write_text(keep)
    strip.shutdown(); strip.server_close()
    check("a strip that is off is unavailable", until(lambda: state("light.wled")["state"] == "unavailable", 25), state("light.wled"))
    # ---- taken out while it runs ----
    code, r = module("remove", "wled")
    check("remove, while Lava runs", code == 0 and until(lambda: state("light.wled").get("status") == 404 and state("sensor.wled_wi_fi_signal").get("status") == 404) and state("switch.desk")["state"] == "off", state("light.wled"))
    check("its program is gone, the other one's is not", until(lambda: [m["name"] for m in module("list")[1]["modules"]] == ["tasmota"]) and not (house / "modules/wled.status.json").exists() and pathlib.Path(f"/proc/{pid}").exists())
    check("the keys are for the owner alone", (house / "modules.json").stat().st_mode & 0o077 == 0 or house.stat().st_mode & 0o077 == 0)
    server.send_signal(signal.SIGTERM); check("Lava stops well, and its modules too", server.wait(10) == 0 and not pathlib.Path(f"/proc/{pid}").exists())
finally:
    server.kill(); server.wait(); log.close()
    if bad: print(open(d / "log").read()[-3000:])
    shutil.rmtree(d, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
