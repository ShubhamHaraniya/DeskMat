// Layout rules, undo history and number formatting. No DOM here, so node can test it
// (tests/web/model.test.mjs). The rules match the phone's LayoutOps, VitalsPreset and VitalsFormat.

export const MAX_GRID = 12;
export const clone = (x) => JSON.parse(JSON.stringify(x));
const span = (t) => [t.rowSpan ?? 1, t.colSpan ?? 1];

// ---- layout -------------------------------------------------------------------------------
export function isValid(page) {
  const used = new Set();
  for (const t of page.tiles) {
    const [rs, cs] = span(t);
    if (t.row < 0 || t.col < 0 || rs < 1 || cs < 1 || t.row + rs > page.rows || t.col + cs > page.cols) return false;
    for (let r = t.row; r < t.row + rs; r++) {
      for (let c = t.col; c < t.col + cs; c++) {
        const k = r * 100 + c;
        if (used.has(k)) return false;
        used.add(k);
      }
    }
  }
  return true;
}

export const tileAt = (page, row, col) => page.tiles.find((t) => {
  const [rs, cs] = span(t);
  return row >= t.row && row < t.row + rs && col >= t.col && col < t.col + cs;
});

// Each of these returns a new tile list, or null when the change isn't possible.
function tryTiles(page, changes) {
  const tiles = page.tiles.map((t) => (changes[t.id] ? { ...t, ...changes[t.id] } : t));
  return isValid({ ...page, tiles }) ? tiles : null;
}

/** Moves a tile; if another one is in the way, they swap places when both still fit. */
export function moveOrSwap(page, id, row, col) {
  const a = page.tiles.find((t) => t.id === id);
  if (!a) return null;
  const moved = tryTiles(page, { [id]: { row, col } });
  if (moved) return moved;
  const b = tileAt(page, row, col);
  if (!b || b.id === id) return null;
  return tryTiles(page, { [id]: { row: b.row, col: b.col }, [b.id]: { row: a.row, col: a.col } });
}

export const resize = (page, id, rowSpan, colSpan) =>
  (rowSpan < 1 || colSpan < 1 ? null : tryTiles(page, { [id]: { rowSpan, colSpan } }));

/**
 * Puts a tile at (row, col) with the given size. Tiles it covers move to the nearest free spot;
 * those that find none are taken off and returned in `spilled` (for the next page). Same rules as
 * the phone's LayoutOps.place. Returns null when the tile itself doesn't fit the grid.
 */
export function place(page, id, row, col, rowSpan, colSpan) {
  const a = page.tiles.find((t) => t.id === id);
  if (!a) return null;
  if (row < 0 || col < 0 || rowSpan < 1 || colSpan < 1 || row + rowSpan > page.rows || col + colSpan > page.cols) return null;
  const used = Array.from({ length: page.rows }, () => Array(page.cols).fill(false));
  const mark = (r0, c0, rs, cs) => { for (let r = r0; r < r0 + rs; r++) for (let c = c0; c < c0 + cs; c++) used[r][c] = true; };
  const fits = (r0, c0, rs, cs) => {
    if (r0 < 0 || c0 < 0 || r0 + rs > page.rows || c0 + cs > page.cols) return false;
    for (let r = r0; r < r0 + rs; r++) for (let c = c0; c < c0 + cs; c++) if (used[r][c]) return false;
    return true;
  };
  const moved = { ...a, row, col, rowSpan, colSpan };
  mark(row, col, rowSpan, colSpan);
  const out = new Map();
  const covered = [];
  for (const t of page.tiles) {
    if (t.id === id) continue;
    const [rs, cs] = span(t);
    const hit = t.row < row + rowSpan && row < t.row + rs && t.col < col + colSpan && col < t.col + cs;
    if (hit) covered.push(t); else { mark(t.row, t.col, rs, cs); out.set(t.id, t); }
  }
  covered.sort((x, y) => span(y)[0] * span(y)[1] - span(x)[0] * span(x)[1] || x.row - y.row || x.col - y.col);
  const spilled = [];
  for (const t of covered) {
    const [rs, cs] = span(t);
    let best = null; let bd = Infinity;
    for (let r = 0; r <= page.rows - rs; r++) {
      for (let c = 0; c <= page.cols - cs; c++) {
        if (!fits(r, c, rs, cs)) continue;
        const d = Math.abs(c - t.col) + Math.abs(r - t.row) * 1.2;
        if (d < bd) { bd = d; best = { row: r, col: c }; }
      }
    }
    if (!best) { spilled.push(t); continue; }
    mark(best.row, best.col, rs, cs);
    out.set(t.id, { ...t, ...best });
  }
  out.set(id, moved);
  return { tiles: page.tiles.filter((t) => out.has(t.id)).map((t) => out.get(t.id)), spilled };
}

