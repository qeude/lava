// Asks what no honest client asks, and checks that the server still stands. For a server made for it, never for a real house.
//   node hostile.mjs BASE USER PASSWORD GUEST PASSWORD [SECONDS] [SEED]
import net from 'node:net';
const [B, U, P, G, GP, SECONDS = '40', SEED = '1'] = process.argv.slice(2), C = B + '/', url = new URL(B), bad = [];
let seed = Number(SEED); const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n; }, pick = a => a[rnd(a.length)];
const check = (name, ok, more = '') => { console.log(ok ? 'ok  ' : 'BAD ', name, more); if (!ok) bad.push(name); };
const ask = (u, o = {}) => fetch(B + u, { signal: AbortSignal.timeout(20000), ...o }).then(async r => ({ status: r.status, text: await r.text() }), e => ({ status: 0, text: String(e.cause ?? e) }));
const alive = async () => (await ask('/auth/providers')).status === 200;
let last = ''; const stands = async name => { const ok = await alive(); check(name, ok, ok ? '' : last.slice(0, 600)); if (!ok) { console.log('the server fell'); process.exit(1); } };
const J = { 'content-type': 'application/json' };
const begin = () => ask('/auth/login_flow', { method: 'POST', headers: J, body: JSON.stringify({ client_id: C, handler: ['homeassistant', null], redirect_uri: C }) }).then(r => r.status === 200 ? JSON.parse(r.text).flow_id : '');
const enter = (f, u, p, h = {}) => ask('/auth/login_flow/' + f, { method: 'POST', headers: { ...J, ...h }, body: JSON.stringify({ client_id: C, username: u, password: p }) }).then(r => JSON.parse(r.text));
const login = async (u, p) => { const d = await enter(await begin(), u, p); return JSON.parse((await ask('/auth/token', { method: 'POST', body: new URLSearchParams({ grant_type: 'authorization_code', code: d.result, client_id: C }) })).text); };
const socket = token => new Promise((yes, no) => {
  const w = new WebSocket(B.replace('http', 'ws') + '/api/websocket'); let id = 0; const waits = new Map(); w.gone = new Promise(r => w.onclose = r);
  w.call = m => new Promise(r => { const n = ++id; const t = setTimeout(() => { waits.delete(n); r('silence'); }, 15000); waits.set(n, x => { clearTimeout(t); r(x); }); w.send(JSON.stringify({ ...m, id: n })); });
  w.onerror = no; w.onmessage = e => { for (const m of [JSON.parse(e.data)].flat()) { if (m.type === 'auth_required') w.send(JSON.stringify({ type: 'auth', access_token: token })); else if (m.type === 'auth_ok') yes(w); else if (m.type === 'auth_invalid') no(m); else if (m.type === 'result' || m.type === 'pong') { waits.get(m.id)?.(m); waits.delete(m.id); } } };
});
const timed = async f => { const t = Date.now(); await f(); return Date.now() - t; };

