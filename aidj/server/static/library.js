import { h, fill, setText, api, fail, on, fmtClock } from './util.js';

export function initLibrary(root) {
  let rows = [], sort = { key: 'category', dir: 1 }, q = '', cat = '';
  const search = h('input', { type: 'search', placeholder: 'Search title, artist, tag', 'aria-label': 'Search', oninput: ev => { q = ev.target.value.toLowerCase(); render(); } });
  const chips = h('div', { class: 'row wrap t-folders' });
  const body = h('div');
  const summary = h('p', { class: 'muted' });
  const sheet = h('span');
  root.append(h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Library'), summary), sheet),
    h('div', { class: 't-toolbar' }, chips, search), body);

  const COLS = [['title', 'Title', ''], ['artist', 'Artist', ''], ['category', 'Category', ''], ['language', 'Language', ''],
    ['bpm', 'BPM', 'num'], ['key', 'Key', ''], ['energy', 'Energy', 'num'], ['vocal_pct', 'Vocal %', 'num'],
    ['grid_reliable', 'Grid', ''], ['lyrics', 'Lyrics', ''], ['duration_s', 'Length', 'num']];

  function render() {
    const cats = [...new Set(rows.map(r => r.category))].sort();
    fill(chips, h('button', { class: 'chip', 'aria-pressed': cat === '', onclick: () => { cat = ''; render(); } }, `All ${rows.length}`),
      ...cats.map(c => h('button', { class: 'chip', 'aria-pressed': cat === c, onclick: () => { cat = c; render(); } }, `${c} ${rows.filter(r => r.category === c).length}`)));
    const shown = rows.filter(r => (!cat || r.category === cat)
      && (!q || `${r.title} ${r.artist} ${r.tags.join(' ')}`.toLowerCase().includes(q)))
      .sort((a, b) => {
        const x = a[sort.key], y = b[sort.key];
        return (x < y ? -1 : x > y ? 1 : 0) * sort.dir;
      });
    if (!rows.length) { fill(body, h('div', { class: 'panel empty' }, h('h3', null, 'No analysed tracks yet'), h('p', { class: 'muted' }, 'Run this in a terminal:'), h('code', null, '.venv-analysis/bin/python -m aidj.analysis run'))); return; }
    fill(body, h('div', { class: 't-wrap' }, h('table', { class: 't-table' },
      h('thead', null, h('tr', null, COLS.map(([k, label, cls]) => h('th', { class: cls, 'aria-sort': sort.key === k ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none' },
        h('button', { class: 'linkish sortbtn', onclick: () => { sort = { key: k, dir: sort.key === k ? -sort.dir : 1 }; render(); } }, label + (sort.key === k ? (sort.dir > 0 ? ' ▲' : ' ▼') : '')))))),
      h('tbody', null, shown.map(r => h('tr', { title: r.path },
        h('td', { class: 'c-title' }, h('div', { class: 't-name' }, r.title), (() => { const own = r.tags.filter(x => !r.lyric_tags.includes(x)); return own.length ? h('div', { class: 'muted small' }, own.join(' · ')) : null; })()),
        h('td', null, r.artist || h('span', { class: 'muted' }, '–')), h('td', null, h('span', { class: 'chip' }, r.category)), h('td', null, r.language),
        h('td', { class: 'num c-bpm' }, r.bpm), h('td', null, r.key || '–'),
        h('td', { class: 'num' }, h('span', { class: `elevel e${r.energy}` }, r.energy)),
        h('td', { class: 'num' }, `${r.vocal_pct}%`),
        h('td', null, h('span', { class: `badge ${r.grid_reliable ? 'verified' : 'unverified'}`, title: `drift ${r.drift_ms} ms` }, r.grid_reliable ? 'reliable' : `drift ${r.drift_ms} ms`)),
        h('td', null, r.lyrics ? h('div', null, h('span', { class: 'badge verified', title: `alignment confidence ${r.lyric_confidence}` }, `lyrics ${Math.round(r.lyric_confidence * 100)}%`),
          r.lyric_tags.length ? h('div', { class: 'row wrap lyric-tags' }, r.lyric_tags.map(x => h('span', { class: `chip flag ${/(explicit)/.test(x) ? 'bad' : ''}` }, x))) : null)
          : h('span', { class: 'muted small' }, 'no lyrics')),
        h('td', { class: 'num' }, fmtClock(r.duration_s))))))));
  }

  async function load() {
    try {
      const l = await api('/api/library');
      rows = l.tracks;
      const s = l.summary;
      const ly = s.lyrics || { with_lyrics: 0, coverage: 0 };
      setText(summary, `${s.n_tracks} tracks · ${Object.entries(s.categories).map(([k, v]) => `${k} ${v}`).join(' · ')} · lyrics for ${ly.with_lyrics}/${s.n_tracks} (${Math.round(ly.coverage * 100)}%)`);
      fill(sheet, l.audit_sheet.exists ? h('a', { class: 'btn', href: l.audit_sheet.url, download: '' }, 'Analysis audit sheet (CSV)')
        : h('span', { class: 'muted small', title: l.audit_sheet.how }, `No audit sheet yet: ${l.audit_sheet.how}`));
      render();
    } catch (e) { fail(e); }
  }
  on('route', r => { if (r === 'library') load(); });
  load();
}
