// Forms for every action type. Built-in types are described here in the same shape the PC's
// plugins use for theirs (deskmat/plugin.py), so one renderer draws them all.
import { api, areaRow, button, dialog, guarded, h, iconButton, numberRow, row, selectRow, sliderRow, switchRow, textRow, toast } from './ui.js';

const VOL_STEP = (a) => a.op === 'up' || a.op === 'down';
const F = (key, label, kind, extra = {}) => ({ key, label, kind, ...extra });

/** optional: an empty value removes the key. when: shown (and kept) only while true. */
const BUILTIN = {
  open_url: { label: 'Website or link', fields: [
    F('url', 'Address', 'text', { default: 'https://', hint: 'Also ms-settings:sound, spotify:, mailto:…' })] },
  open_path: { label: 'File or folder', fields: [
    F('path', 'Path', 'path', { default: '%USERPROFILE%\\Documents', hint: 'Shift + right-click a file in Explorer and choose “Copy as path”, then paste it here.' })] },
  launch: { label: 'Launch app', fields: [
    F('path', 'Program', 'path', { default: 'notepad.exe', hint: 'A name like notepad.exe or chrome, or the full path of an .exe or shortcut.' }),
    F('args', 'Arguments, one per line', 'lines', { optional: true }),
    F('cwd', 'Start in folder', 'path', { optional: true })] },
  media: { label: 'Media', fields: [
    F('op', 'Do', 'choice', { default: 'play_pause', options: [['play_pause', 'Play / pause'], ['next', 'Next'], ['prev', 'Previous'], ['stop', 'Stop']] })] },
  volume: { label: 'Volume and microphone', fields: [
    F('op', 'Do', 'choice', { default: 'up', options: [['up', 'Volume up'], ['down', 'Volume down'], ['set', 'Set volume to…'],
      ['toggle_mute', 'Mute / unmute'], ['mute', 'Mute'], ['unmute', 'Unmute'], ['mic_toggle_mute', 'Microphone on / off'],
      ['mic_mute', 'Mute microphone'], ['mic_unmute', 'Unmute microphone']] }),
    F('step', 'Step', 'slider', { default: 5, min: 1, max: 25, unit: '%', when: VOL_STEP }),
    F('value', 'Volume', 'slider', { default: 50, min: 0, max: 100, unit: '%', when: (a) => a.op === 'set' })] },
  hotkey: { label: 'Keyboard shortcut', fields: [F('keys', 'Keys', 'keys', { default: ['ctrl', 'c'] }),
    F('hold', 'Hold the keys for', 'slider', { optional: true, default: 0, min: 0, max: 1000, step: 10, unit: ' ms', hint: 'Some games and remote desktops need a longer press.' }),
    F('scancode', 'Send as hardware keys (for games)', 'switch', { optional: true, default: false, hint: 'Games that ignore DeskMat’s keys usually notice these.' })] },
  text: { label: 'Type text', fields: [
    F('text', 'Text', 'multiline', { default: '', hint: 'Typed into the app in front. New lines press Enter.' }),
    F('enter', 'Press Enter afterwards', 'switch', { default: false })] },
  multi: { label: 'Several actions in a row', custom: 'multi', template: () => ({ steps: [{ type: 'hotkey', keys: ['ctrl', 'c'] }] }) },
  toggle: { label: 'On / off toggle', custom: 'toggle', template: () => ({ sense: 'mute' }) },
  window: { label: 'Window', fields: [
    F('op', 'Do', 'choice', { default: 'focus', options: [['focus', 'Bring to front'], ['minimize', 'Minimize'], ['maximize', 'Maximize'],
      ['toggle_maximize', 'Maximize / restore'], ['restore', 'Restore'], ['close', 'Close']] }),
    F('app', 'App', 'text', { optional: true, hint: 'Such as spotify.exe (Task Manager > Details shows the names). Empty = the window in front.' }),
    F('launch', 'If it isn’t running, start', 'path', { optional: true, when: (a) => a.op === 'focus' })] },
  script: { label: 'Script', fields: [
    F('shell', 'Run', 'choice', { default: 'powershell', options: [['powershell', 'PowerShell code'], ['cmd', 'Command Prompt commands'],
      ['python', 'Python code'], ['file', 'A script file']] }),
    F('code', 'Code', 'code', { default: '', when: (a) => a.path === undefined }),
    F('path', 'Script file', 'path', { default: '', hint: '.ps1, .bat, .cmd or .py', when: (a) => a.path !== undefined }),
    F('cwd', 'Run in folder', 'path', { optional: true }),
    F('wait', 'Wait for it to finish', 'switch', { default: false, hint: 'Then a failure shows on the phone, with the script’s output.' }),
    F('timeout', 'Give up after', 'slider', { default: 30, min: 1, max: 120, unit: ' s', when: (a) => a.wait })] },
  system: { label: 'Power and lock', fields: [
    F('op', 'Do', 'choice', { default: 'lock', options: [['lock', 'Lock'], ['display_off', 'Turn the screen off'], ['sleep', 'Sleep'],
      ['hibernate', 'Hibernate'], ['logoff', 'Sign out'], ['restart', 'Restart'], ['shutdown', 'Shut down'], ['cancel_shutdown', 'Cancel a shutdown']] }),
    F('delay', 'After', 'slider', { default: 0, min: 0, max: 300, step: 5, unit: ' s', when: (a) => a.op === 'restart' || a.op === 'shutdown' })] },
  folder: { label: 'Open a folder page', fields: [F('page', 'Page', 'page')] },
  back: { label: 'Close the folder page', fields: [] },
  profile: { label: 'Switch profile', fields: [F('profile', 'Profile', 'profile')] },
  mouse: { label: 'Mouse', fields: [
    F('op', 'Do', 'choice', { default: 'click', options: [['click', 'Click'], ['double_click', 'Double-click'], ['right_click', 'Right-click'],
      ['middle_click', 'Middle click'], ['move', 'Move to'], ['move_by', 'Move by'], ['scroll', 'Scroll up / down'], ['hscroll', 'Scroll left / right'],
      ['down', 'Hold the button down'], ['up', 'Let the button go']] }),
    F('x', 'X (pixels from the left)', 'number', { optional: true, min: -100000, max: 100000, when: (a) => !['scroll', 'hscroll'].includes(a.op),
      hint: 'Leave X and Y empty to click where the pointer is. For “Move by”, how far to move.' }),
    F('y', 'Y (pixels from the top)', 'number', { optional: true, min: -100000, max: 100000, when: (a) => !['scroll', 'hscroll'].includes(a.op) }),
    F('amount', 'Notches', 'slider', { default: 3, min: -20, max: 20, unit: '', when: (a) => ['scroll', 'hscroll'].includes(a.op), hint: 'Minus scrolls down or left.' }),
    F('button', 'Button', 'choice', { default: 'left', options: [['left', 'Left'], ['right', 'Right'], ['middle', 'Middle']], when: (a) => ['click', 'double_click', 'down', 'up'].includes(a.op) })] },
  clipboard: { label: 'Clipboard', fields: [
    F('op', 'Do', 'choice', { default: 'from_phone', options: [['from_phone', 'Send the phone’s clipboard to the PC'], ['to_phone', 'Copy the PC’s clipboard to the phone'],
      ['set', 'Put this text on the PC’s clipboard'], ['paste', 'Paste this text on the PC']] }),
    F('text', 'Text', 'multiline', { default: '', when: (a) => a.op === 'set' || a.op === 'paste' })] },
  audio_device: { label: 'Speakers or microphone', fields: [
    F('kind', 'Which', 'choice', { default: 'output', options: [['output', 'Speakers / headphones'], ['input', 'Microphone']] }),
    F('device', 'Switch to', 'device', { default: '' })] },
  app_volume: { label: 'One app’s volume', fields: [
    F('app', 'App', 'text', { default: 'spotify.exe', hint: 'Its exe name, as in Task Manager > Details. It must be playing sound.' }),
    F('op', 'Do', 'choice', { default: 'up', options: [['up', 'Up'], ['down', 'Down'], ['set', 'Set to…'], ['toggle_mute', 'Mute / unmute'], ['mute', 'Mute'], ['unmute', 'Unmute']] }),
    F('step', 'Step', 'slider', { default: 5, min: 1, max: 25, unit: '%', when: VOL_STEP }),
    F('value', 'Volume', 'slider', { default: 50, min: 0, max: 100, unit: '%', when: (a) => a.op === 'set' })] },
  brightness: { label: 'Screen brightness', hint: 'Works for laptop screens, and monitors with DDC/CI switched on in their own menu.', fields: [
    F('op', 'Do', 'choice', { default: 'up', options: [['up', 'Brighter'], ['down', 'Darker'], ['set', 'Set to…']] }),
    F('step', 'Step', 'slider', { default: 10, min: 1, max: 50, unit: '%', when: (a) => a.op !== 'set' }),
    F('value', 'Brightness', 'slider', { default: 70, min: 0, max: 100, unit: '%', when: (a) => a.op === 'set' })] },
  kbd_light: { label: 'Keyboard light', hint: "The laptop keyboard's backlight, 0 (off) to 3. Works on ASUS laptops, where Fn+F2 and Fn+F3 never reach Windows.", fields: [
    F('op', 'Do', 'choice', { default: 'up', options: [['up', 'Brighter'], ['down', 'Dimmer'], ['cycle', 'Next level'], ['off', 'Off'], ['set', 'Set to…']] }),
    F('value', 'Level', 'slider', { default: 2, min: 0, max: 3, when: (a) => a.op === 'set' })] },
  set_var: { label: 'Set a variable', hint: 'Show a variable on any button by writing {name} in its label. “If” actions can test it.', fields: [
    F('name', 'Name', 'text', { default: 'count', hint: 'Letters, digits and _' }),
    F('op', 'Do', 'choice', { default: 'set', options: [['set', 'Set to'], ['add', 'Add a number'], ['toggle', 'Switch between on and off'], ['delete', 'Forget it']] }),
    F('value', 'Value', 'text', { default: '', when: (a) => a.op === 'set' }),
    F('value', 'Add', 'number', { default: 1, min: -1e9, max: 1e9, when: (a) => a.op === 'add' })] },
  if: { label: 'If … then … else', custom: 'if', template: () => ({ if: { var: 'count', is: '>', value: 0 }, then: { type: 'media', op: 'play_pause' } }) },
  stop_all: { label: 'Stop everything that runs', fields: [], hint: 'Stops macros, waits and scripts started by any button.' },
  timer: { label: 'Timer (on the phone)', hint: 'A tap starts or pauses it, a long press resets it. The phone shows the time left.', fields: [
    F('seconds', 'Seconds', 'number', { default: 300, min: 1, max: 86400 }), F('vibrate', 'Vibrate when it ends', 'switch', { default: true })] },
  stopwatch: { label: 'Stopwatch (on the phone)', hint: 'A tap starts or pauses it, a long press resets it.', fields: [] },
  trackpad: { label: 'Trackpad and keyboard (on the phone)', hint: 'Opens a trackpad on the phone: move the pointer, click, scroll and type on this PC.', fields: [
    F('keyboard', 'Open with the keyboard up', 'switch', { default: false })] },
  phone_settings: { label: 'Phone Settings (on the phone)', hint: 'Opens the Settings app of DeskMat on the phone.', fields: [] },
  counter: { label: 'Counter (on the phone)', hint: 'Each tap adds the step, a long press resets it.', fields: [F('step', 'Add per tap', 'number', { default: 1, min: -1000, max: 1000 })] },
  delay: { label: 'Wait', nestedOnly: true, fields: [F('ms', 'Milliseconds', 'number', { default: 200, min: 0, max: 10000 })] },
};
const NOT_NESTED = new Set(['multi', 'toggle', 'folder', 'back', 'profile', 'stop_all', 'timer', 'stopwatch', 'counter', 'trackpad', 'phone_settings']);

