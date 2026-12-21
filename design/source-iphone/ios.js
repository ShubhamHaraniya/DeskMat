/* DeskMat as an iPhone: a working prototype of the whole phone app. */
'use strict';
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const W = 393;
const PC = 'DESKTOP-RAJ';

// ---- icons ------------------------------------------------------------------------------------
const ms = (n, cls = 'g') => `<svg class="${cls}" viewBox="0 -960 960 960"><path d="${ICONS.ms[n] || ICONS.ms.apps}"/></svg>`;
const br = (s) => `<svg class="b" viewBox="0 0 24 24"><path d="${ICONS.brands[s].d}"/></svg>`;
const GRAD = {
  blue: ['#5ac8fa', '#007aff'], green: ['#62e57f', '#28cd41'], red: ['#ff6961', '#ff3b30'], orange: ['#ffb340', '#ff9500'],
  purple: ['#da8fff', '#af52de'], gray: ['#b8b8bd', '#8e8e93'], indigo: ['#8a87ff', '#5856d6'], pink: ['#ff6b8b', '#ff2d55'],
  teal: ['#6ad7e5', '#30b0c7'], yellow: ['#ffe066', '#ffc800'], black: ['#48484a', '#1c1c1e'], mint: ['#66e3d2', '#00c7be'],
};
const shade = (hex, f) => {
  const n = parseInt(hex.slice(1), 16); const c = [n >> 16, (n >> 8) & 255, n & 255].map((v) => Math.round(Math.min(255, Math.max(0, v + f * 255))));
  return '#' + c.map((v) => v.toString(16).padStart(2, '0')).join('');
};
function bgOf(ic) {
  if (ic.k === 'brand') { const h = ICONS.brands[ic.s].hex; return `linear-gradient(${shade(h, .08)}, ${shade(h, -.06)})`; }
  if (ic.k === 'light') return 'linear-gradient(#fff, #ececf0)';
  const g = GRAD[ic.c] || GRAD.blue; return `linear-gradient(${g[0]}, ${g[1]})`;
}
const glyphOf = (ic) => ic.k === 'brand' ? br(ic.s) : ms(ic.g);
const icon = (ic, extra = '') => `<div class="app-ic ${ic.k === 'light' ? 'light' : ''}" style="background:${bgOf(ic)}">${glyphOf(ic)}${extra}</div>`;

// ---- what can be on the home screen ------------------------------------------------------------
const B = (s) => ({ k: 'brand', s }); const S_ = (g, c) => ({ k: 'sys', g, c }); const L_ = (g) => ({ k: 'light', g });
const CAT = {
  spotify: { n: 'Spotify', ic: B('spotify'), does: 'Opens Spotify', cat: 'Entertainment' },
  discord: { n: 'Discord', ic: B('discord'), does: 'Opens Discord', cat: 'Social' },
  youtube: { n: 'YouTube', ic: B('youtube'), does: 'Opens youtube.com', cat: 'Entertainment' },
  chrome: { n: 'Chrome', ic: B('googlechrome'), does: 'Opens Chrome', cat: 'Productivity' },
  steam: { n: 'Steam', ic: B('steam'), does: 'Opens Steam', cat: 'Games' },
  github: { n: 'GitHub', ic: B('github'), does: 'Opens github.com', cat: 'Productivity' },
  obs: { n: 'OBS', ic: B('obsstudio'), does: 'Opens OBS Studio', cat: 'Creativity' },
  twitch: { n: 'Twitch', ic: B('twitch'), does: 'Opens twitch.tv', cat: 'Entertainment' },
  netflix: { n: 'Netflix', ic: B('netflix'), does: 'Opens netflix.com', cat: 'Entertainment' },
  whatsapp: { n: 'WhatsApp', ic: B('whatsapp'), does: 'Opens WhatsApp', cat: 'Social' },
  telegram: { n: 'Telegram', ic: B('telegram'), does: 'Opens Telegram', cat: 'Social' },
  figma: { n: 'Figma', ic: B('figma'), does: 'Opens Figma', cat: 'Creativity' },
  notion: { n: 'Notion', ic: B('notion'), does: 'Opens Notion', cat: 'Productivity' },
  vlc: { n: 'VLC', ic: B('vlcmediaplayer'), does: 'Opens VLC', cat: 'Entertainment' },
  epic: { n: 'Epic Games', ic: B('epicgames'), does: 'Opens the Epic Games Launcher', cat: 'Games' },
  x: { n: 'X', ic: B('x'), does: 'Opens x.com', cat: 'Social' },
  gmail: { n: 'Gmail', ic: B('gmail'), does: 'Opens Gmail', cat: 'Productivity' },
  drive: { n: 'Drive', ic: B('googledrive'), does: 'Opens Google Drive', cat: 'Productivity' },
  lock: { n: 'Lock PC', ic: S_('lock', 'gray'), does: 'Locks the PC', cat: 'PC Control' },
  shot: { n: 'Snip', ic: S_('screenshot_region', 'blue'), does: 'Windows + Shift + S', cat: 'Utilities' },
  task: { n: 'Task Manager', ic: S_('speed', 'green'), does: 'Ctrl + Shift + Esc', cat: 'Utilities' },
  mute: { n: 'Mute Mic', ic: S_('mic', 'red'), does: 'Mutes the microphone', cat: 'Calls', toggle: true, onG: 'mic_off' },
  cam: { n: 'Camera', ic: S_('videocam', 'green'), does: 'Turns the camera off in calls', cat: 'Calls', toggle: true, onG: 'videocam_off' },
  sleep: { n: 'Sleep', ic: S_('bedtime', 'indigo'), does: 'Puts the PC to sleep', cat: 'PC Control' },
  calc: { n: 'Calculator', ic: S_('calculate', 'orange'), does: 'Opens Calculator', cat: 'Utilities' },
  term: { n: 'Terminal', ic: S_('terminal', 'black'), does: 'Runs a PowerShell script', cat: 'Utilities' },
  files: { n: 'Explorer', ic: S_('folder_open', 'yellow'), does: 'Opens File Explorer', cat: 'Productivity' },
  desk: { n: 'Desktop', ic: S_('desktop_windows', 'teal'), does: 'Windows + D', cat: 'PC Control' },
  copy: { n: 'Paste here', ic: S_('content_paste', 'purple'), does: 'Sends the phone\'s clipboard', cat: 'Utilities' },
  light: { n: 'Desk light', ic: S_('lightbulb', 'yellow'), does: 'Plugin: smart plug', cat: 'PC Control', toggle: true, onG: 'lightbulb' },
  settings: { n: 'Settings', ic: S_('settings', 'gray'), app: 'settings', cat: 'On This Phone' },
  trackpad: { n: 'Trackpad', ic: S_('mouse', 'black'), app: 'trackpad', cat: 'On This Phone' },
  keyboard: { n: 'Keyboard', ic: L_('keyboard'), app: 'keyboard', cat: 'On This Phone' },
};
const WIDGETS = { clock: { n: 'Clock', size: 's' }, music: { n: 'Spotify', size: 'm' }, rings: { n: 'PC', size: 's' },
  focus: { n: 'Focus', size: 's' }, vol: { n: 'Volume', size: 's' } };
const SIZE = { s: [2, 2], m: [4, 2], l: [4, 4] };

// ---- state ------------------------------------------------------------------------------------
let uid = 0;
const mk = (o) => ({ id: 'i' + (++uid), ...o });
const S = {
  locked: true, page: 0, jiggle: false, wall: 'spring', on: {}, playing: true, track: 0, vol: 62, bright: 74,
  wifi: true, bt: true, mic: false, muted: false, notes: [], recent: [], focus: { left: 25 * 60, run: false },
  pad: { speed: 1.6, natural: true }, keepOn: true, haptics: true, idle: 5, startWin: true, phoneEdit: true, askPc: false,
  hidden: {},
};
S.pages = [
  [mk({ w: 'clock' }), mk({ w: 'rings' }), mk({ w: 'music' }), mk({ a: 'spotify' }), mk({ a: 'discord' }), mk({ a: 'youtube' }), mk({ a: 'chrome' }),
    mk({ a: 'github' }), mk({ a: 'shot' }), mk({ a: 'task' }), mk({ a: 'mute' })],
  [mk({ w: 'focus' }), mk({ w: 'vol' }), mk({ a: 'obs' }), mk({ a: 'twitch' }), mk({ a: 'cam' }), mk({ a: 'light' }),
    mk({ f: 'Games', items: ['steam', 'epic', 'obs', 'twitch'] }), mk({ f: 'Social', items: ['whatsapp', 'telegram', 'x', 'discord'] }),
    mk({ a: 'netflix' }), mk({ a: 'notion' }), mk({ a: 'figma' }), mk({ a: 'vlc' }), mk({ a: 'calc' }), mk({ a: 'term' }), mk({ a: 'desk' }), mk({ a: 'copy' }),
    mk({ a: 'lock' }), mk({ a: 'sleep' })],
];
S.dock = [mk({ a: 'trackpad' }), mk({ a: 'files' }), mk({ a: 'keyboard' }), mk({ a: 'settings' })];
const TRACKS = [['Midnight City', 'M83', 'cover1'], ['Blinding Lights', 'The Weeknd', 'cover2'], ['Levitating', 'Dua Lipa', 'cover3']];

