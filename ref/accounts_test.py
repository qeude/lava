"""What one account of the house may do to the others, and to Lava, on a fresh server. Needs build/lava only. python3 ref/accounts_test.py [LAVA [PORT]]"""
import base64, json, os, pathlib, shutil, signal, socket, sqlite3, struct, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
os.umask(0o022); base = pathlib.Path(tempfile.mkdtemp()); d = base / "house"; d.mkdir()
with socket.socket() as s: s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", int(sys.argv[2]) if len(sys.argv) > 2 else 0)); PORT = s.getsockname()[1]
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
(d / "release/services.json").write_text('{"light":{}}')
(d / "home.json").write_text(json.dumps({"time_zone": "Europe/Paris", "version": "2026.12.4", "listen": "127.0.0.1", "trial": True, "place": {"name": "Test", "latitude": 48.85, "longitude": 2.35, "elevation": 35, "radius": 100}}))
(d / "modules.json").write_text(json.dumps([{"name": "garden", "command": ["sleep", "1000"]}]))
user("Alice", "alice"); user("Guest", "guest", "guest")

def modes():
    """What the house keeps is for its user alone, whatever started Lava."""
    Phone(alice, "Kept", "k1"); time.sleep(2.5); files = [f for f in d.iterdir() if f.name in ("state.json", "home-assistant_v2.db")]
    check("its files cannot be read by others", len(files) == 2 and not any(f.stat().st_mode & 0o077 for f in files), {f.name: oct(f.stat().st_mode & 0o777) for f in files})

def templates():
    """One template, or one question, neither stops Lava nor holds it."""
    one = lambda t: raw("/api/template", {"template": t}, guest)
    for t in ("{{ is_state() }}", "{{ min() }}", "{{ float(value=1) }}", '{{ today_at(time_str="x") }}', "{{ 1 is divisibleby }}", "{{ (now().date() + timedelta(days=59000)) - (now().date() - timedelta(days=80000)) }}"):
        s, got = one(t); check(f"it stands after {t}", s in (200, 400) and raw("/auth/providers")[0] == 200, (s, got))
    slow = ("{% set n = namespace(a=[]) %}{% for i in range(20000) %}{% set n.a = n.a + ['" + "x" * 2000 + "' * 100] %}{% endfor %}", "{% set a=[1]*1000 %}{% set b=[a]*100000 %}{% set c=[b]*1000 %}{{ c|length }}", "{{ range(100000)|list|unique|list|length }}", "{% set n = namespace(a=[]) %}{% for i in range(15000) %}{% set n.a = [n.a] %}{% endfor %}{{ n.a }}")
    for t in slow: a = time.time(); s, got = one(t); check(f"no template takes a second: {t[:60]}", time.time() - a < 1 and s in (200, 400), (time.time() - a, s, got))
    for _ in range(60): one(slow[2])
    check("a guest does not have the automations read again", raw("/api/services/automation/reload", {}, guest)[0] == 401 and raw("/api/services/homeassistant/reload_all", {}, guest)[0] == 401)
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