// The PC's speakers and microphones, asked once per window.
const devices = {};
function deviceList(kind) {
  devices[kind] ??= api('GET', `audio-devices?kind=${kind}`).then((r) => r.devices ?? []).catch(() => []);
  return devices[kind];
}

const KEYS = { Control: 'ctrl', Shift: 'shift', Alt: 'alt', Meta: 'win', Escape: 'esc', ' ': 'space', ArrowUp: 'up', ArrowDown: 'down',
  ArrowLeft: 'left', ArrowRight: 'right', PageUp: 'pageup', PageDown: 'pagedown', PrintScreen: 'printscreen', Enter: 'enter',
  Tab: 'tab', Backspace: 'backspace', Delete: 'delete', Insert: 'insert', Home: 'home', End: 'end' };
const CODES = { Semicolon: ';', Equal: '=', Comma: ',', Minus: '-', Period: '.', Slash: '/', Backquote: '`', BracketLeft: '[',
  Backslash: '\\', BracketRight: ']', Quote: "'", NumpadAdd: 'add', NumpadSubtract: 'subtract', NumpadMultiply: 'multiply',
  NumpadDivide: 'divide', NumpadDecimal: 'decimal' };

/** DeskMat's name for a key event (by position for symbols, so shift+1 is "1", not "!"). */
export function keyName(e) {
  if (KEYS[e.key]) return KEYS[e.key];
  const m = /^(?:Key([A-Z])|Digit(\d)|(F\d+)|Numpad(\d))$/.exec(e.code);
  if (m) return m[4] ? `num${m[4]}` : (m[1] ?? m[2] ?? m[3]).toLowerCase();
  return CODES[e.code] ?? null;
}

