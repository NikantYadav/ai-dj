// The Theory tab: track overview, lesson reader with citations, quiz and practice.
// All lesson text is untrusted data: it only ever reaches the DOM as text nodes.
import { h, fill, api, fail, humanise, THEORY_SKILLS } from './util.js';
import { store, on, emit, loadCatalog, allCards, isScored, cardTitle } from './store.js';

const KINDS = {
  academic: 'Academic', encyclopedia: 'Encyclopedia', educational: 'Music education',
  practitioner: 'Practitioner', manufacturer: 'Manufacturer', reference: 'Reference',
};
const PRACTICE = { listen: 'Listen', count: 'Count', tap: 'Tap', mixxx_drill: 'Mixxx drill', analyse: 'Analyse' };
const TRACK_NAMES = { core: 'Core', edm: 'EDM', bollywood: 'Bollywood & Punjabi' };
const safeUrl = u => (/^https?:\/\//i.test(u || '') ? u : null);
const skillName = s => THEORY_SKILLS[s] || humanise(s);
const external = (url, ...label) => (safeUrl(url)
  ? h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, label)
  : h('span', null, label));
const kindBadge = k => h('span', { class: `badge kind kind-${k}` }, KINDS[k] || k);

// ---------------------------------------------------------------- citation popover
let pop = null, popFor = null;

function closePop(refocus) {
  if (!pop) return;
  const anchor = popFor;
  pop.remove();
  pop = popFor = null;
  anchor?.setAttribute('aria-expanded', 'false');
  if (refocus) anchor?.focus();
}

function openPop(anchor, source, quote, elsewhere) {
  const same = popFor === anchor;
  closePop();
  if (same) return;
  popFor = anchor;
  anchor.setAttribute('aria-expanded', 'true');
  pop = h('div', { class: 'cite-pop', role: 'dialog', 'aria-label': `Source: ${source.title}` },
    h('div', { class: 'cite-title' }, external(source.url, source.title)),
    h('div', { class: 'row wrap small' }, h('span', { class: 'muted' }, source.publisher), kindBadge(source.kind)),
    quote && elsewhere ? h('p', { class: 'muted small cite-note' }, 'Quoted from this source elsewhere in the lesson:') : null,
    quote ? h('blockquote', null, `“${quote}”`)
      : h('p', { class: 'muted small' }, 'No quote is recorded for this particular sentence.'),
    safeUrl(source.url) ? h('div', { class: 'small' }, external(source.url, 'Open source in a new tab ↗')) : null);
  document.body.append(pop);
  const a = anchor.getBoundingClientRect();
  const width = pop.offsetWidth, height = pop.offsetHeight;
  const left = Math.max(12, Math.min(a.left - 40, document.documentElement.clientWidth - width - 12));
  const below = a.bottom + 8;
  const top = below + height > window.innerHeight && a.top - height - 8 > 60 ? a.top - height - 8 : below;
  pop.style.left = `${left + window.scrollX}px`;
  pop.style.top = `${top + window.scrollY}px`;
}

