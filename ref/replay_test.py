"""`lava replay` on a history that is made up here. Needs build/lava only. python3 ref/replay_test.py [LAVA]"""
import datetime, json, pathlib, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
lava = sys.argv[1] if len(sys.argv) > 1 else str(root / "build/lava")
d = pathlib.Path(tempfile.mkdtemp()); house = d / "house"; bad = 0
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]

def check(name, ok, got=""):
    global bad
    bad += not ok; print("ok  " if ok else "FAIL", name, "" if ok else str(got)[:3000], flush=True)

def replay(*args):
    r = subprocess.run([lava, "replay", str(house), *args], capture_output=True, text=True, timeout=60); return r.returncode, r.stdout + r.stderr

AUTOMATIONS = [
    {"id": "1", "alias": "Hall light", "triggers": [{"trigger": "state", "entity_id": "binary_sensor.hall", "to": "on"}], "conditions": [{"condition": "state", "entity_id": "sun.sun", "state": "below_horizon"}],
     "actions": [{"action": "script.greet"}, {"delay": "00:05:00"}, {"action": "light.turn_off", "target": {"entity_id": "light.hall"}}]},
    {"id": "2", "alias": "Every evening", "triggers": [{"trigger": "time", "at": "20:00:00"}], "actions": [{"event": "evening", "event_data": {"a": 1}}]},
    {"id": "3", "alias": "Too warm", "triggers": [{"trigger": "template", "value_template": "{{ states('sensor.attic') | float(0) > 30 }}"}], "actions": [{"action": "notify.notify", "data": {"message": "{{ states('sensor.attic') }} degrees at {{ now().strftime('%H:%M') }}"}}]},
    {"id": "4", "alias": "High sun", "triggers": [{"trigger": "template", "value_template": "{{ state_attr('sun.sun', 'elevation') > 99 }}"}], "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.never"}}]},
    {"id": "5", "alias": "Unknown", "triggers": [{"trigger": "numeric_state", "entity_id": "sensor.attic", "above": 3}], "actions": []},
]
try:
    for x in ("web", "release"): (d / x).mkdir()
    subprocess.run([lava, "new", str(house), "UTC"], check=True)
    (house / "automations.yaml").write_text(json.dumps(AUTOMATIONS))
    (house / "scripts.yaml").write_text(json.dumps({"greet": {"sequence": [{"variables": {"off": "{{ is_state('binary_sensor.workday', 'off') }}"}}, {"action": "light.turn_on", "target": {"entity_id": "light.hall"}}]}}))
    p = subprocess.Popen([lava, "serve", str(house), str(d / "web"), str(d / "release"), str(PORT)], stderr=subprocess.DEVNULL)
    for _ in range(100):
        try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}/auth/providers").read(); break
        except OSError: time.sleep(.05)
    time.sleep(.5); p.send_signal(signal.SIGTERM); p.wait(10)

    now = time.time(); db = sqlite3.connect(house / "home-assistant_v2.db"); names = {}
    def put(entity, hours, state, attrs="{}"):
        if entity not in names: names[entity] = db.execute("insert into states_meta (entity_id) values (?)", [entity]).lastrowid
        a = db.execute("insert into state_attributes (hash, shared_attrs) values (0, ?)", [attrs]).lastrowid
        db.execute("insert into states (state, last_updated_ts, attributes_id, origin_idx, metadata_id) values (?, ?, ?, 0, ?)", [state, now - hours * 3600, a, names[entity]])
    db.execute("delete from states"); db.execute("delete from states_meta"); db.execute("delete from recorder_runs")
    text = lambda hours: datetime.datetime.fromtimestamp(now - hours * 3600, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")
    for start, end in ((60, 9), (7, 0)): db.execute("insert into recorder_runs (start, \"end\", closed_incorrect, created) values (?, ?, 0, ?)", [text(start), text(end), text(start)])
    put("sun.sun", 50, "above_horizon"); put("binary_sensor.hall", 50, "off"); put("light.hall", 50, "off"); put("sensor.attic", 50, "20")
    put("binary_sensor.hall", 20, "on"); put("binary_sensor.hall", 19, "off")     # in daylight
    put("sun.sun", 12, "below_horizon"); put("binary_sensor.hall", 10, "on"); put("binary_sensor.hall", 9.5, "off")
    put("sensor.attic", 6, "31.5"); put("sensor.attic", 5.9, "32"); put("sensor.attic", 5, "25"); put("sensor.attic", 4, "33")
    kind = db.execute("insert into event_types (event_type) values ('automation_triggered')").lastrowid
    data = db.execute("insert into event_data (hash, shared_data) values (0, ?)", [json.dumps({"name": "Hall light", "entity_id": "automation.hall_light"})]).lastrowid
    db.execute("insert into events (origin_idx, time_fired_ts, data_id, event_type_id) values (0, ?, ?, ?)", [now - 10 * 3600, data, kind]); db.commit(); db.close()
    files = lambda: {f.name: f.read_bytes() for f in house.iterdir() if f.is_file()}; before = files()
    at = lambda hours: datetime.datetime.fromtimestamp(now - hours * 3600, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    code, out = replay("automation.hall_light"); lines = out.splitlines()
    check("what it would have done, with its script and its delay", code == 0 and [x for x in lines if at(10) in x and "triggered by state of binary_sensor.hall" in x] and [x for x in lines if at(10) in x and 'light.turn_on {"entity_id":["light.hall"]}' in x] and [x for x in lines if at(10 - 5 / 60) in x and "light.turn_off" in x], out)
    check("what its script cannot know is said", "Not sure: binary_sensor.workday has no history" in out, out)
    check("a condition that stops it is told", any(at(20) in x and "a condition is not met" in x for x in lines), out)
    check("the count, and what really happened", "It would have run once, and its conditions would have stopped it once. In that time it really ran once." in out, out)
    check("when Lava was stopped", f"Nothing was written from {at(9)} to {at(7)}." in out, out)
    code, out = replay("Every evening", "48"); check("a time trigger, by its name, over two days", code == 0 and out.count("20:00:00  triggered by time") == 2 and out.count('event evening {"a":1}') == 2, out)
    code, out = replay("automation.too_warm"); hour = lambda h: datetime.datetime.fromtimestamp(now - h * 3600, datetime.timezone.utc).strftime("%H:%M")
    check("a template, with the clock of then", "It would have run 2 times" in out and f"31.5 degrees at {hour(6)}" in out and f"33 degrees at {hour(4)}" in out, out)
    code, out = replay("automation.too_warm", "3"); check("it starts from the states of then", "It would have run 0 times" in out, out)
    code, out = replay("automation.high_sun", "240"); check("what the history does not hold is said", "The history only begins at " + at(50) in out, out)
    code, out = replay("automation.unknown"); check("one that can't run here says why", code == 1 and "numeric_state" in out, out)
    code, out = replay("automation.nobody"); check("one that is not there", code == 1 and "automation.every_evening" in out, out)
    check("hours that make no sense", replay("automation.too_warm", "0")[0] == 2 and replay("automation.too_warm", "9999")[0] == 2)
    check("nothing is written", files() == before, [k for k in before if files().get(k) != before[k]])
finally: shutil.rmtree(d, ignore_errors=True)
print("all good" if not bad else f"{bad} wrong"); sys.exit(bad > 0)
