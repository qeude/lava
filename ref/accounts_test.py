"""What one account of the house may do to the others, and to Lava, on a fresh server. Needs build/lava only. python3 ref/accounts_test.py [LAVA [PORT]]"""
import base64, json, os, pathlib, shutil, signal, socket, sqlite3, struct, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
base = pathlib.Path(tempfile.mkdtemp()); d = base / "house"; d.mkdir()
with socket.socket() as s: s.bind(("127.0.0.1", int(sys.argv[2]) if len(sys.argv) > 2 else 0)); PORT = s.getsockname()[1]
B, bad = f"http://127.0.0.1:{PORT}", 0

def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)

def raw(path, body=None, token=None, method=None, form=False, wait=20, headers={}):
    """Status and body; (0, why) when nothing came."""
    data = body if body is None or isinstance(body, bytes) else (urllib.parse.urlencode(body) if form else json.dumps(body)).encode()
    head = {**({} if form else {"Content-Type": "application/json"}), **({"Authorization": "Bearer " + token} if token else {}), **headers}
    try:
        with urllib.request.urlopen(urllib.request.Request(B + path, data, head, method=method), timeout=wait) as r: return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()
    except OSError as e: return 0, repr(e)

def ask(path, body=None, token=None, **k):
    s, t = raw(path, body, token, **k)
    try: return json.loads(t)
    except ValueError: return {"status": s, "text": t}

class Socket:
    """Just enough of a WebSocket."""
    def __init__(s, token):
        s.k = socket.create_connection(("127.0.0.1", PORT), timeout=20); s.b = b""; s.n = 0; s.heard = []
        s.k.sendall(b"GET /api/websocket HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: " + base64.b64encode(os.urandom(16)) + b"\r\n\r\n")
        while b"\r\n\r\n" not in s.b: s.b += s.k.recv(65536)
        s.b = s.b.split(b"\r\n\r\n", 1)[1]; s.next(); s.send({"type": "auth", "access_token": token}); s.ok = s.next()["type"] == "auth_ok"
    def send(s, m):
        p = json.dumps(m).encode(); n = len(p)
        s.k.sendall(b"\x81" + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)) + b"\0\0\0\0" + p)
    def need(s, n):
        while len(s.b) < n:
            x = s.k.recv(1 << 20)
            if not x: raise EOFError
            s.b += x
    def next(s):
        while True:
            s.need(2); n = s.b[1] & 127; op = s.b[0] & 15; a = 2
            if n == 126: s.need(4); n = struct.unpack(">H", s.b[2:4])[0]; a = 4
            elif n == 127: s.need(10); n = struct.unpack(">Q", s.b[2:10])[0]; a = 10
            s.need(a + n); p = s.b[a:a + n]; s.b = s.b[a + n:]
            if op == 1: return json.loads(p)
            if op == 8: raise EOFError
    def call(s, kind, **k):
        s.n += 1; s.send({"id": s.n, "type": kind, **k})
        while True:
            m = s.next()
            if m.get("id") == s.n and m["type"] in ("result", "pong"): return m
            s.heard.append(m)
    def listen(s, seconds=1.0):
        """What comes within this time, with what came before."""
        end = time.time() + seconds
        try:
            while (left := end - time.time()) > 0: s.k.settimeout(left); s.heard.append(s.next())
        except OSError: pass
        s.k.settimeout(20); got, s.heard = s.heard, []; return got
    def closed(s):
        try:
            s.k.settimeout(5)
            while True: s.next()
        except EOFError: return True
        except OSError as e: return not isinstance(e, TimeoutError)

def start():
    global server
    server = subprocess.Popen([lava, "serve", str(d), str(d / "web"), str(d / "release"), str(PORT)], stderr=open(base / "log", "a"))
    for _ in range(200):
        if raw("/auth/providers")[0] == 200: return
        time.sleep(.05)
    print(open(base / "log").read()); sys.exit("the server does not start")
def stop(): server.send_signal(signal.SIGTERM); return server.wait(20)
def log(): return open(base / "log", errors="replace").read()
def user(*words, password="test-password"): return subprocess.run([lava, "user", str(d), *words], input=password.encode(), capture_output=True)
def saved(): return json.loads((d / "state.json").read_text())

def sign_in(name, password="test-password"):
    c = B + "/"
    f = ask("/auth/login_flow", {"client_id": c, "handler": ["homeassistant", None], "redirect_uri": c})
    r = ask("/auth/login_flow/" + f["flow_id"], {"client_id": c, "username": name, "password": password})
    return ask("/auth/token", {"grant_type": "authorization_code", "code": r["result"], "client_id": c}, form=True) if "result" in r else None

