// Shared helpers. All dynamic text goes through h()/textContent, never innerHTML.

export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked' || k === 'disabled' || k === 'selected' || k === 'hidden') el[k] = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
  if (tag === 'select' && attrs && attrs.value !== undefined) el.value = attrs.value;
  return el;
}

export function fill(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
}

/** Patch text only when it changed (cheap at 4 Hz, keeps selection and focus). */
export function setText(el, text) {
  if (el.textContent !== text) el.textContent = text;
}

export async function api(path, body, method) {
  const opts = { method: method || (body === undefined ? 'GET' : 'POST'), headers: {} };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    const err = new Error('The AI DJ server is not reachable. Is "aidj ui" still running?');
    err.status = 0;
    throw err;
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON */ }
  if (!res.ok) {
    const err = new Error((data && data.detail) || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

export function toast(message, level = 'info') {
  const box = document.getElementById('toasts');
  if ([...box.children].some(c => c.dataset.msg === message)) return;
  const el = h('div', { class: `toast toast-${level}` },
    h('span', null, message),
    h('button', { class: 'icon-btn', 'aria-label': 'Dismiss', onclick: () => el.remove() }, '×'));
  el.dataset.msg = message;
  box.append(el);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => el.remove(), level === 'error' ? 9000 : 5000);
}

export const fail = e => toast(e.message || String(e), 'error');

export const fmtNum = (v, d = 1) =>
  (typeof v === 'number' && Number.isFinite(v)) ? String(Number(v.toFixed(d))) : '–';

export function fmtClock(s) {
  if (typeof s !== 'number' || !Number.isFinite(s)) return '–';
  const neg = s < 0;
  s = Math.floor(Math.abs(s));
  return `${neg ? '-' : ''}${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export const humanise = s => {
  const t = String(s).replace(/_/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
};

/** First defined value among several property paths ("now_playing.title"). */
export function pick(obj, ...paths) {
  for (const p of paths) {
    let v = obj;
    for (const k of p.split('.')) { v = v == null ? undefined : v[k]; }
    if (v !== undefined && v !== null) return v;
  }
  return undefined;
}

// ---------------------------------------------------------------- tiny event bus + store
export const store = { live: null, ws: 'connecting', settings: null };
const handlers = {};
export const on = (name, fn) => { (handlers[name] ||= []).push(fn); };
export const emit = (name, data) => (handlers[name] || []).forEach(fn => fn(data));

export const icon = path => {
  const NS = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(NS, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) svg.setAttribute(k, v);
  const p = document.createElementNS(NS, 'path');
  p.setAttribute('d', path);
  svg.append(p);
  return h('span', { class: 'icon', 'aria-hidden': 'true' }, svg);
};
