"""What the network may do to a fresh server: a big message to the Apple bridge, covers that point inside the house, guessed passwords, taken places.
Needs build/lava only, and port 1400 of 127.0.0.9, where the speaker that does not exist is.   python3 ref/net_test.py [LAVA] [PORT]   It uses PORT and the two after it."""
import html, http.client, http.server, json, os, pathlib, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.parse
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
WEB = int(sys.argv[2]) if len(sys.argv) > 2 else 18190
APPLE, INNER, HERE, SPEAKER, PROXY = WEB + 1, WEB + 2, "127.0.0.2", "127.0.0.9", "127.0.0.5"
d, bad = pathlib.Path(tempfile.mkdtemp()), 0
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")

def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:300], flush=True)

def ask(path, body=None, source="127.0.0.1", form=False, **head):
    c = http.client.HTTPConnection(HERE, WEB, timeout=30, source_address=(source, 0))
    head = {k.replace("_", "-"): v for k, v in head.items()}
    if not form: head["Content-Type"] = "application/json"
    c.request("GET" if body is None else "POST", path, None if body is None else urllib.parse.urlencode(body) if form else json.dumps(body), head)
    r = c.getresponse(); got = r.read(); c.close()
    return r.status, r.getheader("Content-Type"), got

def until(what, seconds=6):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if what(): return True
        except (OSError, KeyError, http.client.HTTPException): pass
        time.sleep(.05)
    return False

def sign_in(name, password, source="127.0.0.1", told=""):
    """The code of the sign-in, or "" when the door stays closed."""
    client, head = f"http://{HERE}:{WEB}/", {"X_Forwarded_For": told} if told else {}
    flow = json.loads(ask("/auth/login_flow", {"client_id": client, "handler": ["homeassistant", None], "redirect_uri": client}, source, **head)[2])["flow_id"]
    return json.loads(ask("/auth/login_flow/" + flow, {"client_id": client, "username": name, "password": password}, source, **head)[2]).get("result", "")

# ---- a speaker, and what nobody should reach through it ----

playing, back, reached = {"art": "", "title": "0"}, {}, []
class Quiet(http.server.BaseHTTPRequestHandler):
    def answer(self, body=b"", status=200, **heads):
        self.send_response(status)
        for k, v in {**heads, "Content-Length": len(body)}.items(): self.send_header(k, str(v))
        self.end_headers(); self.wfile.write(body)
    def log_message(self, *_): pass
class Speaker(Quiet):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        about = html.escape(f"<item><dc:title>{playing['title']}</dc:title><upnp:albumArtURI>{html.escape(playing['art'])}</upnp:albumArtURI></item>")
        self.answer(f"<r><CurrentTransportState>PLAYING</CurrentTransportState><PlayMode>NORMAL</PlayMode><TrackURI>x</TrackURI><TrackMetaData>{about}</TrackMetaData><TrackDuration>0:03:00</TrackDuration><RelTime>0:01:00</RelTime></r>".encode())
    def do_SUBSCRIBE(self):
        path = "/" + self.headers.get("CALLBACK", "").strip("<>").split("/", 3)[-1]   # of <http://HOST/path>
        back[path.rsplit("/", 1)[1]] = path
        self.answer(SID="uuid:x")
    def do_GET(self):
        if self.path == "/away": self.answer(b"", 302, Location=f"http://127.0.0.1:{INNER}/secret")
        else: self.answer(JPEG if self.path == "/cover" else b"<html>not a picture, at all</html>")
class Inner(Quiet):
    def do_GET(self): reached.append(self.path); self.answer(JPEG)
for at, kind in [((SPEAKER, 1400), Speaker), (("127.0.0.1", INNER), Inner)]:
    threading.Thread(target=http.server.ThreadingHTTPServer(at, kind).serve_forever, daemon=True).start()

# ---- the house ----

