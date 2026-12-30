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

/** replaceChildren that skips null/false (the DOM would print "null"). */
export function fill(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter(c => c !== null && c !== undefined && c !== false));
}

/** Patch text only when it changed (cheap at 10 Hz, keeps selection/focus). */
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
    const err = new Error('The teacher server is not reachable. Is "djteacher ui" still running?');
    err.status = 0;
    throw err;
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty or non-JSON */ }
  if (!res.ok) {
    let msg = data && data.detail;
    if (Array.isArray(msg)) msg = msg.map(d => d.msg || JSON.stringify(d)).join('; ');
    const err = new Error(msg || `Request failed (${res.status})`);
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

export const fmtNum = (v, d = 2) =>
  (typeof v === 'number' && Number.isFinite(v)) ? String(Number(v.toFixed(d))) : '–';

export function fmtClock(s) {
  if (typeof s !== 'number' || !Number.isFinite(s)) return '0:00';
  s = Math.max(0, Math.floor(s));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export const EVIDENCE = {
  'published exercise': 'The source itself frames this as a practice drill.',
  'published technique': 'The source gives how-to steps, but not a drill.',
  'published practice method': 'The source describes how to practise, not one specific drill.',
  'reference': 'Background or rules only.',
  'practitioner guidance': 'Technique advice from working DJs and DJ schools. It is not a published drill.',
  'teacher design': 'Designed by this teacher, not taken from a source.',
};

export function evidenceBadge(label) {
  if (!label) return null;
  const slug = label.replace(/\s+/g, '-');
  return h('span', { class: `badge ev ev-${slug}`, tabindex: '0', title: EVIDENCE[label] || label,
    'data-tip': EVIDENCE[label] || label }, label);
}

export const SKILLS = {
  levels: 'Levels and loudness', counting: 'Counting beats and bars', cue_prep: 'Cue preparation',
  phrase_entry: 'Entering on the phrase', fade: 'Fades', cut: 'Cuts', bass_swap: 'Bass swap',
  tempo_match: 'Tempo matching', phase_lock: 'Keeping beats locked', filter: 'Filter', echo: 'Echo out',
  loop: 'Loop blend', fx_spinback: 'Spinback and brake', harmonic: 'Harmonic mixing', selection: 'Track selection',
};

export const THEORY_SKILLS = {
  theory_rhythm: 'Rhythm and metre', theory_structure: 'Song structure', theory_harmony: 'Harmony and keys',
  theory_sound: 'Sound and frequencies', theory_energy: 'Energy', theory_genre_edm: 'EDM genres',
  theory_genre_bollywood: 'Bollywood and Punjabi styles', theory_sets: 'Building sets',
};

export const humanise = s => {
  const t = String(s).replace(/_/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
};

// ---------------------------------------------------------------- measured values

const UNITS = { ms: 'ms', pct: '%', bars: 'bars', bar: 'bars', beats: 'beats', beat: 'beats', s: 's',
  db: 'dB', bpm: 'BPM', lu: 'LU', count: 'times' };

function unitOf(parts) {
  const at = parts.indexOf('in', 1);
  const p = at > 0 ? parts.slice(0, at) : parts;
  for (let i = p.length - 1; i >= 0; i--) {
    if (UNITS[p[i]] && (p[i] !== 's' || i === p.length - 1)) return { unit: UNITS[p[i]], at: i };
  }
  return null;
}

/** [{name, value}] from a step's measured dict; units come from the key names. */
export function measuredList(measured) {
  const out = [];
  const keys = Object.keys(measured || {});
  for (const key of keys) {
    const v = measured[key];
    if (key.includes('index') || key === 'line_beat' || key === 'line_beats') continue;
    if (typeof v === 'string') { out.push({ name: humanise(key), value: v }); continue; }
    if (typeof v !== 'number') continue;
    const parts = key.toLowerCase().split('_');
    let u = unitOf(parts);
    const last = parts[parts.length - 1];
    if (last === 'bar' || last === 'beat' || parts.indexOf('in', 1) > 0) u = null; // a position
    const words = u ? parts.filter((_, i) => i !== u.at) : parts;
    const unit = u ? ` ${u.unit}` : '';
    if (words[0] === 'offset' && v !== 0) {
      out.push({ name: 'Timing', value: `${fmtNum(Math.abs(v))}${unit} ${v > 0 ? 'late' : 'early'}` });
      continue;
    }
    out.push({ name: humanise(words.join('_')), value: `${fmtNum(v)}${unit}` });
  }
  return out;
}

export function friendlyFlag(flag) {
  const [name, deck] = String(flag).split(':');
  const d = deck ? ` on ${deck.replace('deck', 'deck ')}` : '';
  switch (name) {
    case 'sync_enabled': return 'Sync was on: beatmatching not observed';
    case 'quantize_on': return `Quantize was on${d}: your own timing was not fully observed`;
    case 'no_anchor': return `No verified downbeat anchor${d}`;
    case 'grid_unreliable': return `Beatgrid unreliable${d}`;
    case 'post_seek_samples_discarded': return 'Readings just after a jump in the track were ignored';
    default: return humanise(name) + d;
  }
}

export function passedOf(result) {
  if (!result) return null;
  if (result.passed !== undefined) return result.passed;
  const obs = (result.steps || []).filter(s => s.status !== 'not_observed');
  return obs.length ? obs.every(s => s.status === 'pass') : null;
}

export function verdict(passed, withheld) {
  if (withheld) return { text: 'Listen first', cls: 'na' };
  if (passed === true) return { text: 'Passed', cls: 'ok' };
  if (passed === false) return { text: 'Needs work', cls: 'bad' };
  return { text: 'Nothing observed', cls: 'na' };
}