document.addEventListener('click', e => {
  if (pop && !pop.contains(e.target) && !popFor.contains(e.target)) closePop();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') closePop(true); });
window.addEventListener('resize', () => closePop());

const COMMON = new Set(('the and for are was with that this from has have can may will not but its their they them you your '
  + 'one two into than then also when where which what how all any more most some such other each these those').split(' '));
const words = s => new Set((String(s).toLowerCase().match(/[\p{L}\p{N}]{3,}/gu) || []).filter(w => !COMMON.has(w)));

/** The quote for source `sid` that best matches the sentence being cited. */
function bestQuote(candidates, sid, sentence) {
  const mine = words(sentence);
  let best = null, score = 0;   // a quote sharing no word with the sentence is not evidence
  for (const c of candidates) {
    if (c.source !== sid || !c.quote) continue;
    const n = [...words(`${c.text || ''} ${c.quote}`)].filter(w => mine.has(w)).length;
    if (n > score) { best = c.quote; score = n; }
  }
  return best;
}

/** cite(sid, sentence) -> superscript button. `quotes` are tried first, then `fallback`. */
function citer(lesson, quotes = [], fallback = []) {
  return (sid, sentence) => {
    const at = lesson.sources.findIndex(s => s.id === sid);
    if (at < 0) return null;
    const source = lesson.sources[at];
    const own = bestQuote(quotes, sid, sentence);
    const quote = own || bestQuote(fallback, sid, sentence);
    const kind = own ? 'own' : quote ? 'elsewhere' : 'none';
    const btn = h('button', { class: 'cite', type: 'button', 'aria-expanded': 'false', 'data-quote': kind,
      'aria-label': `Source ${at + 1}: ${source.title}`,
      onclick: e => { e.stopPropagation(); openPop(btn, source, quote, !own); } }, String(at + 1));
    return h('sup', null, btn);
  };
}

const allQuotes = l => [...l.sections.flatMap(s => s.claims || []), ...(l.dj_application || [])];

// ---------------------------------------------------------------- small, safe Markdown
const INLINE = /\*\*(.+?)\*\*|__(.+?)__|\*([^*\n]+)\*|(?<!\w)_([^_\n]+)_(?!\w)|`([^`]+)`|\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|\s*\[\s*(s\d+[a-z]?(?:\s*[,;]\s*s\d+[a-z]?)*)\s*\]/g;

function inline(text, cite, before = '') {
  const out = [];
  let last = 0;
  for (const m of text.matchAll(INLINE)) {
    out.push(text.slice(last, m.index));
    last = m.index + m[0].length;
    const [, b1, b2, i1, i2, code, linkText, url, ids] = m;
    const context = before + text.slice(0, m.index);
    if (b1 ?? b2) out.push(h('strong', null, inline(b1 ?? b2, cite, context)));
    else if (i1 ?? i2) out.push(h('em', null, inline(i1 ?? i2, cite, context)));
    else if (code) out.push(h('code', null, code));
    else if (url) out.push(external(url, linkText));
    else if (ids && cite) {
      // the sentence this marker closes, without earlier markers
      const sentence = context.replace(/\[[^\]]*\]/g, '').trim().split(/(?<=[.!?])\s+/).pop();
      out.push(...ids.split(/\s*[,;]\s*/).map(id => cite(id, sentence)));
    }
  }
  out.push(text.slice(last));
  return out;
}

const ITEM = /^\s*(?:([-*+])|\d+[.)])\s+(.*)$/;

export function markdown(text, cite) {
  const blocks = [];
  let para = [], list = null, quote = [];
  const flush = () => {
    if (para.length) blocks.push(h('p', null, inline(para.join(' '), cite)));
    if (list) blocks.push(h(list.tag, null, list.items.map(i => h('li', null, inline(i, cite)))));
    if (quote.length) blocks.push(h('blockquote', null, inline(quote.join(' '), cite)));
    para = []; list = null; quote = [];
  };
  for (const line of String(text || '').split(/\r?\n/)) {
    const head = line.match(/^\s*#{1,6}\s+(.*)$/);
    const item = line.match(ITEM);
    if (!line.trim()) flush();
    else if (head) { flush(); blocks.push(h('h4', null, inline(head[1], cite))); }
    else if (item) {
      const tag = item[1] ? 'ul' : 'ol';
      if (!list || list.tag !== tag) { flush(); list = { tag, items: [] }; }
      list.items.push(item[2]);
    } else if (/^\s*>/.test(line)) {
      if (!quote.length) flush();
      quote.push(line.replace(/^\s*>\s?/, ''));
    } else if (list && /^\s+/.test(line)) list.items[list.items.length - 1] += ` ${line.trim()}`;
    else { if (list || quote.length) flush(); para.push(line.trim()); }
  }
  flush();
  return blocks;
}

// ---------------------------------------------------------------- pieces
const svg = d => {
  const ns = 'http://www.w3.org/2000/svg';
  const el = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ class: 'tglyph', viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': '2.2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' })) el.setAttribute(k, v);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', d);
  el.append(path);
  return el;
};
const LOCK = 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z';
const CHECK = 'M5 12.5l4.5 4.5L19 7.5';
const LOCK_TIP = 'Locked until you score 80% on its prerequisites. You can still read it.';

/** Best quiz score as a ring; nothing until a quiz has been taken. */
function scoreRing(score) {
  if (score === null || score === undefined) return null;
  const pct = Math.round(score * 100);
  const el = h('span', { class: `ring${pct >= 80 ? ' passed' : ''}`, role: 'img',
    'aria-label': `Best quiz score ${pct}%`, title: `Best quiz score ${pct}%` },
  h('b', null, `${pct}%`));
  el.style.setProperty('--pct', pct);
  return el;
}

const open = id => { location.hash = `#theory/${encodeURIComponent(id)}`; };
const pageHead = (...aside) => h('div', { class: 'page-head' },
  h('div', null, h('h1', null, 'Theory'),
    h('p', null, 'Sourced lessons: Core first, then EDM and Bollywood side by side. A lesson unlocks at 80% on its prerequisites’ quizzes. Locks are advisory.')),
  aside);

