// The Deck page: a preview of the phone you can rearrange, and an inspector for what is selected.
import { actionForm, keysField } from './actions.js';
import { CATALOG } from './catalog.js';
import { buttonIcon, drawFace, drawIcon, setFolderPages, squircle, themeColors } from './face.js';
import { Doc, MAX_GRID, actionTypes, allPages, allTiles, clone, copyPage, copyProfile, cssColor, findFree, gridFits, moveOrSwap,
  newId, place as placeTile, portraitView, resize, setPortraitPlace, thresholds, tileAt, transposed, unplaced, vitalsPage } from './model.js';
import { api, button, confirmBox, dialog, fill, glyph, guarded, h, iconButton, numberRow, pack, pickFile, row, selectRow,
  sliderRow, switchRow, tabs, textRow, areaRow, toast } from './ui.js';

const S = {
  doc: null, profileId: null, pageId: null, tileId: null, app: null,
  tab: 'look', trigger: 'action', pageTab: 'page', sub: null, portrait: false, showOn: false, clip: null, saving: false,
};
const live = {
  values: {}, metas: new Map(), past: new Map(),
  history(metric, seconds) {
    const now = Date.now();
    return (this.past.get(metric) ?? []).map(([t, v]) => [(now - t) / 1000, v]).filter(([age]) => age <= seconds);
  },
};
let el = null;      // { bar, stage, tools, panel, banner } while the page is open

const profile = () => S.doc.cfg.profiles.find((p) => p.id === S.profileId) ?? S.doc.cfg.profiles[0];
const page = () => profile().pages.find((p) => p.id === S.pageId) ?? profile().pages[0];
/** The dock: a hidden folder page marked "dock", shown under every page on the phone. */
const dockPage = () => profile().pages.find((p) => p.dock);
const tile = () => page().tiles.find((t) => t.id === S.tileId) ?? dockPage()?.tiles.find((t) => t.id === S.tileId);
const inDock = (id) => !!dockPage()?.tiles.some((t) => t.id === id);
const DOCK_MAX = 6;
/** What the preview shows and edits: the page, or its portrait layout while "Portrait" is picked. */
const portraitEdit = () => S.portrait && !!page().portrait;
const layout = () => (portraitEdit() ? portraitView(page()) : page());
/** Saves new positions from the layout being edited. */
const setLayout = (tiles, key = null) => {
  if (portraitEdit()) edit(key, () => setPortraitPlace(page(), tiles), true);
  else setTiles(tiles, key);
};
let catalog = { actions: [], statuses: [] };
const WALL_KEYS = ['spring', 'bloom', 'sunset', 'ocean', 'mint', 'graphite', 'nebula'];
const WALLS = [...WALL_KEYS.map((k) => [k, k[0].toUpperCase() + k.slice(1)]), ['photo', 'Your photo'], ['none', 'Plain']];

// Ready-made buttons for the Add dialog: [name, hint, label, icon, colour, action, widget, colSpan].
const fromCatalog = (group) => CATALOG.filter((c) => c.group === group)
  .map((c) => [c.name, '', c.name, c.icon, c.bg, c.action, null, 1, {}, true]);
const PRESETS = [
  ['Apps on the PC', fromCatalog('Apps')],
  ['Websites', fromCatalog('Websites')],
  ['Make your own', [
    ['Link', 'Opens a website or app link', 'Link', 'mi:link', '#0A84FF', { type: 'open_url', url: 'https://' }],
    ['App', 'Starts a program', 'App', 'mi:apps', '#5E5CE6', { type: 'launch', path: '' }],
    ['File or folder', 'Opens it', 'Folder', 'mi:folder', '#FF9F0A', { type: 'open_path', path: '' }],
    ['Keys', 'Presses a keyboard shortcut', 'Keys', 'mi:keyboard', '#8E8E93', { type: 'hotkey', keys: [] }],
    ['Text', 'Types a message', 'Text', 'mi:chat', '#30D158', { type: 'text', text: '' }],
    ['Script', 'PowerShell, .bat or .py', 'Script', 'mi:terminal', '#1C1C1E', { type: 'script', shell: 'powershell', code: '' }],
  ]],
  ['Quick buttons', [
    ['Play / pause', 'Music and videos', 'Play', 'mi:play_arrow', '#FF375F', { type: 'media', op: 'play_pause' }],
    ['Next song', '', 'Next', 'mi:skip_next', '#FF375F', { type: 'media', op: 'next' }],
    ['Mute mic', 'Follows the real mic state', 'Mic', 'mi:mic', '#30D158', { type: 'toggle', sense: 'mic_mute' }, null, 1, { onLabel: 'Muted', onIcon: 'mi:mic_off' }],
    ['Lock PC', '', 'Lock', 'mi:lock', '#8E8E93', { type: 'system', op: 'lock' }],
    ['Screenshot', 'Windows + Shift + S', 'Snip', 'mi:screenshot', '#64D2FF', { type: 'hotkey', keys: ['win', 'shift', 's'] }],
    ['Focus timer', 'Counts down 25 minutes', 'Focus', '⏳', '', { type: 'timer', seconds: 1500 }],
    ['Trackpad', 'Mouse and keyboard on the phone', 'Trackpad', 'mi:mouse', '#0A84FF', { type: 'trackpad' }],
    ['Keyboard', 'Type on the PC from the phone', 'Keyboard', 'mi:keyboard', '#F2F2F7', { type: 'trackpad', keyboard: true }],
    ['Settings', 'Opens Settings on the phone', 'Settings', 'mi:settings', '#8E8E93', { type: 'phone_settings' }],
    ['Keyboard light up', 'Brighter keyboard backlight', 'Kbd light +', 'mi:keyboard', '#FF9F0A', { type: 'kbd_light', op: 'up' }],
    ['Keyboard light down', 'Dimmer keyboard backlight', 'Kbd light −', 'mi:keyboard', '#5E5CE6', { type: 'kbd_light', op: 'down' }],
  ]],
  ['Widgets', [
    ['PC stats', 'CPU use', 'CPU', 'mi:speed', '', null, { type: 'gauge', metric: 'cpu.usage' }, 1],
    ['Graph', 'CPU over the last minute', 'CPU', 'mi:graphic_eq', '', null, { type: 'graph', metric: 'cpu.usage', span: 60 }, 2],
    ['Volume', 'Drag to set it', 'Volume', 'mi:volume_up', '', null, { type: 'slider', control: 'volume' }, 2],
    ['Clock', '', '', 'mi:schedule', '', null, { type: 'clock', format: 'HH:mm' }, 2],
  ]],
];

function addDialog() {
  dialog('Add to the deck', (close) => PRESETS.map(([title, list]) => [h('h3', {}, title), h('div.presets', {}, ...list.map(
    ([name, hint, label, icon, bg, action, widget, cols = 1, extra = {}, ready = false]) => h(`button.preset${ready ? '.app' : ''}`, { type: 'button', title: name, onclick: () => {
      close();
      const id = newId('t', tileIds());
      const tile0 = { id, rowSpan: 1, label, icon, ...(bg ? { bg } : {}), ...(action ? { action: clone(action) } : {}),
        ...(widget ? { widget: clone(widget) } : {}), ...extra };
      if (portraitEdit()) {
        const spot = findFree(layout()); const land = findFree(page());
        if (!spot || !land) { toast('This page is full. Make its grid larger first.', 'error'); return; }
        edit(null, () => { page().tiles.push({ ...tile0, ...land, colSpan: 1 }); page().portrait.place[id] = [spot.row, spot.col, 1, 1]; });
      } else {
        // here if there is room, otherwise the next page with room (a new page when none has any), like a phone
        const swipe = profile().pages.filter((x) => !x.folder);
        const order = page().folder ? [page()] : [page(), ...swipe.filter((x) => x !== page())];
        let target = null; let spot = null; let wide = 1;
        for (const pg of order) {
          const cs = Math.min(cols, pg.cols);
          spot = findFree(pg, 1, cs);
          if (spot) { wide = cs; target = pg; break; }
          spot = findFree(pg);
          if (spot) { target = pg; break; }
        }
        edit(null, () => {
          if (!target) {
            target = { id: newId('p', pageIds()), name: `Page ${swipe.length + 1}`, rows: page().rows, cols: page().cols, tiles: [] };
            profile().pages.splice(profile().pages.indexOf(swipe.at(-1)) + 1, 0, target);
            spot = { row: 0, col: 0 }; wide = Math.min(cols, target.cols);
          }
          target.tiles.push({ ...tile0, ...spot, colSpan: wide });
        }, true);
        if (target.id !== page().id) { S.pageId = target.id; toast(`Added to ${nameOf(target)}: this page is full.`); }
      }
      select(id);
      if (action && !ready) { S.sub = 'act:action'; renderPanel(); }
    } }, squircle({ icon, bg, label }, 40), h('span', {}, h('b', {}, name), hint && h('small', {}, hint)))))]), 'wide');
}
const nameOf = (x) => x.name || x.id;
const tileIds = () => new Set(allTiles(S.doc.cfg).map((t) => t.id));
const pageIds = () => new Set(allPages(S.doc.cfg).map((p) => p.id));

export const isDirty = () => !!S.doc?.dirty;

/** A search box for the sidebar: finds buttons by name on any page of this profile. */
let found = [];
export function navSearch() {
  if (!el || !S.doc) return [];
  const list = h('div.found', {});
  const show = (q) => {
    q = q.trim().toLowerCase();
    found = !q ? [] : profile().pages.flatMap((pg) => pg.tiles.filter((t) => (t.label || '').toLowerCase().includes(q)).map((t) => [pg, t])).slice(0, 6);
    list.replaceChildren(...found.map(([pg, t]) => h('button.prow', { type: 'button', onclick: () => pick(pg, t) },
      squircle(t, 22), h('span.grow.clip', {}, t.label), h('small', {}, pg.dock ? 'Dock' : nameOf(pg)))));
  };
  const pick = (pg, t) => {
    if (!pg.dock) S.pageId = pg.id;
    S.tileId = t.id; S.sub = null;
    renderAll();
  };
  return [h('label.ssearch', {}, glyph('search', 16), h('input', { type: 'search', placeholder: 'Search', 'aria-label': 'Find a button',
    oninput: (e) => show(e.target.value), onkeydown: (e) => { if (e.key === 'Enter' && found[0]) pick(...found[0]); } })), list];
}