// ---- layout: in order, 4 across, like iOS ------------------------------------------------------
const GX = 24, CELL = (W - 2 * GX) / 4, IC = 62, ROW = 94;
const sizeOf = (it) => it.w ? SIZE[WIDGETS[it.w].size] : [1, 1];
function pack(items) {
  const used = new Set(); const out = [];
  for (const it of items) {
    const [cs, rs] = sizeOf(it); let spot = null;
    for (let r = 0; r < 40 && !spot; r++) for (let c = 0; c <= 4 - cs && !spot; c++) {
      let free = true;
      for (let rr = r; rr < r + rs && free; rr++) for (let cc = c; cc < c + cs; cc++) if (used.has(rr * 8 + cc)) { free = false; break; }
      if (free) spot = [r, c];
    }
    for (let rr = spot[0]; rr < spot[0] + rs; rr++) for (let cc = spot[1]; cc < spot[1] + cs; cc++) used.add(rr * 8 + cc);
    out.push({ it, r: spot[0], c: spot[1], cs, rs });
  }
  return out;
}
const posX = (c) => GX + c * CELL + (CELL - IC) / 2;
const posY = (r) => r * ROW;
const wSize = (cs, rs) => [IC * cs + (CELL - IC) * (cs - 1), IC * rs + (ROW - IC) * (rs - 1) - 18];

// ---- widgets ----------------------------------------------------------------------------------
function clockSvg() {
  const d = new Date(); const s = d.getSeconds(), m = d.getMinutes() + s / 60, h = (d.getHours() % 12) + m / 60;
  let t = '';
  for (let i = 0; i < 60; i++) {
    const a = i * 6 * Math.PI / 180, long = i % 5 === 0, r1 = long ? 40 : 43, r2 = 46;
    t += `<line x1="${50 + r1 * Math.sin(a)}" y1="${50 - r1 * Math.cos(a)}" x2="${50 + r2 * Math.sin(a)}" y2="${50 - r2 * Math.cos(a)}" stroke="${long ? '#1c1c1e' : '#c7c7cc'}" stroke-width="${long ? 1.6 : .8}" stroke-linecap="round"/>`;
  }
  for (let n = 1; n <= 12; n++) { const a = n * 30 * Math.PI / 180; t += `<text x="${50 + 32 * Math.sin(a)}" y="${50 - 32 * Math.cos(a) + 4}" font-size="11" font-weight="600" text-anchor="middle" fill="#1c1c1e">${n}</text>`; }
  const hand = (turn, len, w, c, back = 0) => { const a = turn * 2 * Math.PI; return `<line x1="${50 - back * Math.sin(a)}" y1="${50 + back * Math.cos(a)}" x2="${50 + len * Math.sin(a)}" y2="${50 - len * Math.cos(a)}" stroke="${c}" stroke-width="${w}" stroke-linecap="round"/>`; };
  t += hand(h / 12, 22, 3.4, '#1c1c1e') + hand(m / 60, 34, 2.4, '#1c1c1e') + hand(s / 60, 38, 1, '#ff9500', 8) + '<circle cx="50" cy="50" r="2.4" fill="#ff9500"/><circle cx="50" cy="50" r="1" fill="#fff"/>';
  return `<svg viewBox="0 0 100 100" font-family="-apple-system,Inter Variable,sans-serif">${t}</svg>`;
}
function ringsSvg() {
  const v = [.42 + Math.random() * .08, .31 + Math.random() * .06, .63];
  const col = ['#30d158', '#0a84ff', '#ff9f0a'];
  return `<svg viewBox="0 0 100 100" style="width:86%;height:86%">${v.map((x, i) => { const r = 42 - i * 12; const c = 2 * Math.PI * r;
    return `<circle cx="50" cy="50" r="${r}" fill="none" stroke="${col[i]}" stroke-opacity=".25" stroke-width="9"/><circle cx="50" cy="50" r="${r}" fill="none" stroke="${col[i]}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${c * x} ${c}" transform="rotate(-90 50 50)"/>`; }).join('')}</svg>`;
}
const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
function widgetHTML(it, w, h) {
  const tr = TRACKS[S.track];
  switch (it.w) {
    case 'clock': return `<div class="wdg w-clock" style="width:${w}px;height:${h}px">${clockSvg()}</div>`;
    case 'rings': return `<div class="wdg frost w-rings" style="width:${w}px;height:${h}px"><div class="rr">${ringsSvg()}</div>
      <div class="legend"><span><i style="background:#30d158"></i>CPU</span><span><i style="background:#0a84ff"></i>GPU</span><span><i style="background:#ff9f0a"></i>RAM</span></div></div>`;
    case 'music': return `<div class="wdg w-music" style="width:${w}px;height:${h}px"><svg class="src" viewBox="0 0 24 24"><path d="${ICONS.brands.spotify.d}"/></svg>
      <div class="row"><div class="art" style="background-image:url(${IMG[tr[2]]})"></div><div class="t"><b>${tr[0]}</b><span>${tr[1]}</span></div></div>
      <div class="pc"><button data-do="prev">${ms('skip_previous')}</button><button data-do="play">${ms(S.playing ? 'pause' : 'play_arrow')}</button><button data-do="next">${ms('skip_next')}</button></div></div>`;
    case 'focus': return `<div class="wdg w-focus" style="width:${w}px;height:${h}px"><div class="tg" data-do="focus">${ms(S.focus.run ? 'pause' : 'play_arrow')}</div>
      <div class="sub">Focus</div><div class="big">${mmss(S.focus.left)}</div><div class="sub">${S.focus.run ? 'Counting down' : 'Tap to start'}</div></div>`;
    case 'vol': return `<div class="wdg frost w-vol" style="width:${w}px;height:${h}px"><div class="sub" style="font-size:13px;opacity:.75">PC volume</div>
      <div class="pct">${S.vol}%</div><div class="bar" data-do="volbar"><i style="width:${S.vol}%"></i>${ms('volume_up')}</div></div>`;
  }
  return '';
}

// ---- one icon on the home screen -------------------------------------------------------------
function itemHTML(it, x, y, opts = {}) {
  const st = x == null ? '' : `style="left:${x}px;top:${y}px"`;
  const minus = '<div class="minus" data-do="minus"></div>';
  if (it.w) {
    const [cs, rs] = sizeOf(it); const [w, h] = wSize(cs, rs);
    return `<div class="item" data-id="${it.id}" ${st}>${minus}${widgetHTML(it, w, h)}<div class="lab">${WIDGETS[it.w].n}</div></div>`;
  }
  if (it.f) {
    const minis = it.items.slice(0, 9).map((k) => `<div class="mini" style="background:${bgOf(CAT[k].ic)}">${glyphOf(CAT[k].ic)}</div>`).join('');
    return `<div class="item" data-id="${it.id}" ${st}>${minus}<div class="fold">${minis}</div>${opts.nolab ? '' : `<div class="lab">${it.f}</div>`}</div>`;
  }
  const c = CAT[it.a]; const on = c.toggle && S.on[it.a];
  const ic = on && c.onG ? { ...c.ic, g: c.onG } : c.ic;
  return `<div class="item" data-id="${it.id}" ${st}>${minus}${icon(ic, on ? '<i class="on"></i>' : '')}${opts.nolab ? '' : `<div class="lab">${c.n}</div>`}</div>`;
}
const findItem = (id) => {
  for (const p of S.pages) { const it = p.find((x) => x.id === id); if (it) return [it, p]; }
  const d = S.dock.find((x) => x.id === id); if (d) return [d, S.dock];
  for (const p of S.pages) for (const f of p.filter((x) => x.f)) { /* folder contents are catalogue keys */ }
  return [null, null];
};