const unquote = (s) => s.trim().replace(/^"(.*)"$/, '$1');     // Explorer's "Copy as path" adds quotes

export function keysField(f, value, set) {
  const parse = (s) => s.split('+').map((x) => x.trim().toLowerCase()).filter(Boolean);
  return row(f.label, (id) => {
    const input = h('input', { id, type: 'text', value: (value ?? []).join('+'), spellcheck: 'false', autocomplete: 'off',
      'data-k': f.key, oninput: () => set(parse(input.value)) });
    const rec = button('Record', () => {
      const held = [];
      const down = (e) => {
        e.preventDefault();
        e.stopPropagation();
        const mods = [[e.ctrlKey, 'ctrl'], [e.shiftKey, 'shift'], [e.altKey, 'alt'], [e.metaKey, 'win']];
        for (const name of [...mods.filter(([on]) => on).map(([, n]) => n), keyName(e)]) {
          if (name && !held.includes(name)) held.push(name);
        }
        rec.textContent = held.join(' + ') || 'Press the keys…';
      };
      const up = (e) => {
        e.preventDefault();
        if (!held.length) return;       // the Enter that started the recording
        input.value = held.join('+');
        set([...held]);
        stop();
      };
      const stop = () => {
        rec.textContent = 'Record';
        rec.classList.remove('rec');
        rec.removeEventListener('keydown', down);
        rec.removeEventListener('keyup', up);
        rec.removeEventListener('blur', stop);
      };
      rec.textContent = 'Press the keys…';
      rec.classList.add('rec');
      rec.addEventListener('keydown', down);
      rec.addEventListener('keyup', up);
      rec.addEventListener('blur', stop);
    });
    return h('div.with-button', {}, input, rec);
  }, f.hint ?? 'Such as ctrl+shift+esc, win+d or alt+f4. Type Windows-key shortcuts: Windows grabs them while recording.');
}

