"""A speaker that does not exist, to check that Lava hears what speakers tell it.   python sonos_test.py"""
import http.client, http.server, json, os, re, shutil, subprocess, threading, time
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/.."); D, PORT = "build/check-sonos", 18181
state, asked, back = {"play": "PLAYING"}, [], {}

class Speaker(http.server.BaseHTTPRequestHandler):
    def answer(self, body=b"", **heads):
        self.send_response(200)
        for k, v in {**heads, "Content-Length": len(body)}.items(): self.send_header(k, str(v))
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"])); asked.append(self.headers.get("SOAPACTION", ""))
        self.answer(f"<r><CurrentTransportState>{state['play']}</CurrentTransportState><PlayMode>NORMAL</PlayMode><TrackURI>x</TrackURI><TrackDuration>0:03:00</TrackDuration><RelTime>0:01:00</RelTime><CurrentURI>x</CurrentURI><CurrentVolume>20</CurrentVolume><CurrentMute>0</CurrentMute></r>".encode())
    def do_SUBSCRIBE(self):
        m = re.search(r"<http://[^/]*(/[^>]*)>", self.headers.get("CALLBACK", ""))
        if m: back[m[1].rsplit("/", 1)[1]] = m[1]
        self.answer(SID="uuid:x")
    def do_GET(self): self.answer(b"<r/>")
    def log_message(self, *_): pass

shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
json.dump({"time_zone": "Europe/Paris", "version": "2026.12.4", "listen": "127.0.0.2", "announce": False, "place": {"name": "Test", "latitude": 48.85, "longitude": 2.35, "elevation": 35, "radius": 100}}, open(D + "/home.json", "w"))
json.dump({"names": {}, "sonos": [{"host": "127.0.0.1", "uid": "RINCON_1", "model": "One", "entities": {"player": "media_player.test"}}]}, open(D + "/devices.json", "w"))
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 1400), Speaker).serve_forever, daemon=True).start()
lava = subprocess.Popen(["./build/lava", "serve", D, "web", "release", str(PORT)], stdout=open(D + "/log", "w"), stderr=subprocess.STDOUT)
def tell(path):
    c = http.client.HTTPConnection("127.0.0.2", PORT, timeout=5); c.request("NOTIFY", path, "<e/>"); return c.getresponse().status
try:
    for _ in range(100):
        if "AVTransport" in back: break
        time.sleep(0.2)
    assert "AVTransport" in back, "Lava never asked to be told"
    time.sleep(1.5); before = len(asked); time.sleep(1); assert len(asked) == before, "it still asks by itself"
    assert tell("/api/lava/sonos/" + "0" * 48 + "/0/AVTransport") == 404, "a wrong secret is heard"
    time.sleep(1); assert len(asked) == before, "a wrong secret makes it ask"
    assert tell(back["AVTransport"]) == 200; time.sleep(1)
    assert len(asked) > before, "it was told, and did not ask"
    print("all good")
finally: lava.terminate(); lava.wait()