/** The profiles, for the sidebar while the Deck page is open. */
export function navExtra() {
  if (!el || !S.doc) return [];
  const p = profile();
  const auto = S.app?.autoProfile;
  return [h('p.shead', {}, 'Profiles'),
    ...S.doc.cfg.profiles.map((x, i) => h('button.prow', { type: 'button', 'aria-current': x.id === p.id ? 'true' : null, onclick: () => openProfile(x.id) },
      h('span.ci', { style: { background: ['#5E5CE6', '#FF9F0A', '#30D158', '#FF375F', '#64D2FF'][i % 5] } }, glyph(i ? 'dashboard' : 'home', 15)),
      h('span.grow.clip', {}, nameOf(x)), (x.apps?.length || x.titles?.length) && h('small', { title: auto === x.id ? 'Picked by the app in front' : 'Switches by itself' }, 'Auto'))),
    h('button.prow.add', { type: 'button', onclick: newProfile }, h('span.ci.plus', {}, glyph('add', 15)), 'New profile')];
}

// ---- loading and saving -------------------------------------------------------------------
async function load() {
  const { config, revision } = await api('GET', 'config');
  S.doc = new Doc(config, revision);
  S.profileId ??= config.activeProfile;
  S.pageId ??= profile().pages[0].id;
}

export async function reload() {
  await load();
  renderAll();
}

const save = guarded(async (force = false) => {
  if (S.saving || (!S.doc.dirty && !force)) return;
  S.saving = true;
  renderBar();
  const sent = JSON.stringify(S.doc.cfg);
  try {
    const r = await api('PUT', 'config', { config: S.doc.cfg, base: S.doc.revision, force });
    S.doc.markSaved(sent, r.revision);
    const online = S.app?.phones.some((p) => p.online);
    toast(online ? 'Saved. The phone is up to date.' : 'Saved. The phone gets it when it connects.');
  } catch (e) {
    if (e.code !== 'conflict') throw e;
    const pick = await dialog('The deck was changed somewhere else', (close) => [
      h('p', {}, 'Someone saved the deck on the phone (or edited config.json) after you opened it here. Only one version can stay.'),
      h('div.actions', {}, button('Cancel', () => close()), button('Load the other version', () => close('theirs')),
        button('Keep mine', () => close('mine'), 'primary'))]);
    if (pick === 'theirs') await reload();
    if (pick === 'mine') { S.saving = false; await save(true); }
  } finally {
    S.saving = false;
    renderBar();
    renderBanner();
  }
});

/** Called with each new state from the PC app (every two seconds). */
export function onState(app) {
  const before = S.app;
  S.app = app;
  if (!el || !S.doc) return;
  if (app.revision !== S.doc.revision && !S.saving && !S.doc.dirty) guarded(reload)();
  if (JSON.stringify([before?.plugins, before?.hotkeyErrors]) !== JSON.stringify([app.plugins, app.hotkeyErrors])) renderPanel();
  renderBanner();
  if (before) {
    for (const t of allTiles(S.doc.cfg)) {
      const why = app.hotkeyErrors[t.id];
      if (why && why !== before.hotkeyErrors[t.id]) toast(`The PC shortcut of “${t.label || 'a button'}” doesn’t work: ${why}.`, 'error');
    }
  }
  if (S.showOn || JSON.stringify([before?.tiles, before?.tileStates]) !== JSON.stringify([app.tiles, app.tileStates])
    || page().tiles.some((t) => t.widget?.type === 'clock')) drawTiles();
}

/** Live numbers, only while something on screen shows them. */
export const pollVitals = async () => {
  if (!el || !S.doc || document.hidden || !(page().tiles.some((t) => t.widget) || (tile() && S.tab === 'live'))) return;
  const first = live.metas.size === 0;
  const r = await api('GET', 'vitals');
  live.values = r.values;
  live.metas = new Map(r.metrics.map((m) => [m.key, m]));
  const now = Date.now();
  for (const [k, v] of Object.entries(r.values)) {
    const list = live.past.get(k) ?? [];
    list.push([now, v]);
    while (list.length && now - list[0][0] > 125000) list.shift();
    live.past.set(k, list);
  }
  drawTiles();
  if (first && tile() && S.tab === 'live') renderPanel();
};

// ---- edits --------------------------------------------------------------------------------
/** structural: the inspector has to be rebuilt too (typing in a field leaves it alone). */
function edit(key, fn, structural = false) {
  if (!S.doc.edit(key, fn)) return;
  renderBar();
  renderStage();
  if (structural) renderPanel();
}
const editTile = (key, fn, structural) => edit(key && `${S.tileId}:${key}`, () => fn(tile()), structural);
const setTiles = (tiles, key = null) => edit(key, () => { page().tiles = tiles; }, true);

function select(id) {
  if (id !== S.tileId) S.sub = null;
  S.tileId = id;
  renderStage();
  renderPanel();
}
function openPage(id) { S.pageId = id; S.tileId = null; renderAll(); }
function openProfile(id) { S.profileId = id; S.pageId = profile().pages[0].id; S.tileId = null; renderAll(); }

function addTile(row, col) {
  const id = newId('t', tileIds());
  let spot = { row, col };
  if (portraitEdit()) {                       // it needs a place in the landscape layout too
    spot = findFree(page());
    if (!spot) { toast('The landscape layout of this page is full. Make its grid larger first.', 'error'); return; }
  }
  edit(null, () => {
    page().tiles.push({ id, ...spot, rowSpan: 1, colSpan: 1, label: 'New', icon: 'mi:star' });
    if (portraitEdit()) page().portrait.place[id] = [row, col, 1, 1];
  });
  S.tab = 'look';
  select(id);
}
function paste(src = S.clip) {
  if (!src) return;
  const spot = findFree(page(), src.rowSpan ?? 1, src.colSpan ?? 1);
  const one = spot ?? findFree(page());
  if (!one) { toast('There is no free space on this page. Make the grid larger first.', 'error'); return; }
  const copy = { ...clone(src), id: newId('t', tileIds()), ...one, ...(spot ? {} : { rowSpan: 1, colSpan: 1 }) };
  delete copy.pcHotkey;      // a shortcut can belong to one button only
  const upright = portraitEdit() && findFree(layout(), copy.rowSpan ?? 1, copy.colSpan ?? 1);
  edit(null, () => {
    page().tiles.push(copy);
    if (upright) page().portrait.place[copy.id] = [upright.row, upright.col, copy.rowSpan ?? 1, copy.colSpan ?? 1];
  });
  select(copy.id);
}
function removeTile() {
  if (!tile()) return;
  const id = S.tileId;
  S.tileId = null;
  edit(null, () => {
    page().tiles = page().tiles.filter((t) => t.id !== id);
    if (page().portrait?.place) delete page().portrait.place[id];
    const d = dockPage();
    if (d) d.tiles = d.tiles.filter((t) => t.id !== id).map((t, i) => ({ ...t, col: i }));
  }, true);
}

/** Moves a button from this page into the dock (at position `at`). */
function toDock(id, at = null) {
  const t = page().tiles.find((x) => x.id === id);
  if (!t) return;
  if ((dockPage()?.tiles.length ?? 0) >= DOCK_MAX) { toast(`The dock holds ${DOCK_MAX}. Take one out first.`, 'error'); return; }
  if (t.widget) { toast('Widgets stay on the page. The dock is for buttons.', 'error'); return; }
  edit(null, () => {
    let d = dockPage();
    if (!d) { d = { id: newId('p', pageIds()), name: 'Dock', rows: 1, cols: DOCK_MAX, folder: true, dock: true, tiles: [] }; profile().pages.push(d); }
    page().tiles = page().tiles.filter((x) => x.id !== id);
    if (page().portrait?.place) delete page().portrait.place[id];
    const list = [...d.tiles].sort((a, b) => a.col - b.col);
    list.splice(at ?? list.length, 0, { ...t, row: 0, rowSpan: 1, colSpan: 1 });
    d.cols = DOCK_MAX;
    d.tiles = list.map((x, i) => ({ ...x, col: i }));
  }, true);
}

/** Moves a button from the dock onto this page, at (row, col) or the first free spot; the others make room. */
function fromDock(id, row = null, col = null) {
  const d = dockPage();
  const t = d?.tiles.find((x) => x.id === id);
  if (!t || page().folder) return;
  const spot = row != null ? { row, col } : findFree(page()) ?? { row: 0, col: 0 };
  edit(null, () => {
    d.tiles = d.tiles.filter((x) => x.id !== id).map((x, i) => ({ ...x, col: i }));
    page().tiles.push({ ...t, ...spot, rowSpan: 1, colSpan: 1 });
  }, true);
  const res = placeTile(page(), id, spot.row, spot.col, 1, 1);
  if (res) commitPlace(res);
}
function history(step) {
  if (!S.doc[step]()) return;
  if (!tile()) S.tileId = null;
  renderAll();
}

// ---- preview ------------------------------------------------------------------------------
// A 20:9 phone, like the Realme 6i: 800 x 360 dp in landscape.
function geometry() {
  const d = S.doc.cfg.deck;
  const [w, hgt] = S.portrait ? [360, 800] : [800, 360];
  const room = el.stage.getBoundingClientRect();
  const px = Math.max(0.2, Math.min((room.width - 56) / w, (room.height - 56) / hgt, 1.6));
  const { rows, cols } = layout();
  // the same numbers as the phone (DeckScreen.kt): in the Springboard look the icons and cards bring their own
  // room, so the grid has no gaps and 24 dp at the sides; a 32 dp bar on top, 16 dp of page dots, 82 dp of dock
  const spring = d.look !== 'classic';
  const gap = spring ? 0 : d.tileSpacing * px;
  const padX = (spring ? 24 : d.pagePadding) * px;
  const padY = (spring ? 4 : d.pagePadding) * px;
  const top = (spring ? 32 : 38) * px;
  const dots = profile().pages.filter((x) => !x.folder).length > 1 && !page().folder ? 16 * px : 0;
  const dockH = spring && dockPage()?.tiles.length && !page().folder ? 82 * px : 0;
  const [W, H] = [w * px - 2 * padX, hgt * px - 2 * padY - top - dots - dockH];
  let cw = Math.max(0, (W - gap * (cols - 1)) / cols);
  let ch = Math.max(0, (H - gap * (rows - 1)) / rows);
  if (!spring && d.tileAspect > 0) { if (cw / ch > d.tileAspect) cw = ch * d.tileAspect; else ch = cw / d.tileAspect; }
  const x0 = padX + (W - (cw * cols + gap * (cols - 1))) / 2;
  const y0 = top + padY + (H - (ch * rows + gap * (rows - 1))) / 2;
  return {
    px, width: w * px, height: hgt * px, cw, ch, gap, top, dots, dockH,
    box: (t) => ({ left: x0 + t.col * (cw + gap), top: y0 + t.row * (ch + gap),
      width: cw * (t.colSpan ?? 1) + gap * ((t.colSpan ?? 1) - 1), height: ch * (t.rowSpan ?? 1) + gap * ((t.rowSpan ?? 1) - 1) }),
    cellAt: (x, y) => ({ row: Math.floor((y - y0 + gap / 2) / (ch + gap)), col: Math.floor((x - x0 + gap / 2) / (cw + gap)) }),
  };
}
const place = (node, b) => Object.assign(node.style, Object.fromEntries(Object.entries(b).map(([k, v]) => [k, `${v}px`])));