/** One form field. set(value, structural): structural = other fields may appear or disappear. */
function field(f, a, set, ctx) {
  const value = a[f.key] ?? f.default;
  const o = { hint: f.hint, k: f.key };
  const text = (s) => set(f.optional && !s.trim() ? undefined : s);
  switch (f.kind) {
    case 'choice': return selectRow(f.label, f.key === 'shell' && a.path !== undefined ? 'file' : value, f.options, (v) => set(v, true), o);
    case 'switch': return switchRow(f.label, value, (v) => set(v, true), o);
    case 'multiline': return areaRow(f.label, value, text, o);
    case 'code': return areaRow(f.label, value, text, { ...o, rows: 8, mono: true });
    case 'lines': return areaRow(f.label, (value ?? []).join('\n'), (s) => {
      const list = s.split('\n').filter((x) => x.trim());
      set(list.length ? list : undefined);
    }, { ...o, rows: 2 });
    case 'path': return textRow(f.label, value, (s) => text(unquote(s)), o);
    case 'number': return numberRow(f.label, value, (v) => set(v), { ...o, min: f.min, max: f.max, step: 'any' });
    case 'slider': return sliderRow(f.label, value, f.min, f.max, f.step ?? 1, (v) => `${v}${f.unit}`, (v) => set(v), o);
    case 'keys': return keysField(f, a[f.key], set);
    case 'page': return ctx.folders.length ? selectRow(f.label, value, ctx.folders, (v) => set(v), o)
      : h('p.hint', {}, 'There are no folder pages in this profile yet. Click an empty part of the deck, then switch on “Folder page” for a page.');
    case 'profile': return selectRow(f.label, value, ctx.profiles, (v) => set(v), o);
    case 'device': {
      const box = h('div');
      const draw = (list) => box.replaceChildren(selectRow(f.label, value ?? '',
        [['', 'The next one in the list'], ...list.map((d) => [d.name, d.name + (d.default ? ' (now)' : '')])],
        (v) => set(v), { ...o, hint: 'Each tap of “the next one” goes round all of them.' }));
      draw([]);
      deviceList(a.kind ?? 'output').then(draw);
      return box;
    }
    default: return textRow(f.label, value, text, o);
  }
}

