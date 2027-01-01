# A Bambu Lab printer on this machine, to try src/printer.blood without one: MQTT on 8883, the camera on 6000 and the card on 990 (which takes the right to open it), over TLS 1.2, with a certificate of its own.
# Usage: bambu_sim.py DIR [HOST]     DIR gets bambu.pem, to put in the release folder of the Lava under test. Serial SIM00000000001, code 12345678.
# Each line on standard input is a change of its state, in JSON; "off" cuts every line, "signed" asks for signed orders. It prints the orders it gets.
import io, json, os, socket, ssl, struct, subprocess, sys, threading, time, zipfile
DIR, HOST = sys.argv[1], (sys.argv[2:] or ['127.0.0.1'])[0]
SERIAL, CODE = 'SIM00000000001', '12345678'
def ssl_do(*a): subprocess.run(['openssl', *a], check=True, capture_output=True, cwd=DIR)
if not os.path.exists(DIR + '/sim.pem'):
    ssl_do('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '3650', '-keyout', 'ca.key', '-out', 'bambu.pem', '-subj', '/C=CN/O=Test/CN=Test CA')
    ssl_do('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'sim.key', '-out', 'sim.csr', '-subj', '/CN=' + SERIAL)
    ssl_do('x509', '-req', '-in', 'sim.csr', '-CA', 'bambu.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-days', '3650', '-out', 'sim.pem')
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.maximum_version = ssl.TLSVersion.TLSv1_2; ctx.load_cert_chain(DIR + '/sim.pem', DIR + '/sim.key')
tray = lambda i, kind, color, tag, left: {'id': str(i), 'tray_type': kind.split(' ')[0], 'tray_sub_brands': kind, 'tray_color': color, 'tag_uid': tag, 'remain': left}
state = {'gcode_state': 'IDLE', 'stg_cur': 0, 'mc_percent': 0, 'mc_remaining_time': 0, 'subtask_name': '', 'layer_num': 0, 'total_layer_num': 0, 'nozzle_temper': 21.0, 'nozzle_target_temper': 0, 'bed_temper': 21.0, 'bed_target_temper': 0, 'spd_lvl': 2, 'wifi_signal': '-53dBm', 'print_error': 0, 'hms': [], 'flag3': 0x1b628f,
         'lights_report': [{'node': 'chamber_light', 'mode': 'off'}], 'vt_tray': {'id': '254', 'tray_type': '', 'tray_color': '00000000', 'remain': 0},
         'ams': {'tray_now': '255', 'ams': [{'id': '0', 'tray': [tray(0, 'PLA Basic', '000000FF', 'FED8', 100), tray(1, 'PLA', '18C241FF', '00', 100), tray(2, 'PLA Basic', 'FFFFFFFF', '8EAF', 62), {'id': '3'}]}]}}
lines, lock = [], threading.Lock()
def text(s): return struct.pack('>H', len(s)) + s
def packet(head, body):
    n, size = len(body), b''
    while True:
        b, n = n & 127, n >> 7; size += bytes([b | (128 if n else 0)])
        if not n: return bytes([head]) + size + body
def say(c, d): c.sendall(packet(0x30, text(f'device/{SERIAL}/report'.encode()) + json.dumps(d).encode()))
def change(d):
    with lock:
        state.update({k: {**state[k], **v} if k == 'ams' else v for k, v in d.items()})
        for c in list(lines):
            try: say(c, {'print': {'command': 'push_status', 'msg': 1, **d}})
            except OSError: lines.remove(c)
def exact(c, n):
    b = b''
    while len(b) < n:
        d = c.recv(n - len(b))
        if not d: raise OSError
        b += d
    return b
def talk(c):
    while True:
        head, n, shift = exact(c, 1)[0], 0, 0
        while True:
            b = exact(c, 1)[0]; n |= (b & 127) << shift; shift += 7
            if b < 128: break
        body = exact(c, n); kind = head >> 4
        if kind == 1:
            at, got = 10, []
            while at < len(body): k = struct.unpack('>H', body[at:at + 2])[0]; got.append(body[at + 2:at + 2 + k].decode()); at += 2 + k
            good = got[1:] == ['bblp', CODE]; c.sendall(bytes([0x20, 2, 0, 0 if good else 5]))
            if not good: print('wrong code', flush=True); return
        elif kind == 8: c.sendall(bytes([0x90, 3]) + body[:2] + b'\0'); lines.append(c)
        elif kind == 12: c.sendall(b'\xd0\0')
        elif kind == 3:
            k = struct.unpack('>H', body[:2])[0]; d = json.loads(body[2 + k:]); print('<', json.dumps(d), flush=True)
            if 'pushing' in d: say(c, {'print': {'command': 'push_status', 'msg': 0, **state}})
            # As the real one does: an answer at once, the new state two seconds later.
            if 'system' in d: say(c, {'system': {**d['system'], 'result': 'success'}}); threading.Timer(2, change, [{'lights_report': [{'node': 'chamber_light', 'mode': d['system']['led_mode']}]}]).start()
            if 'print' in d:
                what = d['print']['command']
                if state['flag3'] & 16: say(c, {'print': {'command': what, 'result': 'failed', 'reason': 'mqtt message verify failed'}}); continue
                if what == 'print_speed': change({'spd_lvl': int(d['print']['param'])})
                else: change({'pause': {'gcode_state': 'PAUSE', 'stg_cur': 16}, 'resume': {'gcode_state': 'RUNNING', 'stg_cur': 0}, 'stop': {'gcode_state': 'FAILED', 'stg_cur': 255, 'nozzle_target_temper': 0, 'bed_target_temper': 0}}[what])
def film(c):
    hello = exact(c, 80)
    if hello[48:80].rstrip(b'\0') != CODE.encode(): return
    print('camera open', flush=True)
    try:
        while True:
            p = open(DIR + '/camera.jpg', 'rb').read(); c.sendall(struct.pack('<IIII', len(p), 0, 1, 0) + p); time.sleep(1)
    finally: print('camera closed', flush=True)
# Its card: whatever file of the folder "cache" is asked, here is one.
def file():
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('Metadata/slice_info.config', '<config><plate><metadata key="index" value="1"/><metadata key="prediction" value="9900"/><metadata key="weight" value="96.5"/><filament id="1" type="PLA" color="#18C241" used_g="90"/><filament id="2" type="PLA" color="#FFFFFF" used_g="6.5"/></plate></config>')
        if os.path.exists(DIR + '/model.png'): z.write(DIR + '/model.png', 'Metadata/plate_1_small.png')
    return b.getvalue()
def card(c):
    def tell(s): c.sendall((s + '\r\n').encode())
    tell('220 ready'); data, where, lines_ = None, '/', c.makefile('rb')
    for l in lines_:
        what, _, arg = l.decode().strip().partition(' ')
        if what == 'PASS': tell('230 in' if arg == CODE else '530 no')
        elif what == 'USER': tell('331 and the code')
        elif what == 'PWD': tell('257 "/"')
        elif what == 'CWD': where = arg; tell('250 ok')
        elif what == 'EPSV': data = socket.create_server((HOST, 0)); tell(f'229 here (|||{data.getsockname()[1]}|)')
        elif what == 'SIZE': tell(f'213 {len(file())}')
        elif what == 'RETR':
            print('card', where, arg, flush=True)
            if 'cache' not in where: tell('550 no such file'); continue
            tell('150 coming'); d = ctx.wrap_socket(data.accept()[0], server_side=True); d.sendall(file()); d.unwrap(); d.close(); tell('226 done')
        elif what == 'QUIT': tell('221 bye'); return
        else: tell('200 ok')
held = []
def serve(port, what):
    s = socket.create_server((HOST, port))
    def one(raw):
        try: c = ctx.wrap_socket(raw, server_side=True); held.append(c); what(c)
        except (OSError, ValueError): pass
        finally: raw.close()
    while True: threading.Thread(target=one, args=(s.accept()[0],), daemon=True).start()
for a in ((8883, talk), (6000, film), (990, card)): threading.Thread(target=serve, args=a, daemon=True).start()
print('ready', flush=True)
for l in sys.stdin:
    l = l.strip()
    if l == 'off':
        for c in held:
            try: c.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        held.clear(); lines.clear()
    elif l == 'signed': change({'flag3': state['flag3'] | 16})
    elif l: change(json.loads(l))
while True: time.sleep(60)