let faces = new Map();
function renderStage() {
  if (!el) return;
  const g = geometry();
  const deck = S.doc.cfg.deck;
  const theme = themeColors(deck.theme);
  const refocus = el.stage.contains(document.activeElement);
  const spring = deck.look !== 'classic';
  const wall = spring && deck.wallpaper !== 'none' ? `url(wall_${WALL_KEYS.includes(deck.wallpaper) ? deck.wallpaper : 'spring'}.webp)` : null;
  document.documentElement.style.setProperty('--wall', wall ?? 'none');
  const screen = h(`div.screen${spring ? '.sb' : ''}`, { style: { width: `${g.width}px`, height: `${g.height}px`, background: theme.background,
    backgroundImage: wall, backgroundSize: 'cover', backgroundPosition: 'center' },
    onpointerdown: (e) => { if (e.target === screen) select(null); } });
  if (deck.wallpaper === 'photo' && spring) screen.append(h('span.photo-note', {}, 'Your photo shows on the phone'));
  // the phone's own bar and page dots, so the preview matches the phone
  const ink = wall ? '#fff' : theme.text;
  const phoneOn = (S.app?.phones ?? []).find((x) => x.online);
  const now = new Date();
  screen.append(h('div.pbar', { style: { height: `${g.top}px`, padding: `0 ${24 * g.px}px`, fontSize: `${13.5 * g.px}px`, color: ink } },
    h('b', {}, `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`),
    h('span.grow'),
    h('span.pcn', { title: phoneOn ? 'Connected' : 'Not connected', style: { color: phoneOn ? undefined : '#FFB74D' } },
      glyph(phoneOn ? 'usb' : 'computer', 15 * g.px), phoneOn ? (S.app?.pc ?? 'This PC') : `Connecting to ${S.app?.pc ?? 'this PC'}…`),
    glyph('battery_full', 15 * g.px),
    ...['edit', 'settings'].map((n) => h('span.pc', { style: { width: `${27 * g.px}px`, height: `${27 * g.px}px` } }, glyph(n, 15 * g.px)))));
  if (g.dots) {
    const swipe = profile().pages.filter((x) => !x.folder);
    screen.append(h('div.pdots', { style: { height: `${g.dots}px`, gap: `${6 * g.px}px`, bottom: `${g.dockH}px` } },
      ...swipe.map((x) => h('i', { style: { width: `${(x.id === page().id ? 16 : 7) * g.px}px`, height: `${7 * g.px}px`, background: ink,
        opacity: x.id === page().id ? 0.95 : 0.38 } }))));
  }
  const view = layout();
  for (let r = 0; r < view.rows; r++) {
    for (let c = 0; c < view.cols; c++) {
      if (tileAt(view, r, c)) continue;
      const add = h('button.empty', { type: 'button', title: 'Add a button here', 'aria-label': `Add a button at row ${r + 1}, column ${c + 1}`,
        style: { borderRadius: `${(spring ? 18 : deck.tileRadius) * g.px}px`, color: wall ? '#fff' : theme.text }, onclick: () => addTile(r, c) }, glyph('add', 22));
      place(add, g.box({ row: r, col: c }));
      screen.append(add);
    }
  }
  faces = new Map();
  for (const t of view.tiles) {
    const face = h('span.face');
    const node = h('button.tile', { type: 'button', 'aria-pressed': String(t.id === S.tileId), 'data-id': t.id,
      'aria-label': `${t.label || t.widget?.metric || 'Button'}, row ${t.row + 1}, column ${t.col + 1}`,
      onpointerdown: (e) => drag(e, t.id, node, g, screen), onclick: () => { if (S.tileId !== t.id) select(t.id); } }, face);
    place(node, g.box(t));
    if (t.id === S.tileId) node.append(h('span.grip', { title: 'Drag to resize', onpointerdown: (e) => stretch(e, t, node, g) }));
    if (t.live) node.title = 'Its look comes from the PC (Live data tab)';
    faces.set(t.id, [face, g.box(t), g.px]);
    screen.append(node);
  }
  if (g.dockH) {
    const dk = dockPage();
    const icon = 64 * g.px;
    const bar = h('div.dockbar', { style: { bottom: `${6 * g.px}px`, height: `${74 * g.px}px`, padding: `0 ${16 * g.px}px`, gap: `${16 * g.px}px`,
      borderRadius: `${28 * g.px}px` } });
    for (const t of [...dk.tiles].sort((a, b) => a.col - b.col)) {
      const face = h('span.face');
      const node = h('button.tile.docked', { type: 'button', 'aria-pressed': String(t.id === S.tileId), 'data-id': t.id, 'aria-label': `${t.label || 'Button'}, in the dock`,
        style: { position: 'relative', width: `${icon}px`, height: `${icon}px` },
        onpointerdown: (e) => dockDrag(e, t.id, node, g, screen), onclick: () => { if (S.tileId !== t.id) select(t.id); } }, face);
      faces.set(t.id, [face, { width: icon, height: icon, dock: true }, g.px]);
      bar.append(node);
    }
    screen.append(bar);
  }
  el.stage.replaceChildren(screen);
  drawTiles();
  if (refocus && S.tileId) screen.querySelector(`[data-id="${CSS.escape(S.tileId)}"]`)?.focus({ preventScroll: true });
}

function drawTiles() {
  const { deck } = S.doc.cfg;
  const theme = themeColors(deck.theme);
  const overrides = S.app?.tiles ?? {};
  setFolderPages(profile().pages);
  for (const t of [...layout().tiles, ...(dockPage()?.tiles ?? [])]) {
    const f = faces.get(t.id);
    if (f?.[1].dock) { f[0].replaceChildren(buttonIcon(t, f[1].width * 0.8, t.action?.type === 'toggle' && (S.showOn || S.app?.tileStates?.[t.id]) ? theme.accent : null)); continue; }
    const on = S.showOn && t.action?.type === 'toggle' ? true : (S.app?.tileStates?.[t.id] ?? false) && t.action?.type === 'toggle';
    if (f) drawFace(f[0], t, deck, theme, f[1].width, f[1].height, f[2], live, on, overrides[t.id] ?? null);
  }
}

/** The tiles of the shown layout moved as in `res` (others make room; spilled ones fade). */
function preview(screen, g, view, res, skip) {
  for (const x of view.tiles) {
    if (x.id === skip) continue;
    const n = screen.querySelector(`[data-id="${CSS.escape(x.id)}"]`);
    if (!n) continue;
    const q = res?.tiles.find((y) => y.id === x.id);
    n.classList.toggle('spill', !!res && !q);
    place(n, g.box(q ?? x));
  }
}

/** Applies a place() result. What no longer fits goes to the next page (made if needed). */
function commitPlace(res) {
  if (!res.spilled.length) { setLayout(res.tiles); return; }
  if (portraitEdit()) { setLayout(res.tiles.concat()); return; }
  edit(null, () => {
    const pages = profile().pages;
    const i = pages.indexOf(page());
    page().tiles = res.tiles;
    for (const t of res.spilled) {
      for (let to = i + 1; ; to++) {
        if (to >= pages.length || pages[to].folder) {
          pages.splice(to, 0, { id: newId('p', pageIds()), name: `Page ${to + 1}`, rows: page().rows, cols: page().cols, tiles: [] });
        }
        const target = pages[to];
        const rs = Math.min(t.rowSpan ?? 1, target.rows);
        const cs = Math.min(t.colSpan ?? 1, target.cols);
        const spot = findFree(target, rs, cs);
        if (spot) { target.tiles.push({ ...t, ...spot, rowSpan: rs, colSpan: cs }); break; }
      }
    }
  }, true);
  renderBar();
  toast(res.spilled.length === 1 ? `“${res.spilled[0].label || 'A button'}” moved to the next page` : `${res.spilled.length} buttons moved to the next page`);
}

function drag(e, id, node, g, screen) {
  if (e.button !== 0 || e.target.classList.contains('grip')) return;
  const start = [e.clientX, e.clientY];
  const view = layout();
  const t = view.tiles.find((x) => x.id === id);
  const [rs, cs] = [t.rowSpan ?? 1, t.colSpan ?? 1];
  let ghost = null;
  let target = null;
  let lastCell = '';
  let lastX = 0;
  const move = (ev) => {
    const [dx, dy] = [ev.clientX - start[0], ev.clientY - start[1]];
    lastX = ev.clientX;
    if (!ghost) {
      if (Math.hypot(dx, dy) < 5) return;
      node.setPointerCapture(ev.pointerId);
      node.classList.add('dragging');
      ghost = h('div.ghost', { style: { borderRadius: `${(S.doc.cfg.deck.look !== 'classic' ? 18 : S.doc.cfg.deck.tileRadius) * g.px}px` } });
      screen.append(ghost);
    }
    node.style.transform = `translate(${dx}px, ${dy}px)`;
    const bar = screen.querySelector('.dockbar');
    const r = bar?.getBoundingClientRect();
    const overDock = !portraitEdit() && (r ? ev.clientY > r.top - 10 : g.dockH === 0 && ev.clientY > screen.getBoundingClientRect().bottom - 60 * g.px);
    bar?.classList.toggle('hot', overDock);
    if (overDock) { target = 'dock'; ghost.style.display = 'none'; preview(screen, g, view, null, id); lastCell = ''; return; }
    ghost.style.display = '';
    if (target === 'dock') target = null;
    const b = g.box(t);
    const cell = g.cellAt(b.left + dx + g.cw / 2, b.top + dy + g.ch / 2);
    const row = Math.max(0, Math.min(view.rows - rs, cell.row));
    const col = Math.max(0, Math.min(view.cols - cs, cell.col));
    if (`${row},${col}` === lastCell) return;
    lastCell = `${row},${col}`;
    const res = row === t.row && col === t.col ? null : placeTile(view, id, row, col, rs, cs);
    // a portrait layout has no next page to spill to
    target = res && (!portraitEdit() || !res.spilled.length) ? res : null;
    ghost.classList.toggle('no', !!res && !target);
    preview(screen, g, view, target, id);
    place(ghost, g.box({ ...t, row, col }));
  };
  const up = () => {
    removeEventListener('pointermove', move);
    removeEventListener('pointerup', up);
    removeEventListener('pointercancel', up);
    if (!ghost) return;
    S.tileId = id;
    if (target === 'dock') {
      const bar = screen.querySelector('.dockbar');
      const xs = bar ? [...bar.children].map((n) => { const rr = n.getBoundingClientRect(); return rr.left + rr.width / 2; }) : [];
      const at = xs.findIndex((x) => lastX < x);
      toDock(id, at < 0 ? null : at);
    } else if (target) commitPlace(target);
    renderStage();
    renderPanel();
  };
  addEventListener('pointermove', move);
  addEventListener('pointerup', up);
  addEventListener('pointercancel', up);
}

