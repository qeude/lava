#!/usr/bin/env python3
# Adds a Bambu Lab A1 mini to a house: its driver's settings, its entities and its device. Run it again to change the address or the code.
#   tools/printer.py HOUSE HOST SERIAL < access-code        The code is on the printer's screen: Settings, LAN Only Mode.
# Lava must be stopped meanwhile, or started again afterwards.
import hashlib, json, os, sys, time

DIR, HOST, SERIAL = sys.argv[1:4]
CODE = sys.stdin.readline().strip()
if len(CODE) != 8: sys.exit('an access code has 8 characters')
NAME, DEVICE = 'A1 mini', hashlib.md5(('bambu_lab' + SERIAL).encode()).hexdigest()
ENTRY = hashlib.md5(('bambu_lab entry' + SERIAL).encode()).hexdigest()[:26].upper()
# What the driver calls it, the entity, its name, what never changes in it, and whether it is a detail ("diagnostic").
ALL = [
    ('status', 'sensor.a1_mini_etat', 'État', {'device_class': 'enum', 'options': ['idle', 'init', 'slicing', 'prepare', 'running', 'pause', 'finish', 'failed'], 'icon': 'mdi:printer-3d'}, 0),
    ('stage', 'sensor.a1_mini_etape', 'Étape', {'icon': 'mdi:printer-3d-nozzle'}, 0),
    ('task', 'sensor.a1_mini_impression', 'Impression', {'icon': 'mdi:file-cube-outline'}, 0),
    ('progress', 'sensor.a1_mini_avancement', 'Avancement', {'unit_of_measurement': '%', 'icon': 'mdi:progress-clock'}, 0),
    ('remaining', 'sensor.a1_mini_temps_restant', 'Temps restant', {'unit_of_measurement': 'min', 'device_class': 'duration'}, 0),
    ('end', 'sensor.a1_mini_fin', 'Fin', {'device_class': 'timestamp'}, 0),
    ('layer', 'sensor.a1_mini_couche', 'Couche', {'icon': 'mdi:layers-triple-outline'}, 0),
    ('nozzle', 'sensor.a1_mini_buse', 'Buse', {'unit_of_measurement': '°C', 'device_class': 'temperature', 'state_class': 'measurement'}, 0),
    ('bed', 'sensor.a1_mini_plateau', 'Plateau', {'unit_of_measurement': '°C', 'device_class': 'temperature', 'state_class': 'measurement'}, 0),
    ('filament', 'sensor.a1_mini_filament', 'Filament', {'icon': 'mdi:movie-roll'}, 0),
    ('problem', 'binary_sensor.a1_mini_probleme', 'Problème', {'device_class': 'problem'}, 0),
    ('light', 'light.a1_mini_lampe', 'Lampe', {'supported_color_modes': ['onoff'], 'supported_features': 0}, 0),
    ('speed', 'select.a1_mini_vitesse', 'Vitesse', {'options': ['silent', 'standard', 'sport', 'ludicrous'], 'icon': 'mdi:speedometer'}, 0),
    ('pause', 'button.a1_mini_pause', 'Pause', {'icon': 'mdi:pause'}, 0),
    ('resume', 'button.a1_mini_reprendre', 'Reprendre', {'icon': 'mdi:play'}, 0),
    ('stop', 'button.a1_mini_arreter', 'Arrêter', {'icon': 'mdi:stop'}, 0),
    ('camera', 'image.a1_mini_camera', 'Caméra', {}, 0),
    ('history', 'sensor.a1_mini_historique', 'Historique', {'unit_of_measurement': 'impressions', 'icon': 'mdi:history'}, 0),
    ('film', 'switch.a1_mini_filmer', 'Filmer les impressions', {'icon': 'mdi:movie-open-play'}, 0),
    ('record', 'switch.a1_mini_carte', 'Enregistrement sur la carte', {'icon': 'mdi:sd'}, 0),
    ('wifi', 'sensor.a1_mini_wifi', 'Wi-Fi', {'unit_of_measurement': 'dBm', 'device_class': 'signal_strength', 'state_class': 'measurement'}, 1),
]

def read(name, other):
    try: return json.load(open(os.path.join(DIR, name)))
    except FileNotFoundError: return other
