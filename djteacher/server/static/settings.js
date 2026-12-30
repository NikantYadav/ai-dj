import { h, fill, api, fail, toast, humanise } from './util.js';
import { store, emit, loadSettings } from './store.js';

const CHECKS = {
  mixxx_version: 'Mixxx version', mixxx_running: 'Mixxx running', controller_port: 'Controller',
  telemetry_mapping: 'Telemetry mapping', inpulse_mapping: 'Inpulse mapping', virtual_port_name: 'Virtual MIDI port',
  rate_range: 'Pitch range', recording_dir: 'Recording folder', telemetry_live: 'Telemetry from Mixxx',
  sound_device: 'Sound device',
};

export function initSettings(root) {
  const formBox = h('div');
  const claudeBox = h('section', { class: 'panel' });
  const checks = h('ul', { class: 'doctor' });
  const installBtn = h('button', { class: 'btn', type: 'button', onclick: async () => {
    installBtn.disabled = true;
    try {
      const r = await api('/api/install-mapping', {});
      toast(`Telemetry mapping installed: ${r.path}`);
      loadDoctor();
    } catch (e) {
      if (e.status === 409 && /running/i.test(e.message)) toast('Quit Mixxx first, then install the mapping.', 'warn');
      else fail(e);
    }
    installBtn.disabled = false;
  } }, 'Install telemetry mapping');
  const summary = h('span', { class: 'count-badge', role: 'status' });
  const side = h('div', { class: 'stack' }, claudeBox,
    h('section', { class: 'panel' },
      h('div', { class: 'panel-head' }, h('h2', null, 'Setup and doctor'), summary,
        h('button', { class: 'btn ghost small recheck', type: 'button', onclick: () => loadDoctor() }, 'Re-check')),
      checks));
  root.append(
    h('div', { class: 'page-head' },
      h('div', null, h('h1', null, 'Settings'), h('p', null, 'Choose your coach, how practice behaves, and check the Mixxx setup.'))),
    h('div', { class: 'settings-grid' }, formBox, side));

  function renderClaude() {
    const c = store.settings.claude_code || {};
    fill(claudeBox,
      h('div', { class: 'panel-head' }, h('h2', null, 'Claude Code'),
        h('span', { class: `badge ${c.available ? 'verified' : 'unverified'}` }, c.available ? '✓ Available' : 'Unavailable')),
      c.available ? null : h('p', { class: 'warnbox' }, 'Open Claude Code in VS Code and sign in. Until then the teacher uses the offline template coach.'),
      h('dl', null,
        h('dt', null, 'Version'), h('dd', null, c.version || '–'),
        h('dt', null, 'Binary'), h('dd', null, h('code', null, c.binary || 'not found')),
        c.error ? [h('dt', null, 'Error'), h('dd', { class: 'bad-text' }, c.error)] : null));
  }

  function renderForm() {
    const s = store.settings;
    const models = [...(s.models || [])];
    const modelSelect = (name, label, help) => {
      const opts = models.some(m => m.id === s[name]) || !s[name] ? models : [...models, { id: s[name], label: s[name] }];
      return h('label', { class: 'field' }, h('span', null, label),
        h('select', { name, value: s[name] }, opts.map(m => h('option', { value: m.id }, m.label))),
        h('small', { class: 'muted' }, help));
    };
    const efforts = (s.efforts || []).map(e => typeof e === 'string' ? { id: e, label: e ? humanise(e) : 'Default' } : e);
    if (!efforts.some(e => e.id === '')) efforts.unshift({ id: '', label: 'Default' });
    const radio = (value, title, help) => h('label', { class: 'radio' },
      h('input', { type: 'radio', name: 'coach_backend', value, checked: s.coach_backend === value }),
      h('span', null, h('b', null, title), h('small', { class: 'muted' }, help)));
    const check = (name, label, help) => h('label', { class: 'check' }, h('input', { type: 'checkbox', name, checked: !!s[name] }),
      h('span', null, label, h('small', { class: 'muted' }, help)));
    const section = (title, ...body) => h('section', { class: 'panel' }, h('h2', null, title), ...body);

    const save = h('button', { class: 'btn primary large', type: 'submit', disabled: true }, 'Save settings');
    const state = h('span', { class: 'save-state', role: 'status' }, 'All changes saved');
    const read = () => {
      const f = form.elements;
      return {
        coach_backend: f.coach_backend.value, attempt_model: f.attempt_model.value, plan_model: f.plan_model.value,
        effort: f.effort.value, record: f.record.checked, latency_ms: Number(f.latency_ms.value) || 0,
        mixxx_profile: f.mixxx_profile.value.trim(), live_display: f.live_display.checked,
      };
    };
    let saved = null;   // what the form showed when rendered, to tell real edits from undone ones
    const track = () => {
      const dirty = JSON.stringify(read()) !== saved;
      save.disabled = !dirty;
      state.textContent = dirty ? 'Unsaved changes' : 'All changes saved';
      state.classList.toggle('dirty', dirty);
    };
    const form = h('form', { class: 'settings-form stack', oninput: track, onchange: track,
      onsubmit: async e => {
        e.preventDefault();
        const body = read();
        save.disabled = true;
        try {
          store.settings = { ...store.settings, ...(await api('/api/settings', body)) };
          if (store.status) store.status.settings = store.settings;
          toast('Settings saved');
          emit('settings');
          renderForm();
        } catch (err) { fail(err); save.disabled = false; }
      } },
    section('Coach',
      h('fieldset', null, h('legend', null, 'Coach backend'),
        h('div', { class: 'radios' },
          radio('claude_code', 'Claude Code', 'Written feedback and answers from the Claude Code on this computer'),
          radio('template', 'Template (offline)', 'Instant, deterministic, no model'))),
      modelSelect('attempt_model', 'Model for per-attempt feedback', 'Used after every attempt. A fast model keeps you practising.'),
      modelSelect('plan_model', 'Model for planning and questions', 'Used for “Suggested next” and “Ask the coach”.'),
      h('label', { class: 'field' }, h('span', null, 'Effort'),
        h('select', { name: 'effort', value: s.effort || '' }, efforts.map(e => h('option', { value: e.id }, e.label))))),
    section('Practice',
      check('record', 'Record each attempt', 'Uses Mixxx recording, so you can listen back.'),
      check('live_display', 'Live display', 'BPM, beat counter and phase meter while you play.'),
      h('label', { class: 'field latency' }, h('span', null, 'Controller latency (ms)'),
        h('input', { type: 'number', name: 'latency_ms', step: 'any', value: String(s.latency_ms ?? 0) }),
        h('small', { class: 'muted' }, 'From a tap-along calibration. Leave at 0 if unmeasured.'))),
    section('Mixxx',
      h('label', { class: 'field' }, h('span', null, 'Mixxx profile folder'),
        h('input', { type: 'text', name: 'mixxx_profile', value: s.mixxx_profile || '', spellcheck: 'false' }),
        h('small', { class: 'muted' }, 'The settings folder that contains mixxx.cfg.')),
      h('div', { class: 'install' }, installBtn,
        h('span', { class: 'muted small' }, 'Quit Mixxx first. Your mixxx.cfg is backed up.'))),
    h('div', { class: 'savebar' }, state, save));
    saved = JSON.stringify(read());
    formBox.replaceChildren(form);
  }

  const mark = ok => h('span', { class: 'mark', role: 'img', 'aria-label': ok ? 'Passed' : 'Needs attention' }, ok ? '✓' : '!');
  const checkRow = c => h('li', { class: c.ok ? 'ok' : 'warn' }, mark(c.ok),
    h('div', null, h('b', null, CHECKS[c.check] || humanise(c.check)),
      h('div', { class: 'muted small' }, c.detail),
      !c.ok && c.help ? h('div', { class: 'help' }, c.help) : null));

  async function loadDoctor() {
    summary.textContent = '';
    delete summary.dataset.state;
    checks.replaceChildren(h('li', null, h('i', { class: 'spinner' }), 'Checking…'));
    try {
      const list = await api('/api/doctor');
      const bad = list.filter(c => !c.ok), good = list.filter(c => c.ok);
      summary.textContent = bad.length ? `${bad.length} to fix` : 'All clear';
      summary.dataset.state = bad.length ? 'warn' : 'ok';
      fill(checks, bad.map(checkRow),
        good.length ? h('li', { class: 'passed-group' }, h('details', { open: bad.length ? null : true },
          h('summary', null, `${good.length} check${good.length === 1 ? '' : 's'} passed`),
          h('ul', { class: 'doctor' }, good.map(checkRow)))) : null);
    } catch (e) {
      checks.replaceChildren(h('li', { class: 'warn' }, mark(false), h('div', null, e.message)));
    }
  }

  return {
    async show() {
      await loadSettings();
      if (store.settings) { renderForm(); renderClaude(); }
      loadDoctor();
    },
  };
}