/** Drags a dock button: drop it on the page to take it out of the dock. */
function dockDrag(e, id, node, g, screen) {
  if (e.button !== 0) return;
  const start = [e.clientX, e.clientY];
  let moved = false;
  let ghost = null;
  let cell = null;
  const move = (ev) => {
    const [dx, dy] = [ev.clientX - start[0], ev.clientY - start[1]];
    if (!moved) { if (Math.hypot(dx, dy) < 5) return; moved = true; node.setPointerCapture(ev.pointerId); node.classList.add('dragging');
      ghost = h('div.ghost', { style: { borderRadius: `${18 * g.px}px` } }); screen.append(ghost); }
    node.style.transform = `translate(${dx}px, ${dy}px)`;
    const sr = screen.getBoundingClientRect();
    const bar = screen.querySelector('.dockbar').getBoundingClientRect();
    if (ev.clientY > bar.top - 10 || page().folder || portraitEdit()) { cell = null; ghost.style.display = 'none'; return; }
    const c = g.cellAt(ev.clientX - sr.left, ev.clientY - sr.top);
    cell = { row: Math.max(0, Math.min(page().rows - 1, c.row)), col: Math.max(0, Math.min(page().cols - 1, c.col)) };
    ghost.style.display = '';
    place(ghost, g.box({ ...cell, rowSpan: 1, colSpan: 1 }));
  };
  const up = () => {
    removeEventListener('pointermove', move);
    removeEventListener('pointerup', up);
    removeEventListener('pointercancel', up);
    if (!moved) return;
    S.tileId = id;
    if (cell) fromDock(id, cell.row, cell.col);
    renderStage();
    renderPanel();
  };
  addEventListener('pointermove', move);
  addEventListener('pointerup', up);
  addEventListener('pointercancel', up);
}

function stretch(e, t, node, g) {
  e.preventDefault();
  e.stopPropagation();
  const box = node.getBoundingClientRect();
  const screen = node.parentElement;
  const view = layout();
  let best = null;
  let last = '';
  const move = (ev) => {
    const cs = Math.max(1, Math.min(view.cols - t.col, Math.round((ev.clientX - box.left + g.gap) / (g.cw + g.gap))));
    const rs = Math.max(1, Math.min(view.rows - t.row, Math.round((ev.clientY - box.top + g.gap) / (g.ch + g.gap))));
    if (`${rs}x${cs}` === last) return;
    last = `${rs}x${cs}`;
    const res = placeTile(view, t.id, t.row, t.col, rs, cs);
    if (!res || (portraitEdit() && res.spilled.length)) return;
    best = res;
    preview(screen, g, view, res, t.id);
    place(node, g.box({ ...t, rowSpan: rs, colSpan: cs }));
  };
  const up = () => {
    removeEventListener('pointermove', move);
    removeEventListener('pointerup', up);
    removeEventListener('pointercancel', up);
    if (best) commitPlace(best);
    renderStage();
  };
  addEventListener('pointermove', move);
  addEventListener('pointerup', up);
  addEventListener('pointercancel', up);
}

function onKey(e) {
  if (!el || !S.doc || document.querySelector('dialog[open]')) return;
  const ctrl = e.ctrlKey || e.metaKey;
  const key = e.key.toLowerCase();
  if (ctrl && key === 's') { e.preventDefault(); save(); return; }
  if (e.target.closest('input, textarea, select, .rec')) return;      // those have their own undo, copy...
  const t = layout().tiles.find((x) => x.id === S.tileId) ?? (portraitEdit() ? null : tile());
  const run = (fn) => { e.preventDefault(); fn(); };
  if (ctrl && key === 'z') run(() => history(e.shiftKey ? 'redo' : 'undo'));
  else if (ctrl && key === 'y') run(() => history('redo'));
  else if (ctrl && key === 'v') run(() => paste());
  else if (t && ctrl && key === 'c') run(() => { S.clip = clone(t); toast('Button copied. Ctrl+V pastes it on any page.'); });
  else if (t && ctrl && key === 'd') run(() => paste(t));
  else if (t && key === 'delete') run(removeTile);
  else if (t && key === 'escape') run(() => select(null));
  else if (t && key.startsWith('arrow') && !ctrl) {
    const [dr, dc] = { arrowup: [-1, 0], arrowdown: [1, 0], arrowleft: [0, -1], arrowright: [0, 1] }[key];
    run(() => {
      const tiles = e.shiftKey ? resize(layout(), t.id, (t.rowSpan ?? 1) + dr, (t.colSpan ?? 1) + dc)
        : moveOrSwap(layout(), t.id, t.row + dr, t.col + dc);
      if (tiles) setLayout(tiles, `${t.id}:arrows`);
    });
  }
}

// ---- top bar ------------------------------------------------------------------------------
function renderBar() {
  if (!el) return;
  const p = profile();
  const dirty = S.doc.dirty;
  window.dispatchEvent(new Event('dm-nav'));   // the sidebar lists the profiles
  fill(el.bar,
    h('h1.title', {}, 'Deck'),
    h('div.pages', { role: 'tablist', 'aria-label': 'Pages' },
      p.pages.filter((pg) => !pg.dock).map((pg) => h('button.tab', { type: 'button', role: 'tab', 'aria-selected': String(pg.id === page().id), 'data-k': `pg-${pg.id}`,
        onclick: () => openPage(pg.id) }, pg.folder && glyph('folder', 14), nameOf(pg))),
      iconButton('add', 'New page', newPage)),
    h('div.end', {},
      S.doc.cfg.deck.look !== 'classic' && button('Wallpaper', () => { S.tileId = null; S.sub = 'style'; renderAll(); }, 'pill soft', { title: 'Look and wallpaper' }),
      button('Add', addDialog, 'pill', { title: 'Add a button or a widget' }),
      iconButton('undo', 'Undo (Ctrl+Z)', () => history('undo'), { disabled: !S.doc.past.length }),
      iconButton('redo', 'Redo (Ctrl+Y)', () => history('redo'), { disabled: !S.doc.future.length }),
      button(S.saving ? 'Saving…' : dirty ? 'Save' : 'Saved', () => save(), 'primary', { disabled: !dirty || S.saving, title: 'Ctrl+S' })));
}

function renderBanner() {
  if (!el) return;
  const changed = S.app && S.app.revision !== S.doc.revision && S.doc.dirty && !S.saving;
  fill(el.banner, changed && h('div.banner', {},
    h('span.grow', {}, 'The deck was also changed on the phone. Your changes here aren’t saved yet.'),
    button('Load the phone’s version', guarded(reload))));
}

const newProfile = () => {
  const n = S.doc.cfg.profiles.length + 1;
  const p = { id: newId('profile_', new Set(S.doc.cfg.profiles.map((x) => x.id))), name: `Profile ${n}`, apps: [],
    pages: [{ id: newId('p', pageIds()), name: 'Main', rows: 3, cols: 5, tiles: [] }] };
  edit(null, (c) => c.profiles.push(p));
  S.pageTab = 'profile';
  openProfile(p.id);
};

/** Puts the ready-made Home page (like a phone's home screen) first in this profile. */
const addHomePage = guarded(async () => {
  const home = (await api('GET', 'templates')).templates.find((tp) => tp.id === 'home');
  if (!home) return;
  const c = copyPage(home.page, S.doc.cfg);
  c.name = 'Home';
  edit(null, () => profile().pages.unshift(c));
  if (home.dock && !dockPage()) {
    const d = copyPage(home.dock, S.doc.cfg);
    d.name = 'Dock';
    edit(null, () => profile().pages.push(d));
  }
  openPage(c.id);
  toast('Home page added in front. Drag things around, or remove what you don’t need.');
});

const newPage = async () => {
  const add = (pg) => { edit(null, () => profile().pages.push(pg)); S.pageTab = 'page'; openPage(pg.id); };
  const id = newId('p', pageIds());
  const n = profile().pages.length + 1;
  const kind = await dialog('New page', (close) => h('div.choices', {},
    [['plain', 'grid_view', 'Empty page', 'Reached by swiping'], ['folder', 'folder', 'Folder page', 'Opened by a button, not by swiping'],
      ['vitals', 'speed', 'PC vitals', 'Ready-made gauges and graphs'], ['template', 'dashboard', 'From a template', 'Media, meetings, streaming, coding…'],
      ['copy', 'copy', 'Copy of this page', nameOf(page())]]
      .map(([v, icon, title, text]) => h('button.choice', { type: 'button', onclick: () => close(v) }, glyph(icon, 24), h('span', {}, h('b', {}, title), text)))));
  if (kind === 'plain') add({ id, name: `Page ${n}`, rows: 3, cols: 5, tiles: [] });
  if (kind === 'folder') {
    add({ id, name: 'Folder', rows: 3, cols: 5, folder: true, tiles: [
      { id: newId('t', tileIds()), row: 0, col: 0, rowSpan: 1, colSpan: 1, label: 'Back', icon: '↩', action: { type: 'back' } }] });
  }
  if (kind === 'copy') { const c = copyPage(page(), S.doc.cfg); c.name = `${nameOf(page())} copy`; add(c); }
  if (kind === 'template') {
    const list = (await api('GET', 'templates')).templates;
    const pick = await dialog('Add a page from a template', (close) => h('div.choices', {}, list.map((tp) =>
      h('button.choice', { type: 'button', onclick: () => close(tp) }, glyph('dashboard', 24), h('span', {}, h('b', {}, tp.name), tp.description)))));
    if (pick) { const c = copyPage(pick.page, S.doc.cfg); c.name = pick.page.name; add(c); }
  }
  if (kind === 'vitals') {
    const r = await api('GET', 'vitals').catch(() => ({ metrics: [] }));
    add(vitalsPage(id, new Set(r.metrics.map((m) => m.key)), tileIds()));
  }
};

// ---- inspector: a button ------------------------------------------------------------------
const PALETTE = ['#1C1C1E', '#8E8E93', '#FFFFFF', '#FF3B30', '#FF375F', '#FF9F0A', '#FFD60A', '#30D158', '#00C7BE', '#64D2FF',
  '#0A84FF', '#5E5CE6', '#BF5AF2', '#AC8E68'];

