#!/bin/sh
# Pairs, lists and removes Matter devices, on the machine where Lava runs. The house sees them come and go by itself.
#   tools/matter.sh pair CODE      the 11 or 21 digits, or the MT:... of the QR code; the device must be on the network and ready to pair
#   tools/matter.sh list
#   tools/matter.sh remove NODE    NODE is the number `list` gives
# LAVA_HOUSE is the folder of the house, ~/lava/house if not said; LAVA_PORT its port, 8123. ssh works too: ssh HOST 'sh -s list' < tools/matter.sh
case "$1:$#" in pair:2|remove:2|list:1) ;; *) echo "usage: matter.sh pair CODE | list | remove NODE" >&2; exit 2 ;; esac
exec python3 -c '
import base64, hashlib, hmac, json, os, socket, struct, sys, time, urllib.error, urllib.parse, urllib.request
def stop(why): sys.exit("matter.sh: " + why)
what, arg = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
house, port = os.environ.get("LAVA_HOUSE", os.path.expanduser("~/lava/house")), int(os.environ.get("LAVA_PORT", "8123"))
# Who can read the folder of the house may speak for whoever rules it.
try: kept = json.load(open(house + "/state.json"))
except OSError as e: stop(f"no house there: {e}")
chiefs = [u["id"] for u in kept["users"] if u["admin"]]
text = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def signed(r):
    if r["token"]:
        ask = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": r["token"], "client_id": r["client"]}).encode()
        return json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/auth/token", ask, 10))["access_token"]
    now = int(time.time())
    t = text(b"{\"alg\":\"HS256\",\"typ\":\"JWT\"}") + "." + text(json.dumps({"iss": r["id"], "iat": now, "exp": now + 600}).encode())
    return t + "." + text(hmac.new(r["key"].encode(), t.encode(), hashlib.sha256).digest())
ticket = None
for r in kept["refresh"]:
    if ticket or r["user"] not in chiefs: continue
    try: ticket = signed(r)
    except urllib.error.HTTPError: pass
    except OSError as e: stop(f"Lava does not answer on port {port}: {e}")
if not ticket: stop("nobody who rules the house has ever signed in")
try: s = socket.create_connection(("127.0.0.1", port), 10)
except OSError as e: stop(f"Lava does not answer on port {port}: {e}")
s.settimeout(300); f = s.makefile("rb")
s.sendall(f"GET /api/websocket HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n\r\n".encode())
if b" 101 " not in f.readline(): stop("this is not Lava")
while f.readline().strip(): pass
def send(op, data):
    n, mask = len(data), os.urandom(4)
    s.sendall(bytes([128 | op, 128 | (n if n < 126 else 126)]) + (struct.pack(">H", n) if n > 125 else b"") + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
def read():
    whole = b""
    while True:
        head = f.read(2)
        if len(head) < 2: stop("Lava hung up")
        n = head[1] & 127
        if n > 125: n = struct.unpack(">H" if n == 126 else ">Q", f.read(2 if n == 126 else 8))[0]
        data = f.read(n); op = head[0] & 15
        if op == 9: send(10, data)
        elif op == 8: stop("Lava hung up")
        elif op < 3:
            whole += data
            if head[0] & 128: return json.loads(whole)
def ask(kind, **more):
    send(1, json.dumps({"id": 1, "type": "matter/" + kind, **more}).encode())
    while True:
        m = read()
        if isinstance(m, list) or m.get("id") != 1: continue
        if not m.get("success"): stop(m["error"]["message"])
        return m["result"]
def told(n):
    a = n["attributes"]; name = a.get("0/40/5") or a.get("0/40/3") or "?"
    return "%4s  %-6s  %s (%s %s)" % (n["node_id"], "there" if n["available"] else "absent", name, a.get("0/40/1") or "?", a.get("0/40/3") or "")
try:
    read(); send(1, json.dumps({"type": "auth", "access_token": ticket}).encode())
    if read()["type"] != "auth_ok": stop("Lava refuses the ticket")
    if what == "pair":
        before = {n["node_id"] for n in ask("nodes")}
        print("pairing, up to a few minutes...", flush=True); ask("commission", code=arg)
        print("\n".join(told(n) for n in ask("nodes") if n["node_id"] not in before))
    elif what == "list": print("\n".join(told(n) for n in ask("nodes")) or "no device")
    else:
        if not arg.isdigit(): stop("NODE is a number")
        ask("remove_node", node_id=int(arg)); print(f"node {arg} removed")
except (TimeoutError, socket.timeout): stop("no answer")
' "$@"
