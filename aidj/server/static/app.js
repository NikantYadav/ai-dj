import { h, setText, icon, store, on, emit } from './util.js';
import { initLive } from './live.js';
import { initPlan } from './plan.js';
import { initLibrary } from './library.js';
import { initLog } from './log.js';
import { initSettings } from './settings.js';

const ROUTES = {
  live: ['Live', 'M3 12h4l3-8 4 16 3-8h4'],
  plan: ['Plan', 'M4 6h16M4 12h10M4 18h13'],
  library: ['Library', 'M3 6h13M3 12h13M3 18h8M21 17.5V6l-3 1'],
  log: ['Log', 'M5 4h14v16H5zM9 9h6M9 13h6'],
  settings: ['Settings', 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0'],
};
const screens = {};
let route = null;

for (const a of document.querySelectorAll('.nav a[data-route]')) {
  const [label, path] = ROUTES[a.dataset.route];
  a.append(icon(path), label);
}

// ---------------------------------------------------------------- connection rows
const row = tag => {
  const text = h('span');
  const el = h(tag, { class: 'conn' }, h('i', { class: 'dot', 'aria-hidden': 'true' }), text);
  return { el, set(label, state) { setText(text, label); el.dataset.state = state; } };
};
const cSrv = row('div'), cSet = row('div'), cLlm = row('div');
document.getElementById('conn').append(cSrv.el, cSet.el, cLlm.el);
const banner = document.getElementById('statusbar');
let bannerKey = '';

function renderStatus() {
  const live = store.live, open = store.ws === 'open';
  cSrv.set(open ? 'Server connected' : 'Server offline', open ? 'ok' : 'warn');
  const running = !!live?.running;
  const launch = live?.launch?.phase;
  cSet.set(running ? 'Set running' : launch && launch !== 'idle' ? `Starting: ${launch}` : 'No set running',
    running ? 'ok' : 'off');
  const llm = live?.llm;
  cLlm.set(!llm ? 'Claude …' : llm.available ? `Claude · ${llm.model}${llm.failures ? ` · ${llm.failures} fallback` : ''}`
    : 'Claude unavailable (rule-based)', llm?.available ? 'ok' : 'warn');
  let msg = null;
  if (!open) msg = ['Reconnecting to the AI DJ server…', 'Is "aidj ui" still running in a terminal?'];
  else if (launch === 'error') msg = ['Could not start the set.', live.launch.message];
  const key = msg ? msg.join('|') : '';
  if (key !== bannerKey) {
    bannerKey = key;
    banner.replaceChildren(...(msg ? [h('div', { class: 'banner' }, h('i', { class: 'dot', 'aria-hidden': 'true' }),
      h('span', null, h('b', null, msg[0]), ' ', msg[1]))] : []));
  }
}
on('live', renderStatus); on('ws', renderStatus);

// ---------------------------------------------------------------- router
function go() {
  const name = location.hash.replace(/^#/, '').split('/')[0];
  const next = ROUTES[name] ? name : 'live';
  const changed = next !== route;
  route = next;
  for (const [n, el] of Object.entries(screens)) el.hidden = n !== route;
  for (const a of document.querySelectorAll('.nav a[data-route]')) {
    if (a.dataset.route === route) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  document.title = `${ROUTES[route][0]} · AI DJ`;
  if (changed) emit('route', route);
}
for (const [name, init] of Object.entries({ live: initLive, plan: initPlan, library: initLibrary, log: initLog, settings: initSettings })) {
  screens[name] = document.getElementById(`screen-${name}`);
  init(screens[name]);
}
window.addEventListener('hashchange', go);
go();

// ---------------------------------------------------------------- live feed (WebSocket, ~4 Hz)
function connect() {
  const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onopen = () => { store.ws = 'open'; emit('ws'); };
  ws.onmessage = ev => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === 'live') { store.live = msg; emit('live', msg); }
  };
  ws.onclose = () => { store.ws = 'closed'; emit('ws'); setTimeout(connect, 1000); };
  ws.onerror = () => ws.close();
}
connect();
renderStatus();