class Phone:
    def __init__(s, token, name, device, **k):
        r = ask("/api/mobile_app/registrations", {"app_id": "io.example", "app_name": "x", "app_version": "1", "device_id": device, "device_name": name, "manufacturer": "x", "model": "x", "os_name": "x", "os_version": "1", "supports_encryption": False, **k}, token)
        s.answer = r; s.hook = r.get("webhook_id", "")
    def say(s, kind, data=None): return raw("/api/webhook/" + s.hook, {"type": kind, "data": data})
    def sensor(s, unique, state="1", **k): return s.say("register_sensor", {"type": "sensor", "unique_id": unique, "name": unique, "state": state, **k})

for x in ("web", "release", "covers"): (d / x).mkdir()
(d / "home.json").write_text(json.dumps({"time_zone": "Europe/Paris", "version": "2026.12.4", "listen": "127.0.0.1", "trial": True, "place": {"name": "Test", "latitude": 48.85, "longitude": 2.35, "elevation": 35, "radius": 100}}))
user("Alice", "alice"); user("Guest", "guest", "guest")

def templates():
    """One template, or one question, neither stops Lava nor holds it."""
    one = lambda t: raw("/api/template", {"template": t}, guest)
    for t in ("{{ is_state() }}", "{{ min() }}", "{{ float(value=1) }}", '{{ today_at(time_str="x") }}', "{{ 1 is divisibleby }}", "{{ (now().date() + timedelta(days=59000)) - (now().date() - timedelta(days=80000)) }}"):
        s, got = one(t); check(f"it stands after {t}", s in (200, 400) and raw("/auth/providers")[0] == 200, (s, got))
    slow = ("{% set n = namespace(a=[]) %}{% for i in range(20000) %}{% set n.a = n.a + ['" + "x" * 2000 + "' * 100] %}{% endfor %}", "{% set a=[1]*1000 %}{% set b=[a]*100000 %}{% set c=[b]*1000 %}{{ c|length }}", "{{ range(100000)|list|unique|list|length }}", "{% set n = namespace(a=[]) %}{% for i in range(15000) %}{% set n.a = [n.a] %}{% endfor %}{{ n.a }}")
    for t in slow: a = time.time(); s, got = one(t); check(f"no template takes a second: {t[:60]}", time.time() - a < 1 and s in (200, 400), (time.time() - a, s, got))
    for _ in range(60): one(slow[2])
    t = [one("{{ 1 + 1 }}")[0] for _ in range(3)]; a = time.time(); raw("/api/template", {"template": slow[2]}, guest); took = time.time() - a
    check("who asks for too much waits", took < .05, took); check("and nobody else does", raw("/api/template", {"template": "{{ range(1000)|sum }}"}, alice) == (200, "499500"), t)
    time.sleep(1.5); check("for a moment only", one("{{ 1 + 1 }}") == (200, "2"), one("{{ 1 + 1 }}"))
    w = Socket(guest); a = time.time(); r = w.call("history/history_during_period", start_time="2026-01-01T00:00:00+00:00", entity_ids=[f"sensor.no_{i}" for i in range(150000)])
    check("150000 names in one question are refused", not r["success"] and time.time() - a < 2, (time.time() - a, str(r)[:200]))
    check("a question about what left the house is not", w.call("history/history_during_period", start_time="2026-01-01T00:00:00+00:00", entity_ids=[f"sensor.no_{i}" for i in range(300)])["success"])
    a = time.time(); raw("/api/services/script/none", {f"k{i}": 1 for i in range(200000)}, guest); raw("/api/services/light/turn_on", {"entity_id": ["light.lampe_d_essai"] * 150000}, guest); check("nor do long lists in a service hold it", time.time() - a < 3, time.time() - a)
    w.send([{"id": 1000 + i, "type": "get_states"} for i in range(100000)]); check("100000 commands in one message close the connection", w.closed())
    w = Socket(guest); w.call("render_template", template="{{ states('light.lampe_d_essai') }}"); w.listen(.3); state = ask("/api/states/light.lampe_d_essai", token=guest)["state"]; w.call("call_service", domain="light", service="toggle", service_data={"entity_id": "light.lampe_d_essai"})
    check("a template that is followed is told again", any(m["type"] == "event" and m["event"].get("result") == ("off" if state == "on" else "on") for m in w.listen(1)))
    for _ in range(1100): r = w.call("subscribe_events", event_type="state_changed") if not (_ and not r["success"]) else r
    check("one connection follows a thousand things at most", not r["success"], r)

try:
    start(); alice = sign_in("alice")["access_token"]; guest = sign_in("guest")["access_token"]
    only = os.environ.get("ONLY", "").split()
    for part in (templates,):
        if only and part.__name__ not in only: continue
        print("----", part.__doc__, flush=True)
        try: part()
        except Exception as e: check(part.__name__, False, repr(e))
        if server.poll() is not None or raw("/auth/providers", wait=5)[0] != 200:
            check("the server still answers", False, log()[-300:]); server.kill(); server.wait(); start(); alice = sign_in("alice")["access_token"]; guest = sign_in("guest")["access_token"]
finally:
    server.kill(); server.wait(); shutil.rmtree(base, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