// ---- without an account ----
const part = (head, body) => ask('/auth/token', { method: 'POST', headers: { 'content-type': 'multipart/form-data; boundary=B' }, body: `--B\r\nContent-Disposition: form-data; name="action"${head}\r\n\r\n${body}` });
for (const x of ['é', 'aé', '€', '', 'a', '\r', '\n', 'é\r\n', '--B', '\r\n--B']) await part('', x);
await stands('a form cut short');
const many = '{' + Array.from({ length: 200000 }, (_, i) => `"k${i}":1`).join(',') + '}', b64 = x => Buffer.from(x).toString('base64url');
let ms = await timed(() => ask('/api/states', { headers: { authorization: `Bearer ${b64('{"alg":"HS256"}')}.${b64(many.slice(0, 20000))}.x` } }));
check('a long false token is refused at once', ms < 1000, ms + ' ms');
for (const x of ['[', '{"a":', '[{"a":']) { last = 'deep ' + x; await ask('/auth/login_flow', { method: 'POST', headers: J, body: x.repeat(600000) }); }
await stands('a deeply nested body');
for (const p of ['/api/brands/integration/%C3%A9/icon.png', '/api/brands/%C3%A9/a/icon.png', '/api/map_tiles/fonts/%F0%9F%98%80/0-255.pbf', '/api/map_tiles/vector/-1/é/2.mvt', '/api/image/serve/%C3%A9/512x512', '/api/media_player_proxy/é', '/auth/login_flow/é', '/%', '/%C3', '/local/..%2f..%2fstate.json', '/static/%2e%2e/%2e%2e/etc/passwd', '/é.é'])
  for (const h of [{}, { authorization: 'Bearer é'.normalize('NFC').replace('é', '\xe9') }, { range: 'bytes=9-3' }, { 'x-forwarded-for': ',,,' }]) { last = p; const r = await ask(p, { headers: h }); if (/root:x|"refresh":\[/.test(r.text)) check('no file leaks by ' + p, false); }
await stands('strange addresses');
const raw = text => new Promise(r => { const s = net.connect(url.port, url.hostname, () => s.write(text)); let got = ''; s.on('data', d => got += d); s.on('close', () => r(got)); s.on('error', () => r(got)); setTimeout(() => { s.destroy(); }, 400); });
await Promise.all(['\r\n\r\n', 'GET\r\n\r\n', 'GET / \r\n\r\n', 'GET /é HTTP/1.1\r\n\r\n', Buffer.from([0xff, 0xfe, 13, 10, 13, 10]), 'POST /auth/token HTTP/1.1\r\nContent-Length: 99999999999999999999\r\n\r\n', 'POST /auth/token HTTP/1.1\r\nContent-Length: -1\r\n\r\n', 'GET / HTTP/1.1\r\n:\r\né:é\r\n\r\n', 'POST /auth/token HTTP/1.1\r\nContent-Type: multipart/form-data; boundary=\r\nContent-Length: 1\r\n\r\na', 'NOTIFY /api/lava/sonos/ HTTP/1.1\r\n\r\n', 'NOTIFY /api/lava/sonos/é/é HTTP/1.1\r\n\r\n', 'A'.repeat(40000)].map(raw));
await stands('broken requests');
const wsHead = 'GET /api/websocket HTTP/1.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: a\r\n\r\n';
await Promise.all([[0x81, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0, 0, 0, 0], [0x81, 0x01, 0x41], [0xff, 0x80, 0, 0, 0, 0], [0x88, 0x81, 0, 0, 0, 0, 1], [0x81, 0xfe, 0xff, 0xff, 0, 0, 0, 0, ...Array(65535).fill(0x20)]].map(f => raw(Buffer.concat([Buffer.from(wsHead), Buffer.from(f)]))));
await stands('broken frames');
const flow = await begin(); for (let i = 0; i < 260; i++) await begin();
check('260 sign-ins begun do not keep the next one out', !!(await begin()));

// ---- wrong passwords, seen from two addresses behind the proxy ----
const f2 = await begin(), one = { 'x-forwarded-for': '10.0.0.1' }, two = { 'x-forwarded-for': '10.0.0.2' };
for (let i = 0; i < 5; i++) await enter(f2, U, 'wrong', one);
check('five wrong passwords stop that address', (await enter(f2, U, P, one)).type === 'form');
check('and no other', (await enter(f2, U, P, two)).type === 'create_entry');

// ---- places ----
const held = await Promise.all(Array.from({ length: 230 }, () => new Promise(r => { const s = net.connect(url.port, url.hostname, () => r(s)); s.on('error', () => r(s)); s.on('close', () => s.over = true); })));
await new Promise(r => setTimeout(r, 300)); check('one address cannot take every place', held.filter(s => s.over).length >= 38, held.filter(s => s.over).length + ' of 230 refused'); held.forEach(s => s.destroy());
await new Promise(r => setTimeout(r, 300)); await stands('many connections');

// ---- with an account ----
const mine = await login(U, P), H = { authorization: 'Bearer ' + mine.access_token, ...J }, w = await socket(mine.access_token);
ms = await timed(() => w.call({ type: 'frontend/set_user_data', key: 'x', value: 1 }).then(() => w.call({ type: 'render_template', template: 'a', variables: JSON.parse(many) })));
check('an object of 200000 keys', ms < 6000, ms + ' ms'); await stands('after it');
check('too much kept for a user is refused', (await w.call({ type: 'frontend/set_user_data', key: 'big', value: 'a'.repeat(2200000) })).success === false);
const guest = await login(G, GP), GH = { authorization: 'Bearer ' + guest.access_token, ...J }, gw = await socket(guest.access_token);
const reg = JSON.parse((await ask('/api/mobile_app/registrations', { method: 'POST', headers: GH, body: JSON.stringify({ app_id: 'io.x', app_name: 'x', app_version: '1', device_id: 'h', device_name: 'Hostile', manufacturer: 'x', model: 'x', os_name: 'x', os_version: '1', supports_encryption: false }) })).text);
const hook = (type, data) => ask('/api/webhook/' + reg.webhook_id, { method: 'POST', headers: J, body: JSON.stringify({ type, data }) });
const heard = []; const w2 = await socket(mine.access_token); const old = w2.onmessage; w2.onmessage = e => { heard.push(e.data); old(e); }; await w2.call({ type: 'subscribe_events', event_type: 'call_service' });
await hook('call_service', { domain: 'recorder', service: 'purge', service_data: { keep_days: 0 } }); await hook('call_service', { domain: 'persistent_notification', service: 'create', service_data: { message: 'hello' } }); await w2.call({ type: 'ping' });
check('a guest\'s phone does not purge the history', !heard.some(x => x.includes('"purge"')));

// ---- at random ----
const words = ['', 'é', 'aé', '1234é', '€€€', '😀', 'a'.repeat(5000), '9223372036854775807', '-9223372036854775808', '9'.repeat(40), '1e999', '-1e308', 'nan', 'inf', '1_0', '+-1', '2026-12-31', '2026-12-31T23:59:59.999999+14:00', '9999-12-31T23:59:59Z', '0001-01-01T00:00:00Z', '2026-02-30', '2190-01-01', '99:99', '23:59:59', '9:05', 'é:é', '-1:-1', '%Y-%é%', '%-', '%', 'light.living_room', 'sensor.', '.', '..', 'sensor.é', 'history', 'hour', 'week', 'month', 'day', 'year', '5minute', 'mean', 'fr', 'lovelace', '../x', '\u0000', '"', '\\', '{{ 1 }}', '{%', '{{', '((', '[a-', '(a+)+$', ' ', '\n'];
const nums = [0, 1, -1, 2, 7, 255, 1.5, -0.1, 1001, 100000, 4294967296, 9223372036854775807, -9223372036854775808, 1e19, 1e308, -1e308, 1e-320];
const value = (d = 0) => { const k = rnd(d > 2 ? 6 : 9); return k < 3 ? pick(words) : k < 5 ? pick(nums) : k === 5 ? pick([null, true, false]) : k === 6 ? Array.from({ length: rnd(4) }, () => value(d + 1)) : Object.fromEntries(Array.from({ length: rnd(5) }, () => [pick(keys), value(d + 1)])); };
const keys = ['entity_id', 'entity_ids', 'start_time', 'end_time', 'period', 'offset', 'duration', 'calendar', 'fixed_period', 'rolling_window', 'statistic_id', 'statistic_ids', 'types', 'units', 'temperature', 'key', 'value', 'url_path', 'config', 'template', 'variables', 'domain', 'service', 'service_data', 'target', 'event_type', 'event_data', 'language', 'category', 'integration', 'hours', 'days', 'minutes', 'seconds', 'first_weekday', 'forecast_type', 'brightness', 'brightness_step_pct', 'hs_color', 'color_temp_kelvin', 'transition', 'message', 'title', 'state', 'attributes', 'device_id', 'webhook_id', 'item_type', 'item_id', 'name', 'icon', 'unique_id', 'type', 'gps', 'gps_accuracy', 'battery', 'location_name', 'options', 'options_domain', 'subscription', 'context_id', 'timeout', 'strict', 'report_errors', 'data', 'minimal_response', 'significant_changes_only', 'push_token', 'push_url', 'device_name', 'app_data', 'sensor', 'unit_of_measurement'];
const kinds = 'ping get_config get_states subscribe_entities subscribe_events unsubscribe_events persistent_notification/subscribe config/device_registry/list config/device_registry/update config/entity_registry/list config/entity_registry/get config/entity_registry/update config/entity_registry/settings/get config/entity_registry/get_automatic_entity_ids search/related manifest/get trace/contexts config/auth/list config_entries/get_single sensor/device_class_convertible_units config/entity_registry/get_entries person/list get_services call_service call_service call_service fire_event frontend/get_user_data frontend/set_user_data frontend/get_translations frontend/get_icons lovelace/config weather/subscribe_forecast brands/access_token media_player/browse_media mobile_app/push_notification_channel mobile_app/push_notification_confirm render_template history/history_during_period history/history_during_period recorder/statistics_during_period recorder/statistics_during_period recorder/statistic_during_period recorder/statistic_during_period recorder/statistic_during_period recorder/list_statistic_ids recorder/get_statistics_metadata logbook/get_events history/stream logbook/event_stream matter/node_diagnostics matter/ping_node matter/x'.split(' ');
const domains = ['light', 'switch', 'cover', 'fan', 'vacuum', 'climate', 'media_player', 'select', 'number', 'time', 'button', 'homeassistant', 'persistent_notification', 'notify', 'script', 'automation', 'scene', 'timer', 'input_boolean'], services = ['turn_on', 'turn_off', 'toggle', 'set_value', 'set_temperature', 'set_percentage', 'set_cover_position', 'volume_set', 'select_option', 'press', 'create', 'dismiss', 'reload', 'trigger', 'start', 'x'];
const filters = ['default', 'abs', 'round', 'string', 'list', 'join', 'select', 'map', 'unique', 'count', 'first', 'last', 'sort', 'reverse', 'sum', 'lower', 'upper', 'title', 'trim', 'replace', 'tojson', 'from_json', 'timestamp_local', 'timestamp_utc', 'timestamp_custom', 'as_timestamp', 'as_datetime', 'as_local', 'as_timedelta', 'int', 'float', 'bool', 'items', 'dictsort', 'multiply', 'add', 'regex_match', 'regex_replace', 'regex_findall', 'batch', 'slice', 'ordinal', 'slugify', 'strptime', 'relative_time', 'time_since', 'time_until', 'log', 'sin', 'sqrt', 'min', 'max', 'median', 'average', 'base64_encode', 'base64_decode', 'is_number', 'bitwise_and', 'pack', 'unpack', 'states', 'has_value', 'state_attr', 'expand', 'distance', 'closest', 'md5', 'range', 'timedelta', 'today_at', 'zip', 'namespace'];
const tests = ['number', 'string', 'defined', 'none', 'divisibleby', 'in', 'match', 'search', 'odd', 'even', 'eq', 'lt'], methods = ['strftime', 'isoformat', 'replace', 'split', 'join', 'find', 'count', 'strip', 'timestamp', 'date', 'weekday', 'year', 'day', 'total_seconds', 'days', 'seconds', 'items', 'keys', 'get', 'startswith', 'index', 'attributes', 'state'];
const lit = () => { const k = rnd(10); return k < 4 ? "'" + pick(words).slice(0, 60).replace(/[\\']/g, '') .replace(/\n/g, ' ') + "'" : k < 7 ? String(BigInt(Math.trunc(Math.max(-9e18, Math.min(9e18, pick(nums)))))) : k === 7 ? '1.0e' + pick(['3', '18', '19', '300', '-5']) : k === 8 ? pick(['now()', 'utcnow()', 'today_at()', 'states', 'states.sensor', 'none', 'true', '[]', '{}', 'zz', '-9223372036854775807 - 1', "timedelta(days=99999)"]) : `[${lit()},${lit()}]`; };
const expr = (d = 0) => { if (d > 3) return lit(); const e = () => expr(d + 1); switch (rnd(9)) { case 0: case 1: return lit(); case 2: case 3: return `(${e()} ${pick(['+', '-', '*', '/', '//', '%', '**', '~', '<', '==', 'in', 'and', 'or', '+', '-'])} ${e()})`; case 4: return `(${e()} | ${pick(filters)}${rnd(2) ? `(${e()})` : rnd(3) ? '' : `(${e()},${e()})`})`; case 5: return `(${e()}).${pick(methods)}${rnd(3) ? `(${rnd(2) ? e() : ''})` : ''}`; case 6: return `(${e()} is ${pick(tests)}${rnd(2) ? `(${e()})` : ''})`; case 7: return `${pick(filters)}(${e()}${rnd(2) ? ',' + e() : ''})`; default: return `(${e()})[${rnd(2) ? e() : e() + ':' + e()}]`; } };
const until = Date.now() + Number(SECONDS) * 1000; let n = 0, slow = [0, ''], ws = w; const socks = [w];
const timing = async (what, f) => { last = what; const t = Date.now(); const r = await f(); const d = Date.now() - t; if (d > slow[0]) slow = [d, what.slice(0, 200)]; n++; return r; };
while (Date.now() < until) {
  for (let i = 0; i < 40; i++) {
    const t = '{{ ' + expr() + ' }}'; await timing('template ' + t, () => ask('/api/template', { method: 'POST', headers: H, body: JSON.stringify({ template: t, variables: { zz: value() } }) }));
    const m = { type: pick(kinds) }; for (let k = rnd(7); k > 0; k--) m[pick(keys)] = value();
    if (/history|recorder|logbook/.test(m.type) && rnd(4)) { m.start_time = pick(['2026-12-30T00:00:00Z', '1971-01-01', '2190-12-31']); m.entity_ids = ['light.living_room']; m.statistic_ids = ['sensor.temperature']; m.statistic_id = 'sensor.temperature'; m.period = pick(['hour', 'day', 'month', '5minute', 'week', 'year']); if (m.type.endsWith('statistic_during_period') && rnd(2)) { delete m.period; m[pick(['calendar', 'fixed_period', 'rolling_window'])] = { period: pick(['hour', 'day', 'week', 'month', 'year']), offset: pick([value(), pick(nums)]), duration: pick([{ hours: pick(nums) }, { days: pick(nums) }, value()]), start_time: pick(words), end_time: pick(words) }; } }
    if (m.type === 'call_service') { m.domain = pick(domains); m.service = pick(services); m.target = { entity_id: pick(['light.living_room', 'cover.bay_window', 'light.lampe_d_essai', 'all', value()]) }; m.service_data = value(1); if (typeof m.service_data !== 'object') m.service_data = {}; }
    await timing('socket ' + JSON.stringify(m), () => ws.readyState === 1 ? ws.call(m) : null);
    if (ws.readyState !== 1 && await alive()) { ws = await socket(mine.access_token); socks.push(ws); }
    const kind = pick(['get_config', 'get_zones', 'register_sensor', 'update_sensor_states', 'update_location', 'update_registration', 'call_service', 'render_template', 'fire_event', 'x']); let d = value(); if (kind === 'update_location') d = { gps: [pick(nums), pick(nums)], gps_accuracy: pick(nums), battery: value(), ...(rnd(2) ? { location_name: pick(words) } : {}) }; if (kind === 'register_sensor') d = { type: pick(['sensor', 'binary_sensor', 'é']), unique_id: pick(words), name: pick(words), state: value(), attributes: value(), device_class: pick(words) }; if (kind === 'update_sensor_states') d = [{ type: 'sensor', unique_id: pick(words), state: value(), attributes: value() }];
    await timing('webhook ' + kind + ' ' + JSON.stringify(d), () => hook(kind, d));
    const q = () => encodeURIComponent(pick(words).slice(0, 80)), p = pick([() => `/api/history/period/${q()}?end_time=${q()}&filter_entity_id=light.living_room`, () => `/api/logbook/${q()}?period=${q()}&entity=${q()}`, () => `/api/logbook?period=${pick(nums)}`, () => `/api/states/${q()}`, () => `/api/calendars/${q()}?start=${q()}&end=${q()}`]);
    await timing('GET ' + (last = p()), () => ask(last.replace(/^GET /, ''), { headers: H }));
    await timing('POST service', () => ask(`/api/services/${pick(domains)}/${pick(services)}`, { method: 'POST', headers: H, body: JSON.stringify({ entity_id: pick(['light.living_room', 'all', 'fan.stand']), ...(Object(value(1))) }) }));
    if (rnd(3) === 0) await timing('state', () => ask('/api/states/' + pick(['sensor.temperature', 'sensor.é', 'zone.x', 'sensor.' + 'a'.repeat(300)]), { method: 'POST', headers: H, body: JSON.stringify({ state: value(), attributes: value() }) }));
    if (!(await alive())) { check('at random', false, last.slice(0, 900)); process.exit(1); }
  }
}
check(`${n} questions at random, seed ${SEED}`, await alive(), `slowest ${slow[0]} ms: ${slow[1]}`);

// ---- taken back ----
await ask('/auth/revoke', { method: 'POST', body: new URLSearchParams({ token: guest.refresh_token }) });
check('a sign-in taken back closes its connections', await Promise.race([gw.gone.then(() => true), new Promise(r => setTimeout(() => r(false), 3000))]));
check('and its token', (await ask('/api/states', { headers: GH })).status === 401); check('not the others', (await ask('/api/states', { headers: H })).status === 200);
console.log(bad.length ? `${bad.length} wrong` : 'all good'); process.exit(bad.length ? 1 : 0);