export function findFree(page, rowSpan = 1, colSpan = 1) {
  for (let row = 0; row <= page.rows - rowSpan; row++) {
    for (let col = 0; col <= page.cols - colSpan; col++) {
      if (isValid({ ...page, tiles: [...page.tiles, { row, col, rowSpan, colSpan }] })) return { row, col };
    }
  }
  return null;
}

export const gridFits = (page, rows, cols) =>
  rows >= 1 && cols >= 1 && rows <= MAX_GRID && cols <= MAX_GRID && isValid({ ...page, rows, cols });

export const allTiles = (cfg) => cfg.profiles.flatMap((p) => p.pages.flatMap((pg) => pg.tiles ?? []));
export const allPages = (cfg) => cfg.profiles.flatMap((p) => p.pages);

export function newId(prefix, taken) {
  const abc = 'abcdefghijkmnopqrstuvwxyz23456789';
  for (;;) {
    const id = prefix + Array.from({ length: 6 }, () => abc[Math.floor(Math.random() * abc.length)]).join('');
    if (!taken.has(id)) return id;
  }
}

/** Copy of a page for another place in the config: new page and tile ids. */
export function copyPage(page, cfg, id = null) {
  const pages = new Set(allPages(cfg).map((p) => p.id));
  const tiles = new Set(allTiles(cfg).map((t) => t.id));
  const copy = clone(page);
  copy.id = id ?? newId('p', pages);
  const renamed = {};
  for (const t of copy.tiles) {
    const old = t.id;
    tiles.add(t.id = renamed[old] = newId('t', tiles));
    delete t.pcHotkey;        // a shortcut can belong to one button only
  }
  if (copy.portrait?.place) {
    copy.portrait.place = Object.fromEntries(Object.entries(copy.portrait.place)
      .filter(([k]) => renamed[k]).map(([k, v]) => [renamed[k], v]));
  }
  return copy;
}

// ---- portrait layouts -----------------------------------------------------------------------
// A page can have its own arrangement for when the phone is upright: page.portrait =
// { rows, cols, place: { tileId: [row, col, rowSpan, colSpan] } }. Buttons missing from place
// aren't shown upright. The phone (DeckNav.layoutFor) reads it the same way.

/** The page as the phone shows it upright: same buttons, portrait grid and positions. */
export function portraitView(page) {
  const po = page.portrait;
  if (!po) return page;
  const tiles = page.tiles.filter((t) => po.place?.[t.id]).map((t) => {
    const [row, col, rowSpan, colSpan] = po.place[t.id];
    return { ...t, row, col, rowSpan, colSpan };
  });
  return { ...page, rows: po.rows, cols: po.cols, tiles };
}

/** Buttons of the page that have no spot in its portrait layout. */
export const unplaced = (page) => (page.portrait ? page.tiles.filter((t) => !page.portrait.place?.[t.id]) : []);

/** Writes positions from a portrait view's tiles back into page.portrait.place. */
export function setPortraitPlace(page, tiles) {
  const place = { ...(page.portrait.place ?? {}) };
  for (const t of tiles) place[t.id] = [t.row, t.col, t.rowSpan ?? 1, t.colSpan ?? 1];
  page.portrait.place = place;
}

/** A first portrait layout: the landscape one turned on its side (always fits). */
export function transposed(page) {
  const place = {};
  for (const t of page.tiles) place[t.id] = [t.col, t.row, t.colSpan ?? 1, t.rowSpan ?? 1];
  return { rows: page.cols, cols: page.rows, place };
}