function template(type, ctx) {
  const def = BUILTIN[type] ?? ctx.plugins.find((p) => p.type === type);
  const a = { type, ...(def.template?.() ?? {}) };
  for (const f of def.fields ?? []) {
    if (f.kind === 'page') a.page = ctx.folders[0]?.[0] ?? '';
    else if (f.kind === 'profile') a.profile = ctx.profiles[0]?.[0] ?? '';
    else if (f.default !== undefined && !f.optional && (!f.when || f.when(a))) a[f.key] = f.default;
  }
  return a;
}

/**
 * The editor for one action. onChange(action | null, structural).
 * ctx: { folders, profiles, plugins } as [id, name] lists and the plugin catalog.
 */
export function actionForm(action, onChange, ctx, nested = false) {
  let cur = action;
  const put = (next, structural = false) => { cur = next; onChange(cur, structural); };
  const set = (key, value, structural) => {
    const next = { ...cur };
    if (value === undefined) delete next[key]; else next[key] = value;
    put(next, structural);
  };
  const def = cur && (BUILTIN[cur.type] ?? ctx.plugins.find((p) => p.type === cur.type));
  const names = Object.entries(BUILTIN).filter(([t, d]) => (nested ? !NOT_NESTED.has(t) : !d.nestedOnly)).map(([t, d]) => [t, d.label]);
  const groups = Map.groupBy ? Map.groupBy(ctx.plugins, (p) => p.plugin)
    : ctx.plugins.reduce((m, p) => m.set(p.plugin, [...(m.get(p.plugin) ?? []), p]), new Map());
  const pick = h('select', { 'aria-label': 'Action', 'data-k': `type${nested ? '-n' : ''}`,
    onchange: (e) => put(e.target.value === '' ? null : template(e.target.value, ctx), true) },
  !nested && h('option', { value: '' }, 'Nothing'),
  names.map(([t, label]) => h('option', { value: t }, label)),
  [...groups].map(([plugin, list]) => h('optgroup', { label: plugin }, list.map((p) => h('option', { value: p.type }, p.label)))),
  cur && !def && h('option', { value: cur.type }, `${cur.type} (plugin is off or missing)`));
  pick.value = cur?.type ?? '';
  const parts = [pick];
  if (!cur) return h('div.form', {}, parts);
  if (!def) parts.push(h('p.hint', {}, 'This action comes from a plugin that is switched off or missing. See the Plugins page.'));
  else if (def.custom === 'multi') parts.push(multiForm(cur, put, ctx));
  else if (def.custom === 'toggle') parts.push(toggleForm(cur, put, ctx));
  else if (def.custom === 'if') parts.push(ifForm(cur, put, ctx));
  else {
    if (def.hint) parts.push(h('p.hint', {}, def.hint));
    for (const f of def.fields) {
      if (f.when && !f.when(cur)) continue;
      parts.push(field(f, cur, (v, structural) => {
        if (cur.type === 'script' && f.key === 'shell') {      // "file" isn't a shell: it means path instead of code
          const { shell, code, path, ...rest } = cur;
          put(v === 'file' ? { ...rest, path: path ?? '' } : { ...rest, shell: v, code: code ?? '' }, true);
          return;
        }
        set(f.key, v, structural);
        if (!structural) return;
        // A choice was made: drop values that no longer apply and fill in newly shown ones.
        const next = { ...cur };
        const shown = new Set(def.fields.filter((g) => !g.when || g.when(next)).map((g) => g.key));
        for (const g of def.fields) {
          if (!g.when) continue;
          if (!shown.has(g.key)) delete next[g.key];
          else if (g.when(next) && (next[g.key] === undefined || (g.kind === 'number' && typeof next[g.key] !== 'number'))
            && g.default !== undefined) next[g.key] = g.default;
        }
        put(next, true);
      }, ctx));
    }
  }
  return h('div.form', {}, parts);
}