def turns():
    """Nobody waits long for the questions of another, and none of them is refused."""
    global alice, guest
    def waits(seconds=3):
        """The longest that Alice waits meanwhile."""
        worst, end = 0, time.time() + seconds
        while time.time() < end: a = time.time(); s = raw("/api/", token=alice)[0]; worst = max(worst, time.time() - a if s == 200 else 99); time.sleep(.01)
        return worst
    past = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60)); names = [f"sensor.no_{i}" for i in range(1000)]
    w = Socket(guest); w.send([{"id": i + 1, "type": "history/history_during_period", "start_time": past, "entity_ids": names} for i in range(150)]); worst = waits(); check("150 long questions in one message hold nobody", worst < 1, worst)
    got = [m for m in w.listen(20 if worst < 1 else 1) if m["type"] == "result"]; check("each gets its answer, in order", [m["id"] for m in got] == list(range(1, 151)) and all(m["success"] for m in got), (len(got), got[-1:]))
    least, short = [], [f"s.{i}" for i in range(300)]   # long to answer, and short to send: all three begin together
    # Equal queues: when the first is through, the last one must not be far behind, however slow the machine is. The first rounds spend what the account had saved.
    while len(least) < 12 and (len(least) < 3 or min(least[-3:]) < 80):
        three = [Socket(guest) for _ in range(3)]; got = [0] * 3
        for s in three: s.send([{"id": i + 1, "type": "history/history_during_period", "start_time": past, "entity_ids": short} for i in range(100)])
        def read(k):
            while max(got) < 100: three[k].next(); got[k] += 1
        readers = [threading.Thread(target=read, args=(k,)) for k in range(3)]
        for r in readers: r.start()
        while max(got) < 100 and any(r.is_alive() for r in readers): time.sleep(.001)
        least.append(min(got))
        for r in readers: r.join()
    check("connections of one account share its time", min(least[-3:]) >= 80, least)
    those = [Socket(guest) for _ in range(5)]
    for s in those:
        for i in range(25): s.send({"id": i + 1, "type": "history/history_during_period", "start_time": past, "entity_ids": names})
    worst = waits(); check("nor do many messages on many connections", worst < 1, worst)
    stop(); start(); alice = sign_in("alice")["access_token"]; guest = sign_in("guest")["access_token"]
    w = Socket(guest); ids = lambda i: ["light.lampe_d_essai", f"light.x{i}"]
    w.send([{"id": i + 1, "type": "logbook/event_stream", "start_time": past, "entity_ids": ids(i)} for i in range(900)])
    got = [m for m in w.listen(8) if m["type"] == "result"]; check("900 logbooks are followed", len(got) == 900, len(got))
    a = time.time()
    for _ in range(40): raw("/api/services/light/toggle", {"entity_id": "light.lampe_d_essai"}, alice); w.listen(.001)
    took = time.time() - a; check("and 40 changes are told to them in no time", took < 3, took)
    check("they hear of it", sum(m["type"] == "event" and bool(m["event"].get("events")) for m in w.listen(3)) >= 900)
    w = Socket(guest); many = [f"sensor.with_a_rather_long_name_{i:04}" for i in range(1000)]; got = [w.call("subscribe_entities", entity_ids=many) for _ in range(60)]
    check("the names one connection follows have a limit", got[0]["success"] and not got[-1]["success"], got[-1])

