// Small helpers: talking to the PC app, building DOM, form controls, dialogs.

// ---- API ----------------------------------------------------------------------------------
// The tray opens the window with the key in the #fragment. It is kept for reloads of this window
// only, and removed from the address.
const start = new URLSearchParams(location.hash.slice(1));
const fromUrl = start.get('key');
/** The tray's "Pair a new phone" opens the window straight on the pairing card. */
export const startPairing = start.get('pair') === '1';
if (fromUrl) {
  sessionStorage.setItem('key', fromUrl);
  history.replaceState(null, '', location.pathname);
}

export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code; }
}

/** data: undefined = no body, a Blob/ArrayBuffer is sent as it is, anything else as JSON. */
export async function api(method, path, data, as = 'json') {
  const raw = data instanceof Blob || data instanceof ArrayBuffer;
  let r;
  try {
    r = await fetch(`/api/${path}`, {
      method, headers: { 'X-DeskMat-Key': sessionStorage.getItem('key') ?? '' },
      body: data === undefined ? undefined : raw ? data : JSON.stringify(data),
    });
  } catch {
    throw new ApiError('DeskMat is not running', 0);
  }
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw new ApiError(e.error ?? `Error ${r.status}`, r.status, e.code);
  }
  return as === 'blob' ? r.blob() : r.json();
}

// ---- DOM ----------------------------------------------------------------------------------
const SVG = 'http://www.w3.org/2000/svg';
const SVG_TAGS = new Set(['svg', 'path', 'circle', 'line', 'text', 'g', 'linearGradient', 'stop', 'defs']);

/** h('button.primary', { onclick }, 'Save') */
export function h(spec, props = {}, ...kids) {
  const [tag, ...classes] = spec.split('.');
  const el = SVG_TAGS.has(tag) ? document.createElementNS(SVG, tag) : document.createElement(tag || 'div');
  if (classes.length) el.setAttribute('class', classes.join(' '));
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') Object.assign(el.style, v);
    else if (k === 'value' || k === 'checked' || k === 'disabled') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter((x) => x != null && x !== false));
  return el;
}

/** Replaces an element's content, keeping scroll position and focus (found again by data-k). */
export function fill(el, ...kids) {
  const key = el.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  const same = () => [...el.querySelectorAll(`[data-k="${CSS.escape(key)}"]`)];
  const index = key ? same().indexOf(document.activeElement) : -1;
  const top = el.scrollTop;
  el.replaceChildren(...kids.flat(9).filter((x) => x != null && x !== false));
  el.scrollTop = top;
  if (key) same()[index]?.focus({ preventScroll: true });
}

export const pack = { icons: {}, emoji: [], brands: {}, e3d: new Set(), ui: {} };
export async function loadIcons() {
  Object.assign(pack, await (await fetch('icons.json')).json());
  try {
    const art = await (await fetch('art.json')).json();   // brand logos (Simple Icons, CC0) and the 3D emoji list
    pack.brands = art.brands;
    pack.e3d = new Set(art.e3d);
    pack.ui = art.ui ?? {};
  } catch { /* the plain look still works */ }
}
/** The 3D emoji's file key: code points in hex without FE0F, joined by "_"; null if there is no 3D version. */
export function emoji3d(text) {
  if (!text || text.length > 12) return null;
  const k = Array.from(text).map((c) => c.codePointAt(0)).filter((c) => c !== 0xfe0f).map((c) => c.toString(16)).join('_');
  return pack.e3d.has(k) ? k : null;
}

export const glyph = (name, size = 18) =>
  (pack.icons[name] || !pack.ui[name]
    ? h('svg.glyph', { viewBox: '0 0 24 24', width: size, height: size, 'aria-hidden': 'true' }, h('path', { d: pack.icons[name] ?? '' }))
    // the window's own symbols (Material Symbols, rounded) when the phone's icon set has no such name
    : h('svg.glyph', { viewBox: '0 -960 960 960', width: size, height: size, 'aria-hidden': 'true' }, h('path', { d: pack.ui[name] })));

// Uploaded images need the key, so they are fetched once and shown from memory.
const images = new Map();
export function imageUrl(name) {
  if (!images.has(name)) {
    images.set(name, api('GET', `icons/${encodeURIComponent(name)}`, undefined, 'blob').then(URL.createObjectURL));
    images.get(name).catch(() => images.delete(name));
  }
  return images.get(name);
}

export function toast(text, kind = '') {
  const el = h(`div.toast${kind ? `.${kind}` : ''}`, {}, text);
  const box = document.getElementById('toasts');
  box.append(el);
  while (box.children.length > 3) box.firstChild.remove();
  setTimeout(() => el.remove(), kind === 'error' ? 7000 : 3500);
}

/** Runs an async handler and shows its error instead of losing it. */
export const guarded = (fn) => async (...args) => {
  try { return await fn(...args); } catch (e) { toast(e.message, 'error'); return undefined; }
};

