import { h, fill, api, fail, toast } from './util.js';
import { store, allCards, isScored } from './store.js';

const FOLDERS = ['bollywood', 'punjabi', 'electronic', 'romantic pop', 'practice'];
const COLS = 7;

function searchIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': '2', 'stroke-linecap': 'round', 'aria-hidden': 'true' })) svg.setAttribute(k, v);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', 'M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14ZM20 20l-4-4');
  svg.append(path);
  return svg;
}

const anchorOf = t => t.anchor_verified && t.anchor_s != null ? ['Verified', 'verified']
  : t.anchor_s != null ? ['Unverified', 'unverified'] : ['None', ''];

export function initTracks(root) {
  let tracks = [], folder = 'all', query = '', loading = false, launching = false;
  let openId = null;             // track whose editor row is open
  const slots = [null, null];    // track ids for deck 1 and deck 2

  const chips = h('div', { class: 'row wrap t-folders', role: 'group', 'aria-label': 'Filter by folder' });
  const search = h('input', { type: 'search', placeholder: 'Search titles', 'aria-label': 'Search titles',
    oninput: e => { query = e.target.value.toLowerCase(); render(); } });
  const summary = h('span', { class: 'badge t-summary' });
  const tbody = h('tbody');
  const table = h('table', { class: 't-table' },
    h('thead', null, h('tr', null, [['Practice pair', 'c-pair'], ['Title', 'c-title'], ['BPM', 'c-bpm num'], ['Key', 'c-key'],
      ['Anchor', 'c-anchor'], ['Phrase and beatgrid', 'c-info'], ['', 'c-edit']]
      .map(([t, c]) => h('th', { scope: 'col', class: c }, t || h('span', { class: 't-sr' }, 'Edit'))))), tbody);

  const slotEls = h('div', { class: 't-slots' });
  const hint = h('p', { class: 't-hint', role: 'status' });
  const drillSel = h('select', { 'aria-label': 'Drill for the playlist' });
  const launch = h('button', { class: 'btn primary', type: 'button', onclick: async () => {
    launching = true;
    update();
    try {
      await api('/api/launch-mixxx', { track_ids: [...slots] });
      toast('Launching Mixxx. Dismiss any sound-device dialog.');
    } catch (e) {
      if (e.status === 409 && /running/i.test(e.message)) toast('Mixxx is already running: load them from its library', 'warn');
      else fail(e);
    }
    launching = false;
    update();
  } }, 'Launch Mixxx with these');
  const exportBtn = h('button', { class: 'btn', type: 'button', onclick: async () => {
    try {
      const r = await api('/api/playlist', { drill_id: drillSel.value, track_ids: [...slots] });
      toast(`Playlist saved to ${r.path}. Import it in Mixxx.`);
    } catch (e) { fail(e); }
  } }, 'Export practice playlist');

  root.append(
    h('header', { class: 'page-head' },
      h('div', null, h('h1', null, 'Tracks'),
        h('p', null, 'An anchor is hot cue 1 on a track’s first downbeat: bars and phrases are counted from it. ' +
          'Check it by ear on the Practice screen, with the track loaded in Mixxx.')),
      summary),
    h('div', { class: 't-toolbar' }, chips, h('label', { class: 't-search' }, searchIcon(), search)),
    h('div', { class: 't-wrap' }, table),
    h('div', { class: 't-bar', role: 'region', 'aria-label': 'Practice pair' },
      slotEls,
      h('div', { class: 't-actions' }, hint,
        h('label', { class: 'field inline' }, h('span', null, 'For drill'), drillSel), exportBtn, launch)));

  const byId = id => tracks.find(t => t.track_id === id);
  const title = id => byId(id)?.title ?? id;
  const focusKey = key => key && root.querySelector(`[data-key="${key}"]`)?.focus({ preventScroll: true });

  function setSlot(i, id) {
    if (slots[i] === id) slots[i] = null;
    else {
      if (slots[1 - i] === id) slots[1 - i] = null;
      slots[i] = id;
    }
    render();
  }

  function update() {
    fill(slotEls, slots.map((id, i) => h('div', { class: `t-slot d${i + 1}${id === null ? ' is-empty' : ''}` },
      h('span', { class: 't-deck' }, `Deck ${i + 1}`),
      h('span', { class: 't-slot-title', title: id === null ? null : String(title(id)) },
        id === null ? 'No track chosen' : title(id)),
      id === null ? null : h('button', { class: 'icon-btn', type: 'button', 'data-key': `slot:${i}`,
        'aria-label': `Remove ${title(id)} from deck ${i + 1}`,
        onclick: () => {
          slots[i] = null;
          render();
          const back = root.querySelector(`[data-key="${id}:d${i + 1}"]`);
          if (back) back.focus();   // scrolls it into view
          else search.focus();      // the row is filtered out
        } }, '×'))));
    const n = slots.filter(id => id !== null).length;
    hint.textContent = n === 2 ? 'Pair ready.' : n === 1 ? `Choose a track for deck ${slots[0] === null ? 1 : 2}.`
      : 'Choose two tracks with the Deck buttons.';
    hint.classList.toggle('ready', n === 2);
    launch.disabled = launching || n !== 2;
    exportBtn.disabled = n !== 2 || !drillSel.value;
  }

  async function patch(t, body, control) {
    const key = control.dataset.key;
    control.disabled = true;
    try {
      Object.assign(t, await api(`/api/tracks/${t.track_id}`, body));
      toast(`Saved: ${t.title}`);
    } catch (e) { fail(e); }
    const elsewhere = document.activeElement && document.activeElement !== document.body && document.activeElement !== control;
    render();
    if (!elsewhere) focusKey(key);
  }

  function toggleEditor(id) {
    openId = openId === id ? null : id;
    render();
    focusKey(`${id}:edit`);
    if (openId !== null) tbody.querySelector('.t-editor-row')?.scrollIntoView({ block: 'nearest' });
  }

  function info(t) {
    return [
      h('span', { class: t.phrase_bars ? null : 't-dim' }, t.phrase_bars ? `${t.phrase_bars}-bar phrases` : 'Phrase not set'),
      h('span', { class: t.grid_reliable === false ? 't-warn' : t.grid_reliable === true ? null : 't-dim' },
        t.grid_reliable === true ? 'Grid reliable' : t.grid_reliable === false ? 'Grid unreliable' : 'Grid not checked'),
      t.variable_tempo ? h('span', { class: 't-warn' }, 'Variable tempo') : null,
    ];
  }

  function row(t) {
    const id = t.track_id;
    const pos = slots.indexOf(id);
    const [label, cls] = anchorOf(t);
    const open = openId === id;
    const bpm = t.file_bpm ? t.file_bpm.toFixed(1) : '–';
    return h('tr', { class: `t-row${pos >= 0 ? ` sel sel-${pos + 1}` : ''}${open ? ' open' : ''}`, 'data-id': id,
      onclick: e => { if (!e.target.closest('button, input, select, label') && !String(getSelection())) toggleEditor(id); } },
    h('td', { class: 'c-pair' }, h('div', { class: 't-assign', role: 'group', 'aria-label': `Deck for ${t.title}` },
      [0, 1].map(i => h('button', { type: 'button', class: `t-pick d${i + 1}`, 'data-key': `${id}:d${i + 1}`,
        'aria-pressed': String(slots[i] === id), 'aria-label': `Deck ${i + 1}: ${t.title}`,
        onclick: () => setSlot(i, id) }, h('span', { class: 't-pick-word' }, 'Deck '), String(i + 1))))),
    h('td', { class: 'c-title' },
      h('div', { class: 't-name' }, t.title),
      h('div', { class: 't-sub' }, h('span', null, t.folder || 'No folder'),
        h('span', { class: 't-fold-anchor' }, `Anchor: ${label.toLowerCase()}`), h('span', { class: 't-fold' }, `${bpm} BPM`), h('span', { class: 't-fold' }, t.key || 'No key'),
        h('span', { class: 't-fold t-fold-info' }, info(t)))),
    h('td', { class: 'c-bpm num' }, bpm),
    h('td', { class: 'c-key' }, t.key || '–'),
    h('td', { class: 'c-anchor' }, h('span', { class: `badge ${cls}` }, label)),
    h('td', { class: 'c-info' }, h('div', { class: 't-info' }, info(t))),
    h('td', { class: 'c-edit' }, h('button', { class: 'btn small ghost', type: 'button', 'data-key': `${id}:edit`,
      'aria-expanded': String(open), 'aria-label': `${open ? 'Close editor for' : 'Edit'} ${t.title}`,
      onclick: () => toggleEditor(id) }, open ? 'Close' : 'Edit')));
  }

  function editor(t) {
    const id = t.track_id;
    const [label] = anchorOf(t);
    return h('tr', { class: 't-editor-row', onkeydown: e => { if (e.key === 'Escape') toggleEditor(id); } },
      h('td', { colspan: String(COLS) }, h('div', { class: 't-editor' },
        h('label', { class: 'field' }, h('span', null, 'Phrase length'),
          h('select', { 'aria-label': `Phrase length of ${t.title}`, 'data-key': `${id}:phrase`, value: String(t.phrase_bars || ''),
            onchange: e => patch(t, { phrase_bars: Number(e.target.value) }, e.target) },
          h('option', { value: '', disabled: true }, 'Not set'), ['4', '8', '16'].map(v => h('option', { value: v }, `${v} bars`)))),
        h('label', { class: 'field' }, h('span', null, 'Beatgrid'),
          h('select', { 'aria-label': `Beatgrid of ${t.title}`, 'data-key': `${id}:grid`,
            value: t.grid_reliable === true ? 'yes' : t.grid_reliable === false ? 'no' : '',
            onchange: e => patch(t, { grid_reliable: e.target.value === 'yes' }, e.target) },
          h('option', { value: '', disabled: true }, 'Not checked'), h('option', { value: 'yes' }, 'Reliable'), h('option', { value: 'no' }, 'Unreliable'))),
        h('label', { class: 'check t-vt' }, h('input', { type: 'checkbox', checked: !!t.variable_tempo, 'data-key': `${id}:vt`,
          'aria-label': `${t.title} has variable tempo`, onchange: e => patch(t, { variable_tempo: e.target.checked }, e.target) }),
        h('span', null, 'Variable tempo')),
        h('p', { class: 't-note' }, label === 'Verified' ? 'Anchor verified by ear. '
          : `${label === 'None' ? 'No anchor yet.' : 'Anchor not verified yet.'} Load the track in Mixxx and use the check on the `,
        label === 'Verified' ? null : h('a', { href: '#practice' }, 'Practice screen'),
        label === 'Verified' ? 'Changes here save as you make them.' : '. Changes here save as you make them.'))));
  }

  function render() {
    const key = document.activeElement?.dataset?.key;
    const folders = [...new Set([...FOLDERS, ...tracks.map(t => t.folder).filter(Boolean)])];
    fill(chips, ['all', ...folders].map(f => {
      const n = f === 'all' ? tracks.length : tracks.filter(t => t.folder === f).length;
      return h('button', { class: 'chip', type: 'button', 'data-key': `folder:${f}`,
        'aria-pressed': String(folder === f), onclick: () => { folder = f; render(); } },
      f === 'all' ? 'All' : f, h('span', { class: 't-count' }, String(n)));
    }));
    const verified = tracks.filter(t => anchorOf(t)[0] === 'Verified').length;
    summary.hidden = !tracks.length;
    summary.textContent = `${verified} of ${tracks.length} anchors verified`;
    const shown = tracks.filter(t => (folder === 'all' || t.folder === folder) && String(t.title).toLowerCase().includes(query));
    fill(tbody, shown.length
      ? shown.map(t => [row(t), openId === t.track_id ? editor(t) : null])
      : h('tr', null, h('td', { colspan: String(COLS) }, h('div', { class: 'empty' },
        loading ? [h('i', { class: 'spinner' }), ' Loading library…']
          : tracks.length ? [h('h3', null, 'No tracks match'), 'Try another folder or a shorter search.']
            : [h('h3', null, 'No tracks found'), 'Add the songs folders to the Mixxx library.']))));
    update();
    focusKey(key);
  }

  drillSel.addEventListener('change', update);
  update();
  return {
    async show() {
      const current = drillSel.value || store.status?.drill_id || 'L2.D6';
      fill(drillSel, allCards().filter(isScored).map(c => h('option', { value: c.id }, `${c.id} · ${c.title}`)));
      drillSel.value = current;
      loading = !tracks.length;
      if (loading) render();
      try {
        tracks = await api('/api/tracks');
        slots.forEach((id, i) => { if (id !== null && !byId(id)) slots[i] = null; });
      } catch (e) { fail(e); tracks = []; }
      loading = false;
      render();
    },
  };
}