def phones():
    """Two people give their phones the same name."""
    hers = Phone(alice, "Alice Phone", "a1"); hers.say("update_location", {"location_name": "home"}); state = lambda e: ask("/api/states/" + e, token=alice).get("state")
    his = Phone(guest, "Alice Phone", "g1", app_data={"push_url": "https://mobile-apps.home-assistant.io/x", "push_token": "t"}); his.say("update_location", {"location_name": "elsewhere"})
    check("the phone of somebody else with the same name moves nobody", state("device_tracker.alice_phone") == "home" and state("person.alice") == "home", (state("device_tracker.alice_phone"), state("person.alice")))
    check("it has a place of its own", state("device_tracker.alice_phone_2") == "elsewhere" and state("person.guest") == "elsewhere", state("device_tracker.alice_phone_2"))
    w = Socket(alice); names = w.call("get_services")["result"]["notify"]; check("and a name of its own to be notified by", {"mobile_app_alice_phone", "mobile_app_alice_phone_2"} <= set(names), names.keys())
    own = Phone(guest, "Guest Phone", "g2"); own.say("update_registration", {"device_name": "Alice Phone", "app_version": "2"}); own.say("update_location", {"location_name": "nowhere"})
    check("nor does one that takes this name later", state("device_tracker.alice_phone") == "home" and state("device_tracker.guest_phone") == "nowhere", state("device_tracker.guest_phone"))
    again = Phone(guest, "Renamed", "g1"); again.say("update_location", {"location_name": "back"}); check("a phone that registers again keeps its names", state("device_tracker.alice_phone_2") == "back")
    ask("/api/states/device_tracker.car", {"state": "home"}, alice); Phone(guest, "Car", "g3").say("update_location", {"location_name": "far"}); check("a phone does not take the place of a device", state("device_tracker.car") == "home", state("device_tracker.car"))
    time.sleep(2.5); w.call("config/entity_registry/update", entity_id="device_tracker.guest_phone", name="Called so"); time.sleep(2.5)
    check("a new name is kept at once", any(e["id"] == "device_tracker.guest_phone" and e["name"] == "Called so" for e in saved()["entities"]))
    # A house of before: names are only what the phones are called, and two people share one.
    stop(); s = saved(); old = [p for p in s["phones"] if p["device"] in ("a1", "g1", "g2")]
    for p, n in zip(old, ("Alice Phone", "Alice Phone", "Old Name")): p.update(name=n, place="", service="", push_url="https://mobile-apps.home-assistant.io/x")
    hooks = {p["device"]: p["webhook"] for p in old}; (d / "state.json").write_text(json.dumps(s)); start(); phone = Phone.__new__(Phone)
    for device, at in (("a1", "one"), ("g1", "two"), ("g2", "three")):
        phone.hook = hooks[device]; phone.say("update_registration", {"device_name": "New " + device, "app_version": "3"}); phone.say("update_location", {"location_name": at})
        check(f"the phone {device} of a house of before keeps its place", ask("/api/states/device_tracker." + ("guest_phone" if device == "g2" else "alice_phone"), token=sign_in("alice")["access_token"]).get("state") == at)
    names = Socket(sign_in("alice")["access_token"]).call("get_services")["result"]["notify"]; check("and the names it is notified by", {"mobile_app_alice_phone", "mobile_app_old_name"} <= set(names) and not any("new_" in n for n in names), names.keys())
    check("the log says that two people share one", "two people have a phone called" in log())

def paths():
    """An id is no path."""
    (base / "canary.json").write_text('{"secret":"canary"}'); (d / "covers/media_player.desk").write_text("a cover, of some length")
    for bad_id, file in (("/../state.json", "state"), ("/../../canary.json", "canary"), ("media_player.desk", "a cover"), ("light.Desk/x", ""), ("light.", ""), ("a.b.c", "")):
        at = f"/api/media_player_proxy/{bad_id}?z"; s, _ = raw("/api/states/" + bad_id, {"state": "on", "attributes": {"entity_picture": at}}, alice)
        check(f"{bad_id} is no way to a file", raw(at)[0] == 404 and (s == 400 or bad_id == "media_player.desk"), (s, raw(at)))
    stop(); s = saved(); e = dict(s["entities"][0]); e.update(id="/../modules", attrs={}); s["entities"] += [e, {**e, "id": "sensor.Old-Name é", "state": "kept"}]; (d / "state.json").write_text(json.dumps(s)); (d / "modules.json").write_text("[]"); (d / "registry").mkdir(exist_ok=True); start()
    token = sign_in("alice")["access_token"]; w = Socket(token); r = w.call("config/entity_registry/update", entity_id="/../modules", name="x")
    check("nor to write one, even for an entity that is already there", not r["success"] and (d / "modules.json").read_text() == "[]", (r, (d / "modules.json").read_text()[:80]))
    there = lambda: next((e for e in ask("/api/states", token=token) if e["entity_id"] == "sensor.Old-Name é"), {})
    check("a strange id that the house already has stays", there().get("state") == "kept" and w.call("config/entity_registry/update", entity_id="sensor.Old-Name é", name="Old")["success"], there())
    check("an id is made small, as in Home Assistant", ask("/api/states/sensor.Loud", {"state": "1"}, token).get("entity_id") == "sensor.loud")