// ---- form controls ------------------------------------------------------------------------
let serial = 0;

/** A labelled control. `make` gets the id to put on the input. */
export function row(label, make, hint) {
  const id = `f${++serial}`;
  return h('div.row', {}, h('label', { for: id }, label), make(id), hint && h('p.hint', {}, hint));
}

export const textRow = (label, value, onInput, { hint, k, placeholder, type = 'text' } = {}) =>
  row(label, (id) => h('input', { id, type, value: value ?? '', placeholder, 'data-k': k, spellcheck: 'false',
    autocomplete: 'off', oninput: (e) => onInput(e.target.value) }), hint);

export const areaRow = (label, value, onInput, { hint, k, rows = 4, mono } = {}) =>
  row(label, (id) => h(`textarea${mono ? '.mono' : ''}`, { id, rows, value: value ?? '', 'data-k': k, spellcheck: 'false',
    oninput: (e) => onInput(e.target.value) }), hint);

/** Number box. Calls back with a valid number only (or null when `empty` is allowed). */
export const numberRow = (label, value, onInput, { hint, k, min, max, step = 1, empty, placeholder } = {}) =>
  row(label, (id) => h('input', { id, type: 'number', value: value ?? '', min, max, step, placeholder, 'data-k': k,
    oninput: (e) => {
      const s = e.target.value.trim();
      const n = Number(s);
      const ok = s === '' ? !!empty && !e.target.validity.badInput
        : Number.isFinite(n) && (min == null || n >= min) && (max == null || n <= max) && (step !== 1 || Number.isInteger(n));
      e.target.classList.toggle('bad', !ok);
      if (ok) onInput(s === '' ? null : n);
    } }), hint);

export const sliderRow = (label, value, min, max, step, show, onInput, { k } = {}) =>
  row(label, (id) => {
    const out = h('output', { for: id }, show(value));
    return h('div.slider', {}, h('input', { id, type: 'range', min, max, step, value, 'data-k': k,
      oninput: (e) => { const v = Number(e.target.value); out.textContent = show(v); onInput(v); } }), out);
  });

export const selectRow = (label, value, options, onChange, { hint, k } = {}) =>
  row(label, (id) => {
    const known = options.some((o) => o[0] === value);
    const el = h('select', { id, 'data-k': k, onchange: (e) => onChange(e.target.value) },
      !known && h('option', { value: value ?? '' }, value ? `${value} (missing)` : 'Choose…'),
      options.map(([v, text]) => h('option', { value: v }, text)));
    el.value = value ?? '';
    return el;
  }, hint);

export const switchRow = (label, value, onChange, { hint, k } = {}) => {
  const id = `f${++serial}`;
  return h('div.row.switch', {}, h('label', { for: id }, label),
    h('input.toggle', { id, type: 'checkbox', role: 'switch', checked: !!value, 'data-k': k, onchange: (e) => onChange(e.target.checked) }),
    hint && h('p.hint', {}, hint));
};

export function tabs(options, current, onPick, label) {
  return h('div.seg', { role: 'group', 'aria-label': label }, options.map(([v, text]) =>
    h('button', { type: 'button', 'aria-pressed': String(v === current), 'data-k': `seg-${v}`, onclick: () => onPick(v) }, text)));
}

export const button = (text, onclick, cls = '', props = {}) =>
  h(`button${cls ? `.${cls}` : ''}`, { type: 'button', onclick, ...props }, text);

export const iconButton = (name, title, onclick, props = {}) =>
  h('button.icon', { type: 'button', title, 'aria-label': title, onclick, ...props }, glyph(name));

// ---- dialogs ------------------------------------------------------------------------------
/** build(close) returns the dialog's content. Resolves with what close(value) was given. */
export function dialog(title, build, cls = '') {
  return new Promise((resolve) => {
    let result;
    const d = h(`dialog${cls ? `.${cls}` : ''}`, { 'aria-label': title, onclose: () => { d.remove(); resolve(result); } });
    const close = (v) => { result = v; d.close(); };
    d.append(h('h2', {}, title), ...[build(close)].flat(9).filter((x) => x != null && x !== false && x !== ""));
    document.body.append(d);
    d.showModal();
  });
}

export const confirmBox = (title, text, ok, danger = false) => dialog(title, (close) => [
  h('p', {}, text),
  h('div.actions', {}, button('Cancel', () => close(false)),
    button(ok, () => close(true), danger ? 'danger' : 'primary', { autofocus: true }))]);

export function pickFile(accept) {
  return new Promise((resolve) => {
    const i = h('input', { type: 'file', accept, onchange: () => resolve(i.files[0] ?? null), oncancel: () => resolve(null) });
    i.click();
  });
}

export function download(blob, name) {
  const a = h('a', { href: URL.createObjectURL(blob), download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
