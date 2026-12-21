// The Assistant page: how the island, voice and AI are set up, and what the assistant keeps (routines, timers,
// recent commands).
import { api, button, confirmBox, dialog, fill, guarded, h, iconButton, selectRow, switchRow, tabs, textRow, toast } from './ui.js';

const HOTKEYS = [['ctrl+space', 'Ctrl + Space'], ['ctrl+alt+space', 'Ctrl + Alt + Space'], ['win+alt+d', 'Win + Alt + D'], ['alt+space', 'Alt + Space']];
const SPEAK = [['voice', 'When I asked by voice'], ['always', 'Always'], ['off', 'Never']];
const MODELS = [['base.en', 'Fast (base, 140 MB)'], ['small.en', 'Recommended (small, 480 MB)'], ['medium.en', 'More accurate, slower (medium, 1.5 GB)'],
  ['large-v3-turbo', 'Best for Indian languages (large, 1.6 GB, needs an NVIDIA graphics card)']];
const LANGS = [['indian', 'English and Indian languages (it works out which)'], ['en', 'English only'], ['hi', 'Hindi'], ['gu', 'Gujarati'],
  ['mr', 'Marathi'], ['bn', 'Bengali'], ['ta', 'Tamil'], ['te', 'Telugu'], ['kn', 'Kannada'], ['ml', 'Malayalam'], ['pa', 'Punjabi'],
  ['ur', 'Urdu'], ['ne', 'Nepali'], ['as', 'Assamese'], ['sd', 'Sindhi']];
