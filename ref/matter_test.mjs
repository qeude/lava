// Checks how Lava speaks Matter against virtual devices made with matter.js (ref/matter_devices.mjs), and holds what it shows and
// what the devices become against ref/matter_ha.json, which the real Home Assistant gave with the same devices and the same orders.
//   node ref/matter_test.mjs                         about 3 minutes; needs docker, sudo, build/lava, web/ and release/
//   node ref/matter_test.mjs record BASE USER PASS   writes ref/matter_ha.json from the Home Assistant at BASE, in the same network as the devices
// Everything runs in a docker network with no way out: nothing is announced in the house. KEEP=1 leaves the containers.
//   node ref/matter_test.mjs again [GROUP ...]     those groups only, on the containers and the house a KEEP=1 run left
import fs from 'node:fs'; import path from 'node:path'; import { execFileSync, spawn, spawnSync } from 'node:child_process'; import { fileURLToPath } from 'node:url';
import { STEPS, SETTINGS, SAID } from './matter_steps.mjs';
const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url))), W = ROOT + '/build/matter_test', GOLD = ROOT + '/ref/matter_ha.json', IMAGE = 'ghcr.io/matter-js/matterjs-server:stable';
const DEV = 'lava-matter-test-dev', NET = 'lava-matter-test-net', PORT = 18140, PASS = 'a-long-password';
const docker = (...a) => execFileSync('sudo', ['docker', ...a], { stdio: ['ignore', 'pipe', 'pipe'] }).toString().trim();
const wait = ms => new Promise(r => setTimeout(r, ms));
const until = async (f, ms = 20000) => { const end = Date.now() + ms; for (;;) { let v; try { v = await f(); } catch { } if (v) return v; if (Date.now() > end) return v; await wait(200); } };
const inside = (...a) => ['nsenter', '-t', docker('inspect', '-f', '{{.State.Pid}}', DEV), '-n', 'sudo', '-u', process.env.USER, 'env', 'PATH=' + process.env.PATH, ...a];

// ---- outside: the containers, then this file again inside their network ----
if (!process.env.MATTER_INSIDE) {
  const record = process.argv[2] === 'record', again = process.argv[2] === 'again', keep = process.env.KEEP || record || again;
  const down = () => { spawnSync('sudo', ['docker', 'rm', '-f', DEV]); spawnSync('sudo', ['docker', 'network', 'rm', NET]); spawnSync('sudo', ['rm', '-rf', W + '/dev']); };
  if (!record && !again) {
    if (spawnSync('sudo', ['docker', 'container', 'inspect', DEV]).status === 0 && !process.env.KEEP) { console.error(`${DEV} exists already: remove it, or use KEEP=1`); process.exit(2); }
    down(); fs.mkdirSync(W + '/dev', { recursive: true });
    docker('network', 'create', '--internal', '--ipv6', NET);
    docker('run', '-d', '--name', DEV, '--network', NET, '-v', ROOT + '/ref/matter_devices.mjs:/app/t/matter_devices.mjs:ro', '-v', W + '/dev:/s', '-e', 'STORAGE_PATH=/s', '-e', 'MATTER_STORAGE_PATH=/s', '-e', 'MATTER_LOG_LEVEL=warn', '--entrypoint', 'node', IMAGE, '/app/t/matter_devices.mjs');
  }
  const r = spawnSync('sudo', inside('MATTER_INSIDE=1', ...(process.env.LAVA ? ['LAVA=' + process.env.LAVA] : []), ...(process.env.LOUD ? ['LOUD=1'] : []), process.execPath, fileURLToPath(import.meta.url), ...process.argv.slice(2)), { stdio: 'inherit' });
  if (!keep) down();
  process.exit(r.status ?? 1);
}