/** Swatch, hex box and quick colours. "" = the theme's own colour. */
function colorRow(label, hex, fallback, onPick, { required } = {}) {
  return row(label, (id) => {
    const swatch = h('input.swatch', { type: 'color', value: (cssColor(hex) ?? fallback).slice(0, 7).toLowerCase(), 'aria-label': `${label}: pick`,
      oninput: (e) => { box.value = e.target.value.toUpperCase(); box.classList.remove('bad'); onPick(box.value); } });
    const box = h('input.hex', { id, type: 'text', value: hex ?? '', placeholder: required ? '' : 'Theme', 'data-k': label, spellcheck: 'false', maxlength: 9,
      oninput: (e) => {
        const v = e.target.value.trim();
        const css = cssColor(v);
        const ok = css || (!v && !required);
        box.classList.toggle('bad', !ok);
        if (!ok) return;
        if (css) swatch.value = css.slice(0, 7).toLowerCase();
        onPick(v.toUpperCase());
      } });
    const quick = h('div.palette', {}, PALETTE.map((c) => h('button', { type: 'button', title: c, 'aria-label': `${label} ${c}`, style: { background: c },
      onclick: () => { box.value = c; swatch.value = c.toLowerCase(); box.classList.remove('bad'); onPick(c); } })));
    return h('div', {}, h('div.color', {}, swatch, box, !required && button('Theme', () => { box.value = ''; box.classList.remove('bad'); onPick(''); }, 'quiet')), quick);
  });
}

function iconRow(label, key) {
  const t = tile();
  return row(label, (id) => h('div.inline', {},
    h('button.icon-pick', { id, type: 'button', 'data-k': key, onclick: guarded(async () => {
      const icon = await pickIcon(t[key] ?? '');
      if (icon !== undefined) editTile(null, (x) => { x[key] = icon; }, true);
    }) }, t[key] ? drawIcon(t[key], 26, 'currentColor', { threeD: true }) : null, t[key] ? 'Change…' : 'Choose…'),
    t[key] && button('Remove', () => editTile(null, (x) => { x[key] = ''; }, true), 'quiet')));
}

function pickIcon(current) {
  return dialog('Choose an icon', (close) => {
    const grid = h('div.icon-grid');
    const packTabs = h('div.pack-tabs');
    let packs = {};
    let kind = current.startsWith('mi:') ? 'symbols' : current.startsWith('si:') || !current ? 'logos' : 'emoji';
    let query = '';
    const showPack = (name) => {
      grid.replaceChildren(...packs[name].map((i) => h(`button${current === i.icon ? '.on' : ''}`, { type: 'button', title: i.label, 'aria-label': i.label,
        onclick: () => close(i.icon) }, drawIcon(i.icon, 26, 'currentColor'))));
    };
    api('GET', 'icon-packs').then((r) => {
      packs = r.packs;
      const names = Object.keys(packs);
      if (names.length) packTabs.replaceChildren(...names.map((n) => button(n, () => showPack(n), 'quiet')));
    }).catch(() => {});
    const q = () => query.trim().toLowerCase();
    const draw = () => {
      if (kind === 'logos') {
        const list = Object.entries(pack.brands).filter(([slug, b]) => !q() || b.title.toLowerCase().includes(q()) || slug.includes(q()))
          .sort((a, b) => a[1].title.localeCompare(b[1].title));
        grid.replaceChildren(...list.map(([slug, b]) => h(`button.logo${current === `si:${slug}` ? '.on' : ''}`, { type: 'button', title: b.title, 'aria-label': b.title,
          onclick: () => close(`si:${slug}`) }, squircle({ icon: `si:${slug}` }, 38))));
        if (!list.length) grid.append(h('p.hint', {}, 'No logo with that name.'));
      } else if (kind === 'emoji') {
        const list = [...pack.e3d].map((k) => String.fromCodePoint(...k.split('_').map((x) => parseInt(x, 16))));
        grid.replaceChildren(...list.map((x) => h(`button.e3${current === x ? '.on' : ''}`, { type: 'button', 'aria-label': x, title: x, onclick: () => close(x) },
          drawIcon(x, 30, 'currentColor', { threeD: true }))));
      } else {
        const names = Object.keys(pack.icons).filter((n) => n.replaceAll('_', ' ').includes(q()));
        grid.replaceChildren(...names.map((n) => h(`button${current === `mi:${n}` ? '.on' : ''}`, { type: 'button', title: n.replaceAll('_', ' '), 'aria-label': n.replaceAll('_', ' '),
          onclick: () => close(`mi:${n}`) }, glyph(n, 26))));
        if (!names.length) grid.append(h('p.hint', {}, 'No icon with that name. Use a picture, or type an emoji below.'));
      }
    };
    const kinds = h('div');
    const drawKinds = () => kinds.replaceChildren(tabs([['logos', 'App logos'], ['emoji', '3D emoji'], ['symbols', 'Symbols']], kind, (v) => { kind = v; drawKinds(); draw(); }, 'Kind of icon'));
    drawKinds();
    draw();
    const own = h('input', { type: 'text', maxlength: 8, placeholder: 'Win + . opens the emoji list', 'aria-label': 'Emoji or short text',
      value: current.includes(':') ? '' : current });
    return [
      kinds,
      h('input', { type: 'search', placeholder: 'Search logos and symbols', 'aria-label': 'Search icons', autofocus: true, oninput: (e) => { query = e.target.value; draw(); } }),
      packTabs,
      grid,
      h('form.inline', { onsubmit: (e) => { e.preventDefault(); if (own.value.trim()) close(own.value.trim()); } }, own, h('button', { type: 'submit' }, 'Use this text')),
      h('div.actions', {}, button('Cancel', () => close()), button('Use a picture…', guarded(async () => {
        const file = await pickFile('image/*');
        if (!file) return;
        if (file.size > 4 * 1024 * 1024) throw new Error('That picture is larger than 4 MB.');
        close((await api('POST', 'icons', file)).icon);
      }), 'primary'))];
  }, 'wide');
}

function lookTab(t) {
  const deck = S.doc.cfg.deck;
  const theme = themeColors(deck.theme);
  const set = (key) => (v) => editTile(key, (x) => { x[key] = v; });
  const v = layout().tiles.find((x) => x.id === t.id) ?? t;
  const size = (key, d) => {
    const tiles = resize(layout(), t.id, (v.rowSpan ?? 1) + (key === 'rowSpan' ? d : 0), (v.colSpan ?? 1) + (key === 'colSpan' ? d : 0));
    if (tiles) setLayout(tiles); else toast('Another button is in the way, or the page ends here.', 'error');
  };
  const stepper = (label, key) => row(label, (id) => h('div.stepper', {}, button('−', () => size(key, -1), 'icon', { 'aria-label': `${label}: smaller`, 'data-k': `${key}-`, disabled: (v[key] ?? 1) <= 1 }),
    h('output', { id }, v[key] ?? 1), button('+', () => size(key, 1), 'icon', { 'aria-label': `${label}: larger`, 'data-k': `${key}+` })));
  return [
    textRow('Label', t.label, (x) => set('label')(x.slice(0, 40)), { k: 'label', hint: 'Write {name} to show a variable, such as Count: {count}.' }),
    !t.widget && iconRow('Icon', 'icon'),
    h('div.two', {}, stepper('Columns wide', 'colSpan'), stepper('Rows high', 'rowSpan')),
    selectRow('Label position', t.labelPos ?? 'bottom', [['bottom', 'Below the icon'], ['top', 'Above the icon'], ['hidden', 'Hidden'], ['only', 'Label only, no icon']], set('labelPos'), { k: 'labelPos' }),
    switchRow('Bold label', t.bold, set('bold')),
    !t.widget && switchRow('Own icon size', t.iconScale != null, (on) => editTile(null, (x) => { if (on) x.iconScale = deck.iconScale; else delete x.iconScale; }, true)),
    !t.widget && t.iconScale != null && sliderRow('Icon size', t.iconScale, 0.1, 0.9, 0.01, (v) => `${Math.round(v * 100)}%`, set('iconScale'), { k: 'iconScale' }),
    h('h3', {}, 'Colours'),
    colorRow('Background', t.bg, theme.tile, set('bg')),
    colorRow('Text and icon', t.fg, theme.text, set('fg')),
    h('details', { open: !!(t.bg2 || t.borderWidth || t.pressedBg) }, h('summary', {}, 'More: gradient, border, pressed'),
      colorRow('Fade to (gradient)', t.bg2, cssColor(t.bg) ?? theme.tile, set('bg2')),
      sliderRow('Border', t.borderWidth ?? 0, 0, 8, 1, (v) => (v ? `${v} dp` : 'None'), set('borderWidth'), { k: 'borderWidth' }),
      colorRow('Border colour', t.border, theme.accent, set('border')),
      colorRow('While pressed', t.pressedBg, theme.tile, set('pressedBg'))),
    t.action?.type === 'toggle' && [
      h('h3', {}, 'While it is on'),
      h('p.hint', {}, 'Leave these empty to only outline the button.'),
      textRow('Label', t.onLabel, set('onLabel'), { k: 'onLabel' }), iconRow('Icon', 'onIcon'), colorRow('Background while on', t.onBg, theme.accent, set('onBg'))],
  ];
}

const NEEDS_FOCUS = ['hotkey', 'text', 'window'];
async function test(t, action) {
  const types = actionTypes(action);
  if (types.has('system') && !(await confirmBox('Run this now?', 'This action can lock, sleep, sign out, restart or shut down this PC. Save your work first.', 'Run it', true))) return;
  const delay = NEEDS_FOCUS.some((x) => types.has(x)) ? 3 : 0;
  if (delay) toast('Click the window it should act on. It runs in 3 seconds.');
  const r = await api('POST', 'test', { tile: t.id, action, delay });
  if (!r.ok) toast(r.error, 'error');
  else toast(`${S.app?.dryRun ? 'Dry run: keys, sound and apps were only logged.' : 'Done.'}${typeof r.value === 'string' ? ` ${r.value}` : ''}`);
}

