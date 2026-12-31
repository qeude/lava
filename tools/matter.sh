#!/bin/sh
# Pairs, lists and removes Matter devices, on the machine where matterjs-server runs. Lava sees them come and go by itself.
#   tools/matter.sh pair CODE      the 11 or 21 digits, or the MT:... of the QR code; the device must be on the network and ready to pair
#   tools/matter.sh list
#   tools/matter.sh remove NODE    NODE is the number `list` gives
# MATTER_URL says where the server is, when it is not ws://127.0.0.1:5580/ws. ssh works too: ssh HOST 'sh -s list' < tools/matter.sh
case "$1:$#" in pair:2|remove:2|list:1) ;; *) echo "usage: matter.sh pair CODE | list | remove NODE" >&2; exit 2 ;; esac
exec python3 -c '
import base64, json, os, socket, struct, sys
from urllib.parse import urlsplit
def stop(why): sys.exit("matter.sh: " + why)
what, arg = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
u = urlsplit(os.environ.get("MATTER_URL", "ws://127.0.0.1:5580/ws"))
try: s = socket.create_connection((u.hostname, u.port or 80), 10)
except OSError as e: stop(f"no Matter server at {u.geturl()}: {e}")
s.settimeout(300); f = s.makefile("rb")
s.sendall(f"GET {u.path or chr(47)} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\n\r\n".encode())
if b" 101 " not in f.readline(): stop("this is not a WebSocket server")
while f.readline().strip(): pass
def send(op, data):
    n, key = len(data), os.urandom(4)
    s.sendall(bytes([128 | op, 128 | (n if n < 126 else 126)]) + (struct.pack(">H", n) if n > 125 else b"") + key + bytes(b ^ key[i % 4] for i, b in enumerate(data)))
def read():
    whole = b""
    while True:
        head = f.read(2)
        if len(head) < 2: stop("the server hung up")
        n = head[1] & 127
        if n > 125: n = struct.unpack(">H" if n == 126 else ">Q", f.read(2 if n == 126 else 8))[0]
        data = f.read(n); op = head[0] & 15
        if op == 9: send(10, data)
        elif op == 8: stop("the server hung up")
        elif op < 3:
            whole += data
            if head[0] & 128: return json.loads(whole)
def ask(command, **args):
    send(1, json.dumps({"message_id": "1", "command": command, "args": args}).encode())
    while True:
        m = read()
        if m.get("message_id") != "1": continue
        if "error_code" in m: stop(m.get("details") or "error " + str(m["error_code"]))
        return m["result"]
def told(n):
    a = n["attributes"]; name = a.get("0/40/5") or a.get("0/40/14") or a.get("0/40/3") or "?"
    return "%4s  %-6s  %s (%s %s)" % (n["node_id"], "there" if n["available"] else "absent", name, a.get("0/40/1") or "?", a.get("0/40/3") or "")
try:
    read()
    if what == "pair": print("pairing, up to a few minutes..."); print(told(ask("commission_with_code", code=arg, network_only=True)))
    elif what == "list": print("\n".join(told(n) for n in ask("get_nodes")) or "no device")
    else:
        if not arg.isdigit(): stop("NODE is a number")
        ask("remove_node", node_id=int(arg)); print(f"node {arg} removed")
except (TimeoutError, socket.timeout): stop("no answer")
' "$@"
