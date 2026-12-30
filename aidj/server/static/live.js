import { h, fill, setText, api, toast, fail, store, on, pick, fmtNum, fmtClock, humanise } from './util.js';

const first = (...v) => v.find(x => x !== undefined && x !== null);

/** Read the conductor's status() defensively: key names are tried in order. */
export function norm(st) {
  st = st || {};
  const now = pick(st, 'now_playing', 'current', 'now') || {};
  const next = pick(st, 'next', 'next_track', 'upcoming') || {};
  const dur = pick(now, 'duration_s', 'duration');
  const pos = pick(now, 'position_s', 'position', 'elapsed_s');
  let decks = pick(st, 'decks') || [];
  if (!Array.isArray(decks)) decks = Object.entries(decks).map(([k, v]) => ({ name: k, ...v }));
  const fb = pick(st, 'fallbacks', 'fallback_counters', 'fallback') || {};
  return {
    state: pick(st, 'phase', 'state'),
    paused: !!first(pick(st, 'ai_paused', 'paused'), false),
    title: pick(now, 'title', 'track.title'), artist: pick(now, 'artist', 'track.artist'),
    deck: pick(now, 'deck'),
    pos, dur, bpm: pick(now, 'bpm'), key: pick(now, 'key', 'key_camelot'),
    energy: pick(now, 'energy', 'energy_level'),
    target: pick(st, 'target_energy', 'now_playing.target_energy'),
    block: pick(st, 'block', 'now_playing.block'),
    nextTitle: pick(next, 'title', 'track.title'), nextArtist: pick(next, 'artist'),
    technique: pick(next, 'technique', 'transition.technique'),
    nextIn: first(pick(next, 'eta_s', 'in_s', 'countdown_s', 'starts_in_s'),
      pick(st, 'next_transition_in_s', 'countdown_s')),
    nextEnergy: pick(next, 'energy', 'energy_level'),
    decks, fb,
    underruns: pick(st, 'underruns', 'fallbacks.underrun'), silences: pick(st, 'silences', 'fallbacks.silence'),
    played: typeof st.played === 'number' ? st.played : undefined, total: pick(st, 'total', 'slots'),
    transitions: pick(st, 'transitions'), nextState: pick(next, 'deck_state'),
    error: pick(st, 'error'),
  };
}

