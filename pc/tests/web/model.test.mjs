// node --test tests/web/model.test.mjs     (also run by pytest when node is installed: test_web.py)
import assert from 'node:assert/strict';
import { test } from 'node:test';
import * as M from '../../deskmat/companion/web/model.js';

const page = () => ({
  id: 'p', rows: 2, cols: 3, tiles: [
    { id: 'a', row: 0, col: 0 }, { id: 'b', row: 0, col: 1 }, { id: 'wide', row: 1, col: 0, rowSpan: 1, colSpan: 2 }],
});
const at = (tiles, id) => { const t = tiles.find((x) => x.id === id); return [t.row, t.col]; };

test('moving, swapping and refusing', () => {
  assert.deepEqual(at(M.moveOrSwap(page(), 'a', 0, 2), 'a'), [0, 2]);
  const swapped = M.moveOrSwap(page(), 'a', 0, 1);
  assert.deepEqual([at(swapped, 'a'), at(swapped, 'b')], [[0, 1], [0, 0]]);
  assert.equal(M.moveOrSwap(page(), 'a', 1, 0), null);       // the wide tile doesn't fit in a's place
  assert.equal(M.moveOrSwap(page(), 'a', 5, 5), null);
  assert.deepEqual(at(M.moveOrSwap(page(), 'wide', 1, 1), 'wide'), [1, 1]);
});

test('resizing, free spots and grid size', () => {
  assert.equal(M.resize(page(), 'a', 1, 2), null);
  assert.equal(M.resize(page(), 'wide', 1, 3).length, 3);
  assert.equal(M.resize(page(), 'a', 0, 1), null);
  assert.deepEqual(M.findFree(page()), { row: 0, col: 2 });
  assert.deepEqual(M.findFree(page(), 2, 1), { row: 0, col: 2 });
  assert.equal(M.findFree(page(), 2, 2), null);
  assert.equal(M.gridFits(page(), 2, 2), true);
  assert.equal(M.gridFits(page(), 1, 3), false);
  assert.equal(M.gridFits(page(), 2, 13), false);
});

test('undo groups typing, and saving keeps later edits dirty', () => {
  const d = new M.Doc({ n: '' }, 1);
  d.edit('label', (c) => { c.n = 'a'; }, 1000);
  d.edit('label', (c) => { c.n = 'ab'; }, 1500);
  d.edit('label', (c) => { c.n = 'abc'; }, 9000);
  assert.equal(d.edit('label', () => {}), false);
  assert.equal(d.past.length, 2);
  d.undo(); assert.equal(d.cfg.n, 'ab');
  d.undo(); assert.equal(d.cfg.n, ''); assert.equal(d.dirty, false);
  d.redo(); assert.equal(d.cfg.n, 'ab');
  const sent = JSON.stringify(d.cfg);
  d.edit(null, (c) => { c.n = 'later'; });
  d.markSaved(sent, 2);
  assert.equal(d.dirty, true);
  d.undo(); assert.equal(d.dirty, false);
});

test('copying a profile gives new ids and keeps its folders together', () => {
  const cfg = { profiles: [{ id: 'x', name: 'X', apps: ['a.exe'], pages: [
    { id: 'm', rows: 1, cols: 1, tiles: [{ id: 't', row: 0, col: 0, action: { type: 'folder', page: 'f' } }] },
    { id: 'f', folder: true, rows: 1, cols: 1, tiles: [{ id: 'u', row: 0, col: 0 }] }] }] };
  const p = M.copyProfile(cfg.profiles[0], cfg, 'Y');
  assert.deepEqual([p.name, p.apps], ['Y', []]);
  assert.equal(p.pages[0].tiles[0].action.page, p.pages[1].id);
  const ids = [p, cfg.profiles[0]].flatMap((x) => [x.id, ...x.pages.flatMap((g) => [g.id, ...g.tiles.map((t) => t.id)])]);
  assert.equal(new Set(ids).size, ids.length);
});

