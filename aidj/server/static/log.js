import { h, fill, api, on, fail } from './util.js';

const SKIP = new Set(['t', 'wall', 'src', 'kind']);
let timer = null;

export function initLog(root) {
  let events = [], kind = '';
  const select = h('select', { 'aria-label': 'Filter by kind', onchange: ev => { kind = ev.target.value; render(); } });
  const body = h('div', { class: 'log' });
  root.append(h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Log'), h('p', null, 'The latest events of the running (or last) set. Refreshes every 2 s.')),
    h('label', { class: 'field inline' }, h('span', null, 'Kind'), select)), body);

  function render() {
    const kinds = [...new Set(events.map(e => e.kind))].sort();
    fill(select, h('option', { value: '' }, 'all'), ...kinds.map(k => h('option', { value: k, selected: k === kind }, k)));
    const shown = events.filter(e => !kind || e.kind === kind).slice(-300).reverse();
    if (!shown.length) { fill(body, h('div', { class: 'panel empty' }, h('h3', null, 'No events yet'))); return; }
    fill(body, ...shown.map(e => {
      const bad = e.kind === 'error' || e.ok === false || e.kind === 'silence' || e.kind === 'load_fail';
      const rest = Object.entries(e).filter(([k]) => !SKIP.has(k)).map(([k, v]) => `${k}=${typeof v === 'object' ? JSON.stringify(v) : v}`).join('  ');
      return h('div', { class: `ev ${bad ? 'bad' : ''}` },
        h('span', { class: 'muted small ts' }, (e.wall || '').slice(11, 23)), h('span', { class: `badge src-${e.src}` }, e.src || ''),
        h('b', null, e.kind), h('span', { class: 'muted small rest' }, rest));
    }));
  }
  async function load() {
    try { events = (await api('/api/log?n=500')).events; render(); } catch (e) { if (e.status) fail(e); }
  }
  on('route', r => {
    clearInterval(timer);
    if (r === 'log') { load(); timer = setInterval(load, 2000); }
  });
}