/** Copy of a profile. Folder tiles in it open the copied folder pages, not the originals. */
export function copyProfile(profile, cfg, name) {
  const pageIds = new Set(allPages(cfg).map((p) => p.id));
  const map = {};
  for (const pg of profile.pages) pageIds.add(map[pg.id] = newId('p', pageIds));
  const grown = clone(cfg);
  const pages = profile.pages.map((pg) => {
    const c = copyPage(pg, grown, map[pg.id]);
    grown.profiles[0].pages.push(c);           // so the next page sees these tile ids as taken
    return c;
  });
  for (const pg of pages) for (const t of pg.tiles) {
    for (const k of ['action', 'holdAction', 'doubleAction']) {
      if (t[k]?.type === 'folder' && map[t[k].page]) t[k].page = map[t[k].page];
    }
  }
  return { ...clone(profile), id: newId('profile_', new Set(cfg.profiles.map((p) => p.id))), name, apps: [], pages };
}

// ---- document with undo -------------------------------------------------------------------
export class Doc {
  constructor(config, revision) {
    this.cfg = clone(config);
    this.revision = revision;
    this.past = [];
    this.future = [];
    this.saved = JSON.stringify(this.cfg);
    this.last = { key: null, at: 0 };
  }

  get dirty() { return JSON.stringify(this.cfg) !== this.saved; }

  /** Changes the config. Edits with the same key within a second count as one undo step. */
  edit(key, fn, now = Date.now()) {
    const before = JSON.stringify(this.cfg);
    fn(this.cfg);
    if (JSON.stringify(this.cfg) === before) return false;
    if (!(key && key === this.last.key && now - this.last.at < 1000)) {
      this.past.push(before);
      if (this.past.length > 100) this.past.shift();
    }
    this.last = { key, at: now };
    this.future = [];
    return true;
  }