export function initLive(root) {
  const nowTitle = h('div', { class: 'now-title' }, '–');
  const nowSub = h('div', { class: 'muted' });
  const clock = h('span', { class: 'clock' }, '0:00');
  const bar = h('div', { style: 'width:0%' });
  const meta = h('div', { class: 'row wrap meta' });
  const nextTitle = h('div', { class: 'next-title' }, '–');
  const nextSub = h('div', { class: 'muted' });
  const countdown = h('div', { class: 'countdown' }, '–');
  const decks = h('div', { class: 'decks' });
  const fbBox = h('div', { class: 'fbs' });
  const energy = h('div', { class: 'energy-read' });
  const stateBadge = h('span', { class: 'badge' }, 'idle');
  const raw = h('pre', { class: 'raw' });
  const idle = h('div', { class: 'panel empty' },
    h('h3', null, 'No set is running'),
    h('p', { class: 'muted', id: 'idle-msg' }, 'Plan a set, then press Start set. Mixxx starts after the AI DJ opens its MIDI port.'),
    h('a', { class: 'btn primary', href: '#plan' }, 'Plan a set'));

  const act = (path, body, ok) => async () => {
    try { await api(path, body); if (ok) toast(ok); } catch (e) { fail(e); }
  };
  const big = (cls, label, sub, handler, aria) => h('button', { class: `btn big ${cls}`, 'aria-label': aria, onclick: handler },
    h('span', { class: 'glyph' }, label), h('small', null, sub));
  const pauseBtn = h('button', { class: 'btn', onclick: () => {
    const paused = pauseBtn.dataset.paused === '1';
    act(paused ? '/api/resume' : '/api/pause', {}, paused ? 'AI resumed' : 'AI paused: Mixxx keeps playing the current track but no further transitions are made until you resume')();
  } }, 'Pause AI');

  const reqInput = h('input', { type: 'text', placeholder: 'e.g. something more upbeat Punjabi, or: play Kala Chashma next',
    'aria-label': 'Request', class: 'grow', maxlength: 200 });
  const reqOut = h('div', { class: 'req-out', 'aria-live': 'polite' });
  const reqBtn = h('button', { class: 'btn primary', type: 'submit' }, 'Send request');
  const reqForm = h('form', { class: 'row', onsubmit: async ev => {
    ev.preventDefault();
    const text = reqInput.value.trim();
    if (!text) return;
    reqBtn.disabled = true;
    fill(reqOut, h('span', { class: 'spinner' }), ' Asking Claude…');
    try {
      const r = await api('/api/request', { text });
      fill(reqOut, h('div', { class: r.understood ? 'ok-text' : 'warn-text' }, r.summary),
        h('div', { class: 'muted small' },
          h('span', { class: `badge src ${r.source === 'llm' ? 'claude' : ''}` }, r.source === 'llm' ? 'Claude' : 'rule-based fallback'),
          ' ', r.applied ? 'sent to the conductor' : 'nothing sent',
          r.error && r.source !== 'llm' ? ` · Claude not used: ${r.error}` : '',
          r.notes?.length ? ` · ${r.notes.join('; ')}` : ''));
      if (r.applied) reqInput.value = '';
    } catch (e) { fill(reqOut, h('div', { class: 'bad-text' }, e.message)); } finally { reqBtn.disabled = false; }
  } }, reqInput, reqBtn);

  const live = h('div', { class: 'stack', hidden: true },
    h('div', { class: 'grid2' },
      h('div', { class: 'panel now' },
        h('div', { class: 'panel-head' }, h('div', { class: 'label' }, 'Now playing'), stateBadge),
        nowTitle, nowSub,
        h('div', { class: 'bar big-bar' }, bar), h('div', { class: 'row between' }, clock, h('span', { class: 'muted small', id: 'dur' })),
        meta),
      h('div', { class: 'panel next' },
        h('div', { class: 'label' }, 'Next up'), nextTitle, nextSub,
        h('div', { class: 'row between' }, h('span', { class: 'badge' }, '…'), countdown), energy)),
    h('div', { class: 'panel controls' },
      h('div', { class: 'row wrap ctl' },
        big('up', '▲', 'More energy', act('/api/nudge', { delta: 1 }, 'Energy nudged up'), 'Energy up'),
        big('down', '▼', 'Less energy', act('/api/nudge', { delta: -1 }, 'Energy nudged down'), 'Energy down'),
        h('button', { class: 'btn large', onclick: act('/api/skip', {}, 'Skipping to the next track') }, 'Skip'),
        h('button', { class: 'btn large', 'aria-label': 'Thumbs up', onclick: act('/api/rate', { value: 1 }, 'Rated up') }, '👍'),
        h('button', { class: 'btn large', 'aria-label': 'Thumbs down', onclick: act('/api/rate', { value: -1 }, 'Rated down') }, '👎'),
        pauseBtn,
        h('button', { class: 'btn danger', onclick: () => { if (confirm('Stop the set?')) act('/api/stop', {}, 'Stopping')(); } }, 'Stop set'))),
    h('div', { class: 'panel' }, h('div', { class: 'label' }, 'Request'), reqForm, reqOut),
    h('div', { class: 'grid2' },
      h('div', { class: 'panel' }, h('div', { class: 'label' }, 'Decks'), decks),
      h('div', { class: 'panel' }, h('div', { class: 'label' }, 'Fallbacks and health'), fbBox)),
    h('details', { class: 'panel soft' }, h('summary', { class: 'small muted' }, 'Raw conductor status'), raw));

  root.append(h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Live'),
    h('p', null, 'What is on air, what is next, and your hands on the energy.'))), idle, live);

  function render() {
    const msg = store.live;
    const running = !!msg?.running;
    idle.hidden = running;
    const ended = msg?.ended;
    live.hidden = !running;
    const launch = msg?.launch;
    setText(idle.querySelector('#idle-msg'), launch && launch.phase !== 'idle' && launch.message
      ? `${humanise(launch.phase)}: ${launch.message}` : ended ? `The last set ended (${ended}). Plan or start another.` : 'Plan a set, then press Start set. Mixxx starts after the AI DJ opens its MIDI port.');
    if (!running) return;
    const n = norm(msg.status);
    setText(nowTitle, n.title || (n.error ? 'Conductor error' : 'Waiting for the first track…'));
    setText(nowSub, [n.artist, n.deck && `deck ${n.deck}`, n.block && humanise(n.block)].filter(Boolean).join(' · ') || (n.error || ''));
    setText(clock, fmtClock(n.pos));
    setText(root.querySelector('#dur'), n.dur ? `of ${fmtClock(n.dur)}` : '');
    bar.style.width = n.dur && n.pos != null ? `${Math.min(100, Math.max(0, 100 * n.pos / n.dur))}%` : '0%';
    fill(meta, ...[['BPM', fmtNum(n.bpm, 1)], ['Key', n.key || '–'], ['Energy', n.energy != null ? `E${n.energy}` : '–'],
      ['Target', n.target != null ? `E${n.target}` : '–'], ['Played', n.played != null && n.total ? `${n.played}/${n.total}` : '–']]
      .map(([k, v]) => h('span', { class: 'kv' }, h('i', null, k), h('b', null, v))));
    setText(stateBadge, n.paused ? 'AI paused' : (n.state ? humanise(n.state) : 'running'));
    stateBadge.className = `badge ${n.paused ? 'unverified' : 'verified'}`;
    pauseBtn.dataset.paused = n.paused ? '1' : '0';
    setText(pauseBtn, n.paused ? 'Resume AI' : 'Pause AI');
    setText(nextTitle, n.nextTitle || '–');
    setText(nextSub, [n.nextArtist, n.nextEnergy != null && `E${n.nextEnergy}`].filter(Boolean).join(' · '));
    const tech = live.querySelector('.next .badge');
    setText(tech, n.technique ? humanise(n.technique) : 'technique pending');
    setText(countdown, n.nextIn != null ? fmtClock(n.nextIn) : '–');
    fill(decks, ...(n.decks.length ? n.decks.map(d => {
      const playing = first(d.play, d.playing, ['live', 'outgoing', 'background'].includes(d.state) ? true : undefined),
        loaded = first(d.track_loaded, d.loaded, d.title ? true : undefined);
      const name = String(first(d.name, d.group, '')).replace('[Channel', 'Deck ').replace(']', '');
      return h('div', { class: `deck ${playing ? 'on' : ''}` },
        h('b', null, name), h('span', { class: 'badge' }, d.state ? humanise(d.state) : playing ? 'playing' : loaded ? 'loaded' : 'empty'),
        h('span', { class: 'muted small' }, [d.title, d.job ? `${d.job.status}/${d.job.phase || ''}` : '', d.bpm ? `${fmtNum(d.bpm, 1)} bpm` : '', d.volume != null ? `vol ${fmtNum(d.volume, 2)}` : ''].filter(Boolean).join(' · ')));
    }) : [h('div', { class: 'muted small' }, 'No deck state in the conductor status yet.')]));
    const fb = n.fb;
    fill(fbBox, ...['L1', 'L2', 'L3'].map(k => h('div', { class: 'fb' }, h('b', null, fb[k] ?? fb[k.toLowerCase()] ?? 0), h('span', null, `${k} fallbacks`))),
      h('div', { class: 'fb' }, h('b', null, n.underruns ?? '–'), h('span', null, 'underruns')),
      h('div', { class: 'fb' }, h('b', null, n.silences ?? 0), h('span', null, 'silences')),
      h('div', { class: 'fb' }, h('b', null, fb.load_fail ?? 0), h('span', null, 'load fails')),
      h('div', { class: 'fb' }, h('b', null, fb.errors ?? 0), h('span', null, 'errors')));
    setText(raw, JSON.stringify(msg.status, null, 2));
  }
  on('live', render); on('ws', render);
  render();
}