def events():
    """What a phone may say happened."""
    w = Socket(alice); w.call("subscribe_events"); p = Phone(guest, "Teller", "t1"); w.listen(.3)
    for e in ("state_changed", "call_service", "automation_triggered", "entity_registry_updated", "homeassistant_stop", "logbook_entry", "zha_event", "garden_rain", "x" * 65, ""): p.say("fire_event", {"event_type": e, "event_data": {"entity_id": "lock.made_up", "new_state": {"state": "unlocked"}, "forged": 1}})
    got = [m["event"]["event_type"] for m in w.listen(.5) if "forged" in json.dumps(m)]; check("it does not speak for the house, nor for a module", got == [], got)
    fine = ("ios.action_fired", "mobile_app_notification_action", "tag_scanned", "my_own_event", "android.zone_entered")
    for e in fine: p.say("fire_event", {"event_type": e, "event_data": {"n": 1}})
    got = [m["event"]["event_type"] for m in w.listen(.5)]; check("its own events arrive", all(e in got for e in fine), got)
    check("the log says what was refused", "it may not fire the event state_changed" in log())

def lost_password():
    """A password that was lost is given again."""
    stop(); s = saved(); [u.update(picture="/api/image/serve/x/512x512") for u in s["users"]]; s["refresh"].append({"token": "", "client": "A program", "user": next(u["id"] for u in s["users"] if u["username"] == "guest"), "id": "0" * 32, "key": "k"}); (d / "state.json").write_text(json.dumps(s))
    start(); old = sign_in("guest"); admin = sign_in("alice"); stop()
    r = user("Somebody", "Guest", password="another-password"); s = saved(); g = next(u for u in s["users"] if u["username"] == "guest")
    check("a guest stays a guest, with their name and picture", not g["admin"] and g["name"] == "Guest" and g["picture"], g)
    check("it says what it did", b"guest has a new password and is a guest. Signed out: " in r.stdout and b"1 of them tokens made to last" in r.stdout, r)
    start(); again = lambda t: ask("/auth/token", {"grant_type": "refresh_token", "refresh_token": t["refresh_token"], "client_id": B + "/"}, form=True)
    check("who was signed in with it no longer is", again(old).get("error") == "invalid_grant", again(old)); check("the others still are", "access_token" in again(admin), again(admin))
    check("the new password opens, the old one does not", sign_in("guest", "another-password") and not sign_in("guest")); stop()
    check("a word it does not know changes nothing", user("Guest", "guest", "gest", password="yet-another-one").returncode == 2)
    user("Guest", "guest", "admin"); check("a role that is asked for is given", next(u for u in saved()["users"] if u["username"] == "guest")["admin"]); user("Guest", "guest", "guest"); check("and taken back", not next(u for u in saved()["users"] if u["username"] == "guest")["admin"])
    start()

