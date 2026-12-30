import { h, fill, api, fail, evidenceBadge, EVIDENCE } from './util.js';
import { store, on, emit, loadCatalog, loadCard, allCards, isScored, cardTitle } from './store.js';

// ---------------------------------------------------------------- card drawer (used by every screen)
let drawer = null, opener = null;

export function initDrawer() {
  const rootEl = document.getElementById('drawer-root');
  const close = () => {
    if (!drawer) return;
    rootEl.replaceChildren();
    drawer = null;
    if (location.hash.startsWith('#learn/')) history.replaceState(null, '', '#learn');
    opener?.focus?.();
  };
  on('open-card', async id => {
    if (!drawer) opener = document.activeElement;
    let c;
    try { c = await loadCard(id); } catch (e) { fail(e); return; }
    const closeBtn = h('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Close card', onclick: close }, '×');
    const section = (title, ...body) => h('section', null, h('h3', null, title), body);
    const scored = isScored(c);
    drawer = h('div', { class: 'scrim', onclick: e => { if (e.target.classList.contains('scrim')) close(); } },
      h('div', { class: 'drawer', role: 'dialog', 'aria-modal': 'true', 'aria-label': c.title },
        h('header', null, h('div', null, h('div', { class: 'muted' }, c.id), h('h2', null, c.title)), closeBtn),
        h('div', { class: 'row wrap' }, evidenceBadge(c.evidence_label),
          c.listen_first ? h('span', { class: 'badge' }, 'Listen back first') : null,
          c.live_help === false ? h('span', { class: 'badge' }, 'No live numbers') : null),
        h('p', { class: 'muted small' }, EVIDENCE[c.evidence_label] || ''),
        h('div', { class: 'practise-row' },
          h('button', { class: 'btn primary', type: 'button', disabled: !scored, onclick: () => {
            close(); location.hash = '#practice'; emit('practise', c.id);
          } }, 'Practise this'),
          scored ? null : h('span', { class: 'muted' }, 'Reading only: the teacher has no way to score this one, so study it and try it in Mixxx.')),
        section('What the source says to do', h('p', null, c.source_steps)),
        c.verbatim_drill ? section('The drill', h('blockquote', null, `“${c.verbatim_drill}”`)) : null,
        section('How the source judges success', h('p', null, c.source_success_criterion || 'None stated.')),
        c.teacher_design_choice ? section('Teacher’s settings (uncalibrated)', h('p', { class: 'teacher' }, c.teacher_design_choice)) : null,
        c.reps?.edm ? section('EDM rep', h('p', null, c.reps.edm)) : null,
        c.reps?.bollywood ? section('Bollywood rep', h('p', null, c.reps.bollywood)) : null,
        c.required_settings?.length ? section('Required settings', h('ul', null, c.required_settings.map(r => h('li', null, r)))) : null,
        c.source_urls?.length ? section('Sources', h('ul', { class: 'sources' }, c.source_urls.map(u =>
          h('li', null, /^https?:\/\//.test(u) ? h('a', { href: u, target: '_blank', rel: 'noopener noreferrer' }, u.replace(/^https?:\/\/(www\.)?/, '')) : u)))) : null));
    rootEl.replaceChildren(drawer);
    closeBtn.focus();
  });
  document.addEventListener('keydown', e => {
    if (!drawer) return;
    if (e.key === 'Escape') close();
    if (e.key === 'Tab') {   // keep focus inside the dialog
      const f = [...drawer.querySelectorAll('button:not([disabled]), a[href], [tabindex="0"]')];
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (!drawer.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
      else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  window.addEventListener('hashchange', () => { if (!location.hash.startsWith('#learn/')) close(); });
}

// ---------------------------------------------------------------- learn path
const svg = (cls, d) => {
  const ns = 'http://www.w3.org/2000/svg';
  const el = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ class: cls, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': '2.2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) el.setAttribute(k, v);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', d);
  el.append(path);
  return el;
};
const LOCK = 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z';
const CHECK = 'M5 12.5l4.5 4.5L19 7.5';
const LOCK_TIP = 'Locked (advisory): earlier lessons are not mastered yet. You can still open and practise it.';

const START_P = 0.10;   // the knowledge-tracing estimate before any evidence

const shortTitle = l => l.title.replace(/^(L\d+|Strand B|Optional)\s*—\s*/, '');
function lessonKind(l) {
  const n = l.id.match(/^L(\d+)$/);
  if (/^Optional/.test(l.title) || l.id === 'OPT') return { label: 'Optional', node: '+' };
  if (n) return { label: `Lesson ${n[1]}`, node: n[1] };
  return { label: 'Strand B · alongside', node: '+' };
}

const evSpan = label => (label ? h('span', { class: `badge ev ev-${label.replace(/\s+/g, '-')}`, title: EVIDENCE[label] }, label) : null);

export function initLearn(root) {
  const planBox = h('section', { class: 'feature-card plan', 'aria-live': 'polite', 'aria-label': 'Suggested next' });
  const list = h('ol', { class: 'lessons' });
  const tally = h('span', { class: 'badge' });
  tally.hidden = true;
  root.append(h('div', { class: 'page-head' },
    h('div', null, h('h1', null, 'Drills'),
      h('p', null, 'Lessons in teaching order. Locks are advisory: you can open and practise anything.')),
    tally), planBox, list);
  let plan = null, planLoading = false;

  async function loadPlan() {
    if (planLoading) return;
    planLoading = true;
    planBox.replaceChildren(h('div', { class: 'plan-wait' }, h('i', { class: 'spinner' }),
      h('span', null, store.settings?.coach_backend === 'claude_code'
        ? 'Asking Claude Code what to practise next… this can take a while.' : 'Working out what to practise next…')));
    try {
      plan = await api('/api/plan');
      renderPlan();
    } catch (e) {
      planBox.replaceChildren(h('div', { class: 'plan-wait' },
        h('span', null, `Could not get a suggestion: ${e.message}`),
        h('button', { class: 'btn small', type: 'button', onclick: loadPlan }, 'Retry')));
    }
    planLoading = false;
  }

  const link = id => h('button', { class: 'linkish', type: 'button', title: id, onclick: () => emit('open-card', id) }, cardTitle(id));

  function renderPlan() {
    const id = plan.drill_id;
    const card = id ? allCards().find(c => c.id === id) : null;
    const lesson = card ? store.catalog.lessons.find(l => l.cards.some(c => c.id === id)) : null;
    const scored = card && isScored(card);
    fill(planBox,
      h('div', { class: 'plan-top' },
        h('div', { class: 'eyebrow' }, 'Suggested next'),
        h('span', { class: 'badge src' }, /claude/.test(plan.source) ? 'Claude Code' : 'Template'),
        h('button', { class: 'btn ghost small plan-refresh', type: 'button', onclick: loadPlan }, 'Refresh')),
      h('div', { class: 'plan-row' },
        h('div', { class: 'plan-body' },
          h('h2', { class: 'plan-main' }, id ? cardTitle(id) : 'Nothing left to suggest. Try a recorded full run-through.'),
          id ? h('div', { class: 'row wrap plan-meta' },
            lesson ? h('span', { class: 'small muted' }, `${lessonKind(lesson).label} · ${shortTitle(lesson)}`) : null,
            evSpan(card?.evidence_label), h('span', { class: 'drill-id' }, id)) : null,
          plan.reason ? h('p', { class: 'plan-why' }, h('b', null, 'Why '), plan.reason) : null),
        id ? h('div', { class: 'plan-act' },
          scored ? h('button', { class: 'btn primary large', type: 'button', onclick: () => {
            location.hash = '#practice'; emit('practise', id);
          } }, 'Practise this') : null,
          h('button', { class: scored ? 'btn ghost small' : 'btn', type: 'button', onclick: () => emit('open-card', id) }, 'Read the drill card')) : null),
      plan.strand_b ? h('div', { class: 'plan-ears' }, 'Also today, 15 minutes of ears: ', link(plan.strand_b)) : null);
  }

  function drillButton(c, full, tagUnscored) {
    return h('li', null, h('button', { class: 'drill', type: 'button', title: c.id, onclick: () => emit('open-card', c.id) },
      h('span', { class: 'drill-title' }, c.title),
      h('span', { class: 'drill-meta' }, evSpan(c.evidence_label),
        tagUnscored && !isScored(c) ? h('span', { class: 'small muted' }, 'Reading only') : null,
        full ? h('span', { class: 'drill-id' }, c.id) : null)));
  }

  function mastery(l) {
    if (l.mastered) return null;
    if (!((l.p_known || 0) > START_P + 1e-9)) return h('span', { class: 'status' }, 'Not started');
    const pct = Math.round(l.p_known * 100);
    return h('div', { class: 'mastery', title: 'Estimated mastery. A lesson is mastered at 95%.' },
      h('div', { class: 'bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(pct), 'aria-label': `Mastery of ${shortTitle(l)}` },
        h('div', { style: `width:${pct}%` }), h('i')), h('span', null, `${pct}%`));
  }

  function lessonItem(l, current) {
    const readingOnly = !l.cards.some(isScored);
    const state = l.mastered ? 'mastered' : current ? 'current' : readingOnly ? 'read' : l.unlocked ? 'open' : 'locked';
    const kind = lessonKind(l);
    return h('li', { class: `lesson ${state}`, 'aria-current': current ? 'step' : null },
      h('span', { class: 'node', 'aria-hidden': 'true' }, l.mastered ? svg('glyph', CHECK) : kind.node),
      h('div', { class: 'lesson-body' },
        h('div', { class: 'lesson-head' },
          h('div', { class: 'lesson-name' },
            h('div', { class: 'lesson-kind', title: l.id }, kind.label,
              current ? h('span', { class: 'here' }, 'You’re here') : null),
            h('h2', null, shortTitle(l))),
          h('div', { class: 'lesson-state' },
            l.mastered ? h('span', { class: 'verdict ok' }, 'Mastered') : null,
            readingOnly ? h('span', { class: 'status' }, 'Reading only') : null,
            !l.unlocked && !l.mastered && !readingOnly
              ? h('span', { class: 'status later', title: LOCK_TIP, role: 'img', 'aria-label': 'Locked (advisory)' }, svg('glyph', LOCK), 'Later') : null,
            readingOnly ? null : mastery(l))),
        h('ul', { class: 'drills' }, l.cards.map(c => drillButton(c, current, !readingOnly)))));
  }

  function render() {
    const lessons = store.catalog.lessons;
    const scoredLessons = lessons.filter(l => l.cards.some(isScored));
    const current = scoredLessons.find(l => l.unlocked && !l.mastered);
    tally.textContent = `${scoredLessons.filter(l => l.mastered).length} of ${scoredLessons.length} lessons mastered`;
    tally.hidden = false;
    list.replaceChildren(...lessons.map(l => lessonItem(l, l === current)));
  }

  on('catalog', () => { render(); if (plan && !planLoading) renderPlan(); });
  on('route', ({ route, arg }) => { if (route === 'learn' && arg) emit('open-card', arg); });
  return {
    show() {
      loadCatalog(true).catch(fail);
      if (!plan) loadPlan();
    },
  };
}