// ---- inside ----
let good = 0, bad = 0;
const ok = (yes, what, more = '') => { if (yes) good++; else { bad++; console.log('FAIL', what, more); } };
const same = (is, was, what) => { if (is && was && typeof is === 'object' && typeof was === 'object') { for (const k of new Set([...Object.keys(is), ...Object.keys(was)])) same(is[k], was[k], `${what} ${k}`); } else ok(is === was, what, `${JSON.stringify(is)}, not ${JSON.stringify(was)}`); };
const devices = async b => { const r = await fetch('http://127.0.0.1:5599', b ? { method: 'POST', body: JSON.stringify(b) } : {}); if (!r.ok) throw Error(await r.text()); return r.json(); };
class House {
  constructor(base) { this.base = base; this.events = []; }
  async login(user, pass) {
    const c = this.base + '/', post = async (p, b) => (await fetch(this.base + p, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) })).json();
    const f = await post('/auth/login_flow', { client_id: c, handler: ['homeassistant', null], redirect_uri: c }), d = await post('/auth/login_flow/' + f.flow_id, { client_id: c, username: user, password: pass });
    this.token = (await (await fetch(this.base + '/auth/token', { method: 'POST', body: new URLSearchParams({ grant_type: 'authorization_code', code: d.result, client_id: c }) })).json()).access_token;
    const w = this.ws = new WebSocket(this.base.replace('http', 'ws') + '/api/websocket'); this.n = 0; this.waits = {};
    await new Promise(r => { w.onmessage = m => { for (const d of [JSON.parse(m.data)].flat()) { if (d.type === 'auth_required') w.send(JSON.stringify({ type: 'auth', access_token: this.token })); else if (d.type === 'auth_ok') r(); else if (d.type === 'event') this.events.push(d.event); else this.waits[d.id]?.(d); } }; });
    return this;
  }
  ask(type, x = {}) { return new Promise(r => { const id = ++this.n; this.waits[id] = r; this.ws.send(JSON.stringify({ id, type, ...x })); setTimeout(() => r({ late: true }), 90000).unref(); }); }
  async states() { return Object.fromEntries((await this.ask('get_states')).result.map(s => [s.entity_id, s])); }
  async state(e) { return (await this.states())[e]; }
  async list(k) { return (await this.ask(`config/${k}_registry/list`)).result; }
  async device(name) { return (await this.list('device')).find(d => d.name === name)?.id; }
  entry(e) { return this.ask('config/entity_registry/get', { entity_id: e }).then(r => r.result); }
  async shown(e) { return (await this.ask('config/entity_registry/list_for_display')).result.entities.find(x => x.ei === e); }
  call(e, service, data = {}) { return this.ask('call_service', { domain: e.split('.')[0], service, service_data: data, target: { entity_id: e } }); }
}
// What is worth comparing: no moment, no random id.
const LOOSE = ['id', 'created_at', 'modified_at', 'device_id', 'via_device_id', 'di'];
const tidy = x => Object.fromEntries(Object.entries(x).filter(([k]) => !LOOSE.includes(k)).sort());
const face = s => ({ state: s.entity_id.startsWith('event.') && s.state.length > 20 ? 'a moment' : s.state, ...Object.fromEntries(Object.entries(s.attributes).sort()) });
async function portrait(h) {
  const names = {}, out = { devices: {}, entries: {}, states: {}, display: {} }, all = await h.list('device'), states = await h.states();
  for (const d of all) names[d.id] = d.name;
  for (const d of all) if (d.identifiers.some(i => i[0] === 'matter')) out.devices[d.name] = { ...tidy(d), via: names[d.via_device_id] ?? null, identifiers: d.identifiers.map(i => i[1].replace(/deviceid_[0-9A-F]+-[0-9A-F]+/, 'deviceid_NODE')).sort() };
  for (const e of await h.list('entity')) if (e.platform === 'matter') { const x = await h.entry(e.entity_id); out.entries[e.entity_id] = { ...tidy(x), device: names[x.device_id], unique_id: x.unique_id.replace(/^[0-9A-F]+-[0-9A-F]+/, 'NODE') }; if (states[e.entity_id]) out.states[e.entity_id] = face(states[e.entity_id]); }
  for (const e of (await h.ask('config/entity_registry/list_for_display')).result.entities) if (e.pl === 'matter') out.display[e.ei] = tidy(e);
  return out;
}
// The values of a device, without the description of its clusters.
const PLAIN = ['credentialKey', 'attributeList', 'acceptedCommandList', 'generatedCommandList', 'eventList', 'featureMap', 'clusterRevision'];
const held = ends => Object.fromEntries(Object.entries(ends).map(([e, cs]) => [e, Object.fromEntries(Object.entries(cs).map(([c, v]) => [c, Object.fromEntries(Object.entries(v).filter(([k]) => !PLAIN.includes(k)))]))]));
// Runs the orders, each device beside the others; tells after each what the house shows and what the device holds.
async function orders(h) {
  const out = {};
  await Promise.all(Object.entries(STEPS).map(async ([d, { entity, base, steps }]) => {
    for (const b of base) await devices([d, ...b]);
    await wait(1500);
    for (const [i, [service, data]] of steps.entries()) { await h.call(entity, service, data); await wait(1500); out[`${d} ${i} ${service} ${JSON.stringify(data)}`] = { shows: face(await h.state(entity)), device: held((await devices())[d].ends) }; }
  }));
  for (const [e, service, data] of SETTINGS) await h.call(e, service, data);
  await wait(1500);
  for (const [e] of SETTINGS) out['set ' + e] = { shows: face(await h.state(e)) };
  await Promise.all(SAID.map(x => devices(x.slice(0, 4)))); await wait(2000);
  for (const x of SAID) out[`said ${x.slice(0, 3).join(' ')}`] = { shows: face(await h.state(x[4])) };
  return out;
}
if (process.argv[2] === 'record') {
  const h = await new House(process.argv[3]).login(process.argv[4], process.argv[5]), p = await portrait(h);
  const lines = o => '{\n' + Object.entries(o).map(([k, v]) => JSON.stringify(k) + ':' + JSON.stringify(v)).join(',\n') + '}';
  fs.writeFileSync(GOLD, '{' + Object.entries({ ...p, orders: await orders(h) }).map(([k, v]) => JSON.stringify(k) + ':' + lines(v)).join(',\n') + '}\n'); console.log('recorded', Object.keys(p.entries).length, 'entities'); process.exit();
}