def sessions():
    """Who is signed in, as the profile page of the interface shows it."""
    first, second = sign_in("guest"), sign_in("guest"); w = Socket(second["access_token"]); other = Socket(first["access_token"]); r = w.call("auth/refresh_tokens")
    mine = r.get("result") or []; keys = {"auth_provider_type", "client_icon", "client_id", "client_name", "created_at", "expire_at", "id", "is_current", "last_used_at", "last_used_ip", "type"}
    check("each sign-in is told as Home Assistant does", mine and all(set(t) == keys for t in mine) and sum(t["is_current"] for t in mine) == 1, r)
    if not mine: return
    now = next(t for t in mine if t["is_current"]); year = time.strftime("%Y-%m-%dT", time.gmtime())
    check("when it was made, when it served last, and from where", now["created_at"].startswith(year) and now["last_used_at"].startswith(year) and now["last_used_ip"] == "127.0.0.1" and now["type"] == "normal" and now["client_id"] == B + "/" and now["expire_at"], now)
    check("no secret is among it", first["refresh_token"] not in json.dumps(mine) and second["refresh_token"] not in json.dumps(mine))
    check("one that ends with time may be made to stay", w.call("auth/refresh_token_set_expiry", refresh_token_id=now["id"], enable_expiry=False)["success"] and next(t for t in w.call("auth/refresh_tokens")["result"] if t["is_current"])["expire_at"] is None)
    a = Socket(alice); check("nobody ends the sign-in of another", a.call("auth/delete_refresh_token", refresh_token_id=now["id"])["error"] == {"code": "invalid_token_id", "message": "Received invalid token"})
    w.call("auth/delete_all_refresh_tokens", delete_current_token=False); check("all the others end at once, and their connections", [t["id"] for t in w.call("auth/refresh_tokens")["result"]] == [now["id"]] and other.closed())
    check("with what they had opened", raw("/api/", token=first["access_token"])[0] == 401 and raw("/api/", token=second["access_token"])[0] == 200)
    check("one ends its own", w.call("auth/delete_refresh_token", refresh_token_id=now["id"])["success"] and w.closed())
    # Of before: no id, no date. And a token made to last, signed as Home Assistant signs.
    import hashlib, hmac; b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"="); stop(); s = saved(); g = next(u["id"] for u in s["users"] if u["username"] == "guest")
    s["refresh"] += [{"token": "f" * 128, "client": B + "/", "user": g}, {"token": "", "client": "A program", "user": g, "id": "ab" * 16, "key": "signs"}, {"token": "e" * 128, "client": B + "/", "user": g, "id": "cd" * 16, "until": 1}]; (d / "state.json").write_text(json.dumps(s)); start()
    body = b(b'{"alg":"HS256","typ":"JWT"}') + b"." + b(json.dumps({"iss": "ab" * 16, "iat": 1, "exp": 4102444800}).encode()); jwt = (body + b"." + b(hmac.new(b"signs", body, hashlib.sha256).digest())).decode()
    r = ask("/auth/token", {"grant_type": "refresh_token", "refresh_token": "f" * 128, "client_id": B + "/"}, form=True); check("a sign-in of before this version still serves", "access_token" in r, r); w = Socket(r["access_token"]); raw("/api/", token=jwt, headers={"X-Forwarded-For": "192.0.2.7"})
    t = {x["client_name"]: x for x in w.call("auth/refresh_tokens")["result"]}; check("a token made to last is told by its name, with its last use", t["A program"]["type"] == "long_lived_access_token" and t["A program"]["last_used_ip"] == "192.0.2.7" and t["A program"]["client_id"] is None, t); check("one that nobody used for too long is over", len(t) == 2, t)
    held = Socket(jwt); w.call("auth/delete_refresh_token", refresh_token_id="ab" * 16); check("it can be ended too", raw("/api/", token=jwt)[0] == 401 and held.closed())

def listening():
    """What a guest may hear."""
    g, a = Socket(guest), Socket(alice); r = g.call("subscribe_events"); check("not every event", r.get("error") == {"code": "unauthorized", "message": "Unauthorized"}, r)
    check("nor the calls to services", not g.call("subscribe_events", event_type="call_service")["success"]); check("who administers may", a.call("subscribe_events")["success"])
    kinds = ("state_changed", "entity_registry_updated", "device_registry_updated", "area_registry_updated", "lovelace_updated", "themes_updated", "panels_updated", "service_registered", "core_config_updated", "component_loaded")
    check("those the interface needs, yes", all(g.call("subscribe_events", event_type=k)["success"] for k in kinds)); g.call("subscribe_entities"); g.listen(.2)
    a.call("call_service", domain="persistent_notification", service="create", service_data={"message": "for Alice"}); a.call("call_service", domain="light", service="toggle", service_data={"entity_id": "light.lampe_d_essai"})
    heard = json.dumps(g.listen(.5)); check("a guest hears the lamp, and not what was said to somebody else", "light.lampe_d_essai" in heard and "for Alice" not in heard, heard); check("who administers hears both", "for Alice" in json.dumps(a.listen(.5)))

