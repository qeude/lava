"""Records what Home Assistant itself does with the simulated dongle, into ref/zigbee_zha.json.

sudo docker run --rm --network none -v "$PWD/ref:/ref" \
    ghcr.io/home-assistant/home-assistant:2026.12.4 python3 /ref/zigbee_record.py [GROUP ...]

Each group of ref/zigbee_steps.py runs on a fresh Home Assistant, in its own process, with a
Zigbee database that holds the two devices as the real one knows them.
"""

import asyncio
import json
import multiprocessing
import os
import sqlite3
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zigbee_steps as steps

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zigbee_zha.json")
BULB, REMOTE = "08:dd:eb:ff:fe:00:00:01", "d4:48:67:ff:fe:00:00:02"
DONGLE = "e4:06:bf:ff:fe:00:00:03"

ENTRIES = {
    "version": 1, "minor_version": 5, "key": "core.config_entries",
    "data": {"entries": [{
        "created_at": "2026-01-01T00:00:00+00:00", "modified_at": "2026-01-01T00:00:00+00:00",
        "data": {"radio_type": "ezsp",
                 "device": {"path": "", "baudrate": 115200, "flow_control": None}},
        "disabled_by": None, "discovery_keys": {}, "domain": "zha",
        "entry_id": "01JTESTZIGBEE0000000000000", "minor_version": 1, "options": {},
        "pref_disable_new_entities": False, "pref_disable_polling": False, "source": "user",
        "subentries": [], "title": "dongle", "unique_id": None, "version": 5}]},
}


def database(path, group):
    """The Zigbee database, as build/facts.txt describes the real one."""
    from zigpy import appdb_schemas

    db = sqlite3.connect(path)
    db.executescript(appdb_schemas.SCHEMAS[17])
    db.execute("PRAGMA user_version = 17")
    now = time.time()
    for ieee in (DONGLE, BULB, REMOTE):
        db.execute("INSERT INTO devices_v17 (ieee) VALUES (?)", (ieee,))
    for ieee, nwk, age in ((DONGLE, 0, 0), (BULB, 0x0B37, group.get("bulb_age", 5)),
                           (REMOTE, 0x1847, group.get("remote_age", 5))):
        db.execute("INSERT INTO zigbee_devices_v17 (ieee, nwk, status, last_seen)"
                   " VALUES (?,?,2,?)", (ieee, nwk, now - age))
    db.executemany(
        "INSERT INTO endpoints_v17 (ieee, endpoint_id, profile_id, device_type, status)"
        " VALUES (?,?,?,?,1)",
        [(DONGLE, 1, 260, 1024), (DONGLE, 2, 49246, 2080), (BULB, 1, 260, 269),
         (BULB, 242, 41440, 97), (REMOTE, 1, 260, 2080)])
    clusters = [(BULB, 1, 0, c) for c in (0, 3, 4, 5, 6, 8, 768, 4096, 64636)]
    clusters += [(BULB, 1, 1, 25), (BULB, 242, 0, 33), (BULB, 242, 1, 33)]
    clusters += [(REMOTE, 1, 0, c) for c in (0, 1, 3, 32, 4096, 64599)]
    clusters += [(REMOTE, 1, 1, c) for c in (3, 6, 8, 25, 4096)]
    clusters += [(DONGLE, 1, 0, c) for c in (0, 6, 10, 25, 1281, 37)]
    clusters += [(DONGLE, 1, 1, c) for c in (1, 32, 1280, 1282)] + [(DONGLE, 2, 0, 0)]
    db.executemany("INSERT INTO clusters_v17 (ieee, endpoint_id, cluster_type, cluster_id)"
                   " VALUES (?,?,?,?)", clusters)
    cached = [(BULB, 0, 8, a, 134, None) for a in (18, 19, 20)]
    cached += [(BULB, 0, c, a, 0, v) for c, a, v in (
        (0, 4, "IKEA of Sweden"), (0, 5, "TRADFRI bulb E27 CWS globe 806lm"), (6, 16387, 255),
        (6, 0, 0), (8, 16, 5), (8, 17, 255), (8, 16384, 135), (8, 0, 135), (768, 16395, 250),
        (768, 16396, 454), (768, 16394, 31), (768, 16400, 285), (768, 15, 0), (768, 8, 2),
        (768, 16386, 0), (768, 3, 38731), (768, 4, 25755), (768, 7, 285), (768, 16385, 2),
        (768, 0, 24), (768, 1, 201), (768, 16384, 0))]
    cached += [(BULB, 1, 25, 2, 0, 16777272), (REMOTE, 1, 25, 2, 0, 65572), (REMOTE, 1, 6, 0, 0, 0)]
    cached += [(REMOTE, 0, c, a, 0, v) for c, a, v in (
        (0, 4, "IKEA of Sweden"), (0, 5, "Remote Control N2"), (0, 16384, "1.0.024"),
        (32, 0, 13200), (1, 32, 25), (1, 33, 90), (1, 49, 4), (1, 51, 2))]
    columns = [row[1] for row in db.execute("PRAGMA table_info(attributes_cache_v17)")]
    print("columns", columns)
    db.executemany(
        "INSERT INTO attributes_cache_v17 (ieee, endpoint_id, cluster_type, cluster_id, attr_id,"
        " manufacturer_code, status, value, last_updated) VALUES (?,1,?,?,?,NULL,?,?,?)",
        [(i, k, c, a, s, v, now) for i, k, c, a, s, v in cached])
    db.executemany(
        "INSERT INTO node_descriptors_v17 VALUES (?,?,0,0,0,0,8,?,?,82,?,11264,?,0)",
        [(DONGLE, 0, 143, 43981, 128, 128), (BULB, 1, 142, 4476, 82, 82),
         (REMOTE, 2, 128, 4476, 82, 82)])
    db.execute("INSERT INTO groups_v17 VALUES (0, 'Lightlink Group')")
    db.executemany("INSERT INTO group_members_v17 VALUES (0, ?, ?)", [(DONGLE, 1), (DONGLE, 2)])
    db.executemany("INSERT INTO relays_v17 VALUES (?, ?)",
                   [(BULB, b"\x00"), (REMOTE, b"\x01\x37\x0b")])
    db.commit()
    db.close()