const gold = JSON.parse(fs.readFileSync(GOLD)), D = W + '/house'; let child, log = '';
const start = async (set, fresh) => {
  if (fresh) { fs.rmSync(D, { recursive: true, force: true }); fs.mkdirSync(D + '/registry', { recursive: true });
    fs.writeFileSync(D + '/home.json', JSON.stringify({ time_zone: 'Europe/Paris', version: '2026.12.4', place: { name: 'Home', latitude: 48.8, longitude: 2.3, elevation: 35, radius: 100 }, ...set.home }));
    fs.writeFileSync(D + '/registry/integrations.json', JSON.stringify([{ entry_id: '01MATTERTESTENTRY000000000', domain: 'matter', title: 'Matter' }]));
    fs.mkdirSync(D + '/results'); fs.writeFileSync(D + '/results/config.area_registry.list.json', JSON.stringify([{ area_id: 'salon', name: 'Salon', floor_id: null }]));
    for (const u of [['Test', 'test'], ['Guest', 'guest', 'guest']]) execFileSync((process.env.LAVA ?? ROOT + '/build/lava'), ['user', D, ...u], { input: PASS + '\n' }); }
  if (set) fs.writeFileSync(D + '/devices.json', JSON.stringify({ names: {}, ...set.gear }));
  child = spawn((process.env.LAVA ?? ROOT + '/build/lava'), ['serve', D, ROOT + '/web', ROOT + '/release', String(PORT)]); child.on('exit', (c, sig) => { if (c || sig) console.log('lava ended', c, sig); }); child.stderr.on('data', x => { log += x; if (process.env.LOUD) process.stderr.write(x); });
  await until(async () => (await fetch(`http://127.0.0.1:${PORT}/manifest.json`)).ok, 10000);
  return new House(`http://127.0.0.1:${PORT}`).login('test', PASS);
};
const stop = async () => { const gone = new Promise(r => child.once('exit', r)); child.kill('SIGTERM'); await gone; };
const memory = () => Number(fs.readFileSync(`/proc/${child.pid}/status`, 'utf8').match(/VmRSS:\s+(\d+)/)[1]);
const tool = (...a) => spawnSync(ROOT + '/tools/matter.sh', a, { env: { ...process.env, LAVA_HOUSE: D, LAVA_PORT: String(PORT) }, encoding: 'utf8' });
// Nothing passes any more between Lava and the devices, as when they have no power: what is said meanwhile is lost.
const freeze = on => execFileSync('sudo', ['ip6tables', on ? '-I' : '-D', 'INPUT', '-p', 'udp', '-j', 'DROP']);
const again = process.argv[2] === 'again', only = again ? process.argv.slice(3) : [];
const group = async (name, f) => { if (again && (only.length ? !only.includes(name) : ['without Matter', 'pairing'].includes(name))) return; const g = good, b = bad, t = Date.now(); try { await f(); } catch (e) { bad++; console.log('FAIL', name, e.stack); } console.log(`${name}: ${good - g} right, ${bad - b} wrong (${((Date.now() - t) / 1000).toFixed(0)} s)`); };
const E = 'light.color_lamp', N = 'number.color_lamp_niveau_a_l_allumage', gear = { matter: { on: true, any_maker: true } };
let h, without;
process.on('exit', () => child?.kill('SIGKILL'));

