import { h, fill, api, fail, SKILLS, THEORY_SKILLS, humanise, fmtNum, passedOf, verdict } from './util.js';
import { cardTitle, lessonChip } from './store.js';

const BESTS = {
  phase_error_ms_p50: ['Typical phase error', 'ms'],
  phase_error_ms_p95: ['Worst-case phase error (95th pct)', 'ms'],
  tempo_error_pct: ['Tempo error', '%'],
};

const GROUPS = [
  ['Foundations', ['levels', 'counting', 'cue_prep', 'phrase_entry']],
  ['Transitions', ['fade', 'cut', 'bass_swap']],
  ['Beatmatching', ['tempo_match', 'phase_lock']],
  ['Effects', ['filter', 'echo', 'loop', 'fx_spinback']],
  ['Selection', ['harmonic', 'selection']],
];

const PRIOR = 0.1;     // every skill starts here; a value still equal to it has no evidence
const MASTERED = 0.95;
const hasEvidence = p => typeof p === 'number' && Math.abs(p - PRIOR) > 1e-9;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

const empty = (title, ...text) => h('div', { class: 'empty' }, h('h3', null, title), h('p', null, ...text));

/** "2026-12-28_18-30-00" -> "28 Dec 2026, 18:30"; anything else is shown as it is. */
function sessionName(name) {
  const m = /^(\d{4})-(\d\d)-(\d\d)[_T](\d\d)-(\d\d)/.exec(name);
  if (!m) return name ? `Session ${name}` : 'Past sessions';
  const [, y, mo, d, hh, mm] = m.map(Number);
  return new Date(y, mo - 1, d, hh, mm).toLocaleString('en-GB',
    { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function skillRow(name, p, mastery) {
  const full = mastery && p >= MASTERED;
  const pct = Math.floor(p * 100 + 1e-9);
  return h('div', { class: `skill${full ? ' mastered' : ''}` }, h('span', null, name),
    h('div', { class: 'bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(pct), 'aria-label': name },
      h('div', { style: `width:${pct}%`, class: full ? 'full' : '' }), mastery ? h('i') : null),
    h('span', { class: 'num' }, `${pct}%`));
}

/** groups: [[title, [{name, p | null}]]]. Practised skills get bars; the rest one quiet list.
 *  `note` explains the bars. Only drill skills have the 95% mastery threshold (`mastery`). */
function skillView(groups, { emptyTitle, emptyText, note, mastery }) {
  const practised = groups.map(([title, rows]) => [title, rows.filter(r => r.p !== null)]).filter(g => g[1].length);
  const rest = groups.map(([title, rows]) => [title, rows.filter(r => r.p === null)]).filter(g => g[1].length);
  return [
    practised.length
      ? [practised.map(([title, rows]) => h('div', { class: 'skill-group' },
          title ? h('h3', { class: 'label' }, title) : null, rows.map(r => skillRow(r.name, r.p, mastery)))),
        h('p', { class: 'muted small marker-note' }, note)]
      : empty(emptyTitle, ...emptyText),
    rest.length ? h('div', { class: 'untried' },
      h('h3', { class: 'label' }, 'Not practised yet'),
      h('dl', null, rest.map(([title, rows]) => [
        title ? h('dt', null, title) : null,
        h('dd', null, h('ul', null, rows.map(r => h('li', null, r.name)))),
      ]))) : null,
  ];
}

export function initProgress(root) {
  const stats = h('div', { class: 'stats' });
  const skills = h('div');
  const skillCount = h('span', { class: 'muted small' });
  const bests = h('div', { class: 'bests' });
  const errors = h('div');
  const sessions = h('div', { class: 'sessions' });
  const theorySkills = h('div');
  const quizzes = h('div', { class: 'quizzes' });
  const panel = (title, aside, ...body) => h('section', { class: 'panel' },
    h('div', { class: 'panel-head' }, h('h2', null, title), aside), ...body);
  root.append(
    h('div', { class: 'page-head' },
      h('div', null, h('h1', null, 'Progress'), h('p', null, 'What your attempts and quizzes show so far.')),
      h('a', { class: 'btn', href: '#practice' }, 'Go to practice')),
    stats,
    h('div', { class: 'progress-grid' },
      h('div', { class: 'stack' },
        panel('Drill skills', skillCount, skills),
        panel('Theory skills', null, theorySkills)),
      h('div', { class: 'stack' },
        panel('Personal bests', null, bests),
        panel('Steps you most often miss', null, errors),
        panel('Theory quizzes', null, quizzes))),
    panel('Past attempts', null, sessions));

  function renderStats(profile) {
    const attempts = profile.history || [];
    const passed = attempts.filter(a => a.passed === true).length;
    const drill = Object.values(profile.skills || {}).filter(hasEvidence).length;
    const quizCount = Object.values(profile.theory.results || {}).reduce((n, r) => n + (r.attempts || 0), 0);
    const tile = (label, value, of) => h('div', { class: 'stat' }, h('span', { class: 'label' }, label),
      h('span', null, h('b', null, String(value)), of ? h('small', null, ` ${of}`) : null));
    fill(stats,
      tile('Attempts', attempts.length),
      tile('Passed', passed),
      tile('Drill skills practised', drill, `of ${Object.keys(profile.skills || SKILLS).length}`),
      tile('Quizzes taken', quizCount));
  }

  function renderSkills(profile) {
    const values = profile.skills || {};
    const row = (id, name) => ({ name, p: hasEvidence(values[id]) ? values[id] : null });
    const grouped = new Set(GROUPS.flatMap(g => g[1]));
    const groups = GROUPS.map(([title, ids]) => [title, ids.map(id => row(id, SKILLS[id]))]);
    const other = Object.keys(values).filter(k => !grouped.has(k));
    if (other.length) groups.push(['Other', other.map(k => row(k, SKILLS[k] || humanise(k)))]);
    const mastered = Object.values(values).filter(p => p >= MASTERED).length;
    skillCount.textContent = mastered ? `${mastered} mastered` : '';
    fill(skills, skillView(groups, { mastery: true, emptyTitle: 'No drill skills measured yet',
      emptyText: ['Finish a drill attempt and its skills show up here.'],
      note: 'Estimates. The line on each bar marks 95%, where a skill counts as mastered.' }));
  }

  function renderTheory(t) {
    const rows = Object.entries(THEORY_SKILLS).map(([id, name]) => ({ name, p: t.practised.includes(id) ? t.skills[id] : null }));
    fill(theorySkills, skillView([['', rows]], { emptyTitle: 'No theory skills measured yet',
      emptyText: ['They are estimated from your quiz answers.'], note: 'Estimated from your quiz answers.' }));
    fill(quizzes, t.history.length
      ? h('ul', { class: 'quiz-hist' }, t.history.slice(0, 30).map(r => h('li', null,
          h('span', { class: `verdict ${r.score / r.total >= 0.8 ? 'ok' : 'bad'}` }, `${r.score} / ${r.total}`),
          lessonChip(r.lesson_id, r.title), h('span', { class: 'muted small' }, r.date))))
      : empty('No quizzes taken yet', 'Pick a lesson in the ', h('a', { href: '#theory' }, 'Theory tab'), '.'));
  }

  function attemptRow(r) {
    const v = verdict(r.passed !== undefined ? r.passed : passedOf(r.result));
    const failed = (r.result?.steps || []).filter(s => s.status === 'fail');
    const drill = r.result?.drill_id || r.report?.drill_id || '';
    const title = cardTitle(drill);
    return h('li', null, h('span', { class: `verdict ${v.cls}` }, v.text),
      h('span', { class: 'att-name' }, h('b', null, title), title === drill ? null : h('span', { class: 'muted small' }, drill)),
      h('span', { class: 'muted small' }, failed.length ? `Missed: ${failed.map(s => s.label).join('; ')}` : ''));
  }

  function render(profile, history) {
    renderStats(profile);
    renderSkills(profile);
    renderTheory(profile.theory);

    const pb = Object.entries(profile.personal_bests || {});
    fill(bests, pb.length ? pb.map(([k, v]) => {
      const [name, unit] = BESTS[k] || [humanise(k), ''];
      return h('div', { class: 'best' },
        h('b', null, fmtNum(v, unit === '%' ? 2 : 1), h('small', null, ` ${unit}`)), h('span', null, name));
    }) : empty('No personal bests yet', 'They come from attempts with Sync off. Lower is better.'));

    const labels = {};
    history.forEach(r => (r.result?.steps || []).forEach(s => { labels[s.step_id] ||= s.label; }));
    const errs = Object.entries(profile.recurring_errors || {}).sort((a, b) => b[1] - a[1]).slice(0, 8);
    fill(errors, errs.length ? h('ol', { class: 'errors' }, errs.map(([k, n]) => h('li', null,
      h('span', null, labels[k] || humanise(k)), h('b', { title: `Missed ${plural(n, 'time')}` }, `${n}×`))))
      : empty('No missed steps', 'Steps you fail will be counted here.'));

    const groups = new Map();
    for (const r of history) {
      const s = r.session || '';
      if (!groups.has(s)) groups.set(s, []);
      groups.get(s).push(r);
    }
    fill(sessions, history.length
      ? [...groups].map(([name, rows], i) => h('details', { open: i === 0 ? true : null },
          h('summary', null, sessionName(name), h('span', { class: 'muted' }, ` · ${plural(rows.length, 'attempt')}`)),
          h('ul', { class: 'hist' }, rows.map(attemptRow))))
      : empty('No past attempts yet', 'Choose a drill in ', h('a', { href: '#practice' }, 'Practice'), ' and record your first one.'));
  }

  return {
    async show() {
      try {
        const [profile, history] = await Promise.all([api('/api/profile'), api('/api/history')]);
        render(profile, history);
      } catch (e) { fail(e); }
    },
  };
}