// ---- render -----------------------------------------------------------------------------------
const screen = () => $('.screen');
function renderHome() {
  const pages = S.pages.map((p, i) => `<div class="page" data-p="${i}">${pack(p).map((b) => itemHTML(b.it, posX(b.c), posY(b.r))).join('')}</div>`).join('');
  $('.pages').innerHTML = pages + `<div class="page" data-p="lib">${libraryHTML()}</div>`;
  $('.dock').innerHTML = S.dock.map((it) => itemHTML(it, null, null, { nolab: true })).join('');
  setPage(S.page, false);
}
function setPage(n, anim = true) {
  const max = S.pages.length; S.page = Math.max(0, Math.min(max, n));
  const el = $('.pages'); el.style.transition = anim ? '' : 'none'; el.style.transform = `translateX(${-S.page * W}px)`;
  const dots = $('.pill .dots'); dots.innerHTML = Array.from({ length: max + 1 }, (_, i) => `<i class="${i === S.page ? 'cur' : ''}"></i>`).join('');
  $('.pill').style.display = S.page === max ? 'none' : '';
}
function tickWidgets() {
  $$('.w-clock').forEach((w) => { w.innerHTML = clockSvg(); });
  $$('.w-rings .rr').forEach((w) => { w.innerHTML = ringsSvg(); });
  if (S.focus.run && S.focus.left > 0) { S.focus.left--; $$('.w-focus .big').forEach((b) => { b.textContent = mmss(S.focus.left); }); }
  const d = new Date(); const t = `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
  $$('.status .time').forEach((e) => { e.textContent = t; });
  $$('.lock .clock, .nc .clock').forEach((e) => { e.textContent = t; });
}

// ---- App Library ------------------------------------------------------------------------------
function libraryKeys() {
  const all = []; const seen = new Set();
  const add = (k) => { if (!seen.has(k) && CAT[k] && !CAT[k].app) { seen.add(k); all.push(k); } };
  S.pages.flat().concat(S.dock).forEach((it) => { if (it.a) add(it.a); if (it.f) it.items.forEach(add); });
  return all;
}
const LIB_ORDER = ['Productivity', 'Entertainment', 'Social', 'Utilities', 'Creativity', 'Calls', 'PC Control', 'Games'];
function libraryGroups() {
  const all = libraryKeys(); const groups = {};
  all.forEach((k) => { (groups[CAT[k].cat] ||= []).push(k); });
  const list = Object.entries(groups).sort((a, b) => (LIB_ORDER.indexOf(a[0]) + 99 * (a[1].length < 2)) - (LIB_ORDER.indexOf(b[0]) + 99 * (b[1].length < 2)));
  const sugg = [...new Set([...S.recent, ...all])].slice(0, 4);
  const added = all.slice(-4).reverse();
  return [['Suggestions', sugg, true], ['Recently Added', added, true], ...list];
}
function libraryHTML() {
  return `<div class="lib"><div class="search" data-do="libsearch">${ms('search', '')}<span>App Library</span></div><div class="cats">${libraryGroups().map(([name, keys, fixed]) => {
    const many = !fixed && keys.length > 4;
    const big = keys.slice(0, many ? 3 : 4).map((k) => `<button data-run="${k}" aria-label="${CAT[k].n}">${icon(CAT[k].ic)}</button>`).join('');
    const rest = many ? `<button class="mini4" data-group="${name}" aria-label="Show all in ${name}">${keys.slice(3, 7).map((k) => icon(CAT[k].ic)).join('')}</button>` : '';
    return `<div class="cat"><div class="box${keys.length < 3 ? ' few' : ''}">${big}${rest}</div><span>${name}</span></div>`; }).join('')}</div></div>`;
}

// ---- feedback: Dynamic Island, banners, haptics ------------------------------------------------
let toastT = 0;
function island(ic, title, sub) {
  const el = $('.island'); el.classList.remove('big', 'compact');
  el.innerHTML = `<div class="tw"><div class="ic">${icon(ic)}</div><div><b>${title}</b><span>${sub}</span></div>${ms('task_alt', 'ok')}</div>`;
  $('.island .tw .app-ic').style.cssText = 'width:36px;height:36px;border-radius:9px';
  el.classList.add('toast'); clearTimeout(toastT);
  toastT = setTimeout(() => { el.classList.remove('toast'); setTimeout(idleIsland, 380); }, 1700);
  if (navigator.vibrate && S.haptics) navigator.vibrate(8);
}
function idleIsland() {
  const el = $('.island'); if (el.classList.contains('toast') || el.classList.contains('big')) return;
  const tr = TRACKS[S.track];
  if (S.playing || S.musicShown) {
    el.className = 'island compact' + (S.playing ? '' : ' paused');
    el.innerHTML = `<div class="art" style="background-image:url(${IMG[tr[2]]})"></div><div class="bars"><i></i><i></i><i></i><i></i></div>` + npHTML();
  } else { el.className = 'island'; el.innerHTML = npHTML(); }
}
function npHTML() {
  const tr = TRACKS[S.track];
  return `<div class="np"><div class="top"><div class="art" style="background-image:url(${IMG[tr[2]]})"></div><div><b>${tr[0]}</b><span>${tr[1]} · on ${PC}</span></div></div>
    <div class="prog"><i></i></div><div class="ctrl"><button data-do="prev">${ms('skip_previous')}</button><button data-do="play">${ms(S.playing ? 'pause' : 'play_arrow')}</button><button data-do="next">${ms('skip_next')}</button></div></div>`;
}
function notify(ic, title, text) {
  S.notes.unshift({ ic, title, text, t: new Date() });
  $('.banner')?.remove();
  const b = document.createElement('div'); b.className = 'banner';
  b.innerHTML = `${icon(ic)}<div><b>${title}</b><span>${text}</span></div><small>now</small>`;
  screen().appendChild(b); setTimeout(() => b.remove(), 3200);
}

// ---- running buttons --------------------------------------------------------------------------
function run(key, el) {
  const c = CAT[key]; if (!c) return;
  if (c.app) return openApp(c.app, el);
  S.recent = [key, ...S.recent.filter((k) => k !== key)].slice(0, 8);
  if (c.toggle) {
    S.on[key] = !S.on[key];
    if (key === 'mute') S.mic = S.on[key];
    island(S.on[key] && c.onG ? { ...c.ic, g: c.onG } : c.ic, c.n, S.on[key] ? 'On' : 'Off');
    renderHome(); return;
  }
  island(c.ic, c.n, c.does);
  if (key === 'lock' || key === 'sleep') S.notes.unshift({ ic: c.ic, title: c.n, text: `${c.does} on ${PC}`, t: new Date() });
}
function media(what) {
  if (what === 'play') S.playing = !S.playing;
  if (what === 'next') { S.track = (S.track + 1) % TRACKS.length; S.playing = true; }
  if (what === 'prev') { S.track = (S.track + TRACKS.length - 1) % TRACKS.length; S.playing = true; }
  S.musicShown = true;
  $$('.w-music').forEach((w) => { const it = { w: 'music' }; const p = w.parentElement; w.outerHTML = widgetHTML(it, w.offsetWidth, w.offsetHeight); });
  const big = $('.island').classList.contains('big');
  idleIsland(); if (big) $('.island').classList.add('big');
  if ($('.cc')) openCC(true);
  if ($('.lock .lnote')) renderLock();
}

// ---- apps open from their icon, like iOS -------------------------------------------------------
function openApp(name, el) {
  const r = el ? el.getBoundingClientRect() : null; const s = screen().getBoundingClientRect(); const k = s.width / W;
  const win = document.createElement('div'); win.className = 'appwin';
  if (r) { win.style.setProperty('--ox', `${(r.left + r.width / 2 - s.left) / k}px`); win.style.setProperty('--oy', `${(r.top + r.height / 2 - s.top) / k}px`); }
  win.dataset.app = name;
  screen().appendChild(win);
  $('.home').classList.add('blurred');
  if (name === 'settings') settingsApp(win);
  else trackpadApp(win, name === 'keyboard');
  $('.status').classList.remove('dark');
}
function closeApp() {
  const win = $('.appwin'); if (!win) return;
  win.classList.add('closing'); $('.home').classList.remove('blurred');
  setTimeout(() => win.remove(), 300);
}

// ---- Settings ----------------------------------------------------------------------------------
const row = (o) => {
  const ic = o.ic ? `<div class="si" style="background:${(GRAD[o.c] || GRAD.blue)[1]}">${ms(o.ic, '')}</div>` : '';
  const right = o.sw != null ? `<div class="sw ${o.sw ? 'on' : ''}"></div>` : o.ck ? ms('check', 'ck') : (o.v != null ? `<span class="v">${o.v}</span>` : '') + (o.go ? ms('chevron_right', 'chev') : '');
  return `<button class="row ${o.ic ? '' : 'plain'} ${o.cls || ''}" ${o.go ? `data-go="${o.go}"` : ''} ${o.act ? `data-act="${o.act}"` : ''}>${ic}<div class="t">${o.t}${o.sub ? `<small>${o.sub}</small>` : ''}</div>${right}</button>`;
};
const grp = (rows, h, f) => `${h ? `<div class="gh">${h}</div>` : '<div class="sp-gap"></div>'}<div class="grp">${rows.join('')}</div>${f ? `<div class="gf">${f}</div>` : ''}`;
const SETTINGS = {
  root: () => ['Settings', `<div class="sb">${ms('search', '')}Search</div>` +
    `<div class="sp-gap" style="height:18px"></div><div class="grp"><button class="row pccard" data-go="about"><div class="av">${ms('computer', '')}</div><div class="t"><b>${PC}</b><span>Connected over Wi-Fi · Press and edit</span></div>${ms('chevron_right', 'chev')}</button></div>` +
    grp([row({ ic: 'mouse', c: 'indigo', t: 'Trackpad and Keyboard', act: 'pad' }), row({ ic: 'apps', c: 'orange', t: 'Edit Home Screen', act: 'jiggle' })]) +
    grp([row({ ic: 'wallpaper', c: 'teal', t: 'Wallpaper', go: 'wall' }), row({ ic: 'grid_view', c: 'blue', t: 'Home Screen and App Library', go: 'homes' }),
      row({ ic: 'person', c: 'indigo', t: 'Profiles', v: 'Default', go: 'profiles' })]) +
    grp([row({ ic: 'light_mode', c: 'blue', t: 'Display and Sleep', go: 'display' }), row({ ic: 'notifications', c: 'red', t: 'Sounds and Haptics', go: 'sounds' }),
      row({ ic: 'mouse', c: 'gray', t: 'Trackpad', go: 'tp' }), row({ ic: 'lock', c: 'gray', t: 'Editing Lock', v: 'Off', go: 'lockp' }),
      row({ ic: 'battery_full', c: 'green', t: 'Battery', go: 'batt' })]) +
    grp([row({ ic: 'wifi', c: 'blue', t: 'Connection', v: 'Wi-Fi', go: 'conn' }), row({ ic: 'shield', c: 'gray', t: 'Phones', v: '1', go: 'phones' }),
      row({ ic: 'power_settings_new', c: 'gray', t: 'Start with Windows', sw: S.startWin, act: 'startWin' }), row({ ic: 'shield', c: 'indigo', t: 'Editing and Safety', go: 'safety' })], 'This PC') +
    grp([row({ t: `<span style="color:var(--red)">Unpair This Phone</span>`, cls: 'red', act: 'unpair' })], '', 'DeskMat 1.3.0')],
  about: () => [PC, grp([row({ t: 'Connection', v: 'Wi-Fi' }), row({ t: 'Address', v: '192.168.1.20' }), row({ t: 'This phone may', v: 'Press and edit' }),
    row({ t: 'DeskMat on the PC', v: '1.3.0' }), row({ t: 'DeskMat on this phone', v: '1.3.0' })]) +
    grp([row({ t: 'C14E 7A90 55D2 1B6F 0C3A 9E81 42D7 66B0', sub: 'The phone checks it on every connection' })], 'Security code of the PC')],
  wall: () => ['Wallpaper', `<div class="gh">Choose</div><div class="grp"><div class="walls">${Object.keys(IMG).filter((k) => k.startsWith('wall-')).map((k) => {
    const n = k.slice(5); return `<button class="${S.wall === n ? 'cur' : ''}" data-wall="${n}" style="background-image:url(${IMG[k]})"><span>${n[0].toUpperCase() + n.slice(1)}</span></button>`; }).join('')}</div></div>` +
    grp([row({ ic: 'photo_camera', c: 'blue', t: 'Choose a Photo', go: 'wall' })], '', 'Your own photo stays on this phone.')],
  homes: () => ['Home Screen and App Library', grp([row({ t: 'Show App Library after the last page', sw: true }), row({ t: 'Show Search on Home Screen', sw: true }),
    row({ t: 'Show names under icons', sw: true })], 'Home Screen') + grp([row({ t: 'Edit Pages', cls: 'blue', act: 'pages' })], '', 'Hide a page without deleting it, or change the order.')],
  profiles: () => ['Profiles', grp([row({ t: 'Default', sub: '2 pages · opens first', ck: true }), row({ t: 'Gaming', sub: '1 page · when steam.exe is in front' }),
    row({ t: 'Streaming', sub: '1 page · when obs64.exe is in front' })], '', 'A profile can switch by itself when an app is in front on the PC.') + grp([row({ t: 'Add Profile', cls: 'blue' })])],
  display: () => ['Display and Sleep', grp([row({ t: 'Keep the screen on', sw: S.keepOn, act: 'keepOn' }), row({ t: 'Full screen', sub: 'Hide the phone\'s own bars', sw: true })]) +
    grp([0, 1, 5, 15].map((m) => row({ t: m ? `After ${m} minute${m > 1 ? 's' : ''}` : 'Never', ck: S.idle === m, act: 'idle' + m })), 'Lock Screen', 'Shows the date and a big clock over your wallpaper. It moves a little every minute against burn-in.')],
  sounds: () => ['Sounds and Haptics', grp([row({ t: 'Vibrate on press', sw: S.haptics, act: 'haptics' }), row({ t: 'Click sound', sw: false })])],
  tp: () => ['Trackpad', grp([`<div class="row plain" style="display:block;padding:10px 16px"><div style="margin-bottom:6px">Pointer speed</div><input type="range" min="6" max="32" value="16" style="width:100%;accent-color:#0a84ff"></div>`,
    row({ t: 'Natural scrolling', sub: 'The page follows your fingers', sw: S.pad.natural, act: 'natural' })], '', 'One finger moves, tap clicks, two fingers scroll, two-finger tap right-clicks, double-tap and slide drags.')],
  lockp: () => ['Editing Lock', grp([row({ t: 'Turn On PIN', cls: 'blue' })], '', 'With a PIN, changing the Home Screen asks for it first.')],
  batt: () => ['Battery', grp([row({ t: 'Battery reminders', sub: 'Unplug at 80 %, charge at 20 %', sw: true })], '', 'Keeps the battery healthy on a phone that stays on its stand.')],
  conn: () => ['Connection', grp([row({ t: 'Wi-Fi', sub: 'Phones on the same network connect without a cable', sw: S.wifi, act: 'wifi' }), row({ t: 'USB cable', sw: true })], '', 'Both are encrypted, and only paired phones get in.') +
    grp([row({ t: 'Phones on this network', v: 'Allowed' })], 'Windows Firewall')],
  phones: () => ['Phones', grp([row({ ic: 'computer', c: 'green', t: 'OnePlus CPH2487 (this phone)', sub: 'Press and edit · connected', go: 'phones' }), row({ ic: 'computer', c: 'gray', t: 'iPad', sub: 'Press only', go: 'phones' })])],
  safety: () => ['Editing and Safety', grp([row({ t: 'Phones may change the deck', sw: S.phoneEdit, act: 'phoneEdit' }), row({ t: 'Ask on the PC first', sub: 'Before a change can start programs or scripts', sw: S.askPc, act: 'askPc' })],
    '', 'Whoever changes the deck decides what its buttons run on the PC.') + grp([row({ t: 'Trackpad and keyboard', sw: true }), row({ t: 'Look for updates', sub: 'Once a day', sw: false })])],
};
function settingsApp(win, stack = ['root'], back = false) {
  win.innerHTML = `<div class="set"></div>`;
  const draw = (back2) => {
    const k = stack[stack.length - 1]; const [title, body] = SETTINGS[k]();
    const prev = stack.length > 1 ? SETTINGS[stack[stack.length - 2]]()[0] : null;
    $('.set', win).innerHTML = `<div class="view ${back2 ? 'back' : ''}"><div class="nav">${prev ? `<button class="bk" data-back>${ms('chevron_left', '')}${prev}</button>` : `<button class="bk" data-close>${ms('chevron_left', '')}Home</button>`}</div><h1>${title}</h1>${body}</div>`;
  };
  draw(back);
  win.onclick = (e) => {
    const t = e.target.closest('[data-go],[data-back],[data-close],[data-act],[data-wall]'); if (!t) return;
    if (t.dataset.close != null) return closeApp();
    if (t.dataset.back != null) { stack.pop(); return draw(true); }
    if (t.dataset.go) { stack.push(t.dataset.go); return draw(false); }
    if (t.dataset.wall) { S.wall = t.dataset.wall; setWall(); return draw(true); }
    const a = t.dataset.act;
    if (a === 'pad') { closeApp(); setTimeout(() => openApp('trackpad'), 250); return; }
    if (a === 'jiggle') { closeApp(); setTimeout(() => setJiggle(true), 250); return; }
    if (a === 'pages') { closeApp(); setTimeout(editPages, 250); return; }
    if (a === 'unpair') return alertBox('Unpair from ' + PC + '?', 'The PC forgets this phone too. To connect again, pair with a new code.', [['Cancel', 'bold'], ['Unpair', 'red']]);
    if (a.startsWith('idle')) { S.idle = +a.slice(4); return draw(true); }
    if (a in S) { S[a] = !S[a]; return draw(true); }
    if (a === 'natural') { S.pad.natural = !S.pad.natural; return draw(true); }
  };
}

// ---- Trackpad --------------------------------------------------------------------------------
function trackpadApp(win, keyboard) {
  win.innerHTML = `<div class="pad-app"><div class="wall" style="background-image:url(${IMG['wall-' + S.wall]})"></div>
    <div class="hd"><button class="rnd" data-close>${ms('close', '')}</button><div style="flex:1"><b>Trackpad</b><span>${PC}</span></div>
      <button class="rnd" data-tune>${ms('tune' in ICONS.ms ? 'tune' : 'speed', '')}</button><button class="rnd ${keyboard ? 'on' : ''}" data-kb>${ms('keyboard', '')}</button></div>
    <div class="pad"><div class="tip">${ms('mouse', '')}Slide one finger to move<br>Tap to click · two fingers to scroll<br>Two-finger tap or hold to right-click</div><div class="what"></div></div>
    <div class="kbarea" style="display:${keyboard ? 'flex' : 'none'};flex-direction:column;gap:10px;position:relative">
      <div class="keys">${['Esc', 'Tab', '←', '↑', '↓', '→', 'Del', 'Win', 'Copy', 'Paste', 'Undo', 'Alt+Tab'].map((k) => `<button>${k}</button>`).join('')}</div>
      <div class="typer">Type here: it appears on the PC</div></div>
    <div class="mb" style="position:relative"><button>Left</button><button>Right</button></div></div>`;
  const pad = $('.pad', win); const what = $('.what', pad); let dot = null; let t0 = 0, moved = 0, last = null; const pts = new Map(); let hold = 0;
  const say = (s) => { what.textContent = s; what.classList.add('show'); clearTimeout(say.t); say.t = setTimeout(() => what.classList.remove('show'), 700); };
  pad.onpointerdown = (e) => {
    pad.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.offsetX, e.offsetY]); $('.tip', pad).style.opacity = 0;
    if (pts.size === 1) { t0 = Date.now(); moved = 0; last = [e.offsetX, e.offsetY]; dot = document.createElement('div'); dot.className = 'dot'; pad.appendChild(dot);
      dot.style.left = e.offsetX + 'px'; dot.style.top = e.offsetY + 'px'; hold = setTimeout(() => { if (moved < 8) say('Right-click'); }, 550); }
  };
  pad.onpointermove = (e) => {
    if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, [e.offsetX, e.offsetY]);
    if (dot && last) { moved += Math.hypot(e.offsetX - last[0], e.offsetY - last[1]); last = [e.offsetX, e.offsetY]; dot.style.left = e.offsetX + 'px'; dot.style.top = e.offsetY + 'px';
      if (moved > 8) { clearTimeout(hold); say(pts.size > 1 ? 'Scrolling' : 'Moving the pointer'); } }
  };
  pad.onpointerup = (e) => {
    const n = pts.size; pts.delete(e.pointerId); clearTimeout(hold);
    if (pts.size) return;
    if (moved < 8 && Date.now() - t0 < 300) { const r = document.createElement('div'); r.className = 'rip'; r.style.left = e.offsetX + 'px'; r.style.top = e.offsetY + 'px'; pad.appendChild(r); setTimeout(() => r.remove(), 500); say(n > 1 ? 'Right-click' : 'Click'); }
    dot?.remove(); dot = null;
  };
  win.onclick = (e) => {
    if (e.target.closest('[data-close]')) return closeApp();
    const kb = e.target.closest('[data-kb]'); if (kb) { kb.classList.toggle('on'); $('.kbarea', win).style.display = kb.classList.contains('on') ? 'flex' : 'none'; }
    const k = e.target.closest('.keys button, .mb button'); if (k) say(k.textContent);
  };
}

// ---- long press menu, folders, Spotlight, alerts ------------------------------------------------
function layer(html, onclose) {
  const l = document.createElement('div'); l.className = 'layer'; l.innerHTML = `<div class="scrim"></div>${html}`;
  l.addEventListener('click', (e) => { if (e.target === l || e.target.classList.contains('scrim')) { l.remove(); onclose?.(); } });
  screen().appendChild(l); return l;
}
function contextMenu(it, el) {
  const r = el.getBoundingClientRect(); const s = screen().getBoundingClientRect(); const k = s.width / W;
  const x = (r.left - s.left) / k, y = (r.top - s.top) / k, w = r.width / k, h = r.height / k;
  const isW = !!it.w, isF = !!it.f; const name = isW ? WIDGETS[it.w].n : isF ? it.f : CAT[it.a].n;
  const below = y + h + 12 + 190 < 852;
  const items = [];
  if (!isW && !isF && !CAT[it.a].app) items.push(['Run', 'play_arrow', 'run']);
  if (!isF && !(it.a && CAT[it.a].app)) items.push([isW ? 'Edit Widget' : 'Edit Button', 'edit', 'edit']);
  items.push(['Edit Home Screen', 'apps', 'jiggle']);
  const mx = Math.min(Math.max(12, x), W - 262);
  const l = layer(`<div class="lifted" style="left:${x}px;top:${y}px">${itemHTML(it, null, null).replace('class="item"', 'class="item" style="position:static"')}</div>
    <div class="menu" style="left:${mx}px;top:${below ? y + h + 10 : y - 10 - (items.length * 44 + 52)}px">${items.map(([t, i, a]) => `<button data-m="${a}">${t}${ms(i, '')}</button>`).join('')}
      <div class="gap"></div><button class="danger" data-m="remove">Remove ${isW ? 'Widget' : isF ? 'Folder' : 'Button'}${ms('remove', '')}</button></div>`);
  $('.home').classList.add('blurred'); $('.wall').classList.add('blur');
  const close = () => { l.remove(); $('.home').classList.remove('blurred'); $('.wall').classList.remove('blur'); };
  l.addEventListener('click', (e) => {
    if (e.target === l || e.target.classList.contains('scrim')) return close();
    const m = e.target.closest('[data-m]')?.dataset.m; if (!m) return;
    close();
    if (m === 'run') run(it.a, el);
    if (m === 'jiggle') setJiggle(true);
    if (m === 'edit') editButton(it);
    if (m === 'remove') confirmRemove(it, name);
  });
}
function confirmRemove(it, name) {
  alertBox(`Remove “${name}”?`, it.w ? 'The widget is removed from the Home Screen.' : 'The button is removed from the deck on the PC and on every phone. It stays in the App Library\'s history until you close the app.',
    [['Cancel', 'bold'], ['Remove', 'red', () => { const [, arr] = findItem(it.id); if (arr) arr.splice(arr.indexOf(it), 1); renderHome(); }]]);
}
function alertBox(title, text, buttons) {
  const l = layer(`<div class="alert"><div class="b"><h4>${title}</h4><p>${text}</p></div><div class="bs">${buttons.map(([t, cls], i) => `<button class="${cls || ''}" data-i="${i}">${t}</button>`).join('')}</div></div>`);
  $('.scrim', l).style.cssText = 'background:rgba(0,0,0,.35);backdrop-filter:none;-webkit-backdrop-filter:none';
  l.addEventListener('click', (e) => { const b = e.target.closest('[data-i]'); if (!b) return; l.remove(); buttons[+b.dataset.i][2]?.(); });
}
function openFolder(it) {
  const l = layer(`<div class="folder-open"><h2>${it.f}</h2><div class="panel">${it.items.map((k) => `<div class="item" data-run="${k}">${icon(CAT[k].ic)}<div class="lab">${CAT[k].n}</div></div>`).join('')}</div></div>`, () => { $('.home').classList.remove('blurred'); $('.wall').classList.remove('blur'); });
  $('.home').classList.add('blurred'); $('.wall').classList.add('blur');
  l.addEventListener('click', (e) => { const r = e.target.closest('[data-run]'); if (r) run(r.dataset.run, r); });
}
function spotlight() {
  const all = Object.keys(CAT);
  const l = layer(`<div class="spot"><div style="display:flex;align-items:center"><div class="search" style="flex:1">${ms('search', '')}<input placeholder="Search" autofocus></div><button class="cancel">Cancel</button></div>
    <div class="res"></div></div>`, () => { $('.home').classList.remove('blurred'); });
  $('.home').classList.add('blurred');
  const res = $('.res', l); const inp = $('input', l);
  const draw = () => {
    const q = inp.value.trim().toLowerCase();
    if (!q) { res.innerHTML = `<h3>Suggestions</h3><div class="sugg">${(S.recent.length ? S.recent : ['spotify', 'chrome', 'shot', 'lock', 'trackpad', 'task', 'youtube', 'settings']).slice(0, 8).map((k) => `<div class="item" data-run="${k}">${icon(CAT[k].ic)}<div class="lab">${CAT[k].n}</div></div>`).join('')}</div>`; return; }
    const hits = all.filter((k) => CAT[k].n.toLowerCase().includes(q) || (CAT[k].does || '').toLowerCase().includes(q));
    res.innerHTML = `<h3>${hits.length ? 'Buttons' : 'No Results'}</h3>${hits.length ? `<div class="list">${hits.map((k) => `<button data-run="${k}">${icon(CAT[k].ic)}<div><b>${CAT[k].n}</b><span>${CAT[k].does || 'DeskMat'}</span></div></button>`).join('')}</div>` : ''}`;
  };
  draw(); inp.oninput = draw; setTimeout(() => inp.focus(), 60);
  l.addEventListener('click', (e) => {
    if (e.target.closest('.cancel')) { l.remove(); $('.home').classList.remove('blurred'); }
    const r = e.target.closest('[data-run]'); if (r) { l.remove(); $('.home').classList.remove('blurred'); run(r.dataset.run, r); }
  });
}

// ---- edit mode: jiggle, add widgets and buttons, edit pages, edit a button ----------------------
function setJiggle(on) { S.jiggle = on; $('.home').classList.toggle('jiggle', on); }
function gallery() {
  const prev = (w) => { const [cs, rs] = SIZE[WIDGETS[w].size]; const [ww, hh] = wSize(cs, rs); return `<div style="transform:scale(${cs > 2 ? .92 : .82});transform-origin:center">${widgetHTML({ w }, ww, hh)}</div>`; };
  const l = layer(`<div class="sheet"><div class="grab"></div><div class="sh"><button data-x>Cancel</button><b>Add</b><span style="width:56px"></span></div>
    <div class="search" style="margin:4px 16px 14px">${ms('search', '')}<input placeholder="Search widgets and buttons"></div>
    <div class="gh" style="margin-top:6px">Widgets</div><div class="gal">${Object.keys(WIDGETS).map((w) => `<div class="card ${WIDGETS[w].size === 'm' ? 'wide' : ''}"><div class="prev">${prev(w)}</div>${WIDGETS[w].n}<button data-add-w="${w}">Add Widget</button></div>`).join('')}</div>
    <div class="gh">Buttons</div><div class="btns">${Object.keys(CAT).filter((k) => !CAT[k].app).map((k) => `<div class="item" data-add-a="${k}">${icon(CAT[k].ic)}<div class="lab">${CAT[k].n}</div></div>`).join('')}</div></div>`);
  l.addEventListener('click', (e) => {
    if (e.target.closest('[data-x]')) return l.remove();
    const w = e.target.closest('[data-add-w]')?.dataset.addW; const a = e.target.closest('[data-add-a]')?.dataset.addA;
    if (!w && !a) return;
    const p = Math.min(S.page, S.pages.length - 1); const it = mk(w ? { w } : { a });
    S.pages[p][w ? 'unshift' : 'push'](it);
    if (pack(S.pages[p]).some((b) => b.r + b.rs > 6)) { S.pages[p].splice(S.pages[p].indexOf(it), 1); S.pages.push([it]); S.page = S.pages.length - 1; }
    l.remove(); renderHome();
  });
}
function editPages() {
  setJiggle(false);
  $('.home').classList.add('blurred'); $('.wall').classList.add('blur');
  const l = document.createElement('div'); l.className = 'layer';
  const draw = () => {
    l.innerHTML = `<div class="scrim" style="background:rgba(0,0,0,.2)"></div><div class="pages-edit"><button class="done editbar-done" style="position:absolute;top:58px;right:18px;height:32px;padding:0 15px;border-radius:16px;background:rgba(255,255,255,.85);color:#000;font-weight:600">Done</button>
      ${S.pages.map((p, i) => `<div class="pg" data-pg="${i}" style="opacity:${S.hidden[i] ? .45 : 1}"><div class="del" data-del="${i}"></div><div class="mini">${pack(p).map((b) => itemHTML(b.it, posX(b.c), posY(b.r))).join('')}</div>
        <div class="ck ${S.hidden[i] ? '' : 'on'}" data-ck="${i}">${S.hidden[i] ? '' : ms('check', '')}</div></div>`).join('')}</div>`;
  };
  draw(); screen().appendChild(l);
  l.addEventListener('click', (e) => {
    if (e.target.closest('.done')) { l.remove(); $('.home').classList.remove('blurred'); $('.wall').classList.remove('blur'); renderHome(); return; }
    const c = e.target.closest('[data-ck]'); if (c) { S.hidden[c.dataset.ck] = !S.hidden[c.dataset.ck]; draw(); return; }
    const d = e.target.closest('[data-del]'); if (d && S.pages.length > 1) alertBox('Delete this page?', 'Its buttons are deleted with it.', [['Cancel', 'bold'], ['Delete', 'red', () => { S.pages.splice(+d.dataset.del, 1); S.page = 0; draw(); }]]);
  });
}
function editButton(it) {
  const isW = !!it.w; const c = it.a ? CAT[it.a] : null;
  const st = { name: isW ? WIDGETS[it.w].n : c.n, color: c?.ic.c || 'blue', glyph: c?.ic.g || 'bolt', kind: 'Open an app' };
  const colors = Object.keys(GRAD); const glyphs = ['bolt', 'lock', 'mic', 'videocam', 'music_note', 'language', 'terminal', 'folder', 'keyboard', 'mouse', 'speed', 'lightbulb', 'rocket_launch', 'star', 'cloud', 'home', 'schedule', 'celebration'];
  const kinds = ['Open an app', 'Open a website', 'Press keys', 'Type text', 'Media', 'Run a script', 'Lock or power'];
  const l = layer('<div class="sheet editbtn"></div>');
  const draw = () => {
    const ic = c && c.ic.k === 'brand' && st.glyph === c.ic.g ? c.ic : { k: 'sys', g: st.glyph, c: st.color };
    $('.sheet', l).innerHTML = `<div class="grab"></div><div class="sh"><button data-x>Cancel</button><b>${isW ? 'Edit Widget' : 'Edit Button'}</b><button class="bold" data-x>Done</button></div>
      <div class="prev">${icon(c && c.ic.k === 'brand' ? c.ic : ic)}<div style="font-size:13px;color:var(--sub)">Preview</div></div>
      <div style="padding:0 16px"><input value="${st.name}" data-name></div>
      ${c && c.ic.k === 'brand' ? '' : `<div class="gh">Colour</div><div class="grp"><div class="sw-row">${colors.map((k) => `<button class="${k === st.color ? 'cur' : ''}" data-col="${k}" style="background:linear-gradient(${GRAD[k][0]},${GRAD[k][1]})"></button>`).join('')}</div></div>
      <div class="gh">Symbol</div><div class="grp"><div class="gl-row">${glyphs.map((g) => `<button class="${g === st.glyph ? 'cur' : ''}" data-gl="${g}">${ms(g, '')}</button>`).join('')}</div></div>`}
      <div class="gh">When tapped</div><div class="grp">${kinds.map((k) => row({ t: k, ck: k === st.kind, act: 'k:' + k })).join('')}</div>
      <div class="gh">When held</div><div class="grp">${row({ t: 'Show the menu', sub: 'Run, Edit, Remove', ck: true })}${row({ t: 'Another action', go: '' })}</div>
      <div class="gf">Changes are saved to the PC and every phone as soon as you tap Done.</div><div style="height:40px"></div>`;
  };
  draw();
  l.addEventListener('click', (e) => {
    if (e.target.closest('[data-x]')) return l.remove();
    const col = e.target.closest('[data-col]'); if (col) { st.color = col.dataset.col; draw(); }
    const gl = e.target.closest('[data-gl]'); if (gl) { st.glyph = gl.dataset.gl; draw(); }
    const k = e.target.closest('[data-act]'); if (k && k.dataset.act.startsWith('k:')) { st.kind = k.dataset.act.slice(2); draw(); }
  });
}

// ---- Control Center ----------------------------------------------------------------------------
function openCC(redraw) {
  let cc = $('.cc');
  if (!cc) { cc = document.createElement('div'); cc.className = 'cc'; screen().appendChild(cc); $('.home').classList.add('blurred'); }
  const tr = TRACKS[S.track];
  cc.innerHTML = `<div class="scrim" data-close></div>
    <div class="top"><button data-cc="pc">${ms('computer', '')}</button><button data-cc="power">${ms('power_settings_new', '')}</button></div>
    <div class="grid">
      <div class="mod c2r2 conn"><button class="rb blue ${S.wifi ? 'on' : ''}" data-cc="wifi">${ms('wifi', '')}</button><button class="rb blue ${S.bt ? 'on' : ''}" data-cc="bt">${ms('bluetooth', '')}</button>
        <button class="rb red ${S.mic ? 'on' : ''}" data-cc="mic">${ms(S.mic ? 'mic_off' : 'mic', '')}</button><button class="rb orange ${S.muted ? 'on' : ''}" data-cc="mute">${ms(S.muted ? 'volume_off' : 'volume_up', '')}</button></div>
      <div class="mod c2r2 music"><svg class="air" viewBox="0 -960 960 960"><path d="${ICONS.ms.airplay}"/></svg><div class="art" style="background-image:url(${IMG[tr[2]]})"></div><b>${tr[0]}</b><span>${tr[1]}</span>
        <div class="pc"><button data-cc="prev">${ms('skip_previous', '')}</button><button data-cc="play">${ms(S.playing ? 'pause' : 'play_arrow', '')}</button><button data-cc="next">${ms('skip_next', '')}</button></div></div>
      <button class="mod sq" data-cc="pad">${ms('mouse', '')}</button><button class="mod sq" data-cc="kb">${ms('keyboard', '')}</button>
      <div class="mod c1r2 slider" data-sl="bright"><div class="fill" style="height:${S.bright}%"></div>${ms('light_mode', '')}</div>
      <div class="mod c1r2 slider" data-sl="vol"><div class="fill" style="height:${S.vol}%"></div>${ms(S.muted ? 'volume_off' : 'volume_up', '')}</div>
      <button class="mod sq" data-cc="shot">${ms('screenshot_region', '')}</button><button class="mod sq" data-cc="desk">${ms('desktop_windows', '')}</button>
      <button class="mod c2 wide" data-cc="out"><div class="ic" style="background:#0a84ff">${ms('headphones', '')}</div><div><b>Speakers</b><span>Sound plays on</span></div></button>
      <button class="mod sq" data-cc="lock">${ms('lock', '')}</button><button class="mod sq" data-cc="task">${ms('speed', '')}</button>
      <button class="mod wide" style="grid-column:span 4" data-cc="pc"><div class="ic">${ms('computer', '')}</div><div><b>${PC}</b><span>Connected over Wi-Fi</span></div></button>
    </div>`;
  if (!redraw) cc.onclick = ccClick;
  $$('.slider', cc).forEach(sliderDrag);
}
function closeCC() { $('.cc')?.remove(); $('.home').classList.remove('blurred'); }
function ccClick(e) {
  if (e.target.dataset.close != null) return closeCC();
  const b = e.target.closest('[data-cc]'); if (!b) return; const k = b.dataset.cc;
  if (k === 'wifi') S.wifi = !S.wifi; if (k === 'bt') S.bt = !S.bt;
  if (k === 'mic') { S.mic = !S.mic; S.on.mute = S.mic; renderHome(); }
  if (k === 'mute') S.muted = !S.muted;
  if (['prev', 'play', 'next'].includes(k)) return media(k);
  if (k === 'pad' || k === 'kb') { closeCC(); return openApp(k === 'pad' ? 'trackpad' : 'keyboard'); }
  if (k === 'power') return powerMenu();
  if (k === 'pc') { closeCC(); return openApp('settings'); }
  if (['shot', 'desk', 'lock', 'task'].includes(k)) { closeCC(); return run({ shot: 'shot', desk: 'desk', lock: 'lock', task: 'task' }[k]); }
  if (k === 'out') { const n = $('b', b); n.textContent = n.textContent === 'Speakers' ? 'Headphones (USB)' : 'Speakers'; return; }
  openCC(true);
}
function sliderDrag(el) {
  el.onpointerdown = (e) => {
    el.setPointerCapture(e.pointerId); const r = el.getBoundingClientRect(); let v = S[el.dataset.sl];
    const startY = e.clientY;
    el.onpointermove = (m) => { const nv = Math.max(0, Math.min(100, Math.round(v + (startY - m.clientY) / r.height * 100))); S[el.dataset.sl] = nv; $('.fill', el).style.height = nv + '%'; };
    el.onpointerup = () => { el.onpointermove = null; $$('.w-vol').forEach((w) => { $('.pct', w).textContent = S.vol + '%'; $('.bar i', w).style.width = S.vol + '%'; }); };
  };
}
function powerMenu() {
  closeCC();
  const p = document.createElement('div'); p.className = 'power';
  p.innerHTML = `<div class="slide"><span>slide to shut down</span><div class="knob">${ms('power_settings_new', '')}</div></div>
    <div style="display:flex;gap:14px">${[['restart_alt', 'Restart'], ['bedtime', 'Sleep'], ['lock', 'Lock']].map(([i, t]) => `<button data-pw="${t}" style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px"><i style="width:56px;height:56px;border-radius:50%;background:rgba(120,120,128,.4);display:grid;place-items:center">${ms(i, '')}</i>${t}</button>`).join('')}</div>
    <button class="cancel"><i>${ms('close', '')}</i>Cancel</button>`;
  $$('i svg', p).forEach((s) => { s.style.cssText = 'width:26px;height:26px;fill:#fff'; });
  $('.knob svg', p).style.cssText = 'width:28px;height:28px;fill:#ff3b30';
  screen().appendChild(p);
  const knob = $('.knob', p); let x0 = 0, x = 0;
  knob.onpointerdown = (e) => { knob.setPointerCapture(e.pointerId); x0 = e.clientX - x; knob.style.transition = 'none';
    knob.onpointermove = (m) => { x = Math.max(0, Math.min(236, m.clientX - x0)); knob.style.transform = `translateX(${x}px)`; $('.slide span', p).style.opacity = 1 - x / 180; };
    knob.onpointerup = () => { knob.onpointermove = null; knob.style.transition = 'transform .3s';
      if (x > 220) { p.remove(); notify(CAT.lock.ic, PC, 'Shutting down in 10 seconds. Tap to cancel.'); island(S_('power_settings_new', 'red'), 'Shutting down', 'In 10 s · tap Cancel to stop'); }
      else { x = 0; knob.style.transform = ''; $('.slide span', p).style.opacity = 1; } }; };
  p.onclick = (e) => { if (e.target.closest('.cancel')) p.remove(); const w = e.target.closest('[data-pw]'); if (w) { p.remove(); island(S_(w.dataset.pw === 'Restart' ? 'restart_alt' : w.dataset.pw === 'Sleep' ? 'bedtime' : 'lock', 'gray'), w.dataset.pw, w.dataset.pw === 'Lock' ? PC + ' is locked' : 'In 10 s · you can still cancel'); } };
}
function notificationCentre() {
  const n = document.createElement('div'); n.className = 'nc';
  const d = new Date();
  n.innerHTML = `<div class="wall" style="background-image:url(${IMG['wall-' + S.wall]})"></div><div class="date">${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
    <div class="clock">${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}</div><div class="list"><h5>Notifications</h5>${(S.notes.length ? S.notes : [{ ic: S_('computer', 'blue'), title: PC, text: 'Connected over Wi-Fi', t: d }]).map((x) =>
      `<div class="banner">${icon(x.ic)}<div><b>${x.title}</b><span>${x.text}</span></div><small>${x.t.getHours()}:${String(x.t.getMinutes()).padStart(2, '0')}</small></div>`).join('')}</div>`;
  screen().appendChild(n);
  let y0 = null; n.onpointerdown = (e) => { y0 = e.clientY; }; n.onpointerup = (e) => { if (y0 != null && (y0 - e.clientY > 40 || Math.abs(y0 - e.clientY) < 6)) n.remove(); y0 = null; };
}

// ---- Lock Screen -------------------------------------------------------------------------------
function renderLock() {
  let l = $('.lock');
  if (!S.locked) { l?.remove(); return; }
  if (!l) { l = document.createElement('div'); l.className = 'lock'; screen().appendChild(l); lockDrag(l); }
  const d = new Date(); const tr = TRACKS[S.track];
  l.innerHTML = `<div class="wall" style="background-image:url(${IMG['wall-' + S.wall]})"></div><div class="shade"></div>
    <div class="date">${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</div>
    <div class="clock">${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}</div>
    <div class="lw">${[['CPU', .43, '#30d158'], ['GPU', .32, '#0a84ff'], ['VOL', S.vol / 100, '#fff']].map(([t, v, c]) => `<div><svg class="ring" viewBox="0 0 54 54"><circle cx="27" cy="27" r="24" fill="none" stroke="rgba(255,255,255,.25)" stroke-width="4"/><circle cx="27" cy="27" r="24" fill="none" stroke="${c}" stroke-width="4" stroke-linecap="round" stroke-dasharray="${150.8 * v} 151" transform="rotate(-90 27 27)"/></svg>${Math.round(v * 100)}<small>${t}</small></div>`).join('')}</div>
    <div class="lnote"><div class="art" style="background-image:url(${IMG[tr[2]]})"></div><div><b>${tr[0]}</b><span>${tr[1]} · ${PC}</span></div><button data-do="play">${ms(S.playing ? 'pause' : 'play_arrow', '')}</button></div>
    <button class="qb l" data-q="pad">${ms('mouse', '')}</button><button class="qb r" data-q="lock">${ms('lock', '')}</button>
    <div class="hint">Swipe up to open</div>`;
}
function lockDrag(l) {
  let y0 = null, dy = 0;
  l.onpointerdown = (e) => { if (e.target.closest('button')) return; y0 = e.clientY; dy = 0; l.style.transition = 'none'; l.setPointerCapture(e.pointerId); };
  l.onpointermove = (e) => { if (y0 == null) return; dy = Math.min(0, e.clientY - y0) / (screen().getBoundingClientRect().width / W); l.style.transform = `translateY(${dy}px)`; };
  l.onpointerup = () => { if (y0 == null) return; y0 = null; l.style.transition = '';
    if (dy < -120) { l.style.transform = 'translateY(-100%)'; S.locked = false; $('.home').classList.remove('away'); setTimeout(() => l.remove(), 450); } else l.style.transform = ''; };
  l.onclick = (e) => {
    const q = e.target.closest('[data-q]'); if (q) { if (q.dataset.q === 'lock') island(CAT.lock.ic, 'Lock PC', 'Locks the PC'); else unlock(() => openApp('trackpad')); }
    if (e.target.closest('[data-do="play"]')) media('play');
  };
}
function unlock(then) { const l = $('.lock'); if (!l) return then?.(); l.style.transform = 'translateY(-100%)'; S.locked = false; $('.home').classList.remove('away'); setTimeout(() => { l.remove(); then?.(); }, 420); }

// ---- touches on the home screen ----------------------------------------------------------------
function homeGestures() {
  const home = $('.home'); let st = null;
  home.addEventListener('pointerdown', (e) => {
    if (e.target.closest('.editbar, button[data-do], [data-do]')) return;
    const itemEl = e.target.closest('.item'); const inPages = e.target.closest('.pages');
    st = { x: e.clientX, y: e.clientY, t: Date.now(), item: itemEl, mode: null, k: screen().getBoundingClientRect().width / W };
    if (itemEl) {
      itemEl.classList.add('down');
      st.timer = setTimeout(() => {
        if (!st || st.mode) return;
        itemEl.classList.remove('down');
        const it = findItem(itemEl.dataset.id)[0]; if (!it) return;
        if (S.jiggle) { st_drag(itemEl, it, e); if (drag) st.mode = 'drag'; }
        else { st.mode = 'menu'; contextMenu(it, itemEl); }
      }, S.jiggle ? 160 : 480);
    }
    if (!inPages && !itemEl) st = null;
  });
  home.addEventListener('pointermove', (e) => {
    if (!st || st.mode === 'menu') return;
    const dx = (e.clientX - st.x) / st.k, dy = (e.clientY - st.y) / st.k;
    if (st.mode === 'drag') return dragMove(e);
    if (!st.mode && Math.hypot(dx, dy) > 8) {
      clearTimeout(st.timer); st.item?.classList.remove('down');
      st.mode = Math.abs(dx) > Math.abs(dy) ? 'swipe' : (dy > 0 && !S.jiggle ? 'pull' : 'none');
      if (st.mode === 'swipe') { $('.pages').style.transition = 'none'; $('.pill').classList.add('swiping'); }
    }
    if (st.mode === 'swipe') $('.pages').style.transform = `translateX(${-S.page * W + dx}px)`;
  });
  const end = (e) => {
    if (!st) return; clearTimeout(st.timer); st.item?.classList.remove('down');
    const dx = (e.clientX - st.x) / st.k, dy = (e.clientY - st.y) / st.k;
    if (st.mode === 'drag') { dragEnd(); st = null; return; }
    if (st.mode === 'swipe') { setPage(S.page + (dx < -60 ? 1 : dx > 60 ? -1 : 0)); setTimeout(() => $('.pill').classList.remove('swiping'), 500); }
    else if (st.mode === 'pull' && dy > 70) spotlight();
    else if (!st.mode && st.item && Date.now() - st.t < 480) tapItem(st.item, e);
    else if (!st.mode && !st.item && S.jiggle) setJiggle(false);
    st = null;
  };
  home.addEventListener('pointerup', end); home.addEventListener('pointercancel', end);
  home.addEventListener('click', (e) => {
    const d = e.target.closest('[data-do]')?.dataset.do;
    if (d === 'play' || d === 'next' || d === 'prev') return media(d);
    if (d === 'focus') { S.focus.run = !S.focus.run; return renderHome(); }
    if (d === 'libsearch') return spotlight();
    const r = e.target.closest('[data-run]'); if (r) return run(r.dataset.run, r);
    const g = e.target.closest('[data-group]'); if (g) openGroup(g.dataset.group);
  });
  home.addEventListener('pointerdown', (e) => {
    const bar = e.target.closest('[data-do="volbar"]'); if (!bar) return;
    e.stopPropagation(); bar.setPointerCapture(e.pointerId);
    const set = (x) => { const r = bar.getBoundingClientRect(); S.vol = Math.max(0, Math.min(100, Math.round((x - r.left) / r.width * 100))); $('i', bar).style.width = S.vol + '%'; $('.pct', bar.parentElement).textContent = S.vol + '%'; };
    set(e.clientX); bar.onpointermove = (m) => set(m.clientX); bar.onpointerup = () => { bar.onpointermove = null; };
  }, true);
}
function openGroup(name) {
  const g = libraryGroups().find((x) => x[0] === name);
  openFolder({ f: name, items: g ? g[1] : [] });
}
function tapItem(el, e) {
  if (e.target.closest('.minus')) { const it = findItem(el.dataset.id)[0]; return confirmRemove(it, it.w ? WIDGETS[it.w].n : it.f || CAT[it.a].n); }
  if (S.jiggle) return;
  const it = findItem(el.dataset.id)[0]; if (!it) return;
  if (it.f) return openFolder(it);
  if (it.a) return run(it.a, el);
}
let drag = null;
function st_drag(el, it, e) {
  const [, arr] = findItem(it.id); if (arr === S.dock) return;
  const s = screen().getBoundingClientRect(); const k = s.width / W; const r = el.getBoundingClientRect();
  drag = { el, it, arr, k, ox: (e.clientX - r.left) / k, oy: (e.clientY - r.top) / k, s };
  el.classList.add('lifting');
}
function dragMove(e) {
  if (!drag) return; const { el, k, s } = drag;
  const page = el.closest('.page').getBoundingClientRect();
  const x = (e.clientX - page.left) / k - drag.ox, y = (e.clientY - page.top) / k - drag.oy;
  el.style.left = x + 'px'; el.style.top = y + 'px';
  const c = Math.max(0, Math.min(3, Math.round((x - GX - (CELL - IC) / 2) / CELL))), r = Math.max(0, Math.round(y / ROW));
  const arr = drag.arr; const laid = pack(arr);
  const target = laid.find((b) => b.it !== drag.it && r >= b.r && r < b.r + b.rs && c >= b.c && c < b.c + b.cs);
  if (target) {
    const from = arr.indexOf(drag.it), to = arr.indexOf(target.it);
    arr.splice(from, 1); arr.splice(to, 0, drag.it);
    pack(arr).forEach((b) => { if (b.it === drag.it) return; const n = $(`.item[data-id="${b.it.id}"]`); if (n) { n.style.left = posX(b.c) + 'px'; n.style.top = posY(b.r) + 'px'; } });
  }
}
function dragEnd() { if (!drag) return; drag.el.classList.remove('lifting'); drag = null; renderHome(); }

// ---- wallpaper, status, start --------------------------------------------------------------
function setWall() { $$('.screen > .wall, .lock .wall').forEach((w) => { w.style.backgroundImage = `url(${IMG['wall-' + S.wall]})`; }); }
function fit() {
  const dev = $('.device'); const small = innerWidth < 520;
  if (small) { const k = innerWidth / W; dev.style.setProperty('--ph', `${innerHeight / k}px`); dev.style.transform = `scale(${k})`; dev.classList.remove('framed'); }
  else { dev.style.setProperty('--ph', '852px'); const k = Math.min(1.25, (innerHeight - 60) / 852, (innerWidth - 60) / W); dev.style.transform = `scale(${k})`; dev.classList.add('framed'); }
}
function start() {
  document.body.innerHTML = `<div class="stage"><div class="note"><b>DeskMat for iPhone-style phones</b>Swipe up on the Lock Screen. Swipe between pages and past the last one for the App Library.
    Hold an icon for its menu, or an empty spot to arrange. Pull down on the Home Screen to search. Pull down from the top right for Control Center, from the top left for notifications.
    Tap the Dynamic Island while music plays.</div>
    <div class="device framed"><div class="screen"><div class="wall"></div>
      <div class="home away"><div class="editbar"><div style="display:flex;gap:8px"><button class="round" data-e="add">${ms('add', '')}</button><button data-e="menu">Edit${ms('chevron_right', '')}</button></div><button class="done" data-e="done">Done</button></div>
        <div class="pages"></div><div class="pill"><span class="s" style="display:flex;align-items:center;gap:5px">${ms('search', '')}Search</span><span class="dots"></span></div><div class="dock"></div></div>
      <div class="status"><span class="time"></span><span class="right">${ms('wifi', '')}<span class="batt"><i><b style="width:76%"></b></i><s></s></span></span></div>
      <div class="hotzone l"></div><div class="hotzone r"></div><div class="island"></div><div class="homebar"></div></div></div></div>`;
  setWall(); renderHome(); renderLock(); idleIsland(); tickWidgets(); fit();
  addEventListener('resize', fit);
  setInterval(tickWidgets, 1000);
  homeGestures();
  $('.editbar').addEventListener('click', (e) => {
    const b = e.target.closest('[data-e]'); if (!b) return;
    if (b.dataset.e === 'done') setJiggle(false);
    if (b.dataset.e === 'add') gallery();
    if (b.dataset.e === 'menu') {
      const l = layer(`<div class="menu" style="left:16px;top:96px">${[['Add Widget', 'add', 'add'], ['Edit Pages', 'grid_view', 'pages'], ['Wallpaper', 'wallpaper', 'wall']].map(([t, i, a]) => `<button data-m="${a}">${t}${ms(i, '')}</button>`).join('')}</div>`);
      $('.scrim', l).style.cssText = 'background:transparent;backdrop-filter:none;-webkit-backdrop-filter:none';
      l.addEventListener('click', (ev) => { const m = ev.target.closest('[data-m]')?.dataset.m; if (!m) return; l.remove();
        if (m === 'add') gallery(); if (m === 'pages') editPages(); if (m === 'wall') { setJiggle(false); openApp('settings'); setTimeout(() => $('.row[data-go="wall"]')?.click(), 450); } });
    }
  });
  // top corners: notifications (left) and Control Center (right), by tap or pull
  const zone = (el, fn) => { let y0 = null; el.onpointerdown = (e) => { y0 = e.clientY; }; el.onpointerup = (e) => { if (y0 != null) fn(); y0 = null; }; };
  zone($('.hotzone.r'), () => { if (!S.locked) openCC(); });
  zone($('.hotzone.l'), () => { if (!S.locked) notificationCentre(); });
  $('.island').addEventListener('click', (e) => {
    const isl = $('.island'); const d = e.target.closest('[data-do]')?.dataset.do;
    if (d) { e.stopPropagation(); return media(d); }
    if (isl.classList.contains('toast')) return;
    if (isl.classList.contains('big')) { isl.classList.remove('big'); return; }
    if (S.playing || S.musicShown) isl.classList.add('big');
  });
}
start();
