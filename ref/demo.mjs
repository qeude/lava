// Fills a fresh server with a house that does not exist, and pictures its dashboard for the README.
//   node demo.mjs BASE USER PASSWORD OUT
import { chromium } from 'playwright-core';
const [B, U, P, OUT] = process.argv.slice(2), C = B + '/';
const post = async (u, b, h = {}) => (await fetch(B + u, { method: 'POST', headers: h, body: b instanceof URLSearchParams ? b : JSON.stringify(b) })).json();
const f = await post('/auth/login_flow', { client_id: C, handler: ['homeassistant', null], redirect_uri: C }), d = await post('/auth/login_flow/' + f.flow_id, { client_id: C, username: U, password: P });
const t = await post('/auth/token', new URLSearchParams({ grant_type: 'authorization_code', code: d.result, client_id: C })), H = { Authorization: 'Bearer ' + t.access_token };
const lamp = { supported_color_modes: ['brightness'], color_mode: 'brightness', supported_features: 0 }, cover = { supported_features: 15, device_class: 'shutter' };
const house = {
  'light.living_room': ['on', { friendly_name: 'Living room', brightness: 180, ...lamp }], 'light.reading': ['on', { friendly_name: 'Reading lamp', brightness: 90, ...lamp }],
  'light.kitchen': ['off', { friendly_name: 'Kitchen', supported_color_modes: ['brightness'], supported_features: 0 }], 'switch.coffee': ['off', { friendly_name: 'Coffee machine', icon: 'mdi:coffee' }],
  'cover.bay_window': ['open', { friendly_name: 'Bay window', current_position: 100, ...cover }], 'cover.bedroom': ['closed', { friendly_name: 'Bedroom', current_position: 0, ...cover }],
  'sensor.temperature': ['20.6', { friendly_name: 'Temperature', unit_of_measurement: '°C', device_class: 'temperature', state_class: 'measurement' }],
  'sensor.humidity': ['48', { friendly_name: 'Humidity', unit_of_measurement: '%', device_class: 'humidity', state_class: 'measurement' }],
  'fan.stand': ['on', { friendly_name: 'Fan', percentage: 35, percentage_step: 1, supported_features: 1 }], 'vacuum.robot': ['docked', { friendly_name: 'Vacuum', supported_features: 12, battery_level: 100 }],
};
for (const [id, [state, attributes]] of Object.entries(house)) await post('/api/states/' + id, { state, attributes }, H);
const tile = (entity, ...features) => ({ type: 'tile', entity, features: features.map(type => ({ type })) }), part = (heading, icon, ...cards) => ({ type: 'grid', cards: [{ type: 'heading', heading, icon }, ...cards] });
const config = { views: [{ title: 'Home', path: 'home', type: 'sections', max_columns: 1, sections: [
  part('Lights', 'mdi:lightbulb-group', tile('light.living_room', 'light-brightness'), tile('light.reading', 'light-brightness'), tile('light.kitchen'), tile('switch.coffee')),
  part('Shutters', 'mdi:window-shutter', tile('cover.bay_window', 'cover-open-close'), tile('cover.bedroom', 'cover-open-close')),
  part('Air', 'mdi:thermometer', tile('sensor.temperature'), tile('sensor.humidity'), tile('fan.stand'), tile('vacuum.robot'))] }] };
const b = await chromium.launch({ channel: 'chrome' });
for (const colorScheme of ['light', 'dark']) {
  const p = await (await b.newContext({ viewport: { width: 393, height: 800 }, deviceScaleFactor: 2, locale: 'en-US', colorScheme, serviceWorkers: 'block' })).newPage();
  await p.goto(B); await p.locator('input[name=username]').fill(U); await p.locator('input[name=password]').fill(P); await p.keyboard.press('Enter'); await p.waitForTimeout(3500);
  if (colorScheme === 'light') { console.log(await p.evaluate(c => document.querySelector('home-assistant').hass.callWS({ type: 'lovelace/config/save', url_path: null, config: c }).then(() => 'saved', e => JSON.stringify(e)), config)); await p.reload(); await p.waitForTimeout(3500); }
  await p.waitForTimeout(1500); await p.screenshot({ path: `${OUT}-${colorScheme}.png` });
}
await b.close();