for x in ("web", "release"): (d / x).mkdir()
home = {"time_zone": "Europe/Paris", "version": "2026.12.4", "listen": HERE, "proxies": [PROXY], "place": {"name": "Test", "latitude": 48.85, "longitude": 2.35, "elevation": 35, "radius": 100}}
(d / "home.json").write_text(json.dumps(home))
(d / "devices.json").write_text(json.dumps({"names": {}, "sonos": [{"host": SPEAKER, "uid": "RINCON_1", "model": "One", "entities": {"": "media_player.test"}}]}))
(d / "bridge.json").write_text(json.dumps({"name": "Test", "port": APPLE, "mac": "02:00:00:00:00:01", "setup": "ABCD", "pin": "123-45-678", "seed": "01" * 32}))
(d / "accessories.json").write_text("[]")
for name in ("alice", "bob"): subprocess.run([lava, "user", str(d), name, name], input=f"rightful-{name}".encode(), check=True)
state = json.loads((d / "state.json").read_text())
state["entities"].append({"id": "media_player.test", "name": "Test", "platform": "sonos", "device": "", "state": "idle", "attrs": {}, "changed": 0, "updated": 0, "context": "", "by": ""})
(d / "state.json").write_text(json.dumps(state))
server = subprocess.Popen([lava, "serve", str(d), str(d / "web"), str(d / "release"), str(WEB)], stdout=open(d / "log", "w"), stderr=subprocess.STDOUT)
try:
    if not until(lambda: ask("/auth/providers")[0] == 200): sys.exit("the server does not start: " + (d / "log").read_text())

    # ---- the Apple bridge ----
    def knock(body, path="/pair-verify"):
        s = socket.create_connection((HERE, APPLE), timeout=60); began = time.time()
        try: s.sendall(f"POST {path} HTTP/1.1\r\nContent-Type: application/pairing+tlv8\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body); got = s.recv(4096)
        except OSError: got = b""
        s.close(); return got, time.time() - began
    check("the bridge answers a message of its size", b"200 OK" in knock(bytes([6, 1, 1, 3, 32]) + bytes(32))[0])
    print("     the first step of a pairing took %d ms" % (knock(bytes([6, 1, 1, 0, 1, 0]), "/pair-setup")[1] * 1000))
    big = (bytes([6, 255]) + bytes(255)) * 2040 + bytes([6, 0]) * 260000
    t = threading.Thread(target=knock, args=(big,)); t.start(); time.sleep(.15); began = time.time(); ask("/auth/providers"); took = time.time() - began; t.join()
    check("a message of a megabyte to the bridge holds up nobody", took < .5, f"the web port was silent for {took:.2f} s")

    # ---- the passwords ----
    def took(name): began = time.time(); sign_in(name, "wrong", "127.0.0.3"); return time.time() - began
    known, unknown = min(took("alice") for _ in range(2)), min(took("nobody") for _ in range(2))
    check("the time does not tell who has an account", unknown > known / 2, f"{known * 1000:.0f} ms for a name of the house, {unknown * 1000:.0f} ms for another")
    code = sign_in("alice", "rightful-alice", PROXY, "192.0.2.1"); check("a person signs in through a proxy", code)
    client = f"http://{HERE}:{WEB}/"; token = json.loads(ask("/auth/token", {"grant_type": "authorization_code", "code": code, "client_id": client}, form=True)[2])["access_token"]
    for i in range(5): sign_in(f"none{i}", "wrong", PROXY, "192.0.2.66")
    check("who guesses through a proxy closes the door to themselves", not sign_in("bob", "rightful-bob", PROXY, "192.0.2.66"))
    check("and not to the others behind it", sign_in("bob", "rightful-bob", PROXY, "192.0.2.2"))
    check("who is no proxy is not believed", not any(sign_in(f"nobody{i}", "wrong", "127.0.0.4", f"192.0.2.{i}") for i in range(100, 105)) and not sign_in("bob", "rightful-bob", "127.0.0.4", "192.0.2.3"))
    began = time.time()
    for i in range(60): sign_in("alice", "wrong", told=f"198.51.100.{i}")
    took = time.time() - began
    check("sixty guesses from sixty addresses do not get sixty checks", took < 60 * known / 2, f"{took:.1f} s, {known * 1000:.0f} ms each")
    check("who already signed in still does", sign_in("alice", "rightful-alice", PROXY, "192.0.2.1"))

    # ---- the covers ----
    check("the speaker tells Lava what plays", until(lambda: "AVTransport" in back))
    def play(art):
        """What the interface gets for this cover."""
        playing.update(art=art, title=str(int(playing["title"]) + 1)); attrs = {}
        def heard():
            c = http.client.HTTPConnection(HERE, WEB, timeout=5, source_address=(SPEAKER, 0)); c.request("NOTIFY", back["AVTransport"], "<e/>"); c.getresponse().read(); c.close(); time.sleep(.3)
            attrs.update(json.loads(ask("/api/states/media_player.test", Authorization="Bearer " + token)[2])["attributes"]); return attrs.get("media_title") == playing["title"]
        if not until(heard): return "never heard"
        return ask(attrs["entity_picture"])[1:] if attrs.get("entity_picture") else None
    check("a cover of the speaker is shown", play("/cover") == ("image/jpeg", JPEG))
    for art in (f"http://127.0.0.1:{INNER}/secret", f"http://localhost:{INNER}/secret", f"http://2130706433:{INNER}/secret", f"http://[::ffff:127.0.0.1]:{INNER}/secret", "/away", "/page"):
        got = play(art); check(f"no picture from {art}", got is None, got)
    check("nothing of the house was asked through the speaker", not reached, reached)

    # ---- the places ----
    idle = []
    for n in range(4):
        for _ in range(64):
            try: idle.append(socket.create_connection((HERE, WEB), timeout=5, source_address=(f"127.0.0.1{n + 1}", 0)))
            except OSError: pass
    time.sleep(.5)
    try: got = ask("/auth/providers", source="127.0.0.20")[0]
    except (OSError, http.client.HTTPException) as e: got = repr(e)
    check("four addresses that take every place keep nobody out", got == 200, got)
    for s in idle: s.close()
    time.sleep(.5); idle = [socket.create_connection((HERE, WEB), timeout=5, source_address=(PROXY, 0)) for _ in range(192)]; time.sleep(.5)
    try: got = ask("/auth/providers", source=PROXY)[0]
    except (OSError, http.client.HTTPException) as e: got = repr(e)
    check("one that holds the places of a proxy does not keep out the others behind it", got == 200, got)
    for s in idle: s.close()
    check("the server still stands", server.poll() is None and until(lambda: ask("/auth/providers")[0] == 200))
finally:
    server.terminate(); server.wait()
    if bad: print((d / "log").read_text()[-2000:])
    shutil.rmtree(d, ignore_errors=True)
sys.exit(f"{bad} wrong" if bad else 0)