ROLES = {
    f"{BULB}-1": ("light", "light"),
    f"{BULB}-1-8-on_off_transition_time": ("number", "on_off_transition_time"),
    f"{BULB}-1-8-on_level": ("number", "on_level"),
    f"{BULB}-1-8-start_up_current_level": ("number", "start_up_current_level"),
    f"{BULB}-1-768-start_up_color_temperature": ("number", "start_up_color_temperature"),
    f"{BULB}-1-6-StartUpOnOff": ("select", "start_up_behavior"),
    f"{BULB}-1-3": ("button", "bulb_identify"),
    f"{BULB}-1-25-firmware_update": ("update", "bulb_firmware"),
    f"{REMOTE}-1-3": ("button", "remote_identify"),
    f"{REMOTE}-1-1": ("sensor", "battery"),
    f"{REMOTE}-1-25-firmware_update": ("update", "remote_firmware"),
}


async def home(name, folder, results):
    from homeassistant import bootstrap
    from homeassistant.auth.const import GROUP_ID_ADMIN
    from homeassistant.helpers import entity_registry
    from homeassistant.runner import RuntimeConfig
    import zha.decorators
    from zigbee_sim import Simulator

    began, group = time.monotonic(), steps.GROUPS[name]
    # The periodic tasks start after a random time. The check of availability is made quick, as
    # the test of Lava does it with its own setting.
    real = zha.decorators.random.randint
    zha.decorators.random.randint = lambda low, high: (
        steps.CHECK if (low, high) == (30, 45) else real(low, high))
    port = 18300 + list(steps.GROUPS).index(name)
    link = os.path.join(folder, "dongle")
    simulator = Simulator(link)
    for key, value in group.get("bulb", {}).items():
        setattr(simulator.bulb, key, value)
    if group.get("bulb_silent"):
        simulator.bulb.reachable = False
    simulator.start()
    entries = json.loads(json.dumps(ENTRIES))
    entries["data"]["entries"][0]["data"]["device"]["path"] = link
    if "silence" in group:
        entries["data"]["entries"][0]["options"] = {"custom_configuration": {"zha_options": {
            "consider_unavailable_mains": group["silence"],
            "consider_unavailable_battery": group["silence"]}}}
    os.mkdir(os.path.join(folder, ".storage"))
    with open(os.path.join(folder, ".storage/core.config_entries"), "w") as file:
        json.dump(entries, file)
    with open(os.path.join(folder, "configuration.yaml"), "w") as file:
        file.write(f"homeassistant:\n  time_zone: Europe/Paris\nhttp:\n  server_port: {port}\n"
                   "  server_host: 127.0.0.1\napi:\nwebsocket_api:\nzha:\n"
                   "logger:\n  default: warning\n")
    database(os.path.join(folder, "zigbee.db"), group)
    hass = await bootstrap.async_setup_hass(RuntimeConfig(
        config_dir=folder, skip_pip=True, log_no_color=True))
    user = await hass.auth.async_create_user("test", group_ids=[GROUP_ID_ADMIN])
    refresh = await hass.auth.async_create_refresh_token(user, "http://127.0.0.1/")
    token = hass.auth.async_create_access_token(refresh)
    print(name, "set up", time.monotonic() - began)
    await hass.async_start()
    # The dongle takes a few seconds: the last thing ZHA does then is to add its entities.
    while not any(e.unique_id in ROLES and hass.states.get(e.entity_id)
                  for e in entity_registry.async_get(hass).entities.values()):
        await asyncio.sleep(0.1)
    print(name, "ready", time.monotonic() - began)
    names = {}
    for entity in entity_registry.async_get(hass).entities.values():
        role = ROLES.get(entity.unique_id)
        if entity.domain == "event":
            role = ("event", "button_" + entity.unique_id.rsplit("button_")[-1])
        if role and role[0] == entity.domain:
            names[role[1]] = entity.entity_id
        elif not entity.disabled_by:
            print("not used:", entity.entity_id, entity.unique_id)
    print(json.dumps(names, indent=1))
    results[name] = await asyncio.to_thread(
        steps.run, name, simulator, f"127.0.0.1:{port}", token, names)
    print(name, "done", time.monotonic() - began)
    # Home Assistant may take its time to stop, and there is nothing left to learn from it.
    os._exit(0)


def one(name, results):
    folder = f"/tmp/{name}"
    os.mkdir(folder)
    try:
        asyncio.run(home(name, folder, results))
    except BaseException:
        traceback.print_exc()


def main():
    names = sys.argv[1:] or list(steps.GROUPS)
    results = multiprocessing.Manager().dict()
    workers = [multiprocessing.Process(target=one, args=(name, results)) for name in names]
    for worker in workers:
        worker.start()
        time.sleep(0.5)
    for worker in workers:
        worker.join()
    kept = {}
    if os.path.exists(RESULTS):
        with open(RESULTS) as file:
            kept = json.load(file)
    kept.update(results)
    with open(RESULTS, "w") as file:
        json.dump(kept, file, indent=1, sort_keys=True)
    print("recorded", sorted(results.keys()))


if __name__ == "__main__":
    main()