function actionTab(t) {
  const key = S.trigger;
  const p = profile();
  const ctx = {
    folders: p.pages.filter((x) => x.folder && !x.dock).map((x) => [x.id, nameOf(x)]),
    profiles: S.doc.cfg.profiles.map((x) => [x.id, nameOf(x)]),
    plugins: S.app?.plugins ?? [],
  };
  const a = t[key];
  return [
    tabs([['action', 'Tap'], ['holdAction', 'Long press'], ['doubleAction', 'Double tap']].map(([k, n]) => [k, t[k] ? `${n} •` : n]), key,
      (v) => { S.trigger = v; renderPanel(); }, 'Gesture'),
    key === 'doubleAction' && a && h('p.hint', {}, 'With a double tap set, a single tap waits about 0.3 seconds to see whether a second one follows.'),
    actionForm(a ?? null, (next, structural) => editTile(key, (x) => { if (next) x[key] = next; else delete x[key]; }, structural), ctx),
    key === 'action' && a && switchRow('Ask before running', t.confirm, (v) => editTile(null, (x) => { x.confirm = v; }), { hint: 'The phone shows “Are you sure?” first.' }),
    key === 'action' && a && !['folder', 'back', 'profile'].includes(a.type) && [
      keysField({ label: 'Keyboard shortcut on this PC', key: 'pcHotkey', hint: 'Optional. Runs this button from any program, such as ctrl+alt+f1. Works after you save.' },
        t.pcHotkey, (keys) => editTile('pcHotkey', (x) => { if (keys.length) x.pcHotkey = keys; else delete x.pcHotkey; })),
      S.app?.hotkeyErrors?.[t.id] && h('p.error', { role: 'alert' }, `This shortcut doesn’t work: ${S.app.hotkeyErrors[t.id]}.`)],
    a && !['folder', 'back', 'profile'].includes(a.type) && button('Test on this PC', guarded(() => test(t, tile()[key]))),
  ];
}

function liveTab(t) {
  const w = t.widget;
  const set = (key) => (v) => editTile(`w-${key}`, (x) => { if (v == null || v === '') delete x.widget[key]; else x.widget[key] = v; });
  const levels = (x, metric, type) => {
    const [warn, crit] = type === 'graph' ? [null, null] : thresholds(metric);
    for (const [k, v] of [['warn', warn], ['crit', crit]]) if (v == null) delete x[k]; else x[k] = v;
  };
  const kind = selectRow('Show as', w?.type ?? '', [['', 'Nothing (a normal button)'], ['gauge', 'Gauge'], ['bar', 'Bar'], ['graph', 'Graph'], ['value', 'Number'],
    ['slider', 'Slider (volume, brightness…)'], ['clock', 'Clock (the phone’s time)']],
  (v) => editTile(null, (x) => {
    const was = x.widget?.type;
    if (!v) delete x.widget;
    else if (v === 'slider') x.widget = { type: 'slider', control: 'volume' };
    else if (v === 'clock') x.widget = { type: 'clock', format: 'HH:mm' };
    else if (x.widget && was !== 'slider' && was !== 'clock') x.widget.type = v;
    else { x.widget = { type: v, metric: 'cpu.usage' }; levels(x.widget, 'cpu.usage', v); }
  }, true), { k: 'wtype', hint: w ? null : 'A live value from this PC instead of the icon. The button can still have actions.' });
  if (!w) return [kind, sourcePart(t)];
  if (w.type === 'slider') {
    return [kind,
      selectRow('Controls', w.control, [['volume', 'The PC’s volume'], ['mic', 'The microphone level'], ['app_volume', 'One app’s volume'], ['brightness', 'Screen brightness']],
        (v) => editTile(null, (x) => { x.widget = { type: 'slider', control: v, ...(v === 'app_volume' ? { app: 'spotify.exe' } : {}) }; }, true), { k: 'wctl',
          hint: 'Slide on the phone to change it. Brightness works for laptop screens and monitors with DDC/CI on.' }),
      w.control === 'app_volume' && textRow('App', w.app, (v) => set('app')(v.trim().toLowerCase()), { k: 'wapp', hint: 'Its exe name, such as spotify.exe.' }),
      colorRow('Colour', w.color, themeColors(S.doc.cfg.deck.theme).accent, set('color'))];
  }
  if (w.type === 'clock') {
    return [kind, selectRow('Format', w.format ?? 'HH:mm', [['HH:mm', '14:05'], ['HH:mm:ss', '14:05:09'], ['h:mm a', '2:05 PM'], ['EEE d MMM', 'Sat 20 Dec']],
      set('format'), { k: 'wfmt', hint: 'The time comes from the phone, so it works without the PC.' })];
  }
  const groups = new Map();
  for (const m of live.metas.values()) {
    const g = m.key.startsWith('cpu.core.') ? 'CPU cores' : m.group || 'Other';
    groups.set(g, [...(groups.get(g) ?? []), m]);
  }
  const meta = live.metas.get(w.metric);
  return [
    kind,
    row('Value', (id) => {
      const s = h('select', { id, 'data-k': 'metric', onchange: (e) => editTile(null, (x) => {
        x.widget.metric = e.target.value;
        delete x.widget.max;
        levels(x.widget, e.target.value, w.type);
      }, true) },
      !meta && h('option', { value: w.metric }, live.metas.size ? `${w.metric} (not reported right now)` : w.metric),
      [...groups].map(([g, list]) => h('optgroup', { label: g }, list.map((m) => h('option', { value: m.key }, m.label)))));
      s.value = w.metric;
      return s;
    }, /^cpu\.(temp|power|clock)$/.test(w.metric) ? 'Needs LibreHardwareMonitor running on this PC. See Settings.' : null),
    h('div.two', {}, numberRow('Amber from', w.warn, set('warn'), { k: 'warn', empty: true, step: 'any' }), numberRow('Red from', w.crit, set('crit'), { k: 'crit', empty: true, step: 'any' })),
    h('p.hint', {}, 'Make red lower than amber when low values are the bad ones, such as a battery.'),
    numberRow('Full scale', w.max, set('max'), { k: 'max', empty: true, min: 0, step: 'any', placeholder: meta?.max ? String(meta.max) : 'Automatic' }),
    w.type === 'graph' && sliderRow('Time shown', w.span ?? 60, 10, 120, 5, (v) => `${v} s`, set('span'), { k: 'span' }),
    colorRow('Normal colour', w.color, themeColors(S.doc.cfg.deck.theme).accent, set('color')),
  ];
}

/** "Look follows the PC": the tile's label, picture, colours or on/off come from the PC. */
function sourcePart(t) {
  const lv = t.live;
  const src = lv?.source ?? '';
  const setLive = (fn, structural) => editTile(structural ? null : 'live', (x) => { fn(x.live); }, structural);
  const plugin = catalog.statuses.find((x) => x.source === src);
  const options = [['', 'Nothing'], ['now_playing', 'The song or video playing on the PC'], ['var', 'A variable'], ['script', 'A script’s output'],
    ...catalog.statuses.map((x) => [x.source, x.label])];
  if (src && !options.some((o) => o[0] === src)) options.push([src, `${src} (plugin off or missing)`]);
  const pick = selectRow('Look follows', src, options, (v) => editTile(null, (x) => {
    if (!v) delete x.live;
    else if (v === 'var') x.live = { source: 'var', name: 'count', format: `${x.label || 'Count'}: {count}` };
    else if (v === 'script') x.live = { source: 'script', shell: 'powershell', code: '(Get-Date).ToString("HH:mm")', every: 10 };
    else x.live = { source: v, ...(v.includes('.') ? { args: {} } : {}) };
  }, true), { k: 'lsrc', hint: 'The PC updates the button while a phone is connected. Its actions stay as they are.' });
  if (!lv) return [h('h3', {}, 'From the PC'), pick];
  return [h('h3', {}, 'From the PC'), pick,
    src === 'now_playing' && h('p.hint', {}, 'Shows the title, the artist and the cover. It is “on” while something plays. Give it Media > Play / pause as its action.'),
    src === 'var' && [
      textRow('Variable', lv.name, (v) => setLive((l) => { l.name = v.trim(); }), { k: 'lvar' }),
      textRow('Text', lv.format, (v) => setLive((l) => { l.format = v; }), { k: 'lfmt', hint: 'Write {name} where the value goes. A variable that is on or off also lights the button up.' })],
    src === 'script' && [
      selectRow('Run', lv.shell ?? 'powershell', [['powershell', 'PowerShell'], ['cmd', 'Command Prompt'], ['python', 'Python']], (v) => setLive((l) => { l.shell = v; }, true), { k: 'lsh' }),
      areaRow('Code', lv.code, (v) => setLive((l) => { l.code = v; }), { k: 'lcode', rows: 5, mono: true,
        hint: 'Its last line becomes the label. Or print JSON such as {"label": "Up", "on": true, "bg": "#2E7D32"}.' })],
    (src === 'script' || plugin) && sliderRow('Every', lv.every ?? plugin?.every ?? 5, 1, 300, 1, (v) => `${v} s`, (v) => setLive((l) => { l.every = v; }), { k: 'levery' }),
    plugin && plugin.hint && h('p.hint', {}, plugin.hint),
    plugin && plugin.fields.map((f) => {
      const val = lv.args?.[f.key] ?? f.default;
      const put = (v) => setLive((l) => { l.args = { ...(l.args ?? {}), [f.key]: v }; });
      if (f.kind === 'choice') return selectRow(f.label, val, f.options, put, { k: `la-${f.key}`, hint: f.hint });
      if (f.kind === 'switch') return switchRow(f.label, val, put, { k: `la-${f.key}`, hint: f.hint });
      if (f.kind === 'number') return numberRow(f.label, val, put, { k: `la-${f.key}`, min: f.min, max: f.max, step: 'any', hint: f.hint });
      return textRow(f.label, val, put, { k: `la-${f.key}`, hint: f.hint });
    })];
}