def journal():
    """Nobody writes the log in the name of Lava, nor without end."""
    w = Socket(guest); say = lambda m: w.call("call_service", domain="system_log", service="write", service_data={"message": m})["success"]
    def written(what):
        """Waits for the log, which comes just after the answer."""
        end = time.time() + 5
        while what not in log() and time.time() < end: time.sleep(.02)
    say("one\nlava: forged line\r\x1b[2Jtwo\u2028three\u0085four"); written("four"); check("a message is one line", "lava: forged" not in "".join("|" + x for x in log().split("\n") if x.startswith("lava: forged")) and "one\\nlava: forged line\\r?[2Jtwo?three?four" in log(), log()[-300:])
    say("é" * 100000); written("éé"); check("and not a long one", max(map(len, log().split("\n"))) < 1200)
    before = log().count("\n"); [say(f"again {i}") for i in range(300)]; written("left out"); check("nor one of many", "left out" in log() and log().count("\n") - before <= 62, log().count("\n") - before)
    Phone(guest, "Two\nlava: forged name", "l1").say("fire_event", {"event_type": "state_changed"}); time.sleep(.5); check("nor does the name of a phone", "\nlava: forged name" not in log())

def disk():
    """An account fills neither the disk nor the memory."""
    p = Phone(guest, "Filler", "d1"); size = lambda: sum(f.stat().st_size for f in d.glob("home-assistant_v2.db*")); before = size()
    for i in range(40): p.say("fire_event", {"event_type": "my_own", "event_data": {"x": f"{i}" + "y" * 2800000}})
    time.sleep(6); check("forty events of 2.8 MB do not stay", size() - before < 3e6, size() - before)
    for i in range(700): p.say("fire_event", {"event_type": "my_own", "event_data": {"x": f"{i}" + "y" * 30000}})
    time.sleep(6); check("nor do many that are shorter, beyond a share", size() - before < 25e6, size() - before); check("which the log says", "write too much" in log())
    raw("/api/services/light/toggle", {"entity_id": "light.lampe_d_essai"}, alice); began = time.time(); n = 0
    while not n and time.time() - began < 45: time.sleep(.5); n = sqlite3.connect(f"file:{d}/home-assistant_v2.db?mode=ro", uri=True).execute("select count(*) from states s join states_meta m using(metadata_id) where m.entity_id='light.lampe_d_essai' and last_updated_ts>?", (began - 1,)).fetchone()[0]
    check("the history of the others goes on", n == 1, log()[-400:])
    made = [json.loads(p.sensor(f"s{i}", attributes={"x": "z" * 9000})[1]).get("success") for i in range(520)]; check("a phone has 500 sensors at most", made.count(True) == 500, made.count(True))
    state = lambda e: ask("/api/states/" + e, token=alice); check("the attributes it may keep have a limit", "x" in state("sensor.filler_s1")["attributes"] and "x" not in state("sensor.filler_s499")["attributes"])
    p.say("update_sensor_states", [{"type": "sensor", "unique_id": "s1", "state": "w" * 300}, {"type": "sensor", "unique_id": "s2", "state": "é" * 255}]); check("a state has 255 characters", state("sensor.filler_s1")["state"] == "unknown" and state("sensor.filler_s2")["state"] == "é" * 255, state("sensor.filler_s1")["state"])
    got = [Phone(guest, f"Phone {i}", f"many{i}").hook != "" for i in range(40)]; check("a person has thirty phones at most", not got[-1] and got[0], got.count(True)); check("one that is known registers again", Phone(guest, "Filler", "d1").hook)
    for i in range(300): raw("/api/services/persistent_notification/create", {"message": "m" * 100000, "notification_id": f"n{i}"}, guest)
    w = Socket(alice); w.call("persistent_notification/subscribe"); w.listen(.3) if not w.heard else 0; w = Socket(alice); w.n += 1; w.send({"id": w.n, "type": "persistent_notification/subscribe"}); now = next(m["event"]["notifications"] for m in w.listen(1) if m["type"] == "event"); check("two hundred notices at most, and short", len(now) <= 200 and len(json.dumps(now)) < 7e6, (len(now), len(json.dumps(now))))

