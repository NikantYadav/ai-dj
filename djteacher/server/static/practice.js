import { h, fill, setText, api, fail, fmtNum, fmtClock, evidenceBadge, measuredList, friendlyFlag,
  verdict } from './util.js';
import { store, on, emit, loadCard, allCards, isScored, cardTitle, cardChip, modelLabel } from './store.js';

const lessonName = t => String(t || '').replace(/^(L\d+|Strand B|Optional)\s*—\s*/, '');
const lessonOf = id => (store.catalog?.lessons || []).find(l => l.cards.some(c => c.id === id)) || null;
/** First scored drill of the first lesson not yet mastered (no model call). */
function suggestedDrill() {
  for (const l of store.catalog?.lessons || []) {
    if (l.mastered) continue;
    const c = l.cards.find(isScored);
    if (c) return { card: c, lesson: l };
  }
  return null;
}

// ---------------------------------------------------------------- variants
const SB = [
  { id: 'SB.D4', v: 'align', label: 'Eight steps: align (D4)' },
  { id: 'SB.D5.covered', v: 'covered_screen', label: 'Covered screen (ears only)' },
  { id: 'SB.D5.hold', v: 'one_minute_hold', label: 'One-minute hold' },
  { id: 'SB.D5.launch', v: 'phrase_launch', label: 'Phrase launch' },
  { id: 'SB.D5.recovery', v: 'recovery', label: 'Recovery' },
  { id: 'SB.D5.home', v: 'ear_id', label: 'Which deck is faster' },
];
const GROUPS = [
  [{ id: 'L3.D9', v: 'd9', label: 'Cut on the one (D9)' },
    { id: 'L3.B1', v: 'b1', label: 'Drop on the one (B1)' },
    { id: 'L3.B2', v: 'b2', label: 'Drop on the four (B2)' },
    { id: 'L3.D14', v: 'end_to_end', label: 'End-to-end (D14)' },
    { id: 'L3.D14', v: 'fade_out', label: 'Fade-out (D14)' },
    { id: 'L3.D14', v: 'stop_start', label: 'Stop/start (D14)' }],
  [{ id: 'L4.D8.DDJT', v: 'ddjt_4_into_8', label: 'DDJT: swap 4 bars into 8' },
    { id: 'L4.D8.DDJP', v: 'ddjp_phrase', label: 'Digital DJ Pool: swap on a phrase' }],
  SB,
  [{ id: 'L6.D11.DDJP', v: 'ddjp', label: 'Digital DJ Pool echo out' },
    { id: 'L6.D11.DDJT', v: 'ddjt', label: 'DDJT echo at any BPM' }],
];
const groupOf = id => GROUPS.find(g => g.some(o => o.id === id)) || null;