// ---- inspector: page, profile, style --------------------------------------------------------
function pageTab() {
  const pg = page();
  const p = profile();
  const i = p.pages.indexOf(pg);
  const set = (key, fn, structural) => edit(`${pg.id}:${key}`, () => fn(page()), structural);
  const upright = portraitEdit();
  const g0 = upright ? pg.portrait : pg;
  const grid = (key) => (v) => {
    const next = { rows: g0.rows, cols: g0.cols, [key]: v };
    if (gridFits(layout(), next.rows, next.cols)) set(key, (x) => { (upright ? x.portrait : x)[key] = v; });
    else toast('Some buttons would fall off. Move or delete them first.', 'error');
  };
  const move = (d) => edit(null, () => { const [x] = profile().pages.splice(i, 1); profile().pages.splice(i + d, 0, x); }, true);
  return [
    textRow('Name', pg.name, (v) => set('name', (x) => { x.name = v; }), { k: 'pname' }),
    upright && h('p.hint', {}, 'Rows and columns of the portrait layout (the phone held upright).'),
    h('div.two', {}, numberRow('Rows', g0.rows, grid('rows'), { k: 'rows', min: 1, max: MAX_GRID }), numberRow('Columns', g0.cols, grid('cols'), { k: 'cols', min: 1, max: MAX_GRID })),
    switchRow('Folder page', pg.folder, (v) => {
      if (v && p.pages.filter((x) => !x.folder).length === 1) { toast('A profile needs at least one page that isn’t a folder.', 'error'); renderPanel(); return; }
      set(null, (x) => { x.folder = v; }, true);
    }, { hint: 'Hidden from swiping. A button with the action “Open a folder page” opens it.' }),
    h('div.inline', {}, button('Move left', () => move(-1), '', { disabled: i === 0 }), button('Move right', () => move(1), '', { disabled: i === p.pages.length - 1 })),
    h('div.inline', {}, button('Delete page', async () => {
      if (p.pages.filter((x) => !x.folder && x !== pg).length === 0) { toast('A profile needs at least one page that isn’t a folder.', 'error'); return; }
      if (pg.tiles.length && !(await confirmBox(`Delete “${nameOf(pg)}”?`, `Its ${pg.tiles.length} buttons go with it. Undo brings it back until you close this window.`, 'Delete page', true))) return;
      edit(null, () => profile().pages.splice(i, 1));
      openPage(profile().pages[Math.max(0, i - 1)].id);
    }, 'danger')),
    h('h3', {}, 'Keyboard'),
    h('p.hint', {}, 'Arrows move the selected button, Shift+arrows resize it. Ctrl+C, Ctrl+V and Ctrl+D copy, paste and duplicate. Delete removes it.'),
  ];
}

function profileTab() {
  const p = profile();
  const cfg = S.doc.cfg;
  return [
    textRow('Name', p.name, (v) => edit(`${p.id}:name`, () => { profile().name = v; }), { k: 'prname' }),
    switchRow('Use when nothing else fits', cfg.activeProfile === p.id, (v) => { if (v) edit(null, (c) => { c.activeProfile = p.id; }, true); else renderPanel(); }, { hint: 'One profile is always the default.' }),
    areaRow('Switch to it when one of these apps is in front', (p.apps ?? []).join('\n'), (s) => edit(`${p.id}:apps`, () => {
      profile().apps = s.split(/[\n,]/).map((x) => x.trim().toLowerCase()).filter(Boolean);
    }), { k: 'apps', rows: 3, hint: 'One per line, such as obs64.exe or code.exe. Task Manager > Details shows the names.' }),
    areaRow('…or when the window title contains', (p.titles ?? []).join('\n'), (s) => edit(`${p.id}:titles`, () => {
      const list = s.split('\n').map((x) => x.trim()).filter(Boolean);
      if (list.length) profile().titles = list; else delete profile().titles;
    }), { k: 'titles', rows: 2, hint: 'One per line, such as YouTube or *- Visual Studio Code. With apps above too, both must match. Microsoft Store apps work too.' }),
    S.app?.foreground && h('p.hint', {}, `In front just now: ${S.app.foreground}${S.app.title ? ` — “${S.app.title}”` : ''}`),
    h('div.inline', {}, button('Duplicate profile', () => {
      const copy = copyProfile(p, cfg, `${nameOf(p)} copy`);
      edit(null, (c) => c.profiles.push(copy));
      openProfile(copy.id);
    }), button('Delete profile', async () => {
      if (!(await confirmBox(`Delete “${nameOf(p)}”?`, `All ${p.pages.length} pages go with it. Undo brings it back until you close this window.`, 'Delete profile', true))) return;
      edit(null, (c) => {
        c.profiles = c.profiles.filter((x) => x.id !== p.id);
        if (c.activeProfile === p.id) c.activeProfile = c.profiles[0].id;
      });
      openProfile(S.doc.cfg.activeProfile);
    }, 'danger', { disabled: cfg.profiles.length === 1 })),
  ];
}

function styleTab() {
  const d = S.doc.cfg.deck;
  const set = (key) => (v) => edit(`deck:${key}`, (c) => { c.deck[key] = v; });
  const pct = (v) => `${Math.round(v * 100)}%`;
  const dp = (v) => `${v} dp`;
  const custom = (key, label) => colorRow(label, d.theme.custom[key], themeColors(d.theme)[key], (v) => edit(`theme:${key}`, (c) => { c.deck.theme.custom[key] = v; }), { required: true });
  return [
    h('h3.first', {}, 'Look'),
    tabs([['springboard', 'Icons on a wallpaper'], ['classic', 'Classic tiles']], d.look === 'classic' ? 'classic' : 'springboard',
      (v) => edit(null, (c) => { c.deck.look = v; }, true), 'Look'),
    d.look !== 'classic' && h('div.walls', {}, ...WALLS.map(([k, name]) => h('button.wallpick', { type: 'button', 'aria-pressed': String(d.wallpaper === k),
      onclick: () => edit(null, (c) => { c.deck.wallpaper = k; }, true) },
    k === 'none' ? h('span.th.plain', {}) : k === 'photo' ? h('span.th.plain', {}, glyph('photo_camera', 20)) : h('span.th', { style: { backgroundImage: `url(wall_${k}.webp)` } }), name))),
    d.look !== 'classic' && d.wallpaper === 'photo' && h('p.hint', {}, 'Pick the photo on the phone: Edit, then Wallpaper. It stays on the phone.'),
    d.look !== 'classic' && button('Add the Home page', addHomePage, '', { title: 'A ready-made first page: now playing, PC stats, sound and app logos' }),
    h('h3', {}, 'Colours'),
    selectRow('Theme', d.theme.mode, [['amoled', 'Black (best for OLED)'], ['dark', 'Dark'], ['light', 'Light'], ['dynamic', 'Phone wallpaper (Android 12+)'], ['custom', 'My own colours']],
      (v) => edit(null, (c) => { c.deck.theme.mode = v; }, true), { k: 'theme' }),
    d.theme.mode === 'dynamic' && h('p.hint', {}, 'The phone picks the colours, so this preview shows the dark theme.'),
    d.theme.mode === 'custom' && [custom('background', 'Page'), custom('tile', 'Buttons'), custom('text', 'Text'), custom('accent', 'Accent')],
    h('h3', {}, 'Sizes'),
    sliderRow('Icon size', d.iconScale, 0.05, 0.9, 0.01, pct, set('iconScale'), { k: 's1' }),
    sliderRow('Label size', d.labelScale, 0.04, 0.4, 0.01, pct, set('labelScale'), { k: 's2' }),
    sliderRow('Corner radius', d.tileRadius, 0, 64, 1, dp, set('tileRadius'), { k: 's3' }),
    sliderRow('Space between buttons', d.tileSpacing, 0, 48, 1, dp, set('tileSpacing'), { k: 's4' }),
    sliderRow('Space around the page', d.pagePadding, 0, 64, 1, dp, set('pagePadding'), { k: 's5' }),
    selectRow('Button shape', String([0, 1, 1.5, 0.75].includes(d.tileAspect) ? d.tileAspect : 'other'), [['0', 'Fill the screen'], ['1', 'Square'], ['1.5', 'Wide (3:2)'], ['0.75', 'Tall (3:4)'],
      ...([0, 1, 1.5, 0.75].includes(d.tileAspect) ? [] : [['other', `Set on the phone (${d.tileAspect})`]])],
    (v) => { if (v !== 'other') set('tileAspect')(Number(v)); }, { k: 'aspect' }),
    switchRow('Show labels', d.showLabels, set('showLabels')),
    h('h3', {}, 'Touch'),
    switchRow('Vibrate on press', d.haptics, set('haptics')),
    switchRow('Click sound', d.clickSound, set('clickSound')),
    switchRow('React on touch, not on release', d.fireOnDown, set('fireOnDown'), { hint: 'Faster, but swiping can press a button by accident.' }),
    switchRow('Keep the phone’s screen on', d.keepScreenOn, set('keepScreenOn')),
  ];
}

/** What a link, app or file button opens, editable right under its name (also on the phone's editor). */
function quickOpens(t) {
  const a = t.action;
  const field = { open_url: ['Link', 'url', 'https://…'], launch: ['App', 'path', 'chrome, notepad.exe or C:\\…\\app.exe'],
    open_path: ['Opens', 'path', 'C:\\Users\\…\\Documents'] }[a?.type];
  if (!field) return null;
  const [label, key, hint] = field;
  const fix = (v) => (key === 'url' && v && !/^[a-z][\w+.-]*:/i.test(v) && !v.startsWith('/') ? `https://${v}` : v.trim().replace(/^"|"$/g, ''));
  return h('div.gr', {}, h('span', {}, label), h('input.nmi', { value: a[key] ?? '', 'data-k': `open-${key}`, 'aria-label': label,
    placeholder: hint, spellcheck: 'false',
    onchange: (e) => editTile('action', (x) => { x.action[key] = fix(e.target.value); }) }));
}

/** A short line saying what an action does, for the inspector's rows. */
function summary(a) {
  if (!a) return 'Nothing';
  const KIND = { open_url: 'Open link', launch: 'Start app', open_path: 'Open', hotkey: 'Press keys', text: 'Type text', media: 'Media',
    volume: 'Volume', toggle: 'Switch', system: 'Power', script: 'Script', window: 'Window', multi: 'Several steps', folder: 'Open folder page',
    back: 'Go back', profile: 'Switch profile', timer: 'Timer', stopwatch: 'Stopwatch', counter: 'Counter', trackpad: 'Trackpad', phone_settings: 'Phone Settings', kbd_light: 'Keyboard light', delay: 'Wait', mouse: 'Mouse',
    clipboard: 'Clipboard', audio_device: 'Audio device', app_volume: 'App volume', brightness: 'Brightness', set_var: 'Variable', if: 'If … then' };
  const name = KIND[a.type] ?? catalog.actions.find((x) => x.type === a.type)?.label ?? a.type;
  const detail = a.url ?? a.path ?? (Array.isArray(a.keys) && a.keys.length ? a.keys.join(' + ') : null) ?? a.text ?? a.op ?? a.sense ?? a.app ??
    (a.type === 'multi' ? `${a.steps?.length ?? 0} steps` : null) ?? (a.seconds ? `${Math.round(a.seconds / 60)} min` : null);
  return detail ? `${name} · ${String(detail).slice(0, 40)}` : name;
}

// The inspector, like iPhone Settings: a short list; rows with › open a page of their own (S.sub).
const group = (...rows) => h('div.grp', {}, ...rows.flat().filter(Boolean));
const navRow = (icon, color, label, value, onclick) => h('button.gr.nav', { type: 'button', onclick },
  icon && h('span.gi', { style: { background: color } }, glyph(icon, 16)), h('span', {}, label), h('em.clip', {}, value ?? ''), glyph('chevron_right', 18));
