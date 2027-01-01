// What Lava adds to the official interface: no sidebar, and one button for the person signed in (appearance, tabs, app settings, sign out).
// It only uses events the interface itself listens to: hass-kiosk-mode, settheme, hass-logout, hass-show-notifications.
const WORDS = {
  fr: { me: 'Profil', look: 'Apparence', auto: 'Auto', light: 'Clair', dark: 'Sombre', edit: "Modifier l'écran", news: 'Notifications', app: "Réglages de l'application", out: 'Se déconnecter' },
  en: { me: 'Profile', look: 'Appearance', auto: 'Auto', light: 'Light', dark: 'Dark', edit: 'Edit the screen', news: 'Notifications', app: 'App settings', out: 'Sign out' },
};
const tell = (to, type, detail = {}) => to.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true }));
const root = () => document.querySelector('home-assistant'), hass = () => root()?.hass;
const editing = () => new URLSearchParams(location.search).get('edit') === '1';
// A screen of the house, not a page of the interface such as /profile.
const onScreen = () => hass()?.panels?.[location.pathname.split('/')[1]]?.component_name === 'lovelace';

const box = document.createElement('div'), $ = (s) => box.shadowRoot.querySelector(s);
box.attachShadow({ mode: 'open' }).innerHTML = `<style>
  :host { position: fixed; z-index: 5; top: env(safe-area-inset-top, 0px); right: calc(8px + env(safe-area-inset-right, 0px)); font-family: var(--primary-font-family, var(--ha-font-family-body, system-ui, sans-serif)); color: var(--primary-text-color) }
  :host([hidden]) { display: none }
  button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; -webkit-tap-highlight-color: transparent }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px }
  #me { display: grid; place-items: center; width: 48px; height: 56px; padding: 0 }
  #me span { position: relative; display: grid; place-items: center; width: 32px; height: 32px; border-radius: 50%; background: var(--divider-color); font-size: 14px; font-weight: 600 }
  #me img { position: absolute; inset: 0; width: 100%; height: 100%; border-radius: 50%; object-fit: cover }
  #me[data-news] span::after { content: ''; position: absolute; top: -1px; right: -1px; width: 10px; height: 10px; border-radius: 50%; background: var(--accent-color) }
  #sheet { position: fixed; inset: calc(56px + env(safe-area-inset-top, 0px)) calc(12px + env(safe-area-inset-right, 0px)) auto auto; box-sizing: border-box; width: min(296px, calc(100vw - 24px)); margin: 0; padding: 8px; border: 1px solid var(--divider-color); border-radius: 16px; background: var(--card-background-color); color: inherit; box-shadow: 0 12px 32px rgb(0 0 0 / .28) }
  h2 { margin: 8px 12px 12px; font-size: 18px; font-weight: 600 }
  p { margin: 0 12px 6px; font-size: 13px; color: var(--secondary-text-color) }
  #look { display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; margin: 0 4px 8px; padding: 4px; border-radius: 12px; background: var(--secondary-background-color) }
  #look button { min-height: 40px; border-radius: 8px; font-size: 14px }
  #look button[aria-checked=true] { background: color-mix(in srgb, var(--primary-text-color) 10%, var(--card-background-color)); font-weight: 600; box-shadow: 0 1px 3px rgb(0 0 0 / .24) }
  .row { display: flex; justify-content: space-between; align-items: center; width: 100%; min-height: 44px; padding: 0 12px; border-radius: 10px; font-size: 15px; text-align: start }
  .row[hidden] { display: none } .row b { font-weight: 600; color: var(--secondary-text-color) }
  @media (hover: hover) { .row:hover { background: var(--secondary-background-color) } }
</style>
<button id="me" popovertarget="sheet"><span></span></button>
<div id="sheet" popover><h2></h2><p id="label"></p><div id="look" role="radiogroup" aria-labelledby="label"><button role="radio" data-dark=""></button><button role="radio" data-dark="false"></button><button role="radio" data-dark="true"></button></div>
<button class="row" id="news"><span></span><b></b></button><button class="row" id="edit"></button><button class="row" id="app"></button><button class="row" id="out"></button></div>`;