def places():
    """Nobody takes all the connections, nor all the time of the sign-ins."""
    global alice, guest
    stop(); start(); alice = sign_in("alice")["access_token"]; mine = sign_in("guest"); guest = mine["access_token"]
    first = Socket(alice); many = [Socket(guest) for _ in range(60)]; time.sleep(.3)
    def alive(s):
        try: return s.call("ping")["type"] == "pong"
        except (OSError, EOFError): return False
    n = sum(map(alive, many)); check("one account keeps forty connections, the last ones", n == 40 and alive(many[-1]), n); check("and those of the others stay", alive(first) and raw("/api/", token=alice)[0] == 200)
    again = [ask("/auth/token", {"grant_type": "refresh_token", "refresh_token": mine["refresh_token"], "client_id": B + "/"}, form=True)["access_token"] for _ in range(50)]
    ok = [raw("/api/", token=t)[0] == 200 for t in again]; check("one sign-in has twenty tokens at a time, the last ones", ok == [False] * 30 + [True] * 20, ok.count(True))
    guest = again[-1]
    def enter(name):
        f = ask("/auth/login_flow", {"client_id": B + "/", "handler": ["homeassistant", None], "redirect_uri": B + "/"}); return "result" in ask("/auth/login_flow/" + f["flow_id"], {"client_id": B + "/", "username": name, "password": "test-password"})
    got = [enter("guest") for _ in range(20)]; check("one account signs in ten times a minute", got == [True] * 9 + [False] * 11 and enter("alice"), got)
    p = Phone(guest, "Looker", "l1"); p.sensor("view", attributes={"entity_picture": "/api/image_proxy/sensor.looker_view?token=abc"}); check("a phone registers", "entity_picture" in ask("/api/states/sensor.looker_view", token=alice).get("attributes", {})); got = raw("/api/image_proxy/sensor.looker_view?token=abc")[0]; check("the sensor of a phone does not open the camera", got == 404, got)
    # A module that comes while Lava runs.
    w = Socket(alice); w.call("subscribe_events"); (d / "modules.json").write_text(json.dumps([{"name": n, "command": ["sleep", "1000"]} for n in ("garden", "shed")])); time.sleep(3)
    for e in ("shed_open", "my_shed"): p.say("fire_event", {"event_type": e, "event_data": {"n": 1}})
    got = [m["event"]["event_type"] for m in w.listen(.5) if m.get("event", {}).get("event_type", "").endswith(("_open", "_shed"))]; check("nor does a phone speak for a module that came while Lava runs", got == ["my_shed"], got)

try:
    start(); alice = sign_in("alice")["access_token"]; guest = sign_in("guest")["access_token"]
    only = os.environ.get("ONLY", "").split()
    for part in (modes, templates, turns, phones, events, paths, lost_password, sessions, listening, journal, disk, places):
        if only and part.__name__ not in only: continue
        # A minute has only so many sign-ins for one account.
        if raw("/api/", token=alice)[0] != 200: alice = sign_in("alice")["access_token"]
        if raw("/api/", token=guest)[0] != 200: guest = sign_in("guest")["access_token"]
        print("----", part.__doc__, flush=True)
        try: part()
        except Exception as e: check(part.__name__, False, repr(e))
        if server.poll() is not None or raw("/auth/providers", wait=5)[0] != 200:
            check("the server still answers", False, log()[-300:]); server.kill(); server.wait(); start(); alice = sign_in("alice")["access_token"]; guest = sign_in("guest")["access_token"]
finally:
    server.kill(); server.wait(); shutil.rmtree(base, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
