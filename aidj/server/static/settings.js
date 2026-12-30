import { h, fill, api, toast, fail, store, on } from './util.js';

export function initSettings(root) {
  const form = h('div', { class: 'stack' });
  const doctor = h('div', { class: 'panel' });
  root.append(h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Settings'),
    h('p', null, 'Claude runs through your Claude Code login (headless, no API key, nothing local). Mixxx and its settings folder are set here.'))), form, doctor);

  const field = (label, el, hint) => h('label', { class: 'field' }, h('span', null, label), el, hint ? h('small', { class: 'muted' }, hint) : null);

  async function load() {
    try {
      const s = await api('/api/settings');
      store.settings = s;
      const model = h('select', null, ...s.models.map(m => h('option', { value: m.id, selected: m.id === s.model }, `${m.label} (${m.id})`)));
      if (!s.models.some(m => m.id === s.model)) model.append(h('option', { value: s.model, selected: true }, s.model));
      const effort = h('select', null, ...s.efforts.map(e => h('option', { value: e, selected: e === s.effort }, e || 'CLI default')));
      const timeout = h('input', { type: 'number', min: 1, max: 45, step: 1, value: s.timeout_s });
      const binary = h('input', { type: 'text', value: s.mixxx_binary, placeholder: s.mixxx_binary_effective });
      const path = h('input', { type: 'text', value: s.settings_path, placeholder: '/path/to/mixxx-profile (no default)' });
      const repeats = h('input', { type: 'checkbox', checked: s.allow_repeats });
      const save = async () => {
        try {
          const r = await api('/api/settings', { model: model.value, effort: effort.value, timeout_s: +timeout.value,
            mixxx_binary: binary.value, settings_path: path.value, allow_repeats: repeats.checked });
          store.settings = r; toast('Settings saved');
        } catch (e) { fail(e); }
      };
      const install = async () => {
        if (s.mixxx_running) { toast('Mixxx is running: quit it first (it rewrites mixxx.cfg on exit).', 'error'); return; }
        if (!confirm(`Install the AIDJ mapping into ${path.value}? mixxx.cfg is backed up first.`)) return;
        try {
          await save();
          const r = await api('/api/install-mapping', { settings_path: path.value });
          toast(`Mapping installed. Backup: ${r.backup}`);
          load();
        } catch (e) { fail(e); }
      };
      fill(form,
        h('div', { class: 'panel' }, h('h2', null, 'Claude (brief → skeleton, request → filter, re-rank)'),
          h('div', { class: 'grid3' }, field('Model', model), field('Effort', effort), field('Timeout (s, max 45)', timeout)),
          h('p', { class: 'muted small' }, 'Every call runs off the timing path with a deadline; on timeout or an answer that is not grounded in your library the DJ falls back to its rule-based logic and logs it.')),
        h('div', { class: 'panel' }, h('h2', null, 'Mixxx'),
          field('Mixxx binary', binary, `Default: ${s.mixxx_binary_effective}`),
          field('Mixxx settings folder (--settings-path)', path, 'Required. Use a copy of your profile: the patched Mixxx upgrades the database of whichever profile it opens.'),
          h('label', { class: 'check' }, repeats, h('span', null, 'Allow repeats when planning (small library)')),
          h('div', { class: 'row wrap' }, h('button', { class: 'btn primary', onclick: save }, 'Save'),
            h('button', { class: 'btn', onclick: install, disabled: !!s.mixxx_running, title: s.mixxx_running ? 'Mixxx is running' : '' }, 'Install AIDJ mapping'),
            s.mixxx_running ? h('span', { class: 'badge unverified' }, 'Mixxx is running: quit it to install') : null)));
    } catch (e) { fail(e); }
    checks();
  }

  async function checks() {
    fill(doctor, h('h2', null, 'Doctor'), h('div', { class: 'muted' }, h('span', { class: 'spinner' }), ' checking…'));
    try {
      const r = await api('/api/doctor');
      fill(doctor, h('div', { class: 'panel-head' }, h('h2', null, 'Doctor'), h('button', { class: 'btn small', onclick: checks }, 'Re-check')),
        ...r.checks.map(c => h('div', { class: 'check-row' },
          h('span', { class: `verdict ${c.ok === true ? 'ok' : c.ok === false ? 'bad' : 'na'}` }, c.ok === true ? 'ok' : c.ok === false ? 'fix' : 'info'),
          h('b', null, c.name), h('span', { class: 'muted small' }, c.detail))));
    } catch (e) { fill(doctor); fail(e); }
  }
  on('route', r => { if (r === 'settings') load(); });
  load();
}