  undo() { return this.#step(this.past, this.future); }
  redo() { return this.#step(this.future, this.past); }

  #step(from, to) {
    if (!from.length) return false;
    to.push(JSON.stringify(this.cfg));
    this.cfg = JSON.parse(from.pop());
    this.last = { key: null, at: 0 };
    return true;
  }

  /** Called with what was sent, so edits made while saving stay unsaved. */
  markSaved(sent, revision) {
    this.saved = sent;
    this.revision = revision;
  }
}

// ---- actions ------------------------------------------------------------------------------
/** Calls visit(action) for an action and everything nested in it. */
export function walkAction(a, visit) {
  if (!a || typeof a !== 'object') return;
  visit(a);
  walkAction(a.on, visit);
  walkAction(a.off, visit);
  walkAction(a.then, visit);
  walkAction(a.else, visit);
  if (Array.isArray(a.steps)) a.steps.forEach((s) => walkAction(s, visit));
}

export function actionTypes(a) {
  const types = new Set();
  walkAction(a, (x) => types.add(x.type));
  return types;
}

// ---- vitals -------------------------------------------------------------------------------
/** Default warning and critical levels. crit < warn means "low is bad". */
export function thresholds(metric) {
  if (metric === 'battery.level') return [30, 15];
  if (metric.startsWith('disk.') && metric.endsWith('.usage')) return [85, 95];
  if (metric === 'cpu.temp') return [80, 90];
  if (metric.endsWith('.temp')) return [75, 85];
  if (metric === 'ram.usage') return [75, 90];
  if (metric.endsWith('usage')) return [70, 90];
  return [null, null];
}

export function level(v, warn, crit) {
  if (v == null) return 0;
  const low = warn != null && crit != null && crit < warn;
  const past = (limit) => limit != null && (low ? v <= limit : v >= limit);
  return past(crit) ? 2 : past(warn) ? 1 : 0;
}

export function bytes(v) {
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let x = Math.max(v, 0);
  let i = 0;
  while (x >= 1024 && i < units.length - 1) { x /= 1024; i++; }
  return i > 0 && x < 10 ? `${x.toFixed(1)} ${units[i]}` : `${Math.round(x)} ${units[i]}`;
}

export function format(v, unit, key = '') {
  if (v == null) return '—';
  if (key === 'battery.plugged') return v >= 0.5 ? 'Plugged in' : 'On battery';
  switch (unit) {
    case '%': return `${Math.round(v)}%`;
    case '°C': return `${Math.round(v)}°`;
    case 'W': return Math.abs(v) < 10 ? `${v.toFixed(1)} W` : `${Math.round(v)} W`;
    case 'MHz': return v >= 1000 ? `${(v / 1000).toFixed(2)} GHz` : `${Math.round(v)} MHz`;
    case 'B': return bytes(v);
    case 'B/s': return `${bytes(v)}/s`;
    case 's': {
      const s = Math.max(0, Math.round(v));
      const [d, h, m] = [Math.floor(s / 86400), Math.floor((s % 86400) / 3600), Math.floor((s % 3600) / 60)];
      return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s}s`;
    }
    default: {
      const n = Number.isInteger(v) ? `${v}` : v.toFixed(1);
      return unit ? `${v.toFixed(1)} ${unit}` : n;
    }
  }
}

export function niceCeil(v) {
  if (v <= 1) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  const f = v / p;
  return Math.ceil((f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p);
}

export function scaleMax(tileMax, metricMax, values) {
  if (tileMax > 0) return tileMax;
  if (metricMax > 0) return metricMax;
  return niceCeil(Math.max(0, ...values) * 1.15);
}

const SLOTS = [
  [0, 0, 'gauge', ['cpu.usage']], [0, 1, 'gauge', ['gpu.usage', 'swap.usage']], [0, 2, 'gauge', ['ram.usage']],
  [0, 3, 'gauge', ['gpu.temp', 'cpu.temp', 'battery.level']], [1, 0, 'graph', ['cpu.usage'], 2],
  [1, 2, 'graph', ['net.down', 'disk.read'], 2], [2, 0, 'value', ['cpu.temp', 'gpu.mem.used', 'ram.used']],
  [2, 1, 'value', ['gpu.power', 'cpu.power', 'net.up']], [2, 2, 'bar', ['disk.C.usage', 'disk.root.usage']],
  [2, 3, 'value', ['uptime']],
];
const VITAL_LABELS = {
  'cpu.usage': 'CPU', 'gpu.usage': 'GPU', 'ram.usage': 'RAM', 'swap.usage': 'Page file', 'gpu.temp': 'GPU temp',
  'cpu.temp': 'CPU temp', 'battery.level': 'Battery', 'net.down': 'Download', 'disk.read': 'Disk read',
  'gpu.mem.used': 'VRAM', 'ram.used': 'RAM used', 'gpu.power': 'GPU power', 'cpu.power': 'CPU power',
  'net.up': 'Upload', 'disk.C.usage': 'Drive C:', uptime: 'Uptime',
};

/** The ready-made vitals page, with only what this PC can measure. */
export function vitalsPage(id, available, taken) {
  const ids = new Set(taken);
  const used = new Set();
  const tiles = [];
  for (const [row, col, type, choices, colSpan = 1] of SLOTS) {
    const metric = available.size === 0 ? choices[0]
      : choices.find((m) => available.has(m) && (!used.has(m) || type === 'graph'));
    if (!metric) continue;
    used.add(metric);
    const [warn, crit] = type === 'graph' ? [null, null] : thresholds(metric);
    const widget = { type, metric };
    if (warn != null) Object.assign(widget, { warn, crit });
    const t = { id: newId('v', ids), row, col, rowSpan: 1, colSpan, label: VITAL_LABELS[metric] ?? '', icon: '', widget };
    if (type === 'graph' && metric === 'cpu.usage') t.label = 'CPU history';
    if (type === 'gauge' && metric === 'cpu.usage') t.action = { type: 'hotkey', keys: ['ctrl', 'shift', 'esc'] };
    ids.add(t.id);
    tiles.push(t);
  }
  return { id, name: 'Vitals', rows: 3, cols: 4, tiles };
}

/** "#AARRGGBB" (Android order) or "#RRGGBB" to a CSS colour; null when it isn't one. */
export function cssColor(hex) {
  const m = /^#([0-9a-f]{2})?([0-9a-f]{6})$/i.exec((hex ?? '').trim());
  return m ? `#${m[2]}${m[1] ?? ''}` : null;
}
