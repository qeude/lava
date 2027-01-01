#!/usr/bin/env python3
# Finds what a Bambu Lab printer printed before Lava knew it: the files on its SD card tell their name, day, weight, length and filaments, and carry a picture.
# It can't tell how each one ended. Run it once, Lava stopped:   tools/prints.py HOUSE [KEEP]     KEEP: a folder for the files, about 100 MB.
import html, json, os, re, subprocess, sys, tempfile, time, urllib.parse, zipfile
import xml.etree.ElementTree as xml

DIR, HERE = sys.argv[1], os.path.dirname(os.path.abspath(__file__))
KEEP = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp(dir=os.path.expanduser('~/.cache'))
os.makedirs(KEEP, exist_ok=True)
set_ = json.load(open(f'{DIR}/devices.json'))['printer']
BASE = f"ftps://{set_['serial']}/cache/"
def curl(lines):
    text = f'user = "bblp:{set_["code"]}"\n' + '\n'.join(lines)
    return subprocess.run(['curl', '-sS', '-K', '-', '--cacert', f'{HERE}/../page/bambu.pem', '--connect-to', f"{set_['serial']}:990:{set_['host']}:990"], input=text, capture_output=True, text=True)
def quoted(s): return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
rows = [l.split(None, 8) for l in curl([f'url = "{BASE}"']).stdout.splitlines()]
names = [r[8] for r in rows]
# The printer tells its own local time, without the year: it is the last time there was such a day.
def day(r):
    for year in (time.localtime().tm_year, time.localtime().tm_year - 1):
        at = time.mktime(time.strptime(f'{year} {r[5]} {r[6]} {r[7]}', '%Y %b %d %H:%M')) if ':' in r[7] else time.mktime(time.strptime(f'{r[7]} {r[5]} {r[6]}', '%Y %b %d'))
        if at <= time.time() + 86400: break
    return int(at)
days = {r[8]: day(r) for r in rows}
whole = [n for n in names if n.endswith('.3mf')]
# The name of a .gcode stops at the first dot of the other's.
known = {n[:-4] for n in whole} | {n.split('.')[0] for n in whole}
loose = [n for n in names if n.endswith('.gcode') and re.sub(r'(_plate_\d+)?\.gcode$', '', n) not in known]
def get(files, more=()):
    todo = [f for f in files if not os.path.exists(f'{KEEP}/{f}')]
    if todo: print(len(todo), 'files to fetch', flush=True)
    for f in todo:
        r = curl([*more, f'url = {quoted(BASE + urllib.parse.quote(f))}', f'output = {quoted(KEEP + "/" + f + ".part")}'])
        if os.path.exists(f'{KEEP}/{f}.part') and (r.returncode == 0 or more): os.replace(f'{KEEP}/{f}.part', f'{KEEP}/{f}')
        else: print('left out:', f, r.stderr.strip())
get(whole); get(loose, ['range = "0-60000"'])
# A model of MakerWorld goes by its settings, "0.2mm layer, 2 walls, 15% infill": what it is called stands inside.
def title(z, f):
    m = re.search(r'<metadata name="Title">([^<]*)<', z.read('3D/3dmodel.model').decode('utf8', 'replace')) if 'mm layer' in f else None
    return html.unescape(html.unescape(m.group(1))).strip() if m else ''
found = []
for f in whole:
    try:
        z = zipfile.ZipFile(f'{KEEP}/{f}'); plate = xml.fromstring(z.read('Metadata/slice_info.config')).find('plate')
        if plate is None: continue
        meta = {m.get('key'): m.get('value') for m in plate.findall('metadata')}
        row = {'began': days[f], 'name': f[:-4], 'title': title(z, f), 'grams': float(meta.get('weight') or 0), 'planned': int(meta.get('prediction') or 0) // 60, 'spools': [{'kind': x.get('type'), 'color': x.get('color')[:7], 'id': int(x.get('id'))} for x in plate.findall('filament')], 'file': 'cache/' + f, 'plate': meta.get('index', '1')}
        small = f"Metadata/plate_{meta.get('index', 1)}_small.png"
        found.append((row, z.read(small) if small in z.namelist() else None))
    except (OSError, KeyError, zipfile.BadZipFile) as e: print('left out:', f, e)
for f in loose:
    if not os.path.exists(f'{KEEP}/{f}'): continue
    head = open(f'{KEEP}/{f}', errors='replace').read()
    def one(pattern): m = re.search(pattern, head, re.M); return m.group(1) if m else ''
    long = re.findall(r'(\d+)([dhms])', one(r'total estimated time: (.*)$'))
    kinds, colors = one(r'^; filament_type = (.*)$').split(';'), one(r'^; filament_colour = (.*)$').split(';')
    used = [int(x) - 1 for x in one(r'^; filament: (.*)$').split(',') if x.strip().isdigit()]
    found.append(({'began': days[f], 'name': re.sub(r'(_plate_\d+)?\.gcode$', '', f), 'grams': sum(map(float, filter(None, one(r'total filament weight \[g\] : (.*)$').split(',')))), 'planned': sum(int(n) * {'d': 1440, 'h': 60, 'm': 1, 's': 0}[u] for n, u in long), 'spools': [{'kind': kinds[i], 'color': colors[i][:7]} for i in used if i < min(len(kinds), len(colors))]}, None))

path = f'{DIR}/prints.json'
book = json.load(open(path)) if os.path.exists(path) else {'prints': []}
# A print found again is written anew, but keeps its film. Two files of the same minute are a second apart in the book.
days_of = {row['name']: row['began'] for row, _ in found}
again = [p for p in book['prints'] if p['result'] == 'unknown' and not p['ended'] and 0 <= p['began'] - days_of.get(p['name'], 1e12) < 60]
films = {p['name']: {k: p[k] for k in ('video', 'taped', 'began') if k in p} for p in again}
book['prints'] = [p for p in book['prints'] if p not in again]
have = {p['began'] for p in book['prints']}
os.makedirs(f'{DIR}/prints', mode=0o700, exist_ok=True)
for row, picture in found:
    row.update(films.get(row['name'], {}))
    while row['began'] in have: row['began'] += 1
    have.add(row['began'])
    if picture:
        with open(f"{DIR}/prints/{row['began']}.png", 'wb') as o: o.write(picture)
    book['prints'].append({**row, 'ended': 0, 'result': 'unknown', 'picture': bool(picture), 'layers': 0})
book['prints'].sort(key=lambda p: p['began'])
with os.fdopen(os.open(path + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as o: json.dump(book, o, ensure_ascii=False)
os.replace(path + '.new', path)
print(len(found), 'prints found')