function subPage(title, back, body) {
  return [h('div.subh', {}, button('‹ ' + back, () => { S.sub = null; renderPanel(); }, 'quiet back'), h('b', {}, title)), h('div.body', {}, body)];
}

function renderPanel() {
  if (!el) return;
  const t = tile();
  if (!t) {
    if (S.sub) {
      const [title, body] = { page: ['This page', pageTab], profile: ['Profile', profileTab], style: ['Look and wallpaper', styleTab], view: ['Preview', viewTab] }[S.sub] ?? [];
      if (body) { fill(el.panel, subPage(title, 'Back', body())); return; }
      S.sub = null;
    }
    const d = S.doc.cfg.deck;
    fill(el.panel,
      h('div.pempty', {}, glyph('touch_app', 34), h('b', {}, 'Pick something on the deck'), h('span', {}, 'Then change its name, size and what it does here.'),
        button('Add to the deck', addDialog, 'pill')),
      group(
        navRow('grid_view', '#0A84FF', 'This page', `${nameOf(page())} · ${page().cols}×${page().rows}`, () => { S.sub = 'page'; renderPanel(); }),
        navRow('person', '#FF9F0A', 'Profile', nameOf(profile()), () => { S.sub = 'profile'; renderPanel(); }),
        navRow('palette', '#BF5AF2', 'Look and wallpaper', d.look === 'classic' ? 'Classic tiles' : (d.wallpaper[0].toUpperCase() + d.wallpaper.slice(1)), () => { S.sub = 'style'; renderPanel(); }),
        navRow('smartphone', '#30D158', 'Preview', S.portrait ? 'Held upright' : 'Held sideways', () => { S.sub = 'view'; renderPanel(); })),
      d.look !== 'classic' && !profile().pages.some((x) => x.id.endsWith('home') || x.name === 'Home') &&
        group(navRow('home', '#FF375F', 'Add the Home page', 'Like the prototype', addHomePage)));
    return;
  }
  const back = t.label || 'Button';
  if (S.sub === 'look') { fill(el.panel, subPage('Look', back, lookTab(t))); return; }
  if (S.sub === 'live') { fill(el.panel, subPage('Live data', back, liveTab(t))); pollVitals().catch(() => {}); return; }
  if (S.sub?.startsWith('act:')) {
    S.trigger = S.sub.slice(4);
    fill(el.panel, subPage({ action: 'Tap', holdAction: 'Long press', doubleAction: 'Double tap' }[S.trigger], back, actionTab(t)));
    return;
  }
  S.sub = null;
  const view = layout();
  const docked = inDock(t.id);
  const [rs, cs] = [t.rowSpan ?? 1, t.colSpan ?? 1];
  const sizes = [[1, 1, 'Small'], [1, 2, 'Wide'], [2, 2, 'Big'], [2, 1, 'Tall'], [2, 4, 'Large']]
    .filter(([r, c]) => r <= view.rows && c <= view.cols);
  const resizeTo = (r, c) => {
    const res = placeTile(view, t.id, Math.min(t.row, view.rows - r), Math.min(t.col, view.cols - c), r, c);
    if (!res || (portraitEdit() && res.spilled.length)) { toast('That size doesn’t fit here.', 'error'); return; }
    commitPlace(res);
    renderAll();
  };
  const kind = t.widget ? `${{ gauge: 'Gauge', bar: 'Bar', graph: 'Graph', value: 'Number', slider: 'Slider', clock: 'Clock', rings: 'PC rings' }[t.widget.type] ?? 'Widget'}`
    : t.live?.source === 'now_playing' ? 'Now playing' : t.action ? summary(t.action).split(' · ')[0] : 'Does nothing yet';
  const where = docked ? 'In the dock' : `${nameOf(page())} · row ${t.row + 1}, col ${t.col + 1}`;
  const go = (sub) => () => { S.sub = sub; renderPanel(); };
  fill(el.panel,
    h('div.ih', {}, squircle(t, 58), h('div.grow', {}, h('b.clip', {}, t.label || t.widget?.metric || 'Button'), h('span.clip', {}, kind)),
      button('✕', () => select(null), 'icon', { title: 'Close (Esc)', 'aria-label': 'Close' })),
    group(
      h('div.gr', {}, h('span', {}, 'Name'), h('input.nmi', { value: t.label ?? '', 'data-k': 'name', 'aria-label': 'Name', maxlength: 40,
        oninput: (e) => editTile('label', (x) => { x.label = e.target.value; }) })),
      quickOpens(t),
      !t.widget && h('button.gr.nav', { type: 'button', onclick: async () => { const icon = await pickIcon(t.icon ?? ''); if (icon != null) editTile(null, (x) => { x.icon = icon; }, true); } },
        h('span', {}, 'Icon'), h('em', {}, t.icon ? squircle(t, 24) : 'None'), glyph('chevron_right', 18)),
      h('div.gr', {}, h('span', {}, 'Where'), h('em.clip', {}, where))),
    h('p.gh', {}, docked ? 'Dock' : 'Size'),
    docked ? group(h('div.gr', {}, h('span.grow', {}, 'Shown under every page'), button('Move to the page', () => { fromDock(t.id); renderAll(); }, 'pill soft sm')))
      : h('div.szs', {}, ...sizes.map(([r, c, n]) => h(`button${r === rs && c === cs ? '.cur' : ''}`, { type: 'button', onclick: () => resizeTo(r, c) },
        h('span.gl', { style: { gridTemplateColumns: `repeat(${c}, auto)` } }, ...Array.from({ length: r * c }, () => h('i'))), n)),
      !sizes.some(([r, c]) => r === rs && c === cs) && h('button.cur', { type: 'button' }, h('b', {}, `${cs}×${rs}`), 'Custom'),
      !t.widget && !portraitEdit() && h('button', { type: 'button', title: 'Show it under every page', onclick: () => { toDock(t.id); renderAll(); } },
        h('span.gl.dk', {}, h('i'), h('i'), h('i')), 'Dock')),
    h('p.gh', {}, 'What it does'),
    group(
      t.widget ? navRow('monitoring', '#30D158', t.widget.type === 'slider' ? 'Controls' : 'Shows', t.widget.type === 'slider' ? (t.widget.control ?? 'volume') : (t.widget.metric ?? ''), go('live')) : null,
      navRow('touch_app', '#0A84FF', 'Tap', summary(t.action), go('act:action')),
      navRow('back_hand', '#FF9F0A', 'Hold', summary(t.holdAction), go('act:holdAction')),
      navRow('ads_click', '#30D158', 'Double tap', summary(t.doubleAction), go('act:doubleAction')),
      !t.widget && navRow('sensors', '#5E5CE6', 'Live data', t.live ? ({ now_playing: 'Now playing', var: 'Variable', script: 'Script' }[t.live.source] ?? t.live.source) : 'None', go('live'))),
    group(
      h('div.gr', {}, h('span.grow', {}, 'Ask before running'), h('input.toggle', { type: 'checkbox', checked: !!t.confirm, 'aria-label': 'Ask before running',
        onchange: (e) => editTile(null, (x) => { x.confirm = e.target.checked; }) })),
      navRow('palette', '#BF5AF2', 'Colours and label', t.bg ? t.bg : 'Automatic', go('look'))),
    h('div.ibtns', {}, t.action && button('Try it', guarded(() => test(t, t.action)), 'pill'),
      button('Duplicate', () => paste(t), 'pill soft'), button('Remove', removeTile, 'pill soft red')));
}

function viewTab() {
  const pg = page();
  const missing = S.portrait ? unplaced(pg) : [];
  return [
    tabs([['land', 'Held sideways'], ['port', 'Held upright']], S.portrait ? 'port' : 'land', (v) => { S.portrait = v === 'port'; S.tileId = null; renderAll(); }, 'Phone orientation'),
    S.portrait && !pg.portrait && h('p.hint', {}, 'This page has no upright layout, so the phone shows the sideways one turned.'),
    S.portrait && !pg.portrait && button('Make an upright layout', () => {
      edit(null, () => { page().portrait = transposed(page()); }, true);
      renderAll();
      toast('This page now has its own upright layout. Arrange it here; sideways stays as it was.');
    }),
    S.portrait && pg.portrait && button('Remove the upright layout', guarded(async () => {
      if (!(await confirmBox('Remove the upright layout?', 'The phone then shows the sideways layout when held upright.', 'Remove'))) return;
      edit(null, () => { delete page().portrait; }, true);
      renderAll();
    }), 'quiet'),
    missing.length > 0 && h('p', {}, `Not shown upright: ${missing.length}`),
    missing.length > 0 && button('Place them', () => {
      edit(null, () => {
        const view = portraitView(page());
        for (const t of unplaced(page())) {
          const spot = findFree(view, 1, 1);
          if (!spot) break;
          page().portrait.place[t.id] = [spot.row, spot.col, 1, 1];
          view.tiles.push({ ...t, ...spot, rowSpan: 1, colSpan: 1 });
        }
      }, true);
      if (unplaced(page()).length) toast('No room for all of them. Make the upright grid larger.', 'error');
      renderAll();
    }),
    switchRow('Show switches as on', S.showOn, (v) => { S.showOn = v; drawTiles(); }, { hint: 'To see how a switch looks while it is on.' }),
  ];
}

function renderTools() {
  if (!el) return;
  fill(el.tools,
    h('span.hint.drag', {}, S.portrait ? 'Held upright. ' : '', 'Drag anything to move it. Pull the blue corner to resize. Drop a button on the dock to keep it on every page.'),
    S.clip && button('Paste button', () => paste(), 'pill soft sm'));
}

function renderAll() {
  renderBar();
  renderBanner();
  renderTools();
  renderStage();
  renderPanel();
}

// ---- page life cycle ----------------------------------------------------------------------
let observer = null;
export async function open(main, app) {
  S.app = app;
  if (!S.doc || (!S.doc.dirty && S.doc.revision !== app.revision)) await load();
  el = { bar: h('header.bar'), banner: h('div'), stage: h('div.stage'), tools: h('div.tools'), panel: h('aside.panel', { 'aria-label': 'Inspector' }) };
  main.replaceChildren(h('div.deck', {}, h('div.canvas', {}, el.bar, el.banner, el.stage, el.tools), el.panel));
  renderAll();
  api('GET', 'catalog').then((c) => { catalog = c; if (tile() && S.tab === 'live') renderPanel(); }).catch(() => {});
  observer = new ResizeObserver(() => renderStage());
  observer.observe(el.stage);
  pollVitals().catch(() => {});
}
export function close() {
  observer?.disconnect();
  el = null;
}

addEventListener('keydown', onKey);
addEventListener('beforeunload', (e) => { if (isDirty()) e.preventDefault(); });
