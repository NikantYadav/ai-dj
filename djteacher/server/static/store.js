// App-wide state and a tiny event bus.
import { api, fail, h } from './util.js';

export const store = {
  status: null,      // TeacherEngine.status()
  live: null,        // TeacherEngine.live()
  wsState: 'connecting',
  settings: null,    // GET /api/settings (includes models, efforts, claude_code)
  catalog: null,
  cards: new Map(),  // id -> full card
  coach: {},         // attempt_id -> coach payload (from ws)
  lastAttemptId: null,
};

const subs = {};
export const on = (name, fn) => { (subs[name] ||= []).push(fn); };
export const emit = (name, arg) => (subs[name] || []).forEach(fn => fn(arg));

export async function loadSettings() {
  try {
    store.settings = await api('/api/settings');
    emit('settings');
  } catch (e) { fail(e); }
}

export async function loadCatalog(force) {
  if (!store.catalog || force) {
    store.catalog = await api('/api/catalog');
    emit('catalog');
  }
  return store.catalog;
}

export async function loadCard(id) {
  if (!store.cards.has(id)) store.cards.set(id, await api(`/api/card/${encodeURIComponent(id)}`));
  return store.cards.get(id);
}

export function allCards() {
  return (store.catalog?.lessons || []).flatMap(l => l.cards.map(c => ({ ...c, lesson: c.lesson || l.id })));
}

export function isScored(card) {
  if (card.scored !== undefined) return !!card.scored;
  if (card.scorer !== undefined) return !!card.scorer;
  return !/^(L9|L10|L11|OPT)\./.test(card.id);
}

export function modelLabel(id) {
  const m = store.settings?.models?.find(x => x.id === id);
  return m ? m.label : (id || 'default model');
}

export const cardTitle = id => allCards().find(c => c.id === id)?.title || store.cards.get(id)?.title || id;

export function lessonChip(id, title) {
  return h('a', { class: 'chip chip-card chip-lesson', href: `#theory/${encodeURIComponent(id)}` },
    h('b', null, id), ' ', title || '');
}

export function cardChip(id) {
  return h('button', { class: 'chip chip-card', type: 'button', onclick: () => emit('open-card', id) },
    h('b', null, id), ' ', cardTitle(id) === id ? '' : cardTitle(id));
}