export function initPractice(root) {
  let card = null;          // full card of the current drill
  let cardFor = null;
  let opts = { variant: null, deck_a: '1', fade_bars: 8, random: false };
  let busy = null;          // 'starting' | 'stopping'
  let results = null;       // results() of the attempt on screen
  let resultsSession = '';
  let preflightKey = '';
  let anchorOpen = null;    // deck whose anchor form is open
  let preflightTimer = null;

  // ------------------------------------------------------------ stage (top card)
  const eyebrowEl = h('div', { class: 'eyebrow' });
  const titleEl = h('h1', { class: 'drill-name' });
  const subEl = h('div', { class: 'drill-sub' });
  const recEl = h('span', { class: 'rec-chip', hidden: true }, h('i', { class: 'dot', 'aria-hidden': 'true' }), 'REC');
  const elapsedEl = h('div', { class: 'elapsed', 'aria-label': 'Elapsed time' }, '0:00');
  const startLabel = h('span', { class: 'start-label' }, 'Start attempt');
  const startKey = h('kbd', null, 'Space');
  const startBtn = h('button', { class: 'start', type: 'button', onclick: () => toggle() }, startLabel, startKey);
  const pickEl = h('div', { class: 'pick-drill', hidden: true });
  const stageAct = h('div', { class: 'stage-act' }, h('div', { class: 'clock' }, recEl, elapsedEl), startBtn);
  const startBar = h('section', { class: 'stage', 'aria-label': 'Current drill' },
    h('div', { class: 'stage-main' }, h('div', { class: 'stage-text' }, eyebrowEl, titleEl, subEl), stageAct),
    pickEl);

  // ------------------------------------------------------------ setup checklist (shown until Mixxx is connected)
  const setupEl = h('section', { class: 'setup panel', hidden: true, 'aria-label': 'Get connected' });
  let setupKey = '';
  function renderSetup() {
    const open = store.wsState === 'open', s = store.status;
    const connected = open && !!s?.mixxx_connected;
    setupEl.hidden = connected;
    if (connected) return;
    const steps = [
      [open, 'Teacher running', 'The terminal running "djteacher ui" must stay open.'],
      [!!s?.controller_open, 'Inpulse plugged in', 'Connect the controller by USB. If you plugged it in after starting the teacher, restart the teacher.'],
      [connected, 'Start Mixxx', 'Open Mixxx now (after the teacher). If it shows a sound-device dialog, dismiss it: controllers stay offline until you do.'],
      [false, 'Load a track on each deck', 'Pick two tracks in the Tracks tab, or load them straight from the Mixxx library.'],
    ];
    const key = JSON.stringify(steps.map(x => x[0]));
    if (key === setupKey) return;
    setupKey = key;
    const firstTodo = steps.findIndex(x => !x[0]);
    fill(setupEl,
      h('div', { class: 'panel-head' }, h('h2', null, 'Get connected'), h('span', { class: 'muted small' }, 'This updates by itself')),
      h('ol', { class: 'setup-steps' }, steps.map(([done, title, help], i) =>
        h('li', { class: done ? 'done' : i === firstTodo ? 'now' : 'todo' },
          h('span', { class: 'step-no', 'aria-hidden': 'true' }, done ? '✓' : String(i + 1)),
          h('div', null, h('b', null, title), done ? null : h('p', { class: 'muted small' }, help))))),
      h('p', { class: 'muted small' }, 'Still stuck? ', h('a', { href: '#settings' }, 'Settings › Setup check'), ' lists what is missing.'));
  }

  // ------------------------------------------------------------ decks
  function deckView(n) {
    const role = h('span', { class: 'role' });
    const title = h('div', { class: 'track-title' });
    const meta = h('div', { class: 'track-meta' });
    const playing = h('span', { class: 'playstate' });
    const bpm = h('div', { class: 'bpm' }, '–');
    const bpmBox = h('div', { class: 'bpm-box' }, bpm, h('span', { class: 'unit' }, 'BPM'));
    const dots = [1, 2, 3, 4].map(i => h('span', { class: 'beat' }, String(i)));
    const barText = h('div', { class: 'bartext' });
    const phraseFill = h('div', { class: 'phrase-fill' });
    const ticks = h('div', { class: 'phrase-ticks' });
    const phrase = h('div', { class: 'phrase', role: 'img', 'aria-label': `Deck ${n} position in the phrase` },
      phraseFill, ticks);
    const vol = h('div', { class: 'vol-fill' });
    const countRow = h('div', { class: 'count-row' },
      h('div', { class: 'beats', 'aria-hidden': 'true' }, dots), bpmBox);
    const phraseRow = h('div', { class: 'count-text' }, barText, phrase);
    const el = h('article', { class: `deck deck-${n}`, 'aria-label': `Deck ${n}` },
      h('div', { class: 'deck-head' },
        h('span', { class: 'deck-no' }, `Deck ${n}`), role, playing),
      h('div', { class: 'deck-names' }, title, meta),
      countRow, phraseRow,
      h('div', { class: 'vol', title: 'Channel volume' }, h('span', null, 'Volume'), h('div', { class: 'vol-bar' }, vol)));
    let ticksFor = null;
    function update(d, allowed, isA) {
      setText(role, isA ? 'A · outgoing' : 'B · incoming');
      const t = d?.track;
      setText(title, t ? t.title : d?.loaded ? 'Track not found in the Mixxx library' : 'No track loaded');
      const bits = [];
      if (t) {
        if (t.folder) bits.push(t.folder);
        if (t.key) bits.push(`Key ${t.key}`);
        bits.push(t.anchor_verified ? `${t.phrase_bars || 8}-bar phrases` : 'no verified anchor');
      }
      if (d?.sync) bits.push('SYNC on');
      setText(meta, bits.join(' · '));
      el.classList.toggle('is-playing', !!d?.playing);
      setText(playing, d?.playing ? 'Playing' : d?.loaded ? 'Stopped' : '');
      vol.style.width = `${Math.round(Math.max(0, Math.min(1, d?.volume ?? 0)) * 100)}%`;
      bpmBox.hidden = !allowed;
      countRow.hidden = !allowed;
      phraseRow.hidden = !allowed;
      const c = allowed ? d?.count : null;
      setText(bpm, allowed && d?.loaded && d?.bpm ? d.bpm.toFixed(1) : '–');
      dots.forEach((dot, i) => dot.classList.toggle('lit', !!c && !c.before_anchor && c.beat_in_bar === i + 1));
      let text = '';
      if (c && c.before_anchor) text = 'Before the first downbeat';
      else if (c) text = `Bar ${c.bar_in_phrase} of ${c.phrase_bars} · Phrase ${c.phrase}`;
      else if (d?.loaded) text = 'No bar count: verify a downbeat anchor';
      else text = 'Load a track in Mixxx';
      setText(barText, text);
      barText.classList.toggle('muted', !c);
      const pb = c?.phrase_bars || t?.phrase_bars || 8;
      if (ticksFor !== pb) {
        ticksFor = pb;
        ticks.replaceChildren(...Array.from({ length: pb }, () => h('i')));
      }
      const done = c && !c.before_anchor ? ((c.bar_in_phrase - 1) * 4 + c.beat_in_bar) / (pb * 4) : 0;
      phraseFill.style.width = `${done * 100}%`;
      el.classList.toggle('last-bar', !!c && !c.before_anchor && c.bar_in_phrase === pb);
    }
    return { el, update };
  }
  const decks = { 1: deckView(1), 2: deckView(2) };

  const marker = h('div', { class: 'phase-marker' });
  const phaseVal = h('div', { class: 'phase-val' }, '–');
  const phaseBand = h('div', { class: 'phase-band' });
  const phase = h('div', { class: 'phase panel' },
    h('div', { class: 'phase-head' }, h('b', null, 'Phase between decks'), h('span', { class: 'uncal', title: 'The colour bands are teacher thresholds, not published numbers.' }, 'uncalibrated'), phaseBand, phaseVal),
    h('div', { class: 'phase-track', role: 'img', 'aria-label': 'Phase difference between the decks, minus 60 to plus 60 milliseconds' },
      h('div', { class: 'phase-bands' }), h('div', { class: 'phase-zero' }), marker),
    h('div', { class: 'phase-scale' }, h('span', null, '−60 ms · deck 2 ahead'), h('span', null, '0'),
      h('span', null, 'deck 1 ahead · +60 ms')));
  const redacted = h('div', { class: 'redacted', hidden: true });
  const deckStack = h('div', { class: 'decks' }, redacted, h('div', { class: 'deck-pair' }, decks[1].el, decks[2].el), phase);

  // ------------------------------------------------------------ results
  const resultsEl = h('section', { class: 'results panel', hidden: true, 'aria-label': 'Attempt results' });

  // ------------------------------------------------------------ side column
  const drillPanel = h('section', { class: 'panel drill', 'aria-label': 'Drill brief' });
  const preflightList = h('ul', { class: 'preflight' });
  const preflightSummary = h('span', { class: 'count-badge' });
  const preflightPanel = h('section', { class: 'panel checks' }, h('div', { class: 'panel-head' }, h('h2', null, 'Before you start'), preflightSummary), preflightList);
  const historyList = h('ul', { class: 'attempts' });
  const historyPanel = h('section', { class: 'panel' }, h('h2', null, 'This session'), historyList);

  root.append(h('div', { class: 'practice' },
    h('div', { class: 'practice-main' }, startBar, setupEl, resultsEl, deckStack),
    h('div', { class: 'practice-side' }, drillPanel, preflightPanel, historyPanel)));

  const attemptRunning = () => !!store.status?.attempt;

  // ------------------------------------------------------------ drill panel
  async function chooseDrill(drillId, patch) {
    const next = { ...opts, ...patch };
    const entry = groupOf(drillId)?.find(o => o.id === drillId && (!next.variant || o.v === next.variant))
      || groupOf(drillId)?.find(o => o.id === drillId);
    next.variant = entry ? entry.v : null;
    const body = { drill_id: drillId, deck_a: next.deck_a };
    if (next.variant) body.variant = next.variant;
    if (drillId.startsWith('L2.')) body.fade_bars = next.fade_bars;
    if (drillId === 'L3.D9') body.random = next.random;
    try {
      const res = await api('/api/drill', body);
      opts = next;
      cardFor = drillId;
      if (results && results.drill_id !== drillId) { results = null; renderResults(); }
      card = { ...(await loadCard(drillId)), ...res.card };
      if (store.status) {
        Object.assign(store.status, { drill_id: drillId,
          live_help_allowed: card.live_help !== false && store.status.settings?.live_display !== false });
      }
      renderDrill();
      renderLive();
      preflightKey = '';
      pollPreflight();
    } catch (e) { fail(e); renderDrill(); }
  }
  on('practise', id => { opts.variant = null; chooseDrill(id, { variant: null }); });

  // Follow the server's drill (page reload, or changed from elsewhere).
  async function syncFromStatus() {
    const s = store.status;
    if (!s || !s.drill_id || s.drill_id === cardFor) return;
    cardFor = s.drill_id;
    const p = s.params || {};
    opts = {
      variant: p.variant || groupOf(s.drill_id)?.find(o => o.id === s.drill_id)?.v || null,
      deck_a: p.deck_a === '[Channel2]' ? '2' : '1',
      fade_bars: p.fade_bars || 8, random: !!p.random,
    };
    try { card = await loadCard(s.drill_id); } catch (e) { fail(e); return; }
    renderDrill();
    renderLive();
  }

  const select = (label, value, options, onchange, disabled) =>
    h('label', { class: 'field' }, h('span', null, label),
      h('select', { value, disabled, onchange: e => onchange(e.target.value) },
        options.map(([v, t]) => h('option', { value: v }, t))));

  function drillPicker(current) {
    const scored = allCards().filter(isScored);
    return select(current ? 'Switch drill' : 'Or pick any drill', current || '',
      [['', 'Choose a drill…'], ...scored.map(c => [c.id, `${c.id} · ${c.title}`])],
      v => v && chooseDrill(v, { variant: null }), attemptRunning());
  }

  let renderedRunning = false;
  function renderPick() {
    const sug = suggestedDrill();
    fill(pickEl,
      sug ? h('div', { class: 'suggest' },
        h('div', { class: 'grow' },
          h('div', { class: 'eyebrow' }, lessonName(sug.lesson.title).toLowerCase() === sug.card.title.toLowerCase() ? 'Suggested next' : `Suggested next · ${lessonName(sug.lesson.title)}`),
          h('div', { class: 'suggest-title' }, sug.card.title),
          h('div', { class: 'row wrap' }, evidenceBadge(sug.card.evidence_label),
            h('button', { class: 'linkish small', type: 'button', onclick: () => emit('open-card', sug.card.id) }, 'Read the drill card'))),
        h('button', { class: 'btn primary large', type: 'button', disabled: attemptRunning(),
          onclick: () => chooseDrill(sug.card.id, { variant: null }) }, 'Use this drill')) : null,
      h('div', { class: 'pick-other' }, drillPicker(null),
        h('a', { class: 'btn ghost', href: '#learn' }, 'Browse all drills')));
  }

  function renderDrill() {
    const locked = attemptRunning() || !!busy;
    renderedRunning = locked;
    startBar.dataset.state = !card ? 'pick' : attemptRunning() ? 'running' : 'ready';
    pickEl.hidden = !!card;
    stageAct.hidden = !card;
    if (!card) {
      setText(eyebrowEl, 'Practice');
      setText(titleEl, 'What do you want to practise?');
      setText(subEl, 'One attempt = one transition. The teacher watches your hands and Mixxx, then scores each step.');
      renderPick();
      fill(drillPanel, h('h2', null, 'How a session works'),
        h('ol', { class: 'how' },
          h('li', null, 'Pick a drill. Its card says exactly what to do.'),
          h('li', null, 'Clear the checks: anchors, Sync and Quantize off.'),
          h('li', null, 'Press ', h('kbd', null, 'Space'), ' (or Start), mix one transition, press it again.'),
          h('li', null, 'Read the step-by-step result and the coach’s one fix.')));
      updateStart();
      return;
    }
    const lesson = lessonOf(card.id);
    const ln = lesson ? lessonName(lesson.title) : '';
    setText(eyebrowEl, ln && ln.toLowerCase() !== card.title.toLowerCase() ? ln : 'Drill');
    setText(titleEl, card.title);
    const variantText = groupOf(card.id)?.find(o => o.id === card.id && o.v === opts.variant)?.label;
    setText(subEl, [variantText, card.id.startsWith('L2.') ? `${opts.fade_bars}-bar fade` : null,
      opts.random && card.id === 'L3.D9' ? 'random points, unscored' : null, `Deck ${opts.deck_a} plays out, deck ${opts.deck_a === '1' ? 2 : 1} comes in`]
      .filter(Boolean).join(' · '));

    const controls = h('div', { class: 'controls' });
    const g = groupOf(card.id);
    if (g) {
      controls.append(select('Variant', `${card.id}|${opts.variant}`,
        g.map(o => [`${o.id}|${o.v}`, o.label]),
        val => { const [id, v] = val.split('|'); chooseDrill(id, { variant: v }); }, locked));
    }
    controls.append(select('Outgoing deck (A)', opts.deck_a, [['1', 'Deck 1'], ['2', 'Deck 2']],
      v => chooseDrill(card.id, { deck_a: v }), locked));
    if (card.id.startsWith('L2.')) {
      controls.append(select('Fade length', String(opts.fade_bars), [['8', '8 bars'], ['16', '16 bars']],
        v => chooseDrill(card.id, { fade_bars: Number(v) }), locked));
    }
    if (card.id === 'L3.D9') {
      controls.append(h('label', { class: 'check' },
        h('input', { type: 'checkbox', checked: opts.random, disabled: locked,
          onchange: e => chooseDrill(card.id, { random: e.target.checked }) }),
        h('span', null, 'Random cut points (recorded, not scored)')));
    }
    fill(drillPanel,
      h('div', { class: 'panel-head' }, h('h2', null, 'What to do'),
        h('button', { class: 'btn ghost small', type: 'button', onclick: () => emit('open-card', card.id) }, 'Full card')),
      card.verbatim_drill
        ? h('blockquote', null, `“${card.verbatim_drill}”`)
        : h('div', { class: 'steps-text' }, h('p', { class: 'clamp' }, card.source_steps)),
      h('div', { class: 'row wrap brief-tags' }, evidenceBadge(card.evidence_label),
        card.listen_first ? h('span', { class: 'badge' }, 'Listen back first') : null,
        card.live_help === false ? h('span', { class: 'badge' }, 'Ears only') : null),
      card.required_settings?.length
        ? h('div', { class: 'required' }, h('p', { class: 'label' }, 'Set in Mixxx first'),
          h('ul', null, card.required_settings.map(r => h('li', null, r)))) : null,
      h('details', { class: 'options', open: optionsOpen || null, ontoggle: e => { optionsOpen = e.target.open; } },
        h('summary', null, 'Options and other drills'), controls, drillPicker(card.id)));
    updateStart();
  }
  let optionsOpen = false;

  // ------------------------------------------------------------ preflight
  async function pollPreflight() {
    if (document.body.dataset.route !== 'practice' || attemptRunning() || busy) return;
    let checks;
    try { checks = await api('/api/preflight'); } catch { return; }
    const key = JSON.stringify(checks);
    if (key === preflightKey) return;
    // Never rebuild under an open anchor form unless that check is resolved.
    if (anchorOpen && checks.some(c => c.fix?.action === 'anchor' && c.fix.deck === anchorOpen)
        && preflightList.querySelector('.anchor-form')) return;
    preflightKey = key;
    renderPreflight(checks);
  }

  let passedOpen = false;
  function renderPreflight(checks) {
    const bad = checks.filter(c => !c.ok).length;
    preflightPanel.style.order = bad && card ? '-1' : '';   // problems go to the top of the column
    preflightPanel.classList.toggle('has-issues', bad > 0);
    setText(preflightSummary, bad ? `${bad} to fix` : 'All clear');
    preflightSummary.dataset.state = bad ? 'warn' : 'ok';
    if (!checks.some(c => c.fix?.action === 'anchor' && c.fix.deck === anchorOpen)) anchorOpen = null;
    const item = c => {
      const li = h('li', { class: c.ok ? 'ok' : 'warn' },
        h('span', { class: 'mark', 'aria-label': c.ok ? 'OK' : 'Needs attention' }, c.ok ? '✓' : '!'),
        h('span', { class: 'pf-msg' }, c.message));
      if (c.fix?.action === 'set') {
        li.append(h('button', { class: 'btn small', type: 'button', onclick: async e => {
          e.target.disabled = true;
          try { await api('/api/fix', c.fix); preflightKey = ''; setTimeout(pollPreflight, 300); }
          catch (err) { fail(err); e.target.disabled = false; }
        } }, 'Fix'));
      } else if (c.fix?.action === 'anchor') {
        const deck = c.fix.deck;
        if (anchorOpen === deck) li.append(anchorForm(deck));
        else li.append(h('button', { class: 'btn small', type: 'button',
          onclick: () => { anchorOpen = deck; renderPreflight(checks); } }, 'Set anchor'));
      }
      return li;
    };
    const ok = checks.filter(c => c.ok);
    fill(preflightList, checks.filter(c => !c.ok).map(item),
      ok.length ? h('li', { class: 'passed-group' }, h('details', { open: passedOpen || null, ontoggle: e => { passedOpen = e.target.open; } },
        h('summary', null, `${ok.length} check${ok.length === 1 ? '' : 's'} passed`),
        h('ul', { class: 'preflight' }, ok.map(item)))) : null);
  }

  function anchorForm(deck) {
    const bars = h('select', { value: '8' }, ['4', '8', '16'].map(v => h('option', { value: v }, `${v} bars`)));
    const tick = h('input', { type: 'checkbox', required: true });
    const save = h('button', { class: 'btn primary small', type: 'submit' }, 'Save');
    return h('form', { class: 'anchor-form', onsubmit: async e => {
      e.preventDefault();
      save.disabled = true;
      try {
        await api('/api/anchor', { deck, phrase_bars: Number(bars.value), confirmed_by_ear: tick.checked });
        anchorOpen = null; preflightKey = '';
        pollPreflight();
      } catch (err) { fail(err); save.disabled = false; }
    } },
    h('label', { class: 'field' }, h('span', null, `Phrase length for deck ${deck}`), bars),
    h('label', { class: 'check' }, tick,
      h('span', null, 'I counted bars from hot cue 1 and it lands on the downbeat')),
    h('div', { class: 'row' }, save,
      h('button', { class: 'btn ghost small', type: 'button',
        onclick: () => { anchorOpen = null; preflightKey = ''; pollPreflight(); } }, 'Cancel')));
  }

  on('ws', state => {
    if (state === 'open') { pollPreflight(); return; }
    preflightKey = '';   // never leave old green ticks up while the server is away
    anchorOpen = null;
    setText(preflightSummary, 'waiting');
    preflightSummary.dataset.state = 'warn';
    preflightList.replaceChildren(h('li', { class: 'warn' }, h('span', { class: 'mark' }, '!'),
      h('span', { class: 'pf-msg' }, 'Waiting for the teacher server…')));
  });

  // ------------------------------------------------------------ start / stop
  function updateStart() {
    const running = attemptRunning();
    const connected = store.wsState === 'open' && !!store.status?.mixxx_connected;
    let label = running ? 'Stop and score' : 'Start attempt';
    if (busy === 'starting') label = 'Starting…';
    if (busy === 'stopping') label = 'Scoring…';
    setText(startLabel, label);
    startBtn.classList.toggle('running', running);
    startBtn.disabled = !!busy || (!running && (!card || !connected));
    startBtn.title = !card ? 'Choose a drill first' : !connected && !running ? 'Waiting for Mixxx' : '';
    setText(elapsedEl, fmtClock(running ? store.status.attempt.elapsed_s : results?.duration_s ?? 0));
    elapsedEl.classList.toggle('running', running);
    recEl.hidden = !(store.wsState === 'open' && store.live?.recording);
    startBar.dataset.state = !card ? 'pick' : running ? 'running' : 'ready';
  }

  async function toggle() {
    if (busy || startBtn.disabled) return;
    const stopping = attemptRunning();
    busy = stopping ? 'stopping' : 'starting';
    renderDrill();
    try {
      if (stopping) {
        const res = await api('/api/attempt/stop', {});
        if (store.status) store.status.attempt = null;
        store.lastAttemptId = res.attempt_id;
        showResults(res, true);
        loadAttempts();
      } else {
        const res = await api('/api/attempt/start', {});
        if (store.status) store.status.attempt = { attempt_id: res.attempt_id, drill_id: card.id, elapsed_s: 0 };
        results = null;
        resultsEl.hidden = true;
        window.scrollTo({ top: 0 });
      }
    } catch (e) { fail(e); }
    busy = null;
    renderDrill();
    preflightKey = '';
    pollPreflight();
  }

  const onPracticeSpace = e => {
    if (e.code !== 'Space' || e.ctrlKey || e.metaKey || e.altKey) return false;
    if (document.body.dataset.route !== 'practice' || document.querySelector('.drawer')) return false;
    const t = e.target;
    if (t === startBtn) return true;
    return !t.closest?.('input, textarea, select, button, audio, summary, [contenteditable]');
  };
  document.addEventListener('keydown', e => {
    if (!onPracticeSpace(e)) return;
    e.preventDefault();
    if (!e.repeat) toggle();
  });
  document.addEventListener('keyup', e => { if (onPracticeSpace(e)) e.preventDefault(); });

  // ------------------------------------------------------------ results
  function showResults(res, scroll) {
    results = res;
    resultsSession = store.status?.session_dir || '';
    mergeCoach();
    renderResults();
    if (scroll) requestAnimationFrame(() => resultsEl.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  }

  function mergeCoach() {
    const c = results && store.coach[results.attempt_id];
    if (c && !results.withheld && (!results.coach || results.coach.pending)) results.coach = c;
  }

  const coachBox = h('div', { class: 'coach', 'aria-live': 'polite' });
  function renderCoach() {
    const c = results.coach;
    if (!c) { coachBox.replaceChildren(); return; }
    const cfg = store.status?.settings || store.settings || {};
    let badge;
    if (c.pending) badge = h('span', { class: 'badge src thinking' }, h('i', { class: 'spinner' }), 'Claude Code thinking…');
    else if (c.source === 'claude_code' || c.source === 'claude') {
      badge = h('span', { class: 'badge src claude' }, `Claude Code · ${modelLabel(c.model || cfg.attempt_model)}`);
    } else badge = h('span', { class: 'badge src' }, 'Template');
    fill(coachBox,
      h('div', { class: 'coach-head' }, h('h3', null, 'Coach'), badge,
        c.pending ? h('span', { class: 'muted small' }, 'Quick template note shown meanwhile')
          : h('span', { class: `badge ${c.verified ? 'verified' : 'unverified'}`,
            title: c.verified ? 'Every number and event in this text was checked against the measurements'
              : (c.problems || []).join('; ') }, c.verified ? '✓ Verified' : 'Not verified')),
      h('p', { class: 'coach-text' }, c.text || ''),
      c.next_drill_id ? h('div', { class: 'row wrap' }, h('span', { class: 'muted small' }, 'Next drill:'), cardChip(c.next_drill_id)) : null,
      !c.pending && c.problems?.length
        ? h('details', { class: 'problems' }, h('summary', null, 'Why this text'), h('ul', null, c.problems.map(p => h('li', null, p)))) : null);
  }

  function stepRow(s) {
    const m = measuredList(s.measured);
    const uncal = /\s*\((teacher threshold, )?uncalibrated\)/i;
    const target = String(s.target || '');
    return h('li', { class: `step ${s.status}` },
      h('span', { class: 'status' }, s.status === 'fail' ? 'FAIL' : s.status === 'pass' ? 'PASS' : '—'),
      h('div', { class: 'step-body' },
        h('div', { class: 'step-label' }, s.label),
        s.status !== 'not_observed' && m.length
          ? h('div', { class: 'measured' }, m.map(x => h('span', { class: 'metric' }, h('small', null, x.name), h('b', null, x.value)))) : null,
        s.status === 'not_observed' && s.note ? h('div', { class: 'note' }, s.note) : null,
        h('div', { class: 'target' }, 'Target: ', target.replace(uncal, ''),
          uncal.test(target) ? h('span', { class: 'uncal', title: 'Teacher threshold. No source publishes pass/fail numbers.' }, 'uncalibrated') : null),
        s.status !== 'not_observed' && s.note ? h('div', { class: 'note' }, s.note) : null));
  }

  function audio() {
    return h('audio', { controls: true, preload: 'metadata', 'aria-label': 'Recording of this attempt',
      src: `/api/attempt/${encodeURIComponent(results.attempt_id)}/recording?s=${encodeURIComponent(resultsSession.split('/').pop())}` });
  }

  function renderResults() {
    const r = results;
    resultsEl.hidden = !r;
    if (!r) return;
    const v = verdict(r.result?.passed, r.withheld);
    const steps0 = r.result?.steps || [];
    const firstFail = steps0.find(s => s.status === 'fail');
    const close = h('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Close results', title: 'Close',
      onclick: () => { results = null; renderResults(); updateStart(); window.scrollTo({ top: 0 }); } }, '×');
    const again = !r.withheld && card?.id === r.drill_id
      ? h('button', { class: 'btn', type: 'button', onclick: () => toggle(), disabled: !!busy || attemptRunning() }, 'Try again ', h('kbd', null, 'Space')) : null;
    const headline = r.withheld ? 'Listen back first' : v.cls === 'ok' ? 'Passed' : v.cls === 'bad' ? 'Needs work' : 'Nothing was scored';
    const lead = r.withheld ? 'Results are hidden until you have listened.'
      : firstFail ? h('span', null, 'Fix first: ', h('b', null, firstFail.label))
      : v.cls === 'ok' ? 'Every observed step was on target.' : 'No step could be observed. See the notes below.';
    const head = h('div', { class: `result-hero ${v.cls}` },
      h('div', { class: 'result-mark', 'aria-hidden': 'true' }, r.withheld ? '♪' : v.cls === 'ok' ? '✓' : v.cls === 'bad' ? '!' : '–'),
      h('div', { class: 'grow' },
        h('div', { class: 'eyebrow' }, `Attempt ${r.attempt_id.replace(/^a/, '')} · ${cardTitle(r.drill_id)} · ${fmtClock(r.duration_s)}`),
        h('h2', null, headline), h('div', { class: 'result-lead' }, lead)),
      again, close);

    if (r.withheld) {
      const btn = h('button', { class: 'btn primary', type: 'button', onclick: async () => {
        btn.disabled = true;
        try {
          delete store.coach[r.attempt_id];
          showResults(await api(`/api/attempt/${encodeURIComponent(r.attempt_id)}/listened`, {}), false);
          loadAttempts();
        } catch (e) { fail(e); btn.disabled = false; }
      } }, 'I’ve listened — show results');
      resultsEl.replaceChildren(head, h('div', { class: 'listen' },
        h('h3', null, 'Listen back before you look'),
        card?.id === r.drill_id && card.verbatim_drill
          ? h('blockquote', null, `“${card.verbatim_drill}”`)
          : h('p', null, 'The source for this drill says to listen back without looking. Listen first, then see the numbers.'),
        r.has_recording ? audio() : h('p', { class: 'muted' }, 'No recording was captured for this attempt. Replay what you heard in your head, then continue.'),
        btn));
      return;
    }

    const steps = r.result?.steps || [];
    const failed = steps.filter(s => s.status === 'fail');
    const passed = steps.filter(s => s.status === 'pass');
    const unseen = steps.filter(s => s.status === 'not_observed');
    renderCoach();
    fill(resultsEl,
      head,
      r.error ? h('div', { class: 'errorbox' }, h('b', null, 'This attempt could not be scored. '), 'The session log was kept. ', h('code', null, r.error)) : null,
      coachBox,
      r.result?.validity?.length
        ? h('div', { class: 'flags' }, r.result.validity.map(f => h('span', { class: 'chip flag', title: f }, friendlyFlag(f)))) : null,
      failed.length || passed.length ? h('ul', { class: 'steps' }, failed.map(stepRow), passed.map(stepRow)) : null,
      unseen.length ? h('details', { class: 'unseen' }, h('summary', null, `Not observed (${unseen.length})`), h('ul', { class: 'steps' }, unseen.map(stepRow))) : null,
      r.has_recording ? h('div', { class: 'replay' }, h('span', { class: 'label' }, 'Recording'), audio()) : null);
  }

  async function refetch(id) {
    try {
      const res = await api(`/api/attempt/${encodeURIComponent(id)}`);
      if (results?.attempt_id !== id || results.withheld || res.withheld) return;
      const coach = res.coach?.pending && store.coach[id] ? store.coach[id] : res.coach;
      if (JSON.stringify(coach) === JSON.stringify(results.coach)) return;
      results.coach = coach;
      renderCoach();
    } catch { /* server restarted: keep what is shown */ }
  }
  on('coach', id => { if (results?.attempt_id === id && !results.withheld) { results.coach = store.coach[id]; renderCoach(); } });
  on('ws', state => { if (state === 'open') { if (results?.coach?.pending) refetch(results.attempt_id); loadAttempts(); preflightKey = ''; } });
  setInterval(() => { if (results?.coach?.pending) refetch(results.attempt_id); }, 6000);

  // ------------------------------------------------------------ session history
  async function loadAttempts() {
    let list;
    try { list = await api('/api/attempts'); } catch { return; }
    store.lastAttemptId = list[0]?.attempt_id || null;
    historyList.replaceChildren(...(list.length ? list.map(a => {
      const v = verdict(a.passed, a.withheld);
      return h('li', null, h('button', { type: 'button', onclick: async () => {
        try { showResults(await api(`/api/attempt/${encodeURIComponent(a.attempt_id)}`), true); }
        catch (e) { fail(e); }
      } },
      h('b', null, `#${a.attempt_id.replace(/^a/, '')}`), h('span', { class: 'att-drill', title: a.drill_id }, cardTitle(a.drill_id)),
      h('span', { class: 'muted' }, fmtClock(a.duration_s)), h('span', { class: `verdict ${v.cls}` }, v.text)));
    }) : [h('li', { class: 'muted' }, 'No attempts yet. One transition per attempt.')]));
  }

  // After a page load or refresh, show this session's newest attempt again.
  async function restoreLast() {
    const idle = () => !results && !busy && !attemptRunning();
    try {
      const list = await api('/api/attempts');
      if (!list.length || !idle()) return;
      const res = await api(`/api/attempt/${encodeURIComponent(list[0].attempt_id)}`);
      // the listen-back view quotes the drill card: load it before rendering
      if (res.withheld) await loadCard(res.drill_id).then(c => { if (!card) { card = c; cardFor = res.drill_id; renderDrill(); } });
      if (!idle()) return;
      showResults(res, false);
      updateStart();
    } catch { /* nothing to restore */ }
  }

  // ------------------------------------------------------------ live
  function renderLive() {
    const L = store.live, s = store.status;
    const drillAllows = card && card.id === s?.drill_id ? card.live_help !== false
      : !String(s?.drill_id || '').startsWith('SB.D5');
    const allowed = drillAllows && s?.live_help_allowed !== false && L?.live_help_allowed !== false;
    redacted.hidden = allowed;
    if (!allowed) {
      const msg = !drillAllows
        ? ['Live numbers are off for this drill', 'The source says check the display afterward. Use your ears.']
        : ['Live numbers are off', 'You turned the live display off in Settings.'];
      if (redacted.dataset.msg !== msg[0]) {
        redacted.dataset.msg = msg[0];
        redacted.replaceChildren(h('h3', null, msg[0]), h('p', null, msg[1]));
      }
    }
    phase.hidden = !allowed;
    for (const n of [1, 2]) decks[n].update(L?.decks?.[String(n)], allowed, String(n) === opts.deck_a);
    const ms = allowed ? L?.phase_ms : undefined;
    const has = typeof ms === 'number';
    marker.hidden = !has;
    if (has) {
      const abs = Math.abs(ms);
      const [band, cls] = abs < 10 ? ['Tight', 'b0'] : abs < 20 ? ['Fine-tune', 'b1'] : abs < 40 ? ['Audible flam', 'b2']
        : abs < 60 ? ['Correct now', 'b3'] : ['Trainwreck', 'b4'];
      marker.style.left = `${50 + Math.max(-60, Math.min(60, ms)) / 120 * 100}%`;
      setText(phaseVal, `${ms > 0 ? '+' : ms < 0 ? '−' : ''}${fmtNum(abs, 0)} ms`);
      setText(phaseBand, band);
      phase.dataset.band = cls;
    } else {
      setText(phaseVal, '–');
      setText(phaseBand, 'Play both decks');
      delete phase.dataset.band;
    }
  }

  function renderConn() {
    renderSetup();
    deckStack.hidden = !(store.wsState === 'open' && store.status?.mixxx_connected);
  }
  on('ws', renderConn);
  let lastSession = null, lastConnected = null;
  on('live', () => {
    const s = store.status;
    renderConn();
    renderLive();
    if (s) {
      syncFromStatus();
      if (renderedRunning !== (attemptRunning() || !!busy)) renderDrill();
      if (s.session_dir !== lastSession) {
        if (lastSession !== null) {   // server restarted: attempt ids start again at a1
          store.coach = {};
          store.lastAttemptId = null;
          results = null;
          cardFor = null;
          renderResults();
        }
        const firstMessage = lastSession === null;
        lastSession = s.session_dir;
        loadAttempts();
        if (firstMessage) restoreLast();
      }
      if (s.mixxx_connected !== lastConnected) { lastConnected = s.mixxx_connected; preflightKey = ''; pollPreflight(); }
    }
    updateStart();
  });
  on('settings', () => { if (results && !results.withheld) renderCoach(); });
  on('catalog', renderDrill);

  renderDrill();
  renderLive();
  renderConn();
  loadAttempts();
  return {
    show() {
      preflightKey = '';
      pollPreflight();
      preflightTimer ||= setInterval(pollPreflight, 2000);
    },
  };
}