function multiForm(action, put, ctx) {
  let cur = action;
  const steps = () => cur.steps ?? [];
  const update = (list, structural) => { cur = { ...cur, steps: list }; put(cur, structural); };
  const move = (i, d) => { const l = [...steps()]; const [s] = l.splice(i, 1); l.splice(i + d, 0, s); update(l, true); };
  return h('div', {},
    steps().map((s, i) => h('fieldset.step', {},
      h('legend', {}, `Step ${i + 1}`),
      h('div.step-tools', {},
        button('↑', () => move(i, -1), 'icon', { disabled: i === 0, title: 'Move up', 'aria-label': 'Move up' }),
        button('↓', () => move(i, 1), 'icon', { disabled: i === steps().length - 1, title: 'Move down', 'aria-label': 'Move down' }),
        iconButton('delete', 'Remove step', () => update(steps().filter((_, j) => j !== i), true), { disabled: steps().length === 1 })),
      actionForm(s, (a, structural) => update(steps().map((x, j) => (j === i ? a : x)), structural), ctx, true))),
    h('div.inline', {},
      button('Add step', () => update([...steps(), { type: 'hotkey', keys: [] }], true), '', { disabled: steps().length >= 50 }),
      button('Add wait', () => update([...steps(), { type: 'delay', ms: 200 }], true), '', { disabled: steps().length >= 50 }),
      button('Record keys…', guarded(async () => {
        const recorded = await recordMacro();
        if (recorded?.length) update([...steps(), ...recorded].slice(0, 50), true);
      }), '', { disabled: steps().length >= 50 })),
    switchRow('Stop at the first step that fails', cur.stopOnError !== false, (v) => {
      const { stopOnError, ...rest } = cur;
      cur = v ? rest : { ...rest, stopOnError: false };
      put(cur);
    }));
}

