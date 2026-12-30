import { h, setText, fail, toast } from './util.js';
import { store, on, emit, loadSettings, loadCatalog, modelLabel } from './store.js';
import { initPractice } from './practice.js';
import { initLearn, initDrawer } from './learn.js';
import { initTheory } from './theory.js';
import { initAsk } from './ask.js';
import { initTracks } from './tracks.js';
import { initProgress } from './progress.js';
import { initSettings } from './settings.js';

const ROUTES = ['practice', 'learn', 'theory', 'ask', 'tracks', 'progress', 'settings'];
const screens = {};
let route = null;

// ---------------------------------------------------------------- status (sidebar + banner)
const row = (tag, attrs) => {
  const text = h('span');
  const el = h(tag, { class: 'conn', ...attrs }, h('i', { class: 'dot', 'aria-hidden': 'true' }), text);
  return { el, set(label, cls) { setText(text, label); el.dataset.state = cls; } };
};
const cMixxx = row('div');
const cCtl = row('div');
const cRec = row('div');
const cCoach = row('a', { href: '#settings', title: 'Change the coach and model in Settings' });
document.getElementById('conn').append(cMixxx.el, cCtl.el, cRec.el, cCoach.el);
const banner = document.getElementById('statusbar');
let bannerKey = '';

function renderStatus() {
  const s = store.status, open = store.wsState === 'open';
  const connected = open && !!(s?.mixxx_connected ?? store.live?.connected);
  cMixxx.set(!open ? 'Teacher offline' : connected ? 'Mixxx connected' : 'Mixxx not connected', connected ? 'ok' : 'warn');
  cCtl.set(!open || !s ? 'Controller unknown' : s.controller_open ? 'Inpulse found' : 'Inpulse not found',
    open && s?.controller_open ? 'ok' : 'warn');
  const rec = open && !!(store.live?.recording ?? s?.recording);
  cRec.set(rec ? 'Recording' : 'Not recording', rec ? 'rec' : 'off');
  const cfg = s?.settings || store.settings;
  cCoach.set(!cfg ? 'Coach …' : cfg.coach_backend === 'claude_code'
    ? `Claude Code · ${modelLabel(cfg.attempt_model)}` : 'Template coach (offline)', 'off');
  let msg = null;
  if (!open) msg = ['Reconnecting to the teacher…', 'Is "djteacher ui" still running in a terminal?'];
  else if (!connected) msg = ['Mixxx is not connected.', 'Start Mixxx after the teacher. If Mixxx shows a sound-device dialog, dismiss it: the controller stays offline until you do.'];
  const key = msg ? msg[0] : '';
  if (key !== bannerKey) {
    bannerKey = key;
    banner.replaceChildren(...(msg ? [h('div', { class: 'banner' }, h('i', { class: 'dot', 'aria-hidden': 'true' }),
      h('span', null, h('b', null, msg[0]), ' ', msg[1]))] : []));
  }
}
on('live', renderStatus); on('ws', renderStatus); on('settings', renderStatus); on('status', renderStatus);

// ---------------------------------------------------------------- router
function go() {
  const [name, ...rest] = location.hash.replace(/^#/, '').split('/');
  const next = ROUTES.includes(name) ? name : 'practice';
  const changed = next !== route;
  route = next;
  document.body.dataset.route = route;
  for (const r of ROUTES) document.getElementById(`screen-${r}`).hidden = r !== route;
  document.querySelectorAll('.nav a').forEach(a => {
    if (a.dataset.route === route) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  document.title = `DJ Teacher · ${document.querySelector(`.nav a[data-route=${route}]`).textContent.trim()}`;
  if (changed) { window.scrollTo(0, 0); screens[route]?.show?.(); }
  emit('route', { route, arg: rest.length ? decodeURIComponent(rest.join('/')) : null });
}
window.addEventListener('hashchange', go);

// ---------------------------------------------------------------- live channel
let backoff = 500;
function connect() {
  const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.onopen = () => {
    backoff = 500;
    store.wsState = 'open';
    emit('ws', 'open');
  };
  ws.onmessage = ev => {
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    if (m.type === 'live') {
      store.live = m.data;
      store.status = m.status;
      emit('live');
    } else if (m.type === 'coach') {
      store.coach[m.attempt_id] = m.coach;
      emit('coach', m.attempt_id);
    } else if (m.type === 'toast') {
      toast(m.message, m.level);
    }
  };
  ws.onclose = () => {
    store.wsState = 'reconnecting';
    store.live = null;
    emit('ws', 'closed');
    emit('live');
    setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, 8000);
  };
}

// ---------------------------------------------------------------- boot
initDrawer();
const el = name => document.getElementById(`screen-${name}`);
screens.practice = initPractice(el('practice'));
screens.learn = initLearn(el('learn'));
screens.theory = initTheory(el('theory'));
screens.ask = initAsk(el('ask'));
screens.tracks = initTracks(el('tracks'));
screens.progress = initProgress(el('progress'));
screens.settings = initSettings(el('settings'));

window.addEventListener('unhandledrejection', e => fail(e.reason || {}));
(async () => {
  await Promise.all([loadSettings(), loadCatalog().catch(fail)]);
  go();
  connect();
})();
