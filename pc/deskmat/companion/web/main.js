// Start-up, navigation, and the two-second heartbeat that keeps every page current.
import { askBox } from './ask.js';
import { assistantPage } from './assistant.js';
import * as deck from './deck.js';
import { historyPage, logPage, phones, plugins, settings } from './pages.js';
import { api, emoji3d, glyph, h, loadIcons, startPairing, toast } from './ui.js';

const main = document.getElementById('main');
const nav = document.getElementById('nav');
const PAGES = {
  deck: ['Deck', 'grid_view', { open: deck.open, close: deck.close, update: deck.onState }, '#0A84FF'],
  assistant: ['Assistant', 'graphic_eq', assistantPage, '#BF5AF2'],
  phones: ['Phones', 'cast', phones, '#30D158'],
  plugins: ['Plugins', 'build', plugins, '#5E5CE6'],
  history: ['History', 'schedule', historyPage, '#FF9F0A'],
  log: ['Log', 'terminal', logPage, '#636366'],
  settings: ['Settings', 'settings', settings, '#8E8E93'],
};
let current = null;
let app = null;
let lost = false;

function drawNav() {
  const online = app.phones.filter((p) => p.online);
  nav.replaceChildren(
    h('div.brand', {}, h('img', { src: 'logo.svg', alt: '', width: 28, height: 28 }), h('b', {}, 'DeskMat')),
    askBox(),
    ...(current === 'deck' ? deck.navSearch() : []),
    ...Object.entries(PAGES).map(([id, [title, icon, , color]]) => h('button', { type: 'button', 'aria-current': id === current ? 'page' : null, onclick: () => go(id) },
      h('span.ci', { style: { background: color } }, glyph(icon, 16)), h('span.grow', {}, title),
      id === 'phones' && app.approvals?.length > 0 && h('span.badge', { title: 'A phone’s edit waits for you' }, app.approvals.length))),
    ...(current === 'deck' ? deck.navExtra() : []),
    h('div.conn', { title: online.map((p) => p.name).join(', ') || 'No phone is connected' },
      h('span.ci.em', {}, emoji3d('📱') ? h('img', { src: `e3d/e3d_${emoji3d('📱')}.webp`, alt: '', width: 22, height: 22 }) : glyph('cast', 16)),
      h('span.grow', {}, h('b', {}, online[0]?.name ?? 'No phone'), h('span', {}, h(`span.dot${online.length ? '.on' : ''}`), online.length ? 'Connected' : 'Not connected',
        app.dryRun && h('span.tag', {}, 'Dry run')))));
}

addEventListener('dm-nav', () => { if (app) drawNav(); });

async function go(id) {
  if (id === current) return;
  PAGES[current]?.[2].close?.();
  current = id;
  drawNav();
  try { await PAGES[id][2].open(main, app); } catch (e) { toast(e.message, 'error'); }
}

function offline(e) {
  if (lost) return;
  lost = true;
  const text = e.status === 401 ? 'This window belongs to an earlier start of DeskMat.' : 'DeskMat isn’t running.';
  document.body.append(h('div.offline', { role: 'alert' }, h('div.card', {}, h('h2', {}, text),
    h('p', {}, 'Click the DeskMat icon next to the Windows clock to open the window again.'),
    deck.isDirty() && h('p.warn', {}, 'Changes you haven’t saved are still in this window, but can’t be saved from it any more.'))));
}

async function beat() {
  try {
    const before = JSON.stringify([app?.phones, app?.dryRun, app?.approvals]);
    app = await api('GET', 'state');
    if (lost) { document.querySelector('.offline')?.remove(); lost = false; }
    if (JSON.stringify([app.phones, app.dryRun, app.approvals]) !== before) drawNav();
    await PAGES[current]?.[2].update?.(app);
    if (current === 'deck') await deck.pollVitals();
  } catch (e) {
    if (e.status === 0 || e.status === 401) offline(e); else toast(e.message, 'error');
  }
  setTimeout(beat, document.hidden ? 6000 : 2000);
}

await loadIcons();
try {
  app = await api('GET', 'state');
  await go(startPairing ? 'phones' : 'deck');
  if (startPairing) await phones.pair();
  setTimeout(beat, 2000);
} catch (e) { offline(e); }