def write(name, what):
    path = os.path.join(DIR, name); os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with os.fdopen(os.open(path + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: json.dump(what, f, ensure_ascii=False)
    os.replace(path + '.new', path)
def put(all, key, row): return [x for x in all if x.get(key) != row[key]] + [row]

gear = read('devices.json', {'names': {}})
gear['printer'] = {'host': HOST, 'serial': SERIAL, 'code': CODE, 'entities': {k: e for k, e, *_ in ALL}}
mine = {e for _, e, *_ in ALL}
gear['placed'] = [p for p in gear.get('placed', []) if p['entity'] not in mine] + [{'entity': e, 'name': f'{NAME} {n}', 'platform': 'bambu_lab', 'device': DEVICE, 'attrs': json.dumps(a, ensure_ascii=False)} for _, e, n, a, _ in ALL]
write('devices.json', gear)

now = time.time()
write('registry/integrations.json', put(read('registry/integrations.json', []), 'entry_id', {'entry_id': ENTRY, 'domain': 'bambu_lab', 'title': NAME, 'source': 'user', 'pref_disable_new_entities': False, 'pref_disable_polling': False, 'disabled_by': None, 'state': 'loaded', 'supports_options': False, 'supports_remove_device': False, 'supports_unload': False, 'supports_reconfigure': False, 'supported_subentry_types': {}, 'reason': None, 'error_reason_translation_domain': None, 'error_reason_translation_key': None, 'error_reason_translation_placeholders': None, 'num_subentries': 0}))
devices = read('registry/devices.json', [])
old = next((d for d in devices if d['id'] == DEVICE), {})
write('registry/devices.json', put(devices, 'id', {'area_id': None, 'configuration_url': None, 'config_entries': [ENTRY], 'config_entries_subentries': {ENTRY: [None]}, 'config_entry_id': ENTRY, 'config_subentry_id': None, 'connections': [], 'created_at': now, 'disabled_by': None, 'entry_type': None, 'hw_version': None, 'id': DEVICE, 'identifiers': [['bambu_lab', SERIAL]], 'labels': [], 'manufacturer': 'Bambu Lab', 'model': 'A1 mini', 'model_id': 'N1', 'modified_at': now, 'name_by_user': None, 'name': NAME, 'next_name_part': None, 'parent_device_id': None, 'primary_config_entry': ENTRY, 'serial_number': SERIAL, 'sw_version': None, 'via_device_id': None, **{k: old[k] for k in ('area_id', 'name_by_user', 'labels') if k in old}}))
shown, entries = read('registry/display.json', []), read('registry/entities.json', None)
for k, e, n, a, detail in ALL:
    # What its owner chose stays: its name, room, icon, labels, and whether it is hidden.
    brief = {'lb': [], 'np': 'device', 'en': n, **next((x for x in shown if x.get('ei') == e), {}), 'ei': e, 'pl': 'bambu_lab', 'di': DEVICE}
    if detail: brief['ec'] = 1
    shown = put(shown, 'ei', brief)
    was = read(f'registry/{e}.json', {})
    entry = {'area_id': None, 'categories': {}, 'config_entry_id': ENTRY, 'config_subentry_id': None, 'created_at': now, 'device_id': DEVICE, 'disabled_by': None, 'entity_category': 'diagnostic' if detail else None, 'entity_id': e, 'hidden_by': None, 'icon': None, 'id': hashlib.md5((SERIAL + k).encode()).hexdigest(), 'labels': [], 'modified_at': now, 'name': None, 'next_name_part': 'device', 'options': {}, 'original_name': n, 'platform': 'bambu_lab', 'translation_key': None, 'unique_id': f'{SERIAL}_{k}'}
    entry.update({x: was[x] for x in ('area_id', 'hidden_by', 'icon', 'labels', 'name', 'next_name_part', 'options') if x in was})
    if entries is not None: entries = put(entries, 'entity_id', entry)
    write(f'registry/{e}.json', {**entry, 'aliases': [None], 'capabilities': {'options': a['options']} if 'options' in a else None, 'device_class': None, 'original_device_class': a.get('device_class'), 'original_icon': a.get('icon')})
write('registry/display.json', shown)
if entries is not None: write('registry/entities.json', entries)
print(f'{NAME}: {len(ALL)} entities in {DIR}')
