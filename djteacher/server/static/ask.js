import { h, fill, api } from './util.js';
import { store, on, cardChip, lessonChip, modelLabel, cardTitle } from './store.js';

const STARTERS = [
  'What is a phrase and how do I count it?',
  'How do I mix two Bollywood songs with different tempos?',
  'Why did my last fade fail?',
  'When should I cut instead of fade?',
  'How do I count a taal under a Bollywood song?',
  'What does a bass swap sound like when it goes wrong?',
];
const NOT_COVERED = /do(es)? not (seem to )?cover|not covered|isn[’']t covered|no drill card matches|not in the (drill )?catalogue/i;

const ICONS = {
  coach: 'M5 5h14a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-7l-5 4v-4H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1ZM8 9h8M8 12h5',
  send: 'M12 19V5M6 11l6-6 6 6',
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor',
    'stroke-width': '1.8', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) svg.setAttribute(k, v);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', ICONS[name]);
  svg.append(path);
  return h('span', { class: 'icon', 'aria-hidden': 'true' }, svg);
}

export function initAsk(root) {
  const log = h('div', { class: 'chat-log', 'aria-live': 'polite' });
  const input = h('textarea', { rows: '2', placeholder: 'Ask about timing, phrases, a drill, your last attempt…', 'aria-label': 'Your question' });
  const send = h('button', { class: 'btn primary ask-send', type: 'submit' }, icon('send'), 'Ask');
  const useAttempt = h('input', { type: 'checkbox' });
  const useDrill = h('input', { type: 'checkbox' });
  const useLesson = h('input', { type: 'checkbox' });
  const attemptText = h('span'), drillText = h('span'), lessonText = h('span');
  const toggle = (box, text) => h('label', { class: 'ask-toggle' }, box, h('i', { 'aria-hidden': 'true' }), text);
  const lessonLabel = toggle(useLesson, lessonText);
  lessonLabel.hidden = true;
  let lesson = null;   // {id, title}, set from a lesson's "Ask the coach" button
  on('ask-lesson', l => {
    lesson = l;
    lessonText.textContent = `About the lesson: ${l.title}`;
    lessonLabel.hidden = false;
    useLesson.checked = true;
    input.focus();
    requestAnimationFrame(() => input.focus());
  });

  const starterButton = (q, cls) => h('button', { class: cls, type: 'button', onclick: () => {
    if (/my last/i.test(q) && !useAttempt.disabled) useAttempt.checked = true;
    showIdeas(false);
    input.focus();   // this button is about to be hidden
    ask(q);
  } }, q);

  const welcome = h('div', { class: 'empty ask-welcome' },
    h('div', { class: 'ask-mark' }, icon('coach')),
    h('h2', null, 'What do you want to know?'),
    h('p', null, 'The coach answers from the drill catalogue, the theory lessons and your measured attempts. ' +
      'When those sources do not cover something, it says so instead of guessing.'),
    h('div', { class: 'ask-cards' }, STARTERS.map(q => starterButton(q, 'ask-card'))));

  // Once the conversation has started, the same questions stay one click away.
  const ideas = h('div', { class: 'ask-ideas', id: 'ask-ideas', hidden: true }, STARTERS.map(q => starterButton(q, 'chip')));
  const ideasBtn = h('button', { class: 'btn small ghost', type: 'button', hidden: true, 'aria-controls': 'ask-ideas',
    'aria-expanded': 'false', onclick: () => showIdeas(ideas.hidden) }, 'Suggested questions');
  function showIdeas(yes) {
    ideas.hidden = !yes;
    ideasBtn.setAttribute('aria-expanded', String(yes));
  }

  const form = h('form', { class: 'ask-composer', onsubmit: e => { e.preventDefault(); ask(input.value); } },
    ideas,
    h('div', { class: 'ask-toggles' }, toggle(useAttempt, attemptText), toggle(useDrill, drillText), lessonLabel, ideasBtn),
    h('div', { class: 'ask-row' }, input, send),
    h('div', { class: 'ask-hint' }, h('kbd', null, 'Enter'), ' to send · ', h('kbd', null, 'Shift+Enter'), ' for a new line'));
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });

  root.append(
    h('header', { class: 'page-head' }, h('div', null, h('h1', null, 'Ask the coach'),
      h('p', null, 'Questions about timing, technique, theory or your own attempts.'))),
    welcome, log, form);

  const reply = (cls, ...children) => h('div', { class: 'msg coach-msg' },
    h('div', { class: 'msg-avatar' }, icon('coach')),
    h('div', { class: `msg-body ${cls}` }, ...children));
  const cites = (label, items) => h('div', { class: 'row wrap msg-cites' }, h('span', { class: 'label' }, label), items);

  let busy = false;
  async function ask(question) {
    question = question.trim();
    if (!question || busy) return;
    busy = true;
    send.disabled = true;
    welcome.hidden = true;
    ideasBtn.hidden = false;
    const body = { question };
    if (useAttempt.checked && store.lastAttemptId) body.attempt_id = store.lastAttemptId;
    if (useDrill.checked && store.status?.drill_id) body.drill_id = store.status.drill_id;
    if (useLesson.checked && lesson) body.lesson_id = lesson.id;
    const secs = h('span', { class: 'muted small', 'aria-hidden': 'true' });
    const waiting = reply('thinking', h('i', { class: 'spinner' }),
      h('span', null, store.settings?.coach_backend === 'claude_code'
        ? `Claude Code · ${modelLabel(store.settings.plan_model)} is thinking…` : 'Looking it up…'), secs);
    const started = Date.now();
    const timer = setInterval(() => { secs.textContent = `${Math.round((Date.now() - started) / 1000)} s`; }, 1000);
    log.append(h('div', { class: 'msg you' }, h('span', { class: 'msg-who' }, 'You'), h('div', { class: 'msg-body' }, question)), waiting);
    waiting.scrollIntoView({ block: 'nearest' });
    input.value = '';
    try {
      const a = await api('/api/ask', body);
      const none = NOT_COVERED.test(a.text || '');
      const claude = /claude/.test(a.source);
      const el = reply(none ? 'not-covered' : '',
        h('div', { class: 'row wrap' },
          h('span', { class: `badge src${claude ? ' claude' : ''}` }, claude ? `Claude Code · ${modelLabel(a.model || store.settings?.plan_model)}` : 'Template'),
          h('span', { class: `badge ${a.verified ? 'verified' : 'unverified'}`, title: (a.problems || []).join('; ') }, a.verified ? '✓ Verified' : 'Not verified'),
          none ? h('span', { class: 'badge unverified' }, 'Not covered by the teacher’s sources') : null),
        h('p', { class: 'coach-text' }, a.text || ''),
        a.cited_cards?.length ? cites('Cards', a.cited_cards.map(cardChip)) : null,
        a.cited_lessons?.length ? cites('Lessons', a.cited_lessons.map(id => lessonChip(id, a.lesson_titles?.[id]))) : null,
        a.problems?.length ? h('details', { class: 'problems' }, h('summary', null, 'Why this answer'), h('ul', null, a.problems.map(p => h('li', null, p)))) : null);
      waiting.replaceWith(el);
      // a long answer is read from its top
      el.scrollIntoView({ block: el.offsetHeight > innerHeight - 260 ? 'start' : 'nearest' });
    } catch (e) {
      const el = reply('errorbox', e.message);
      el.setAttribute('role', 'alert');
      waiting.replaceWith(el);
      el.scrollIntoView({ block: 'nearest' });
      if (!input.value) input.value = question;
    }
    clearInterval(timer);
    busy = false;
    send.disabled = false;
  }

  let toggleKey = '';
  function refresh() {
    const a = store.lastAttemptId, d = store.status?.drill_id;
    useAttempt.disabled = !a;
    useDrill.disabled = !d;
    fill(attemptText, a ? `About my last attempt (#${a.replace(/^a/, '')})` : 'About my last attempt (none yet)');
    fill(drillText, d ? `About this drill (${d} · ${cardTitle(d)})` : 'About this drill (none chosen)');
    if (!d) useDrill.checked = false;
    if (!a) useAttempt.checked = false;
  }
  on('live', () => {
    const key = `${store.lastAttemptId}|${store.status?.drill_id}`;
    if (key !== toggleKey) { toggleKey = key; refresh(); }
  });
  on('catalog', refresh);
  return { show: refresh };
}
