// Takes from a running Home Assistant (with its `demo` integration) what is data, not program: the page, the texts,
// the icons, the descriptions of services. Usage: node tools/release.mjs BASE TOKENFILE FRONTEND WEB RELEASE
// FRONTEND is the hass_frontend folder of the same version. Rerun it for each version of Home Assistant followed.
import { dress } from './dress.mjs';
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync } from 'node:child_process'; import { fileURLToPath } from 'node:url';
const [B, T, F, W, R] = process.argv.slice(2);
const refresh_token = JSON.parse(fs.readFileSync(T)).refresh_token;
const { access_token } = await (await fetch(B + '/auth/token', { method: 'POST', body: new URLSearchParams({ grant_type: 'refresh_token', refresh_token, client_id: B + '/' }) })).json();
const ws = new WebSocket(B.replace('http', 'ws') + '/api/websocket'), wait = {}; let id = 0;
await new Promise(ok => ws.onmessage = e => { for (const m of [JSON.parse(e.data)].flat()) { if (m.type === 'auth_required') ws.send(JSON.stringify({ type: 'auth', access_token })); else if (m.type === 'auth_ok') ok(); else if (m.type === 'result') wait[m.id]?.(m); } });
const ask = (type, x = {}) => new Promise(r => { wait[++id] = m => r(m.result); ws.send(JSON.stringify({ id, type, ...x })); });
const save = (f, x) => { fs.mkdirSync(path.dirname(R + '/' + f), { recursive: true }); fs.writeFileSync(R + '/' + f, JSON.stringify(x)); };
// Only what this server has: the interface shows a page or a button for each component it is told about.
const HAS = ['api', 'auth', 'http', 'websocket_api', 'webhook', 'homeassistant', 'frontend', 'lovelace', 'person', 'zone', 'light', 'button', 'sensor', 'binary_sensor', 'device_tracker', 'notify', 'persistent_notification', 'mobile_app', 'mobile_app.sensor', 'mobile_app.binary_sensor', 'mobile_app.device_tracker', 'mobile_app.notify', 'history', 'logbook', 'recorder', 'map_tiles', 'brands', 'automation', 'script', 'scene', 'sun', 'weather'];
const c = await ask('get_config'); for (const k of ['latitude', 'longitude', 'elevation', 'radius', 'location_name', 'version', 'state']) delete c[k];
// The units each kind of measurement can be shown in.
const units = {}; for (const k of Object.keys((await ask('frontend/get_translations', { language: 'en', category: 'entity_component' })).resources).map(x => x.match(/^component\.sensor\.entity_component\.(\w+)\.name$/)?.[1]).filter(Boolean)) { const u = (await ask('sensor/device_class_convertible_units', { device_class: k }))?.units; if (u?.length) units[k] = u; }
save('units.json', units);
save('config.json', { ...c, components: HAS, config_dir: '', allowlist_external_dirs: [], internal_url: null, external_url: null });
for (const l of ['fr', 'en']) for (const k of ['title', 'state', 'entity', 'entity_component', 'services', 'selector', 'exceptions', 'device_automation', 'config_panel']) save(`translations/${l}/${k}.json`, (await ask('frontend/get_translations', { language: l, category: k }))?.resources ?? {});
for (const k of ['entity', 'entity_component', 'services']) save(`icons/${k}.json`, (await ask('frontend/get_icons', { category: k }))?.resources ?? {});
// Those of src/home.blood: DEVICE_SERVICES and Home.offers.
const s = await ask('get_services'), blood = fs.readFileSync(new URL('../src/home.blood', import.meta.url), 'utf8'), offered = { homeassistant: 'turn_on turn_off toggle update_entity reload_all', light: 'turn_on turn_off toggle', button: 'press', persistent_notification: 'create dismiss dismiss_all', automation: 'turn_on turn_off toggle trigger reload', script: 'turn_on turn_off toggle reload', logbook: 'log', recorder: 'purge', weather: 'get_forecasts', backup: 'create_automatic' };
for (const [, d, l] of blood.matchAll(/^    \("([a-z_]+)", " ([a-z_ ]+) "\),$/gm)) offered[d] = l;
save('services.json', Object.fromEntries(Object.entries(offered).filter(([d]) => s[d]).map(([d, l]) => [d, Object.fromEntries(l.split(' ').filter(n => s[d][n]).map(n => [n, s[d][n]]))])));
for (const k of ['sensor/numeric_device_classes', 'energy/info', 'energy/validate', 'network/url']) save(`results/${k.replaceAll('/', '.')}.json`, await ask(k));
// What it does not have: assistants, tags, categories, integrations to set up.
for (const k of ['tag/list', 'manifest/list', 'config_entries/get', 'config/category_registry/list', 'assist_pipeline/device/list']) save(`results/${k.replaceAll('/', '.')}.json`, []);
save('results/assist_pipeline.pipeline.list.json', { pipelines: [], preferred_pipeline: null }); save('results/conversation.agent.list.json', { agents: [] });
const p = await ask('get_panels');
save('results/get_panels.json', Object.fromEntries(['lovelace', 'profile', 'notfound'].filter(k => p[k]).map(k => [k, k === 'lovelace' ? { ...p[k], icon: 'mdi:view-dashboard', title: 'Lava', config: { mode: 'storage' } } : p[k]])));
for (const k of ['config/area_registry/list', 'config/floor_registry/list', 'config/label_registry/list', 'lovelace/resources', 'zone/list', 'webhook/list']) save(`results/${k.replaceAll('/', '.')}.json`, []);
for (const k of ['repairs/list_issues', 'frontend/get_themes', 'lovelace/info', 'http/config', 'recorder/info', 'weather/convertible_units']) save(`results/${k.replaceAll('/', '.')}.json`, await ask(k));
save('results/recorder.info.json', { ...(await ask('recorder/info')), recording: false, thread_running: false }); save('results/repairs.list_issues.json', { issues: [] }); save('results/lovelace.dashboards.list.json', [{ id: 'lovelace', icon: 'mdi:view-dashboard', title: 'Lava', url_path: 'lovelace', mode: 'storage', require_admin: false, show_in_sidebar: true }]); save('results/usage_prediction.common_control.json', { entities: [] });
ws.close();
fs.mkdirSync(W, { recursive: true });
for (const [u, f] of [['/', 'index.html'], ['/manifest.json', 'manifest.json']]) fs.writeFileSync(W + '/' + f, await (await fetch(B + u)).text());
fs.cpSync(F, W, { recursive: true, filter: x => !/\.(gz|map|py|pyc|typed)$|__pycache__|\/(index|onboarding)\.html/.test(x) });
// What Lava adds to the page.
const page = fs.readFileSync(W + '/index.html', 'utf8'); if (!page.includes('/lava.js')) fs.writeFileSync(W + '/index.html', page.replace('</body>', '<script type="module" src="/lava.js"></script></body>'));
fs.copyFileSync(new URL('../page/lava.js', import.meta.url), W + '/lava.js');
dress(W);
// The authority that signs the Freebox's certificate.
fs.copyFileSync(new URL('../page/freebox.pem', import.meta.url), R + '/freebox.pem');
// Who may vouch for the makers of Matter devices, and their names.
fs.copyFileSync(new URL('../page/makers.txt', import.meta.url), R + '/makers.txt');
// Who vouches for the Bambu Lab printers, and the words of their faults.
for (const f of ['bambu.pem', 'bambu.txt', 'bambu-en.txt']) fs.copyFileSync(new URL('../page/' + f, import.meta.url), R + '/' + f);
// The nightly backup.
fs.copyFileSync(new URL('../page/backup.sh', import.meta.url), R + '/backup.sh');
// What Matter's entities are called, even when that Home Assistant has none.
execFileSync('node', [fileURLToPath(new URL('./matter-texts.mjs', import.meta.url)), R]);