let news = 0, kiosk;
function draw() {
  const h = hass(); if (!h?.user) return;
  const plain = onScreen() && !editing();
  box.hidden = !plain;
  if (kiosk !== !editing()) tell(window, 'hass-kiosk-mode', { enable: (kiosk = !editing()) });
  if (!plain) return;
  const w = WORDS[h.language?.startsWith('fr') ? 'fr' : 'en'], name = h.user.name, photo = Object.values(h.states).find((s) => s.attributes.user_id === h.user.id)?.attributes.entity_picture;
  const face = $('#me span'), key = name + photo;
  if (face.dataset.key !== key) {
    face.dataset.key = key; face.textContent = name.slice(0, 1).toUpperCase();
    if (photo) { const i = new Image(); i.alt = ''; i.onload = () => face.append(i); i.src = photo; }
  }
  $('#me').ariaLabel = `${w.me} ${name}`; $('#me').toggleAttribute('data-news', news > 0);
  $('h2').textContent = name; $('#label').textContent = w.look;
  const dark = h.selectedTheme?.dark;
  $('#look').querySelectorAll('button').forEach((b, i) => { b.textContent = [w.auto, w.light, w.dark][i]; b.ariaChecked = String(b.dataset.dark === (dark === undefined || dark === null ? '' : String(dark))); });
  $('#news span').textContent = w.news; $('#news b').textContent = news || '';
  $('#edit').textContent = w.edit; $('#edit').hidden = !h.user.is_admin;
  $('#app').textContent = w.app; $('#app').hidden = !h.auth.external;
  $('#out').textContent = w.out;
}
const act = (id, what) => $(id).addEventListener('click', () => { $('#sheet').hidePopover(); what(); });
$('#look').addEventListener('click', (e) => { const d = e.target.dataset.dark; if (d === undefined) return; tell(root(), 'settheme', { dark: d === '' ? undefined : d === 'true' }); draw(); });
$('#sheet').addEventListener('beforetoggle', draw);
act('#news', () => tell(root().shadowRoot.querySelector('home-assistant-main'), 'hass-show-notifications'));
act('#edit', () => location.assign(location.pathname + '?edit=1'));
act('#app', () => hass().auth.external.fireMessage({ type: 'config_screen/show' }));
act('#out', () => tell(root(), 'hass-logout'));

// The interface ends the title of each page with its own name.
const named = () => { const t = document.title.replace(/Home Assistant$/, 'Lava'); if (t !== document.title) document.title = t; };
new MutationObserver(named).observe(document.querySelector('title'), { childList: true });

// A page shown in a screen (an iframe card) can ask for the appearance chosen here, to follow it: it posts { type: 'lava-look' } to its parent,
// and gets { type: 'lava-look', dark } now and at each change.
let askers = [];
const look = (to) => to.postMessage({ type: 'lava-look', dark: !!hass()?.themes?.darkMode }, '*');
const looks = () => setTimeout(() => { askers = askers.filter((w) => !w.closed); askers.forEach(look); }, 50);
addEventListener('message', (e) => { if (e.data?.type !== 'lava-look' || !e.source || e.source === window || e.source.parent !== window) return; if (!askers.includes(e.source)) askers.push(e.source); if (hass()?.themes) look(e.source); });
addEventListener('settheme', looks); matchMedia('(prefers-color-scheme: dark)').addEventListener('change', looks);

async function start() {
  while (!hass()?.user || !hass().panels) await new Promise((r) => setTimeout(r, 50));
  document.body.append(box); draw(); looks();
  hass().connection.subscribeMessage((m) => {
    if (m.type === 'current') news = Object.keys(m.notifications).length; else news += { added: 1, removed: -1 }[m.type] * Object.keys(m.notifications).length || 0;
    draw();
  }, { type: 'persistent_notification/subscribe' });
  // The interface changes the address without telling the page in every case (it leaves the edit mode that way).
  let last = location.href; setInterval(() => { if (last !== location.href) { last = location.href; draw(); } }, 250);
}
start();