export function initTheory(root) {
  let shown = null;      // lesson id on screen, null for the overview
  let ticket = 0;        // drops answers to requests the learner has navigated away from

  // ------------------------------------------------------------ overview
  function lessonCard(l, n, current) {
    const state = l.passed ? 'passed' : current ? 'current' : l.unlocked ? 'open' : 'locked';
    return h('li', { class: `tstep ${state}`, 'aria-current': current ? 'step' : null },
      h('button', { class: 'tcard', type: 'button', title: l.id, onclick: () => open(l.id) },
        h('span', { class: 'tnode', 'aria-hidden': 'true' }, l.passed ? svg(CHECK) : String(n)),
        h('span', { class: 'tcard-text' },
          current ? h('span', { class: 'here' }, 'You’re here') : null,
          h('span', { class: 'tcard-title' }, l.title),
          current ? h('span', { class: 'tcard-summary' }, l.summary.replace(INLINE_MARKERS, '')) : null,
          l.passed || l.read ? h('span', { class: 'tcard-meta' },
            l.passed ? h('span', { class: 'ok-tick' }, 'Passed') : null,
            l.read ? h('span', null, '✓ Read') : null) : null),
        !l.unlocked && !l.passed
          ? h('span', { class: 'tlock', title: LOCK_TIP, role: 'img', 'aria-label': 'Locked (advisory)' }, svg(LOCK)) : null,
        scoreRing(l.best_score)));
  }

  async function renderOverview() {
    const mine = ++ticket;
    if (!root.querySelector('.tracks-grid')) {
      fill(root, pageHead(), h('p', { class: 'muted' }, h('i', { class: 'spinner' }), ' Loading lessons…'));
    }
    let data, next;
    try {
      [data, next] = await Promise.all([api('/api/theory'), api('/api/theory/next')]);
    } catch (e) {
      if (mine === ticket) fill(root, pageHead(), h('div', { class: 'errorbox' }, e.message));
      return;
    }
    if (mine !== ticket) return;
    const total = data.tracks.reduce((n, t) => n + t.lessons.length, 0);
    const done = data.tracks.reduce((n, t) => n + t.lessons.filter(l => l.passed).length, 0);
    const banner = next.lesson
      ? h('section', { class: 'feature-card continue' },
        h('div', { class: 'plan-row' },
          h('div', { class: 'plan-body' }, h('div', { class: 'eyebrow' }, `Continue · ${TRACK_NAMES[next.lesson.track]}`),
            h('h2', { class: 'plan-main' }, next.lesson.title), h('p', { class: 'plan-why' }, next.lesson.summary.replace(INLINE_MARKERS, ''))),
          h('button', { class: 'btn primary large', type: 'button', onclick: () => open(next.lesson.id) }, 'Continue →')))
      : total ? h('section', { class: 'feature-card' }, next.reason) : null;
    fill(root,
      pageHead(total ? h('span', { class: 'badge' }, `${done} of ${total} lessons passed`) : null),
      banner,
      total ? null : h('div', { class: 'warnbox' }, next.reason || 'No theory lessons are installed yet.'),
      data.skipped.length ? h('details', { class: 'problems' },
        h('summary', null, 'Some lesson files were skipped because they are invalid'),
        h('ul', null, data.skipped.map(p => h('li', null, p)))) : null,
      h('div', { class: 'tracks-grid' }, data.tracks.map(t => {
        const passed = t.lessons.filter(l => l.passed).length;
        const levels = [...new Set(t.lessons.map(l => l.level))];
        const current = t.lessons.find(l => l.unlocked && !l.passed);
        let n = 0;
        return h('section', { class: `track track-${t.id}` },
          h('div', { class: 'track-head' }, h('h2', null, t.title),
            h('span', { class: 'muted small' }, t.lessons.length ? `${passed} of ${t.lessons.length} passed` : 'Coming soon')),
          levels.map(level => h('div', { class: 'level' }, h('h3', { class: 'label' }, `Level ${level}`),
            h('ol', { class: 'tsteps' }, t.lessons.filter(l => l.level === level).map(l => lessonCard(l, ++n, l === current))))));
      })));
  }

  // ------------------------------------------------------------ reader
  function quizSection(lesson, onGraded) {
    const box = h('section', { class: 'panel quiz', id: 'quiz' });
    function render() {
      const chosen = {};
      const submit = h('button', { class: 'btn primary large', type: 'submit', disabled: true }, 'Submit answers');
      const count = h('span', { class: 'muted small' });
      const update = () => {
        const done = lesson.quiz.filter(q => chosen[q.id]?.length).length;
        submit.disabled = done < lesson.quiz.length;
        count.textContent = `${done} of ${lesson.quiz.length} answered`;
      };
      const questions = lesson.quiz.map((q, n) => h('fieldset', { class: 'question', 'data-qid': q.id },
        h('legend', null, h('span', { class: 'qno' }, `${n + 1}. `), inline(q.question, null),
          q.type === 'multi' ? h('span', { class: 'muted small' }, ' (choose all that apply)') : null),
        q.options.map((o, i) => h('label', { class: 'qopt' },
          h('input', { type: q.type === 'multi' ? 'checkbox' : 'radio', name: `q-${lesson.id}-${q.id}`, value: String(i),
            onchange: () => {
              chosen[q.id] = [...box.querySelectorAll(`[data-qid="${CSS.escape(q.id)}"] input:checked`)].map(x => Number(x.value));
              update();
            } }),
          h('span', null, inline(o, null))))));
      const form = h('form', { onsubmit: async e => {
        e.preventDefault();
        submit.disabled = true;
        try {
          const res = await api(`/api/theory/${encodeURIComponent(lesson.id)}/quiz`, { answers: chosen });
          showResult(res);
          onGraded(res);
        } catch (err) { fail(err); submit.disabled = false; }
      } }, questions, h('div', { class: 'quiz-foot' }, submit, count));
      update();
      fill(box, h('h2', null, 'Quiz'),
        h('p', { class: 'muted small' }, 'Scoring 80% or more passes the lesson. Your answers feed your theory skills.'), form);
    }

    function showResult(res) {
      const byId = Object.fromEntries(lesson.quiz.map(q => [q.id, q]));
      const summary = h('div', { class: `quiz-score ${res.score / res.total >= 0.8 ? 'ok' : 'bad'}`, role: 'status', tabindex: '-1' },
        h('b', null, `${res.score} / ${res.total}`),
        h('div', { class: 'score-text' },
          h('span', null, res.score / res.total >= 0.8 ? 'Passed' : 'Not yet: 80% passes'),
          h('span', { class: 'muted small' }, `Best so far ${Math.round(res.best_score * 100)}%`)),
        h('button', { class: 'btn', type: 'button', onclick: () => { render(); box.scrollIntoView(); } }, 'Retake'));
      fill(box, h('h2', null, 'Quiz results'), summary, res.per_question.map((r, n) => {
        const q = byId[r.qid];
        const source = lesson.sources.find(s => s.url === r.source.url && s.title === r.source.title);
        const cite = citer(lesson, source ? [{ source: source.id, quote: r.quote }] : [], allQuotes(lesson));
        return h('div', { class: `answer ${r.correct ? 'right' : 'wrong'}` },
          h('div', { class: 'answer-head' }, h('span', { class: `verdict ${r.correct ? 'ok' : 'bad'}` }, r.correct ? 'Correct' : 'Wrong'),
            h('b', null, `${n + 1}. `, inline(q.question, null))),
          h('ul', { class: 'choices' }, q.options.map((o, i) => {
            const yours = r.your_answer.includes(i), right = r.correct_answer.includes(i);
            return h('li', { class: right ? 'right' : yours ? 'wrong' : '' },
              h('span', { class: 'mark', 'aria-hidden': 'true' }, right ? '✓' : yours ? '✗' : ''),
              h('span', null, inline(o, null)),
              yours ? h('span', { class: 'badge' }, 'your answer') : null,
              right && !yours ? h('span', { class: 'badge' }, 'correct answer') : null);
          })),
          h('div', { class: 'explain' }, markdown(r.explanation, cite)),
          h('blockquote', null, `“${r.quote}”`, h('footer', { class: 'small muted' }, external(r.source.url, r.source.title))));
      }));
      summary.focus({ preventScroll: true });
      box.scrollIntoView();
    }
    render();
    return box;
  }

  function practiceItem(p) {
    let action = null;
    if (p.drill_id) {
      const card = allCards().find(c => c.id === p.drill_id);
      const scored = card && isScored(card);
      action = h('div', { class: 'row wrap' },
        h('button', { class: 'btn primary small', type: 'button', onclick: () => {
          if (scored) { location.hash = '#practice'; emit('practise', p.drill_id); } else emit('open-card', p.drill_id);
        } }, scored ? 'Practise this drill' : 'Read the drill card'),
        h('span', { class: 'muted small' }, `${p.drill_id} · ${cardTitle(p.drill_id)}`));
    }
    return h('li', { class: 'exercise' },
      h('div', { class: 'row wrap' }, h('span', { class: 'badge' }, PRACTICE[p.type] || p.type),
        (p.folders || []).map(f => h('span', { class: 'chip folder' }, `Folder: ${f}`))),
      markdown(p.instructions),
      p.self_check ? h('div', { class: 'self-check' }, h('b', null, 'Check yourself: '), inline(p.self_check, null)) : null,
      action);
  }

  async function renderLesson(id) {
    const mine = ++ticket;
    fill(root, h('p', { class: 'muted' }, h('i', { class: 'spinner' }), ' Loading lesson…'));
    let l;
    try {
      [l] = await Promise.all([api(`/api/theory/${encodeURIComponent(id)}`), loadCatalog()]);
    } catch (e) {
      if (mine === ticket) fill(root, h('a', { href: '#theory' }, '← All lessons'), h('div', { class: 'errorbox' }, e.message));
      return;
    }
    if (mine !== ticket) return;
    const everywhere = allQuotes(l);
    const lessonCite = citer(l, everywhere);
    const ring = h('span', null, scoreRing(l.best_score));
    const readBtns = [];
    const markRead = () => {
      const b = h('button', { class: 'btn outline', type: 'button', onclick: async () => {
        try {
          await api(`/api/theory/${encodeURIComponent(l.id)}/read`, {});
          l.read = true;
          readBtns.forEach(setRead);
        } catch (e) { fail(e); }
      } });
      readBtns.push(b);
      setRead(b);
      return b;
    };
    function setRead(b) {
      b.textContent = l.read ? '✓ Read' : 'Mark as read';
      b.disabled = l.read;
    }
    const askBtn = () => h('button', { class: 'btn', type: 'button', onclick: () => {
      emit('ask-lesson', { id: l.id, title: l.title }); location.hash = '#ask';
    } }, 'Ask the coach about this lesson');
    const panel = (title, cls, ...body) => h('section', { class: `panel ${cls}` }, h('h2', null, title), body);
    const need = (l.needs || []).filter(n => !n.passed);

    fill(root, h('article', { class: 'lesson-reader' },
      h('a', { class: 'back', href: '#theory' }, '← All lessons'),
      h('header', { class: 'reader-head' },
        h('div', null,
          h('div', { class: 'eyebrow' }, `${TRACK_NAMES[l.track]} · Level ${l.level}`, h('span', { class: 'lesson-code' }, l.id)),
          h('h1', null, l.title),
          h('div', { class: 'row wrap' }, l.skills.map(s => h('span', { class: 'badge' }, skillName(s))))),
        ring),
      need.length ? h('div', { class: 'prereq' }, svg(LOCK), h('div', null, 'Locked (advisory). Pass these quizzes first: ',
        need.map((n, i) => [i ? ', ' : '', h('a', { href: `#theory/${n.id}` }, n.title)]))) : null,
      h('div', { class: 'summary' }, markdown(l.summary, lessonCite)),
      h('div', { class: 'row wrap actions' }, markRead(), askBtn(),
        h('button', { class: 'btn ghost', type: 'button', onclick: () => root.querySelector('#quiz').scrollIntoView() }, 'Jump to quiz')),
      l.sections.map(s => h('section', { class: 'prose' }, h('h2', null, s.heading),
        markdown(s.body, citer(l, s.claims || [], everywhere)))),
      l.dj_application?.length ? panel('How this changes your mixing', 'apply',
        h('ul', null, l.dj_application.map(d => h('li', null,
          markdown(d.text, citer(l, [d], everywhere)),
          d.course_inference
            ? h('span', { class: 'badge inference', title: 'The teacher’s own advice. No source states it.' }, 'application by this course')
            : d.source && !/\[s\d/.test(d.text) ? h('div', { class: 'small muted' }, 'Source', citer(l, [d])(d.source, d.text)) : null)))) : null,
      l.glossary?.length ? panel('Glossary', '', h('dl', { class: 'glossary' }, l.glossary.map(g => [
        h('dt', null, g.term),
        h('dd', null, inline(g.definition, lessonCite), /\[s\d/.test(g.definition) ? null : lessonCite(g.source, `${g.term} ${g.definition}`))]))) : null,
      l.caveats?.length ? panel('Where sources disagree / limits', 'caveats',
        h('ul', null, l.caveats.map(c => h('li', null, inline(c, lessonCite))))) : null,
      l.practice?.length ? panel('Practice from this lesson', 'practice-list', h('ul', null, l.practice.map(practiceItem))) : null,
      quizSection(l, res => {
        l.best_score = res.best_score;
        fill(ring, scoreRing(res.best_score));
      }),
      panel('Sources', '', h('ol', { class: 'source-list' }, l.sources.map(s => h('li', null,
        h('div', null, external(s.url, s.title)),
        h('div', { class: 'row wrap small' }, h('span', { class: 'muted' }, s.publisher), kindBadge(s.kind),
          s.accessed ? h('span', { class: 'muted' }, `accessed ${s.accessed}`) : null))))),
      h('div', { class: 'row wrap actions' }, markRead(), askBtn(), h('a', { href: '#theory' }, '← All lessons'))));
  }

  on('route', ({ route, arg }) => {
    closePop();
    if (route !== 'theory') { shown = undefined; return; }
    if (arg && arg === shown) return;
    shown = arg;
    window.scrollTo(0, 0);
    if (arg) renderLesson(arg);
    else { root.replaceChildren(); renderOverview(); }
  });
  return {};
}

const INLINE_MARKERS = /\s*\[\s*s\d+[a-z]?(?:\s*[,;]\s*s\d+[a-z]?)*\s*\]/g;