const PRESETS = [['groq', 'Groq (free tier, recommended)'], ['gemini', 'Google Gemini'], ['openrouter', 'OpenRouter'], ['openai', 'OpenAI'], ['custom', 'Other (OpenAI-compatible)']];
const KEY_PAGES = { groq: 'console.groq.com/keys', gemini: 'aistudio.google.com/apikey', openrouter: 'openrouter.ai/keys', openai: 'platform.openai.com/api-keys' };
const ago = (s) => {
  const m = Math.round((Date.now() / 1000 - s) / 60);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : new Date(s * 1000).toLocaleDateString();
};
const left = (s) => (s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`);

export const assistantPage = {
  async open(main) {
    this.main = main;
    this.key = '';
    this.body = h('div');
    main.replaceChildren(h('div.sheet', {}, h('h1', {}, 'Assistant'), this.body));
    await this.update(true);
  },

  async update(force = false) {
    force = force === true;                 // the window's heartbeat passes its state object
    let st;
    try { st = await api('GET', 'assistant'); } catch (e) { fill(this.body, h('p.status', {}, e.message)); return; }
    // Redraw only when something changed, and never while you're typing in a field.
    const key = JSON.stringify([st.ai, st.vision, st.voice, st.timers.map((t) => t.id), st.routines, st.history[0], st.island, st.settings]);
    if (!force && (key === this.key || this.body.contains(document.activeElement) && document.activeElement.matches('input, select, textarea'))) {
      this.tick(st);
      return;
    }
    this.key = key;
    this.st = st;
    fill(this.body, this.status(st), this.tryBox(), this.islandSection(st), this.screenSection(st), this.aiSection(st), this.routinesSection(st),
      this.timersSection(st), this.historySection(st));
  },

  tick(st) {
    this.body.querySelectorAll('[data-timer]').forEach((el) => {
      const t = st.timers.find((x) => x.id === el.dataset.timer);
      if (t) el.textContent = left(t.left);
    });
  },

  save: async function save(values, note = 'Saved.') {
    try {
      await api('PUT', 'assistant/settings', values);
      toast(note);
    } catch (e) { toast(e.message, 'error'); }
    await this.update(true);
  },

  // ---- three tiles: the island, voice, the AI ----
  status(st) {
    const s = st.settings;
    const hot = (HOTKEYS.find((x) => x[0] === s.hotkey) || [0, s.hotkey])[1];
    const v = st.voice;
    const voiceText = v.state === 'ready' ? `Ready · ${v.model}${v.device === 'cuda' ? ' on the GPU' : ''}`
      : v.state === 'loading' ? 'Getting ready… (first time: downloading the speech model)'
        : v.state === 'missing' ? 'Not installed in this build' : v.state === 'off' ? 'Off' : (v.error || 'Not available').slice(0, 90);
    const ai = st.ai.ok ? `${st.ai.model}${st.ai.where && st.ai.where !== 'this PC' ? ` · ${st.ai.where}` : ' · on this PC'}` : (st.ai.error || 'Not set up').slice(0, 120);
    const tile = (on, title, text, sub) => h(`div.as-tile${on ? '.on' : ''}`, {},
      h('span.as-dot'), h('b', {}, title), h('span', {}, text), sub && h('small', {}, sub));
    return h('div.as-tiles', {},
      tile(s.island && st.island, 'Island', s.island ? (st.island ? `Tap ${hot} to type, hold to talk` : (st.platform === 'win32' ? 'Starting…' : 'Windows only')) : 'Off'),
      tile(v.state === 'ready', 'Voice', voiceText, s.wake_word ? 'Listening for \u201CHey DeskMat\u201D or \u201CHey buddy\u201D' : null),
      tile(st.ai.ok, 'AI', ai, st.ai.ok ? null : 'Built-in commands still work'));
  },

  tryBox() {
    const out = h('p.hint');
    const input = h('input', { type: 'text', placeholder: 'Try a command: volume 30, remind me in 5 minutes to stretch…', 'aria-label': 'Try a command' });
    return h('section', {}, h('form.as-try', { onsubmit: guarded(async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (!text) return;
      out.textContent = 'Working on it…';
      const r = await api('POST', 'ask', { text });
      out.textContent = r.say || (r.ok ? 'Done.' : 'That didn\u2019t work.');
      input.value = '';
      setTimeout(() => this.update(true), 400);
    }) }, input, h('button.primary', { type: 'submit' }, 'Run')), out);
  },

  islandSection(st) {
    const s = st.settings;
    return h('section', {}, h('h2', {}, 'Island and voice'),
      switchRow('Show the island', s.island, (v) => this.save({ island: v }), { hint: 'A small capsule at the top of the screen. It only appears when you use it.' }),
      selectRow('Shortcut', s.hotkey, HOTKEYS, (v) => this.save({ hotkey: v }), { hint: 'Tap it to type, hold it to talk. Ctrl + Space is also VS Code\u2019s \u201Cshow suggestions\u201D: pick another if you need that.' }),
      switchRow('Hold the shortcut to talk', s.hold_to_talk, (v) => this.save({ hold_to_talk: v })),
      switchRow('\u201CHey DeskMat\u201D / \u201CHey buddy\u201D', s.wake_word, (v) => this.save({ wake_word: v }, v ? 'Listening for \u201CHey DeskMat\u201D and \u201CHey buddy\u201D.' : 'Stopped listening.'),
        { hint: 'Listens all the time, on this PC only; nothing is sent anywhere or kept (unless you turn on \u201CKeep recordings\u201D below). Uses a little CPU while people talk nearby.' }),
      selectRow('Languages you speak', s.language, LANGS, (v) => this.save({ language: v }, 'Saved. Answers stay in English.'),
        { hint: 'Hindi, Gujarati, Hinglish and the rest are understood and done in English. Other languages use the multilingual speech model (downloads once).' }),
      selectRow('Speech recognition', s.voice_model, MODELS, (v) => this.save({ voice_model: v }, 'Saved. The new model downloads the first time it\u2019s used.')),
      textRow('Names it should know', s.words, (v) => { clearTimeout(this._wordsT); this._wordsT = setTimeout(() => this.save({ words: v }, 'Saved. Used from the next thing you say.'), 1200); },
        { hint: 'People, shows and places you say often, separated by commas (Taarak Mehta, Arijit Singh, Pune). Your own name is added by itself.' }),
      switchRow('Keep recordings of what you say', s.keep_recordings, (v) => this.save({ keep_recordings: v }),
        { hint: 'Only what you say to DeskMat (after \u201CHey DeskMat\u201D or the shortcut), the last 150, in %APPDATA%\\DeskMat\\logs\\voice. For checking mistakes; off by default.' }),
      switchRow('Glow round the screen while listening', s.glow, (v) => this.save({ glow: v })),
      switchRow('Sounds', s.sounds, (v) => this.save({ sounds: v }), { hint: 'A soft chime when it starts and stops listening.' }),
      switchRow('May read the screen when asked', s.screen_text, (v) => this.save({ screen_text: v }),
        { hint: '\u201CSummarise this\u201D, \u201Cwhat does this say\u201D: reads the window in front with Windows\u2019 own text recognition, only when you ask.' }),
      selectRow('Spoken answers', s.speak, SPEAK, (v) => this.save({ speak: v })));
  },

  // ---- doing things in apps: the screen agent and the vision model it looks with ----
  screenSection(st) {
    const s = st.settings, v = st.vision || {};
    const installed = v.installed || [];
    const parts = [h('h2', {}, 'Doing things for you'),
      h('p.hint', {}, 'Ask for a task in the app in front (\u201Creply ok to this chat\u201D, \u201Cturn on dark mode in this app\u201D). DeskMat looks at the window, '
        + 'numbers every button and line of text, and works step by step, checking each step. It asks before anything that sends, buys, deletes or posts. '
        + 'Say \u201Cstop\u201D or press Esc twice to stop it.'),
      switchRow('Do things for me in apps', s.agent, (v2) => this.save({ agent: v2 })),
      switchRow('Do them by looking at the screen', s.vision, (v2) => this.save({ vision: v2 }),
        { hint: 'With a vision model. Without one, DeskMat uses only the names Windows gives buttons and fields, which misses icons and many web pages.' })];
    if (v.ok) {
      parts.push(h('p.as-ok', {}, `Looking with ${v.model}${v.where && v.where !== 'this PC' ? ` \u00B7 ${v.where}` : ' \u00B7 on this PC'}`));
      if (installed.length > 1 || s.vision_model) {
        const opts = [['', 'Best installed (automatic)'], ...installed.map((m) => [m, m])];
        parts.push(selectRow('Vision model', s.vision_model || '', opts, (m) => this.save({ vision_model: m })));
      }
    } else if (v.ollama === false) {
      parts.push(h('p.as-warn', {}, 'Ollama isn\u2019t running. Install it from ollama.com (free), then come back here to add the vision model.'));
    }
    if (!v.ok && v.ollama !== false || v.ok && v.where === 'this PC') {
      parts.push(this.installBox(v, installed));
    }
    return h('section', {}, ...parts);
  },

  installBox(v, installed) {
    const choices = (v.choices || []).filter((c) => !installed.includes(c.model));
    if (!choices.length) return null;
    let pick = choices[0].model;
    const bar = h('i'), prog = h('div.as-prog', { hidden: true }, bar), note = h('span.hint');
    const go = button(v.ok ? 'Add' : 'Install', guarded(async () => {
      go.disabled = true; prog.hidden = false; note.textContent = 'Starting\u2026';
      const r = await fetch('/api/assistant/pull', { method: 'POST', body: JSON.stringify({ model: pick }),
        headers: { 'X-DeskMat-Key': sessionStorage.getItem('key') ?? '' } });
      if (!r.ok || !r.body) { note.textContent = `Couldn\u2019t start (${r.status}).`; go.disabled = false; return; }
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = '', failed = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, i); buf = buf.slice(i + 1);
          let p; try { p = JSON.parse(line); } catch { continue; }
          if (p.status === 'error') failed = p.error;
          else if (p.total && p.completed) {
            const pct = Math.round(p.completed / p.total * 100);
            bar.style.width = `${pct}%`;
            note.textContent = `Downloading ${pick}\u2026 ${pct}% (${(p.completed / 1e9).toFixed(2)} of ${(p.total / 1e9).toFixed(2)} GB)`;
          } else if (p.status && p.status !== 'done') note.textContent = p.status.charAt(0).toUpperCase() + p.status.slice(1) + '\u2026';
        }
      }
      if (failed) { note.textContent = failed; go.disabled = false; toast(failed, 'error'); return; }
      bar.style.width = '100%';
      toast(`${pick} is ready. Ask for a task in any app.`);
      await this.update(true);
    }), 'primary');
    return h('div.as-install', {},
      h('b', {}, v.ok ? 'Add a bigger vision model' : 'Add the vision model (free, runs on this PC)'),
      selectRow('Model', pick, choices.map((c) => [c.model, c.label]), (m) => { pick = m; }),
      h('div.as-install-row', {}, go, note), prog);
  },

  aiSection(st) {
    const s = st.settings;
    const box = h('div');
    const draw = (mode) => {
      const form = { preset: s.cloud.preset || 'groq', base_url: s.cloud.base_url || '', model: s.cloud.model || '' };
      const keyInput = h('input', { type: 'password', placeholder: s.has_key ? 'A key is saved (type to replace it)' : 'Paste your key', autocomplete: 'off', 'aria-label': 'API key' });
      fill(box, mode === 'local'
        ? [h('p.hint', {}, 'Free and offline: the AI runs on this PC with Ollama. Install it from ollama.com, then in a terminal: ', h('code', {}, 'ollama pull qwen2.5:1.5b'), '. DeskMat uses the best model you have.'),
          textRow('Model', s.local_model, (v) => { s.local_model = v.trim(); }, { placeholder: 'Automatic', hint: 'Leave empty to pick automatically.' }),
          button('Save', guarded(() => this.save({ ai: 'local', local_model: s.local_model })), 'primary')]
        : [h('p.hint', {}, 'Smarter answers from a cloud AI, with your own key. The key is encrypted for your Windows account and only sent to the service you choose. If the service fails, the AI on this PC takes over.'),
          selectRow('Service', form.preset, PRESETS, (v) => { form.preset = v; drawKeyHint(); }),
          textRow('Model', form.model, (v) => { form.model = v.trim(); }, { placeholder: 'The service\u2019s default', hint: 'Leave empty for a good default.' }),
          textRow('Address', form.base_url, (v) => { form.base_url = v.trim(); }, { placeholder: 'Only for \u201COther\u201D', hint: 'An OpenAI-compatible address ending in /v1.' }),
          h('div.row', {}, h('label', {}, 'Key'), keyInput, h('p.hint.keyhint', {})),
          h('div.inline', {},
            button('Save', guarded(async () => {
              if (keyInput.value.trim()) await api('PUT', 'assistant/key', { key: keyInput.value.trim() });
              await this.save({ ai: 'cloud', cloud: { preset: form.preset === 'custom' ? '' : form.preset, base_url: form.base_url, model: form.model } });
            }), 'primary'),
            s.has_key && button('Forget the key', guarded(async () => {
              if (!(await confirmBox('Forget the key?', 'It\u2019s deleted from this PC. The AI on this PC is used instead.', 'Forget', true))) return;
              await api('PUT', 'assistant/key', { key: '' });
              await this.save({ ai: 'local' }, 'Key deleted.');
            }), 'quiet'))]);
      const drawKeyHint = () => {
        const where = KEY_PAGES[form.preset];
        const el = box.querySelector('.keyhint');
        if (el) el.textContent = where ? `Get one at ${where}.` : '';
      };
      drawKeyHint();
    };
    const seg = tabs([['local', 'On this PC (free)'], ['cloud', 'My own key']], s.ai, (v) => {
      seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.k === `seg-${v}`)));
      draw(v);
    }, 'Which AI');
    draw(s.ai);
    return h('section', {}, h('h2', {}, 'AI'), h('p.hint', {}, 'Everyday commands never need the AI. It handles the rest, like \u201Cit\u2019s too bright and I can barely hear\u201D.'), seg, box);
  },

  routinesSection(st) {
    const edit = (r) => guarded(async () => {
      const v = await dialog(r ? `Change \u201C${r.name}\u201D` : 'New routine', (close) => {
        const name = h('input', { type: 'text', value: r?.name ?? '', placeholder: 'goodnight', maxlength: 40, required: true, autofocus: true });
        const cmd = h('textarea', { rows: 3, placeholder: 'turn everything down and lock the pc', maxlength: 400, required: true }, r?.command ?? '');
        return [h('form', { onsubmit: (e) => { e.preventDefault(); close({ name: name.value.trim(), command: cmd.value.trim() }); } },
          h('label', {}, 'Say'), name, h('label', {}, 'and DeskMat does'), cmd),
        h('div.actions', {}, button('Cancel', () => close()), button('Save', () => close({ name: name.value.trim(), command: cmd.value.trim() }), 'primary'))];
      });
      if (!v || !v.name || !v.command) return;
      await api('PUT', 'assistant/routines', { ...v, old: r?.name });
      toast(`Say \u201C${v.name}\u201D to run it.`);
      await this.update(true);
    });
    return h('section', {}, h('h2', {}, 'Routines'),
      h('p.hint', {}, 'One word for several commands. You can also say \u201Ccreate a routine called goodnight that turns everything down and locks the PC\u201D.'),
      st.routines.length ? h('ul.cards', {}, st.routines.map((r) => h('li.card.line', {},
        h('b', {}, r.name), h('span.grow.dim', {}, r.command),
        button('Run', guarded(async () => { const o = await api('POST', 'ask', { text: r.name }); toast(o.say || 'Done.'); }), 'quiet'),
        iconButton('edit', `Change ${r.name}`, edit(r)),
        iconButton('delete', `Delete ${r.name}`, guarded(async () => { await api('DELETE', `assistant/routines/${encodeURIComponent(r.name)}`); await this.update(true); })))))
        : null,
      button('New routine', edit(null)));
  },

  timersSection(st) {
    if (!st.timers.length) return null;
    return h('section', {}, h('h2', {}, 'Timers'),
      h('ul.cards', {}, st.timers.map((t) => h('li.card.line', {}, h('b.grow', {}, t.label), h('code', { 'data-timer': t.id }, left(t.left)),
        button('Cancel', guarded(async () => { await api('POST', 'assistant/timers/cancel', { id: t.id }); await this.update(true); }), 'quiet')))));
  },

  historySection(st) {
    const from = { voice: 'voice', wake: 'Hey DeskMat', island: 'island', phone: 'phone', window: 'this window' };
    return h('section', {}, h('h2', {}, 'Recent commands'),
      st.history.length ? h('table.history', {},
        h('thead', {}, h('tr', {}, ['When', 'From', 'You said', 'DeskMat', ''].map((x) => h('th', {}, x)))),
        h('tbody', {}, st.history.map((i) => h('tr', {},
          h('td', { title: new Date(i.t * 1000).toLocaleString() }, ago(i.t)), h('td', {}, from[i.from] || i.from || ''),
          h('td', {}, i.text), h(`td${i.ok ? '' : '.bad'}`, {}, i.say, i.by === 'ai' && h('span.tag', {}, 'AI')),
          h('td', {}, button('Again', guarded(async () => { const o = await api('POST', 'ask', { text: i.text }); toast(o.say || 'Done.'); await this.update(true); }), 'quiet'))))))
        : h('p.hint', {}, 'Nothing yet. Press Ctrl + Space and try \u201Cvolume 30\u201D.'));
  },
};