function toggleForm(action, put, ctx) {
  let cur = action;
  const branch = (key) => actionForm(cur[key] ?? { type: 'media', op: 'play_pause' }, (a, s) => { cur = { ...cur, [key]: a }; put(cur, s); }, ctx, true);
  const own = !cur.sense;
  return h('div', {},
    selectRow('Follows', cur.sense ?? '', [['mute', 'Whether the speakers are muted'], ['mic_mute', 'Whether the microphone is muted'], ['', 'Its own on / off state']],
      (v) => put(v ? { type: 'toggle', sense: v } : { type: 'toggle', on: { type: 'media', op: 'play_pause' }, off: { type: 'media', op: 'play_pause' } }, true),
      { k: 'sense', hint: own ? 'Each tap switches between the two actions below.' : 'The tile shows the PC’s real state, even when you mute with the keyboard.' }),
    own && h('fieldset.step', {}, h('legend', {}, 'When it is off, a tap does'), branch('on')),
    own && h('fieldset.step', {}, h('legend', {}, 'When it is on, a tap does'), branch('off')));
}

/** Records keys typed anywhere on the PC until Stop (at most 60 s), as macro steps. */
async function recordMacro() {
  await api('POST', 'record/start');
  let steps = null;
  await dialog('Recording keys', (close) => [
    h('p', {}, 'Switch to the program and type what the macro should type, shortcuts included. Pauses are recorded too.'),
    h('p.hint', {}, 'DeskMat reads keys only while this box is open, for at most 60 seconds. Mouse clicks are not recorded.'),
    h('div.actions', {}, button('Stop recording', guarded(async () => {
      steps = (await api('POST', 'record/stop')).steps;
      close();
    }), 'primary', { autofocus: true }))]);
  if (steps === null) await api('POST', 'record/stop').catch(() => {});
  if (steps && !steps.length) toast('No keys were recorded.');
  return steps;
}

const COND_OPS = [['==', 'is'], ['!=', 'is not'], ['>', 'is more than'], ['<', 'is less than'], ['>=', 'is at least'], ['<=', 'is at most'],
  ['contains', 'contains'], ['is_on', 'is on'], ['is_off', 'is off']];

function ifForm(action, put, ctx) {
  let cur = action;
  const cond = cur.if ?? {};
  const kind = 'app' in cond ? 'app' : 'title' in cond ? 'title' : 'var';
  const setCond = (c, structural = false) => { cur = { ...cur, if: c }; put(cur, structural); };
  const branch = (key, legend, optional) => h('fieldset.step', {}, h('legend', {}, legend),
    optional && !cur[key] ? button('Add an action', () => { cur = { ...cur, [key]: { type: 'media', op: 'play_pause' } }; put(cur, true); })
      : [actionForm(cur[key] ?? null, (a, s) => { cur = { ...cur }; if (a) cur[key] = a; else delete cur[key]; put(cur, s); }, ctx, true)]);
  return h('div', {},
    selectRow('Test', kind, [['var', 'A variable'], ['app', 'Which app is in front'], ['title', 'The title of the window in front']],
      (v) => setCond(v === 'var' ? { var: 'count', is: '==', value: '1' } : { [v]: '' }, true), { k: 'ifkind' }),
    kind === 'var' && [
      textRow('Variable', cond.var, (v) => setCond({ ...cond, var: v.trim() }), { k: 'ifvar' }),
      selectRow('Is', cond.is ?? '==', COND_OPS, (v) => setCond({ ...cond, is: v }, true), { k: 'ifop' }),
      !['is_on', 'is_off'].includes(cond.is) && textRow('Value', cond.value == null ? '' : String(cond.value), (v) => {
        const n = Number(v);
        setCond({ ...cond, value: v.trim() !== '' && Number.isFinite(n) ? n : v });
      }, { k: 'ifval' })],
    kind === 'app' && textRow('App', cond.app, (v) => setCond({ app: v.trim().toLowerCase() }), { k: 'ifapp', hint: 'Such as obs64.exe.' }),
    kind === 'title' && textRow('Title contains', cond.title, (v) => setCond({ title: v }), { k: 'iftitle', hint: 'Text, or a pattern such as *YouTube*.' }),
    branch('then', 'Then', false), branch('else', 'Otherwise (optional)', true));
}