if (again) h = await start();
await group('without Matter', async () => {
  h = await start({ gear: {} }, true); await wait(1500); without = memory();
  ok((await h.ask('matter/commission', { code: '1' })).error?.code === 'not_loaded', 'no Matter: the question is refused at once');
  ok(!(await h.ask('get_config')).result.components.includes('matter'), 'no Matter: the page is not told of it'); await stop();
  h = await start({ gear, home: { mute: true } }, true); await wait(500); ok((await h.ask('matter/commission', { code: '1' })).error?.code === 'not_loaded', 'mute: no Matter'); await stop();
});
await group('pairing', async () => {
  const all = await until(async () => { const x = await devices(); return Object.keys(x).length === 12 && x; }, 40000);
  h = await start({ gear }, true); await h.ask('subscribe_events', { event_type: 'device_registry_updated' });
  ok(await until(() => tool('list').stdout.includes('no device')), 'none yet'); const r = tool('pair', all.color.code); ok(r.status === 0 && r.stdout.includes('Color Lamp'), 'tools/matter.sh pair', r.stdout + r.stderr);
  ok(await until(() => h.state(E)), 'the lamp is there without a restart'); ok(h.events.some(e => e.data.action === 'create'), 'the page is told');
  const guest = await new House(h.base).login('guest', PASS);
  ok((await guest.ask('matter/commission', { code: all.white.code })).error?.code === 'unauthorized', 'a guest pairs nothing');
  same((await h.ask('matter/commission', { code: all.white.code })), { id: h.n, type: 'result', success: true, result: null }, 'matter/commission');
  for (const [k, d] of Object.entries(all)) if (!['color', 'white'].includes(k)) { const r = await h.ask('matter/commission', { code: d.code }); ok(r.success, 'pair ' + k, JSON.stringify(r)); }
  await until(async () => (await h.states())['light.lampe_pont']); await wait(1000);
});
await group('as Home Assistant shows them', async () => { const p = await portrait(h); for (const k of ['devices', 'entries', 'states', 'display']) same(p[k], gold[k], k); });
await group('orders and what devices say', async () => { const o = await orders(h); for (const k of Object.keys(gold.orders)) same(o[k], gold.orders[k], k); });
await group('questions', async () => {
  const d = await h.device('Color Lamp'), r = (await h.ask('matter/node_diagnostics', { device_id: d })).result;
  ok(r.node_id === 1 && r.available && r.node_type && Array.isArray(r.ip_adresses) && r.active_fabrics.length === 1, 'diagnostics', JSON.stringify(r));
  ok(Object.values((await h.ask('matter/ping_node', { device_id: d })).result).includes(true), 'ping');
  ok((await h.ask('matter/open_commissioning_window', { device_id: d })).result.commissioning_timeout === 300, 'window');
  ok((await h.ask('matter/interview_node', { device_id: d })).result === null, 'interview'); ok((await h.ask('matter/ping_node', { device_id: 'zz' })).error.code === 'node_not_found', 'nobody');
  for (const [k, x] of [['set_thread', { thread_operation_dataset: '0e08' }], ['set_wifi_credentials', { network_name: 'x', password: 'yyyyyyyy' }], ['commission', { code: '12' }], ['network_topology', {}]]) { const r = await h.ask('matter/' + k, x); ok(!r.late && (r.success || r.error.code), k, JSON.stringify(r)); }
  const g = await new House(h.base).login('guest', PASS); ok((await g.ask('matter/ping_node', { device_id: d })).success, 'a guest may ping'); ok((await g.ask('matter/remove_matter_fabric', { device_id: d, fabric_index: 1 })).error.code === 'unauthorized', 'a guest removes nothing');
});
await group('names that last', async () => {
  const d = await h.device('Color Lamp'), set = (e, x) => h.ask('config/entity_registry/update', { entity_id: e, ...x }), dset = x => h.ask('config/device_registry/update', { device_id: d, ...x });
  await dset({ name_by_user: 'Lampadaire', area_id: 'salon' }); await set(E, { name: 'Ambiance', icon: 'mdi:lamp' }); await set(N, { hidden_by: 'user', area_id: 'salon' });
  const look = async when => {
    ok((await h.state(E)).attributes.friendly_name === 'Lampadaire Ambiance', when + ' name', (await h.state(E)).attributes.friendly_name); ok((await h.state(N)).attributes.friendly_name === "Lampadaire Niveau à l'allumage", when + ' device name');
    const x = (await h.list('device')).find(x => x.id === d); ok(x.area_id === 'salon' && x.name_by_user === 'Lampadaire', when + ' area'); ok((await h.entry(N)).hidden_by === 'user' && (await h.shown(N)).hb && (await h.shown(N)).np === 'area', when + ' hidden');
  };
  await look('now'); await wait(1500); await stop(); h = await start(); ok(await until(async () => (await h.state(E)).state !== 'unavailable'), 'back after a restart'); await look('after a restart');
  ok((await h.state('event.two_buttons_bouton_1')).state.length > 20, 'the last press is not forgotten');
  await dset({ name_by_user: null }); await set(E, { name: null, icon: null }); ok((await h.state(E)).attributes.friendly_name === 'Color Lamp', 'its own name again');
});
await group('devices that go and come back', async () => {
  const before = await h.states(); freeze(true); for (const e of Object.keys(STEPS)) h.call(STEPS[e].entity, 'turn_off'); h.call('cover.volet_salon', 'stop_cover'); h.call('lock.front_lock', 'lock'); h.call('switch.volet_salon_inverser_le_sens_du_moteur', 'turn_off');
  ok(await until(async () => Object.entries(await h.states()).every(([e, s]) => !gold.states[e] || s.state === 'unavailable'), 110000), 'unavailable');
  const all = await h.states(); for (const e of Object.keys(gold.states)) ok(all[e].state === 'unavailable', e + ' is unavailable'); ok(!('brightness' in all[E].attributes) && all[E].attributes.supported_color_modes, 'only what lasts stays');
  const r = await h.ask('matter/ping_node', { device_id: await h.device('Prise') }); ok(!Object.values(r.result).includes(true), 'it does not answer', JSON.stringify(r));
  freeze(false); ok(await until(async () => (await h.state('switch.prise')).state !== 'unavailable', 60000), 'back');
  await until(async () => Object.values(await h.states()).every(s => s.state !== 'unavailable' || !gold.states[s.entity_id]), 60000);
  const now = await h.states(); for (const e of Object.keys(gold.states)) same(face(now[e]), face(before[e]), 'again ' + e);
  await h.call(E, 'turn_on', { brightness: 77 }); ok(await until(async () => (await h.state(E)).attributes.brightness === 77, 10000), 'orders pass again');
});
await group('a bridge', async () => {
  await devices(['bridge', '7', 'add', 'Lampe grenier']); ok(await until(() => h.state('light.lampe_grenier')), 'a new device behind it appears'); const d = await h.device('Lampe grenier'); ok(d, 'with its device');
  await h.call('light.lampe_grenier', 'turn_on'); ok(await until(async () => (await h.state('light.lampe_grenier')).state === 'on'), 'and works');
  await devices(['bridge', '7', 'bridgedDeviceBasicInformation', { reachable: false }]); ok(await until(async () => (await h.state('light.lampe_grenier')).state === 'unavailable'), 'out of reach'); ok((await h.state('light.lampe_pont')).state !== 'unavailable', 'the others are not');
  await devices(['bridge', '7', 'delete']); ok(await until(async () => !(await h.state('light.lampe_grenier')) && !(await h.device('Lampe grenier'))), 'then leaves');
});
const full = memory();
await group('removal', async () => {
  const list = tool('list').stdout, node = n => list.split('\n').find(l => l.includes(n)).trim().split(' ')[0];
  ok(tool('remove', node('Color Lamp')).status === 0, 'tools/matter.sh remove'); ok(await until(async () => !(await h.state(E)) && !(await h.device('Color Lamp'))), 'the lamp leaves');
  ok(!(await h.list('entity')).some(e => e.entity_id.includes('color_lamp')) && !fs.existsSync(`${D}/registry/${E}.json`), 'its entries too');
  tool('remove', node('Prise')); await wait(1200); await stop(); h = await start(); ok(await until(async () => !(await h.state('switch.prise')), 10000), 'one removed stays away'); ok(await until(async () => (await h.state('light.dim_lamp')).state !== 'unavailable'), 'the others stay');
  ok(await until(async () => !(await devices()).color.paired), 'the device is free'); 
  // matter.js 0.18.2 keeps a session that the other side closed, and only lets itself be found again without any: its button is pressed.
  await devices(['color', '1', 'reset']); const r = tool('pair', (await devices()).color.code); ok(r.status === 0, 'paired again', r.stderr); ok(await until(() => h.state(E)), 'and back under the same name');
});
await stop(); console.log(log.split('\n').filter(l => l && !/server went away|no server at/.test(l)).slice(0, 12).join('\n'));
console.log(`memory: ${without} kB without Matter, ${full} kB with 12 nodes, 14 devices and ${Object.keys(gold.states).length} entities`);
console.log(`${good} checks right, ${bad} wrong`); process.exit(bad ? 1 : 0);