test('numbers look the same as on the phone', () => {
  const f = M.format;
  assert.deepEqual(
    [f(42.4, '%'), f(61.6, '°C'), f(7.25, 'W'), f(3400, 'MHz'), f(1536, 'B/s'), f(90061, 's'), f(null, '%'), f(21.5, 'fps')],
    ['42%', '62°', '7.3 W', '3.40 GHz', '1.5 KB/s', '1d 1h', '—', '21.5 fps']);
  assert.deepEqual([M.level(95, 70, 90), M.level(75, 70, 90), M.level(10, 30, 15), M.level(50, 30, 15)], [2, 1, 2, 0]);
  assert.deepEqual([M.niceCeil(0), M.niceCeil(130), M.niceCeil(420), M.niceCeil(501)], [1, 200, 500, 1000]);
  assert.deepEqual([M.cssColor('#80112233'), M.cssColor('#112233'), M.cssColor('red'), M.cssColor('')],
    ['#11223380', '#112233', null, null]);
});

test('the vitals page uses what this PC reports', () => {
  const p = M.vitalsPage('p1', new Set(['cpu.usage', 'ram.usage', 'ram.used', 'net.up', 'net.down', 'uptime']), []);
  assert.equal(M.isValid(p), true);
  assert.deepEqual(p.tiles.map((t) => t.widget.metric),
    ['cpu.usage', 'ram.usage', 'cpu.usage', 'net.down', 'ram.used', 'net.up', 'uptime']);
});

test('nested action types are found', () => {
  const a = { type: 'toggle', on: { type: 'multi', steps: [{ type: 'system' }] }, off: { type: 'text' } };
  assert.deepEqual([...M.actionTypes(a)].sort(), ['multi', 'system', 'text', 'toggle']);
});

test('copies do not take the PC shortcut along', () => {
  const tile = { id: 't', row: 0, col: 0, pcHotkey: ['ctrl', 'f1'] };
  const cfg = { profiles: [{ id: 'x', name: 'X', pages: [{ id: 'm', rows: 1, cols: 1, tiles: [tile] }] }] };
  assert.equal(M.copyPage(cfg.profiles[0].pages[0], cfg).tiles[0].pcHotkey, undefined);
  assert.equal(M.copyProfile(cfg.profiles[0], cfg, 'Y').pages[0].tiles[0].pcHotkey, undefined);
  assert.deepEqual(tile.pcHotkey, ['ctrl', 'f1']);
});

test('portrait layouts', () => {
  const p = page();
  assert.equal(M.portraitView(p), p);                       // none: the page itself
  p.portrait = M.transposed(p);
  assert.deepEqual([p.portrait.rows, p.portrait.cols], [3, 2]);
  const v = M.portraitView(p);
  assert.ok(M.isValid(v));
  assert.deepEqual(at(v.tiles, 'wide'), [0, 1]);
  assert.deepEqual([v.tiles.find((t) => t.id === 'wide').rowSpan, v.tiles.find((t) => t.id === 'wide').colSpan], [2, 1]);
  const moved = M.moveOrSwap(v, 'a', 2, 0);
  M.setPortraitPlace(p, moved);
  assert.deepEqual(p.portrait.place.a, [2, 0, 1, 1]);
  assert.deepEqual(at(p.tiles, 'a'), [0, 0]);                // landscape untouched
  delete p.portrait.place.b;
  assert.deepEqual(M.unplaced(p).map((t) => t.id), ['b']);
  const copy = M.copyPage(p, { profiles: [{ pages: [p] }] });
  assert.equal(Object.keys(copy.portrait.place).length, 2);
  assert.ok(Object.keys(copy.portrait.place).every((id) => copy.tiles.some((t) => t.id === id)));
});

test('actions nested in conditions are found', () => {
  const types = M.actionTypes({ type: 'if', if: { var: 'x' }, then: { type: 'script' }, else: { type: 'multi', steps: [{ type: 'text' }] } });
  assert.deepEqual([...types].sort(), ['if', 'multi', 'script', 'text']);
});

test('place makes room and spills what does not fit', () => {
  const p = page();
  // a to b's cell: b moves to the nearest free cell
  const r1 = M.place(p, 'a', 0, 1, 1, 1);
  assert.ok(M.isValid({ ...p, tiles: r1.tiles }));
  assert.deepEqual(at(r1.tiles, 'a'), [0, 1]);
  assert.equal(r1.spilled.length, 0);
  // a grows to fill the top row and the second row: something has to go
  const r2 = M.place(p, 'a', 0, 0, 2, 3);
  assert.equal(r2.tiles.length, 1);
  assert.equal(r2.spilled.length, 2);
  assert.equal(M.place(p, 'a', 1, 2, 1, 2), null);
});
