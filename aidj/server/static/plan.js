import { h, fill, setText, api, toast, fail, store, on, fmtClock, humanise } from './util.js';

const LS = 'aidj.plan.v1';
const csv = s => s.split(',').map(x => x.trim()).filter(Boolean);

export function initPlan(root) {
  let blocks = [];
  let library = null;
  let planned = null;
  const saved = (() => { try { return JSON.parse(localStorage.getItem(LS) || '{}'); } catch { return {}; } })();

  const brief = h('textarea', { rows: 3, 'aria-label': 'Event brief', maxlength: 600,
    placeholder: 'Sangeet, 2 hours, families, peak with Punjabi, a romantic slot for the couple dance' }, saved.brief || '');
  const minutes = h('input', { type: 'number', min: 10, max: 600, step: 5, placeholder: 'from brief', 'aria-label': 'Minutes', value: saved.minutes || '', style: 'width:110px' });
  const skelBtn = h('button', { class: 'btn primary', onclick: makeSkeleton }, 'Make skeleton');
  const skelMsg = h('div', { class: 'muted small', 'aria-live': 'polite' });
  const table = h('div', { class: 'blocks' });
  const total = h('span', { class: 'muted' });
  const repeats = h('input', { type: 'checkbox', checked: !!saved.repeats });
  const planBtn = h('button', { class: 'btn primary', onclick: makePlan }, 'Plan the set');
  const result = h('div', { class: 'stack' });
  const startBox = h('div', { class: 'panel soft', hidden: true });

  root.append(h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Plan'),
    h('p', null, 'Describe the event. Claude drafts the block skeleton; you edit it; the optimiser picks and orders the tracks.'))),
    h('div', { class: 'stack' },
      h('div', { class: 'panel' }, h('div', { class: 'label' }, '1 · Event brief'), brief,
        h('div', { class: 'row wrap', style: 'margin-top:10px' },
          h('label', { class: 'field inline' }, h('span', null, 'Minutes'), minutes), skelBtn, skelMsg)),
      h('div', { class: 'panel' }, h('div', { class: 'panel-head' }, h('div', { class: 'label' }, '2 · Skeleton (editable)'), total),
        table, h('div', { class: 'row wrap', style: 'margin-top:12px' },
          h('button', { class: 'btn ghost small', onclick: () => { blocks.push({ name: `block_${blocks.length + 1}`, minutes: 15, energy_start: 5, energy_end: 6, filters: {} }); renderBlocks(); } }, '+ Add block'),
          h('label', { class: 'check', style: 'margin:0' }, repeats, h('span', null, 'Allow repeats (small library)')),
          planBtn)),
      result, startBox));

  function save() {
    localStorage.setItem(LS, JSON.stringify({ brief: brief.value, minutes: minutes.value, repeats: repeats.checked }));
  }
  [brief, minutes, repeats].forEach(el => el.addEventListener('change', save));

  function vocabTitle(key) {
    const s = library?.summary;
    const vals = s ? Object.keys(s[key] || {}) : [];
    return vals.length ? `available: ${vals.join(', ')}` : '';
  }

  function renderBlocks() {
    const sum = blocks.reduce((a, b) => a + (+b.minutes || 0), 0);
    setText(total, blocks.length ? `${blocks.length} blocks · ${Math.round(sum)} min` : '');
    if (!blocks.length) { fill(table, h('div', { class: 'muted' }, 'No skeleton yet: write a brief and press Make skeleton, or add blocks by hand.')); return; }
    const head = h('div', { class: 'b-row b-head' }, ...['Block', 'Minutes', 'E start', 'E end', 'Category', 'Language', 'Tags'].map(t => h('span', null, t)), h('span'));
    const num = (b, key, min, max, step) => h('input', { type: 'number', min, max, step, value: b[key], 'aria-label': key,
      onchange: ev => { b[key] = +ev.target.value; renderBlocks(); } });
    const list = (b, key, titleKey) => h('input', { type: 'text', value: (b.filters[key] || []).join(', '), title: vocabTitle(titleKey),
      placeholder: 'any', 'aria-label': key, onchange: ev => { const v = csv(ev.target.value); if (v.length) b.filters[key] = v; else delete b.filters[key]; } });
    fill(table, head, ...blocks.map((b, i) => h('div', { class: 'b-row' },
      h('input', { type: 'text', value: b.name, 'aria-label': 'name', onchange: ev => { b.name = ev.target.value; } }),
      num(b, 'minutes', 1, 600, 1), num(b, 'energy_start', 1, 10, 1), num(b, 'energy_end', 1, 10, 1),
      list(b, 'category', 'categories'), list(b, 'language', 'languages'), list(b, 'tags_any', 'tags'),
      h('button', { class: 'icon-btn', 'aria-label': 'Remove block', onclick: () => { blocks.splice(i, 1); renderBlocks(); } }, '×'))));
  }

  async function makeSkeleton() {
    if (!brief.value.trim()) { toast('Write a brief first.', 'warn'); return; }
    save();
    skelBtn.disabled = true;
    fill(skelMsg, h('span', { class: 'spinner' }), ' Asking Claude (up to 45 s)…');
    try {
      const r = await api('/api/skeleton', { brief: brief.value, minutes: minutes.value ? +minutes.value : null });
      blocks = r.blocks;
      renderBlocks();
      fill(skelMsg, h('span', { class: `badge src ${r.source === 'llm' ? 'claude' : ''}` }, r.source === 'llm' ? 'Claude' : 'default skeleton'),
        ` ${Math.round(r.minutes)} min`, r.error ? ` · Claude not used: ${r.error}` : '');
    } catch (e) { fill(skelMsg); fail(e); } finally { skelBtn.disabled = false; }
  }

  async function makePlan() {
    save();
    planBtn.disabled = true;
    fill(result, h('div', { class: 'panel muted' }, h('span', { class: 'spinner' }), ' Planning (annealing and checking every transition)…'));
    try {
      planned = await api('/api/plan', { blocks, allow_repeats: repeats.checked });
      renderPlan();
    } catch (e) { fill(result); fail(e); } finally { planBtn.disabled = false; }
  }

  function renderPlan() {
    const p = planned;
    if (!p || !p.slots.length) { fill(result, h('div', { class: 'panel warnbox' }, 'The plan has no tracks. ', (p?.notes || []).join(' '))); startBox.hidden = true; return; }
    const secs = p.slots.reduce((a, s) => a + (s.duration_s || 0), 0);
    fill(result, h('div', { class: 'panel' },
      h('div', { class: 'panel-head' }, h('div', { class: 'label' }, '3 · The set'), h('span', { class: 'muted' }, `${p.tracks} tracks`)),
      p.notes.length ? h('div', { class: 'warnbox small', style: 'margin-bottom:10px' }, p.notes.map(n => h('div', null, n))) : null,
      h('div', { class: 't-wrap' }, h('table', { class: 't-table' },
        h('thead', null, h('tr', null, ...['#', 'Block', 'Track', 'BPM', 'Key', 'E / target', 'Transition into it'].map(t => h('th', null, t)))),
        h('tbody', null, p.slots.map(s => {
          const t = s.transition;
          return h('tr', null, h('td', { class: 'num' }, s.i), h('td', null, h('span', { class: 'chip' }, humanise(s.block))),
            h('td', { class: 'c-title' }, h('div', { class: 't-name' }, s.title), h('div', { class: 'muted small' }, s.artist || '')),
            h('td', { class: 'num' }, s.bpm ?? '–'), h('td', null, s.key || '–'), h('td', null, `E${s.energy ?? '?'} / ${s.target_energy}`),
            h('td', null, t ? h('div', null, h('span', { class: `badge ${t.fallback_only ? 'unverified' : 'verified'}` }, humanise(t.technique)),
              ` ${Math.round(t.overlap_beats / 4)} bars · score ${t.score}`, h('div', { class: 'muted small' }, t.reason)) : h('span', { class: 'muted' }, 'opening track')));
        }))))));
    fill(startBox, h('div', { class: 'label' }, '4 · Start'),
      h('p', { class: 'muted small' }, 'Starting opens the AIDJ MIDI port first, then launches Mixxx with the settings folder below, waits for it to connect, then runs the set. Install the mapping in Settings first (Mixxx closed).'),
      h('div', { class: 'row wrap' },
        h('label', { class: 'field grow', style: 'margin:0' }, h('span', null, 'Mixxx settings folder (required, no default)'),
          h('input', { type: 'text', id: 'start-path', value: store.settings?.settings_path || '', placeholder: '/path/to/mixxx-profile' })),
        h('button', { class: 'btn primary large', onclick: startSet }, 'Start set')));
    startBox.hidden = false;
    if (!store.settings) api('/api/settings').then(s => { store.settings = s; const i = startBox.querySelector('#start-path'); if (i && !i.value) i.value = s.settings_path || ''; }).catch(() => {});
  }

  async function startSet() {
    const path = startBox.querySelector('#start-path').value.trim();
    try {
      await api('/api/start', { settings_path: path });
      toast('Starting: MIDI port, then Mixxx…');
      location.hash = '#live';
    } catch (e) { fail(e); }
  }

  api('/api/library').then(l => { library = l; }).catch(() => {});
  api('/api/plan').then(p => { if (p.slots?.length) { planned = p; blocks = p.blocks; renderBlocks(); renderPlan(); } }).catch(() => {});
  renderBlocks();
}
