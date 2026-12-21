/* Springboard v2 deck engine: one layout model drawn on the phone and in the Windows editor.
   Items sit on an 8 x 3 grid with a column, row, width and height; any item can be moved anywhere
   and resized, the others make room. */
(function () {
  const D = window.SB2;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const COLS = 8, ROWS = 3, CW = 104, CH = 90, GW = COLS * CW, DOCK_MAX = 6;
  const SIZES = {
    app: [[1, 1, 'Small'], [2, 1, 'Wide'], [2, 2, 'Big']],
    np: [[4, 2, 'Large'], [2, 2, 'Square'], [4, 1, 'Strip']],
    sys: [[2, 1, 'Wide'], [2, 2, 'Square']],
    focus: [[1, 1, 'Small'], [2, 1, 'Wide'], [2, 2, 'Square']],
    vol: [[4, 1, 'Strip'], [2, 1, 'Wide']],
  };
  const WICON = { np: 'note', sys: 'chart', focus: 'hourglass', vol: 'speaker' };
  const HINT = { discord: 'Tap to mute', obs: 'Tap to start streaming', lights: 'Tap to switch on', mic: 'Tap to mute',
    cam: 'Tap to put on air', screen: 'Tap to put on air', brb: 'Tap to put on air' };
  const say = (el, t) => window.DMsay && window.DMsay(el, t);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // ---- model -------------------------------------------------------------------------------------------
  let uid = 0;
  const app = (k, c = 0, r = 0, w = 1, h = 1) => ({ id: k + '-' + (++uid), t: 'app', k, c, r, w, h });
  const wid = (t, c, r, w, h) => ({ id: t + '-' + (++uid), t, c, r, w, h });
  function fresh() {
    uid = 0;
    return {
      wall: 'spring', labels: true, appear: 'auto',
      pages: [
        [wid('np', 0, 0, 4, 2), wid('sys', 0, 2, 2, 1), wid('focus', 2, 2, 2, 1),
          app('spotify', 4, 0), app('discord', 5, 0), app('twitch', 6, 0), app('steam', 7, 0),
          app('chrome', 4, 1), app('figma', 5, 1), app('shot', 6, 1), app('lights', 7, 1),
          app('obs', 4, 2, 2, 1), app('deploy', 6, 2), app('github', 7, 2)],
        [wid('vol', 0, 0, 4, 1), app('cam', 0, 1, 2, 2), app('screen', 2, 1), app('brb', 3, 1), app('game', 2, 2, 2, 1),
          app('youtube', 4, 0), app('notion', 5, 0), app('hype', 6, 0), app('coffee', 7, 0), app('folder', 4, 1), app('sleep', 5, 1)],
      ],
      dock: [app('mic'), app('headset'), app('speaker'), app('lock')],
    };
  }
  let M;
  try { M = JSON.parse(localStorage.getItem('deskmat-sb2') || 'null'); } catch (e) { M = null; }
  if (!M || !M.pages) M = fresh();
  uid = 1000 + Math.floor(Math.random() * 1000);
  let photo = null;
  try { photo = localStorage.getItem('deskmat-sb2-photo'); } catch (e) { /* no storage */ }
  const save = () => { try { localStorage.setItem('deskmat-sb2', JSON.stringify(M)); } catch (e) { /* no storage */ } };

  const all = () => [...M.pages.flat(), ...M.dock];
  const find = (id) => {
    for (let p = 0; p < M.pages.length; p++) { const it = M.pages[p].find((x) => x.id === id); if (it) return { it, page: p }; }
    const it = M.dock.find((x) => x.id === id);
    return it ? { it, page: -1 } : null;
  };
  // ---- your own shortcuts: link, app, file or folder, keys, text, script --------------------------------------
  const OWN = {
    link: { emo: 'globe', title: 'Link', field: 'Address', ph: 'youtube.com/@yourchannel', run: 'Opened' },
    app: { emo: 'desktop', title: 'App', field: 'App or its path', ph: 'C:\\Program Files\\Blender\\blender.exe', run: 'Started' },
    path: { emo: 'folder', title: 'File or folder', field: 'Path', ph: 'D:\\Videos\\Raw', run: 'Opened' },
    keys: { emo: 'keyboard', title: 'Keyboard shortcut', field: 'Keys', ph: 'Ctrl + Shift + M', run: 'Pressed' },
    text: { emo: 'speech', title: 'Type text', field: 'Text', ph: 'Thanks for watching!', run: 'Typed' },
    script: { emo: 'scroll', title: 'Script', field: 'PowerShell command or script file', ph: 'D:\\scripts\\backup.ps1', run: 'Ran' },
  };
  const BRANDS = { 'youtube.com': 'youtube', 'youtu.be': 'youtube', 'github.com': 'github', 'spotify.com': 'spotify', 'twitch.tv': 'twitch',
    'discord.com': 'discord', 'discord.gg': 'discord', 'notion.so': 'notion', 'figma.com': 'figma', 'store.steampowered.com': 'steam', 'steamcommunity.com': 'steam' };
  const host = (v) => { try { return new URL(/^[a-z][\w+.-]*:/i.test(v) ? v : 'https://' + v).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
  const hue = (str) => { let h = 0; for (const ch of str) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
  function ownIcon(o) {
    if (o.kind === 'link') {
      const h = host(o.value), b = BRANDS[h] || BRANDS[h.split('.').slice(-2).join('.')];
      if (b) return D.ICONS[b];
      const x = hue(h || o.label);
      return `<span class="ico sq own" style="--g1:hsl(${x} 85% 62%);--g2:hsl(${(x + 40) % 360} 80% 46%)"><b class="lt">${esc((h || o.label || '?')[0].toUpperCase())}</b><b class="badge"></b></span>`;
    }
    return `<span class="ico sq em"><i class="emo e-${OWN[o.kind].emo}"></i><b class="badge"></b></span>`;
  }
  const metaOf = (it) => it.k === 'own'
    ? { label: it.own.label, kind: 'own', press: `${OWN[it.own.kind].run} ${it.own.value || it.own.label}` }
    : D.META[it.k];
  const iconOf = (it) => it.k === 'own' ? ownIcon(it.own) : D.ICONS[it.k];
  const nameOf = (it) => it.name || (it.t === 'app' ? metaOf(it).label : D.WNAMES[it.t]);
  const sizeName = (it) => (SIZES[it.t].find((s) => s[0] === it.w && s[1] === it.h) || [0, 0, ''])[2];

  // ---- layout ---------------------------------------------------------------------------------------------
  const blank = () => Array.from({ length: ROWS }, () => Array(COLS).fill(0));
  const fits = (g, c, r, w, h) => {
    if (c < 0 || r < 0 || c + w > COLS || r + h > ROWS) return false;
    for (let y = r; y < r + h; y++) for (let x = c; x < c + w; x++) if (g[y][x]) return false;
    return true;
  };
  const mark = (g, c, r, w, h) => { for (let y = r; y < r + h; y++) for (let x = c; x < c + w; x++) g[y][x] = 1; };
  const overlap = (a, b) => a.c < b.c + b.w && b.c < a.c + a.w && a.r < b.r + b.h && b.r < a.r + a.h;
  /* Puts `mov` at its spot; anything it covers moves to the nearest free place. Whatever no longer fits
     on the page "spills" and goes to the next page. Returns {pos: id -> {c, r}, spill: [items]} or null. */
  function arrange(items, mov) {
    if (mov.c < 0 || mov.r < 0 || mov.c + mov.w > COLS || mov.r + mov.h > ROWS) return null;
    const g = blank(); mark(g, mov.c, mov.r, mov.w, mov.h);
    const pos = new Map(), moved = [], spill = [];
    for (const it of items) {
      if (it.id === mov.id) continue;
      if (overlap(it, mov)) moved.push(it); else { mark(g, it.c, it.r, it.w, it.h); pos.set(it.id, { c: it.c, r: it.r }); }
    }
    moved.sort((a, b) => b.w * b.h - a.w * a.h || a.r - b.r || a.c - b.c);
    for (const it of moved) {
      let best = null, bd = 1e9;
      for (let r = 0; r <= ROWS - it.h; r++) for (let c = 0; c <= COLS - it.w; c++) {
        if (!fits(g, c, r, it.w, it.h)) continue;
        const d = Math.abs(c - it.c) + Math.abs(r - it.r) * 1.2;
        if (d < bd) { bd = d; best = { c, r }; }
      }
      if (!best) { spill.push(it); continue; }
      mark(g, best.c, best.r, it.w, it.h); pos.set(it.id, best);
    }
    pos.set(mov.id, { c: mov.c, r: mov.r });
    return { pos, spill };
  }
  /* Applies an arrange() result to page p and sends spilled items to the pages after it. */
  function commit(p, res, T) {
    const page = M.pages[p];
    page.forEach((x) => { const q = res.pos.get(x.id); if (q) { x.c = q.c; x.r = q.r; } });
    if (!res.spill.length) return;
    res.spill.forEach((x) => page.splice(page.indexOf(x), 1));
    let to = p + 1;
    for (const x of res.spill) {
      for (;; to++) {
        if (to >= M.pages.length) M.pages.push([]);
        const spot = firstFree(M.pages[to], x.w, x.h);
        if (spot) { Object.assign(x, spot); M.pages[to].push(x); break; }
      }
      to = p + 1;
    }
    say(T.root, `${res.spill.length === 1 ? '“' + nameOf(res.spill[0]) + '” moved' : res.spill.length + ' items moved'} to the next page`);
  }
  function firstFree(items, w, h) {
    const g = blank(); items.forEach((it) => mark(g, it.c, it.r, it.w, it.h));
    for (let r = 0; r <= ROWS - h; r++) for (let c = 0; c <= COLS - w; c++) if (fits(g, c, r, w, h)) return { c, r };
    return null;
  }

  // ---- targets: the phone and the deck preview in the Windows editor -----------------------------------
  const targets = $$('[data-deck]').map((root) => ({
    root, mode: root.dataset.deck, grid: $('[data-grid]', root), dock: $('[data-dock]', root), dots: $('[data-dots]', root),
    nodes: new Map(), cur: 0, sel: null, editing: root.dataset.deck === 'editor',
  }));
  const phoneT = targets.find((t) => t.mode === 'phone');
  const edT = targets.find((t) => t.mode === 'editor');
  const win = $('.sb2w');
  targets.forEach((T) => {
    ['l', 'r'].forEach((s) => { const e = document.createElement('i'); e.className = 'edge ' + s; T.grid.appendChild(e); });
    const gh = document.createElement('i'); gh.className = 'dghost'; gh.style.display = 'none'; T.grid.appendChild(gh); T.ghost = gh;
  });

  function makeNode(it) {
    const n = document.createElement('div');
    n.dataset.id = it.id;
    if (it.t === 'app') {
      const m = metaOf(it);
      const hint = it.k === 'own' ? (it.own.value || OWN[it.own.kind].title) : HINT[it.k] || (m.kind === 'br' ? 'Opens on Studio PC' : 'Runs on Studio PC');
      n.innerHTML = `<button class="tap" aria-label="${esc(nameOf(it))}">${iconOf(it)}<span class="al"><span class="nl">${esc(nameOf(it))}</span>` +
        `${m.onl ? `<span class="ol">${esc(m.onl)}</span>` : ''}<small>${esc(hint)}</small></span></button>`;
    } else n.innerHTML = D.WIDGETS[it.t];
    n.insertAdjacentHTML('beforeend', `<b class="rm" role="button" aria-label="Remove">${D.MS.remove}</b><i class="rz" aria-label="Resize"></i>`);
    return n;
  }

  function syncTarget(T) {
    const seen = new Set();
    const put = (it, page) => {
      seen.add(it.id);
      let n = T.nodes.get(it.id);
      if (!n) { n = makeNode(it); T.nodes.set(it.id, n); }
      const home = page < 0 ? T.dock : T.grid;
      if (n.parentElement !== home) {
        if (page < 0) T.dock.appendChild(n); else T.grid.insertBefore(n, T.ghost);
      }
      const m = it.t === 'app' ? metaOf(it) : {};
      n.className = `it t-${it.t} s-${page < 0 ? '1x1' : it.w + 'x' + it.h}${m.cls ? ' ' + m.cls : ''}${it.on ? ' on' : ''}` +
        `${T.sel === it.id ? ' sel' : ''}${page >= 0 && page !== T.cur ? ' off' : ''}${T.dragId === it.id ? ' drag' : ''}`;
      const nl = $('.nl', n); if (nl && nl.textContent !== nameOf(it)) nl.textContent = nameOf(it);
      if (page >= 0) {
        n.style.left = it.c * CW + 'px'; n.style.top = it.r * CH + 'px';
        n.style.width = it.w * CW + 'px'; n.style.height = it.h * CH + 'px';
      } else { n.style.left = n.style.top = n.style.width = n.style.height = ''; }
    };
    M.pages.forEach((p, i) => p.forEach((it) => put(it, i)));
    M.dock.forEach((it) => put(it, -1));
    // dock order follows the model
    M.dock.forEach((it) => T.dock.appendChild(T.nodes.get(it.id)));
    for (const [id, n] of T.nodes) if (!seen.has(id)) { n.remove(); T.nodes.delete(id); }
    if (T.cur >= M.pages.length) T.cur = M.pages.length - 1;
    T.dots.innerHTML = M.pages.map((_, i) => `<i class="${i === T.cur ? 'cur' : ''}" data-page="${i}"></i>`).join('');
    T.root.classList.toggle('nolabels', !M.labels);
  }

  function syncAll() {
    targets.forEach(syncTarget);
    walls();
    if (phoneT) sizebar();
    if (win) { inspector(); wpages(); }
  }

  // ---- wallpaper and appearance ---------------------------------------------------------------------------
  let photoDark = false;
  function walls() {
    $$('[data-wall]').forEach((w) => {
      w.className = 'wall art' + (M.wall === 'own' ? '' : ' a-wall-' + M.wall);
      w.style.backgroundImage = M.wall === 'own' && photo ? `url(${photo})` : '';
    });
    const wl = D.WALLS.find((w) => w.k === M.wall);
    $$('[data-wall-name]').forEach((n) => { n.textContent = wl ? wl.name : 'Your photo'; });
    if (win) {
      const dark = M.appear === 'dark' || (M.appear === 'auto' && (wl ? wl.dark : photoDark));
      win.classList.toggle('dark', dark);
      $$('[data-ap]', win).forEach((b) => b.classList.toggle('cur', b.dataset.ap === M.appear));
      $$('[data-labels]', win).forEach((b) => b.classList.toggle('on', M.labels));
    }
  }
  function measurePhoto() {
    if (!photo) return;
    const img = new Image();
    img.onload = () => {
      try {
        const c = document.createElement('canvas'); c.width = c.height = 8;
        const x = c.getContext('2d'); x.drawImage(img, 0, 0, 8, 8);
        const d = x.getImageData(0, 0, 8, 8).data; let s = 0;
        for (let i = 0; i < d.length; i += 4) s += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
        photoDark = s / 64 < 120; walls();
      } catch (e) { /* ignore */ }
    };
    img.src = photo;
  }

  // ---- actions ----------------------------------------------------------------------------------------------
  function run(it, el) {
    if (it.t !== 'app') return;
    const m = metaOf(it);
    if (m.toggle) {
      it.on = !it.on;
      if (it.on && m.group) all().forEach((o) => { if (o !== it && o.t === 'app' && metaOf(o).group === m.group) o.on = false; });
      say(el, m.toggle.split('|')[it.on ? 0 : 1]);
      syncAll(); save();
    } else say(el, m.press || `Opened ${m.label} on Studio PC`);
  }

  function select(T, id) {
    T.sel = id;
    syncAll();
  }
  function setEditing(T, on) {
    if (T.mode !== 'phone') return;
    T.editing = on;
    T.root.classList.toggle('editing', on);
    if (!on) {
      T.sel = null;
      // drop empty pages at the end
      while (M.pages.length > 1 && !M.pages[M.pages.length - 1].length) M.pages.pop();
      save();
    }
    syncAll();
  }

  function removeItem(T, id) {
    const f = find(id); if (!f) return;
    const list = f.page < 0 ? M.dock : M.pages[f.page];
    list.splice(list.indexOf(f.it), 1);
    targets.forEach((t) => { if (t.sel === id) t.sel = null; });
    say(T.root, `Removed “${nameOf(f.it)}”`);
    syncAll(); save();
  }

  function resizeTo(T, it, w, h) {
    const f = find(it.id); if (!f || f.page < 0) return;
    const items = M.pages[f.page];
    const res = arrange(items, { id: it.id, c: Math.min(it.c, COLS - w), r: Math.min(it.r, ROWS - h), w, h });
    it.w = w; it.h = h;
    commit(f.page, res, T);
    syncAll(); save();
  }

  function addItem(T, spec) {
    const [w, h] = spec.t === 'app' ? [1, 1] : SIZES[spec.t][0];
    const it = spec.t === 'app' ? app(spec.k, 0, 0, w, h) : wid(spec.t, 0, 0, w, h);
    if (spec.own) it.own = spec.own;
    const order = [T.cur, ...M.pages.map((_, i) => i).filter((i) => i !== T.cur)];
    let page = -1, spot = null;
    for (const p of order) { spot = firstFree(M.pages[p], w, h); if (spot) { page = p; break; } }
    if (!spot) { M.pages.push([]); page = M.pages.length - 1; spot = { c: 0, r: 0 }; }
    Object.assign(it, spot);
    M.pages[page].push(it);
    T.cur = page; T.sel = it.id;
    if (T.mode === 'phone') { T.editing = true; T.root.classList.add('editing'); }
    say(T.root, `Added “${nameOf(it)}” to page ${page + 1}`);
    syncAll(); save();
  }

  function goPage(T, p) {
    if (p < 0 || p >= M.pages.length || p === T.cur) return;
    const dir = p > T.cur ? 1 : -1;
    T.cur = p;
    syncAll();
    T.grid.animate([{ transform: `translateX(${dir * 60}px)`, opacity: 0 }, { transform: 'none', opacity: 1 }], { duration: 280, easing: 'cubic-bezier(.3,1,.5,1)' });
  }

  // ---- pointer: tap, long press, swipe, drag, resize ------------------------------------------------------
  const gp = (T, ev) => { const r = T.grid.getBoundingClientRect(); const k = r.width / GW; return { x: (ev.clientX - r.left) / k, y: (ev.clientY - r.top) / k, k }; };
  let S = null; // the current pointer session

  targets.forEach((T) => {
    T.root.addEventListener('pointerdown', (ev) => {
      if (ev.button > 0 || ev.target.closest('.sheet,.sizebar,.ebar,.sbar button,[data-dots]')) return;
      const node = ev.target.closest('.it');
      const inDeck = ev.target.closest('[data-grid],[data-dock]');
      if (!inDeck && !ev.target.closest('.wall') && !(T.mode === 'phone' && ev.target === T.root)) return;
      const id = node && node.dataset.id;
      const f = id && find(id);
      // remove badge
      if (ev.target.closest('.rm') && f && (T.editing || T.mode === 'editor')) { ev.preventDefault(); removeItem(T, id); return; }
      // resize handle
      if (ev.target.closest('.rz') && f && f.page >= 0) { ev.preventDefault(); startResize(T, f.it, ev); return; }
      // normal-mode sliders stay sliders
      if (!T.editing && ev.target.closest('[data-slider]')) return;
      if (T.editing) ev.stopPropagation();
      const p = gp(T, ev);
      S = { T, f, node, x0: ev.clientX, y0: ev.clientY, p0: p, moved: false, kind: 'tap', pid: ev.pointerId };
      if (T.editing && f) S.armed = true;
      if (!T.editing) {
        if (node && f && f.it.t === 'app') node.classList.add('down');
        S.lp = setTimeout(() => {
          if (!S || S.moved) return;
          node && node.classList.remove('down');
          S.kind = 'longpress'; S.armed = !!f;
          if (navigator.vibrate) navigator.vibrate(12);
          T.sel = f ? f.it.id : null;
          setEditing(T, true);
        }, 450);
      }
      if (T.mode === 'editor' && f) { T.sel = f.it.id; syncAll(); }
    });
  });

  addEventListener('pointermove', (ev) => {
    if (!S || ev.pointerId !== S.pid) return;
    if (S.kind === 'resize') { moveResize(ev); return; }
    const dx = ev.clientX - S.x0, dy = ev.clientY - S.y0;
    const k = S.p0.k;
    if (!S.moved && Math.hypot(dx, dy) > 6 * Math.max(k, .5)) {
      S.moved = true;
      clearTimeout(S.lp);
      S.node && S.node.classList.remove('down');
      if (S.armed && S.f) startDrag(ev);
      else if (!S.T.editing || !S.f) S.kind = 'swipe';
    }
    if (S.kind === 'drag') moveDrag(ev);
  });

  const end = (ev) => {
    if (!S || (ev && ev.pointerId !== S.pid)) return;
    const s = S; S = null;
    clearTimeout(s.lp);
    s.node && s.node.classList.remove('down');
    if (s.kind === 'resize') { endResize(s); return; }
    if (s.kind === 'drag') { endDrag(s, ev); return; }
    if (s.kind === 'swipe') {
      const dx = ev.clientX - s.x0, dy = ev.clientY - s.y0;
      if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)) goPage(s.T, s.T.cur + (dx < 0 ? 1 : -1));
      return;
    }
    if (s.kind === 'longpress') { s.T.suppress = true; return; }
    // a plain tap
    const T = s.T;
    if (T.editing || T.mode === 'editor') {
      T.sel = s.f ? s.f.it.id : null;
      T.suppress = true;
      syncAll();
    } else if (s.f && s.f.it.t === 'app') { run(s.f.it, s.node); T.suppress = true; }
  };
  addEventListener('pointerup', end);
  addEventListener('pointercancel', (ev) => { if (S && S.kind === 'drag') { restore(); } S && clearTimeout(S.lp); S = null; });

  // While editing, clicks must not press buttons inside widgets (play, timer, like).
  targets.forEach((T) => T.root.addEventListener('click', (ev) => {
    if (T.suppress || T.editing) {
      if (!ev.target.closest('.sheet,.sizebar,.ebar,.sbar button,[data-dots]')) ev.stopPropagation();
      T.suppress = false;
    }
  }, true));

  // ---- drag ---------------------------------------------------------------------------------------------
  let snap = null;
  const clone = (o) => JSON.parse(JSON.stringify(o));
  function restore() {
    if (!snap) return;
    M.pages = snap.pages; M.dock = snap.dock; if (snap.T) snap.T.cur = snap.cur; snap = null;
    targets.forEach((t) => { t.dragId = null; t.ghost.style.display = 'none'; });
    $$('.it').forEach((n) => { n.style.transform = ''; });
    syncAll();
  }
  function startDrag(ev) {
    const T = S.T, it = S.f.it;
    S.kind = 'drag';
    snap = { pages: clone(M.pages), dock: clone(M.dock), cur: T.cur, T };
    T.dragId = it.id; T.sel = it.id;
    // where inside the item the pointer grabbed it, in grid units
    if (S.f.page >= 0) S.grab = { x: S.p0.x - it.c * CW, y: S.p0.y - it.r * CH };
    else S.grab = { x: CW / 2, y: CH / 2 };
    S.w = S.f.page >= 0 ? it.w : 1; S.h = S.f.page >= 0 ? it.h : 1;
    S.page = S.f.page; // -1 = dock
    S.res = null;
    syncTarget(T);
    if (T.mode === 'phone' && phoneT) sizebar(true);
  }
  function moveDrag(ev) {
    const T = S.T, it = S.f.it, p = gp(T, ev);
    S.node.style.transform = `translate(${(ev.clientX - S.x0) / p.k}px, ${(ev.clientY - S.y0) / p.k}px)`;
    const dr = T.dock.getBoundingClientRect();
    const overDock = ev.clientY > dr.top - 8 * p.k && ev.clientX > dr.left - 30 * p.k && ev.clientX < dr.right + 30 * p.k;
    T.dock.classList.toggle('hot', overDock && it.t === 'app');
    S.overDock = overDock;
    // page edges
    const edge = !overDock && S.f.page >= 0 && p.y > -20 && p.y < ROWS * CH + 20 ? (p.x < 14 ? -1 : p.x > GW - 14 ? 1 : 0) : 0;
    $$('.edge', T.grid).forEach((e) => e.classList.toggle('hot', (e.classList.contains('l') && edge < 0) || (e.classList.contains('r') && edge > 0)));
    if (edge !== S.edge) {
      S.edge = edge; clearTimeout(S.et);
      if (edge && (edge > 0 || T.cur > 0)) S.et = setTimeout(() => flip(edge), 550);
    }
    if (overDock) { T.ghost.style.display = 'none'; resetOthers(T); S.res = null; return; }
    const c = Math.round((p.x - S.grab.x) / CW), r = Math.round((p.y - S.grab.y) / CH);
    const cc = Math.max(0, Math.min(COLS - S.w, c)), rr = Math.max(0, Math.min(ROWS - S.h, r));
    if (S.res && S.rc === cc && S.rr === rr) return;
    S.rc = cc; S.rr = rr;
    const items = M.pages[T.cur].filter((x) => x.id !== it.id);
    const res = arrange(items, { id: it.id, c: cc, r: rr, w: S.w, h: S.h });
    const g = T.ghost;
    g.style.display = 'block';
    g.style.left = cc * CW + 6 + 'px'; g.style.top = rr * CH + 6 + 'px'; g.style.width = S.w * CW - 12 + 'px'; g.style.height = S.h * CH - 12 + 'px';
    g.classList.toggle('bad', !res);
    S.res = res;
    // let the others make room right away; anything that won't fit fades, it goes to the next page
    items.forEach((x) => {
      const n = T.nodes.get(x.id), q = res && res.pos.get(x.id);
      n.classList.toggle('spill', !!res && !q);
      if (q) { n.style.left = q.c * CW + 'px'; n.style.top = q.r * CH + 'px'; }
    });
  }
  function resetOthers(T) {
    M.pages[T.cur].forEach((x) => { if (x.id === T.dragId) return; const n = T.nodes.get(x.id); n.classList.remove('spill'); n.style.left = x.c * CW + 'px'; n.style.top = x.r * CH + 'px'; });
  }
  function flip(dir) {
    if (!S || S.kind !== 'drag') return;
    const T = S.T, it = S.f.it;
    let to = T.cur + dir;
    if (to < 0) return;
    if (to >= M.pages.length) M.pages.push([]);
    // take the item along to the next page
    const from = S.page >= 0 ? M.pages[S.page] : M.dock;
    if (from.includes(it)) from.splice(from.indexOf(it), 1);
    if (S.page < 0) { it.w = S.w; it.h = S.h; }
    M.pages[to].push(it);
    S.page = to;
    resetOthers(T);
    T.cur = to; S.res = null; S.rc = -1; S.edge = 0;
    syncTarget(T);
    S.node.classList.add('drag');
    T.grid.animate([{ transform: `translateX(${dir * 60}px)`, opacity: .3 }, { transform: 'none', opacity: 1 }], { duration: 260 });
  }
  function endDrag(s, ev) {
    const T = s.T, it = s.f.it;
    clearTimeout(s.et);
    $$('.edge', T.grid).forEach((e) => e.classList.remove('hot'));
    T.dock.classList.remove('hot');
    T.ghost.style.display = 'none';
    s.node.style.transform = '';
    T.dragId = null;
    const home = s.page >= 0 ? M.pages[s.page] : M.dock;
    if (s.overDock) {
      if (it.t !== 'app') { say(T.root, 'Widgets live on the deck, not in the dock'); restore(); return; }
      if (s.page >= 0 && M.dock.length >= DOCK_MAX) { say(T.root, 'The dock holds 6. Take one out first.'); restore(); return; }
      home.splice(home.indexOf(it), 1);
      // insert where it was dropped
      const xs = M.dock.map((d) => { const r = T.nodes.get(d.id).getBoundingClientRect(); return r.left + r.width / 2; });
      let at = xs.findIndex((x) => ev.clientX < x); if (at < 0) at = M.dock.length;
      M.dock.splice(at, 0, it);
      snap = null; syncAll(); save();
      return;
    }
    if (!s.res) { restore(); return; }
    if (s.page < 0) { home.splice(home.indexOf(it), 1); it.w = s.w; it.h = s.h; M.pages[T.cur].push(it); }
    commit(T.cur, s.res, T);
    snap = null;
    syncAll(); save();
  }

  // ---- resize ---------------------------------------------------------------------------------------------
  function startResize(T, it, ev) {
    T.sel = it.id;
    S = { T, it, kind: 'resize', pid: ev.pointerId, p0: gp(T, ev), w0: it.w, h0: it.h, last: { w: it.w, h: it.h, c: it.c, r: it.r, res: null } };
    snap = { pages: clone(M.pages), dock: clone(M.dock) };
    syncAll();
  }
  function moveResize(ev) {
    const T = S.T, it = S.it, p = gp(T, ev);
    const want = { w: S.w0 + (p.x - S.p0.x) / CW, h: S.h0 + (p.y - S.p0.y) / CH };
    let best = null, bd = 1e9;
    for (const [w, h] of SIZES[it.t]) { const d = (w - want.w) ** 2 + (h - want.h) ** 2; if (d < bd) { bd = d; best = { w, h }; } }
    if (best.w === S.last.w && best.h === S.last.h) return;
    const c = Math.min(it.c, COLS - best.w), r = Math.min(it.r, ROWS - best.h);
    const res = arrange(M.pages[T.cur], { id: it.id, c, r, w: best.w, h: best.h });
    if (!res) return;
    S.last = { ...best, c, r, res };
    // preview: the original layout from the snapshot, then this size
    const base = clone(snap.pages[T.cur]);
    M.pages[T.cur].forEach((x) => { const o = base.find((y) => y.id === x.id); if (o) { x.c = o.c; x.r = o.r; } });
    it.w = best.w; it.h = best.h;
    M.pages[T.cur].forEach((x) => { const q = res.pos.get(x.id); if (q) { x.c = q.c; x.r = q.r; } });
    syncAll();
    res.spill.forEach((x) => { const n = T.nodes.get(x.id); n && n.classList.add('spill'); });
  }
  function endResize(s) {
    snap = null;
    if (s.last.res) { commit(s.T.cur, s.last.res, s.T); if (!s.last.res.spill.length) say(s.T.root, `${nameOf(s.it)}: ${sizeName(s.it).toLowerCase()}`); }
    save(); syncAll();
  }

  // ---- phone: size bar, sheets ------------------------------------------------------------------------------
  const glyph = (w, h) => `<span class="gl" style="grid-template-columns:repeat(${w},auto)">${'<i></i>'.repeat(w * h)}</span>`;
  const bigIcon = (it) => it.t === 'app' ? iconOf(it) : `<span class="wi"><i class="emo e-${WICON[it.t]}"></i></span>`;
  function sizebar(hide) {
    const T = phoneT, bar = $('[data-sizebar]', T.root);
    const f = T.sel && find(T.sel);
    if (!T.editing || !f || hide) { bar.classList.remove('show'); return; }
    const it = f.it;
    const chips = f.page < 0 ? '<span class="nm" style="opacity:.7;font-weight:500">In the dock. Drag it up to make it bigger.</span>'
      : SIZES[it.t].map(([w, h, n]) => `<button class="sz${w === it.w && h === it.h ? ' cur' : ''}" data-sz="${w}x${h}">${glyph(w, h)}${n}</button>`).join('');
    bar.innerHTML = `<span class="nm">${bigIcon(it)}${esc(nameOf(it))}</span>${chips}<button class="x" data-sz="close" aria-label="Close">${D.MS.check}</button>`;
    bar.classList.add('show');
  }

  function addSheet() {
    const w = Object.keys(D.WNAMES).map((t) => `<button class="wg" data-add-w="${t}"><span class="wi" style="background:${{ np: '#1db954', sys: '#1c1c1e', focus: '#fff', vol: '#0a84ff' }[t]}"><i class="emo e-${WICON[t]}"></i></span>` +
      `<span>${D.WNAMES[t]}<small>${SIZES[t].map((s) => s[2]).join(', ')}</small></span></button>`).join('');
    const b = Object.keys(D.META).map((k) => `<button class="bg" data-add-b="${k}">${D.ICONS[k]}<span>${esc(D.META[k].label)}</span></button>`).join('');
    const o = Object.keys(OWN).map((k) => `<button class="wg" data-own="${k}"><span class="wi own-${k}"><i class="emo e-${OWN[k].emo}"></i></span><span>${{ path: 'File or folder', keys: 'Keys', text: 'Text' }[k] || OWN[k].title}</span></button>`).join('');
    return `<div class="sh-h"><b>Add to the deck</b><span class="sp"></span><button class="x" data-close aria-label="Close">${D.MS.close}</button></div>
      <div class="sh-sc"><p class="sh-l">Make your own</p><div class="wgal own6">${o}</div><p class="sh-l">Widgets</p><div class="wgal">${w}</div><p class="sh-l">Buttons</p><div class="bgal">${b}</div></div>`;
  }
  function ownForm(kind) {
    const k = OWN[kind];
    return `<div class="sh-h"><button class="x" data-back aria-label="Back">${D.MS.chevron_left}</button><b>${k.title}</b><span class="sp"></span>
        <button class="x" data-close aria-label="Close">${D.MS.close}</button></div>
      <form class="ownf" data-ownf="${kind}"><span class="prev" data-own-prev>${ownIcon({ kind, value: '', label: k.title })}</span>
        <div class="flds"><label>${k.field}<input name="value" placeholder="${esc(k.ph)}" autocomplete="off" required></label>
          <label>Name<input name="label" placeholder="${kind === 'link' ? 'Uses the website name if empty' : esc(k.title)}" autocomplete="off"></label>
          <button class="pill" type="submit">${D.MS.add}Add to the deck</button></div></form>`;
  }
  function wallSheet() {
    const t = D.WALLS.map((w) => `<button class="wp${M.wall === w.k ? ' cur' : ''}" data-wall-k="${w.k}"><span class="th art a-wall-${w.k}"></span>${w.name}</button>`).join('');
    const own = `<label class="wp${M.wall === 'own' ? ' cur' : ''}"><span class="th own"${photo ? ` style="background:center/cover url(${photo})"` : ''}>${photo ? '' : D.MS.photo}</span>Your photo<input type="file" accept="image/*" data-photo hidden></label>`;
    return `<div class="sh-h"><b>Wallpaper</b><span class="sp"></span><button class="x" data-close aria-label="Close">${D.MS.close}</button></div>
      <div class="sh-sc"><div class="walls">${t}${own}</div>
      <div class="wopts"><div class="wopt">Show names under icons<button class="sw${M.labels ? ' on' : ''}" data-labels><i></i></button></div>
        <button class="wopt btn" data-reset>${D.MS.restart_alt}Start the layout over</button></div></div>`;
  }
  function openSheet(T, kind) {
    if (T.mode === 'phone') {
      const sh = $('[data-sheet]', T.root);
      $('[data-sheet-in]', sh).innerHTML = kind === 'add' ? addSheet() : wallSheet();
      sh.dataset.kind = kind; sh.classList.add('show');
      sizebar(true);
    } else {
      const m = $('[data-wmodal]', win);
      $('[data-wmodal-in]', m).innerHTML = kind === 'add' ? addSheet() : wallSheet();
      m.dataset.kind = kind; m.classList.add('show');
    }
  }
  function closeSheets() {
    $$('[data-sheet].show,[data-wmodal].show').forEach((s) => s.classList.remove('show'));
    if (phoneT) sizebar();
  }
  const refreshSheets = () => $$('[data-sheet].show,[data-wmodal].show').forEach((s) => {
    if (s.dataset.kind === 'wall') $('[data-sheet-in],[data-wmodal-in]', s).innerHTML = wallSheet();
  });

  document.addEventListener('click', (ev) => {
    const t = ev.target;
    const T = t.closest('.sb2w') ? edT : phoneT;
    if (!T) return;
    const ed = t.closest('[data-ed],[data-wed]');
    if (ed) {
      const a = ed.dataset.ed || ed.dataset.wed;
      if (a === 'edit') { T.sel = null; setEditing(T, true); }
      else if (a === 'done') setEditing(T, false);
      else openSheet(T, a);
      return;
    }
    if (t.closest('[data-close]') || t.matches('[data-sheet],[data-wmodal]')) { closeSheets(); return; }
    const ow = t.closest('[data-own]');
    if (ow) { const box = t.closest('[data-sheet-in],[data-wmodal-in]'); box.innerHTML = ownForm(ow.dataset.own); $('input', box).focus(); return; }
    if (t.closest('[data-back]')) { t.closest('[data-sheet-in],[data-wmodal-in]').innerHTML = addSheet(); return; }
    const aw = t.closest('[data-add-w]'), ab = t.closest('[data-add-b]');
    if (aw || ab) { closeSheets(); addItem(T, aw ? { t: aw.dataset.addW } : { t: 'app', k: ab.dataset.addB }); return; }
    const wk = t.closest('[data-wall-k]');
    if (wk) { M.wall = wk.dataset.wallK; save(); walls(); refreshSheets(); return; }
    if (t.closest('[data-labels]')) { M.labels = !M.labels; save(); syncAll(); refreshSheets(); return; }
    if (t.closest('[data-reset]')) {
      const keep = { wall: M.wall, appear: M.appear }; M = Object.assign(fresh(), keep); uid = 2000 + Math.floor(Math.random() * 1000);
      targets.forEach((x) => { x.cur = 0; x.sel = null; }); edT && (edT.sel = M.pages[0][4].id);
      closeSheets(); save(); syncAll(); say(T.root, 'The layout is back to the start'); return;
    }
    const ap = t.closest('[data-ap]');
    if (ap) { M.appear = ap.dataset.ap; save(); walls(); return; }
    const sz = t.closest('[data-sz]');
    if (sz) {
      if (sz.dataset.sz === 'close') { T.sel = null; syncAll(); return; }
      const f = find(T.sel); if (!f) return;
      const [w, h] = sz.dataset.sz.split('x').map(Number);
      resizeTo(T, f.it, w, h); return;
    }
    const dot = t.closest('[data-page]');
    if (dot) { const tt = targets.find((x) => x.root.contains(dot)); goPage(tt, +dot.dataset.page); return; }
    const wp = t.closest('[data-wpage]');
    if (wp) {
      if (wp.dataset.wpage === 'new') { M.pages.push([]); save(); edT.sel = null; goPage(edT, M.pages.length - 1); return; }
      goPage(edT, +wp.dataset.wpage); return;
    }
    const tr = t.closest('[data-try]');
    if (tr) { const f = find(edT.sel); if (f) run(f.it, tr); return; }
    const rmv = t.closest('[data-remove]');
    if (rmv) { if (edT.sel) removeItem(edT, edT.sel); return; }
  });
  document.addEventListener('submit', (ev) => {
    const f = ev.target.closest('[data-ownf]'); if (!f) return;
    ev.preventDefault();
    const kind = f.dataset.ownf, value = f.elements['value'].value.trim(), h = kind === 'link' ? host(value) : '';
    let label = f.elements['label'].value.trim();
    const br = BRANDS[h] || BRANDS[h.split('.').slice(-2).join('.')];
    if (!label && br) label = D.META[br].label;
    if (!label) label = kind === 'link' ? (h.split('.').slice(-2, -1)[0] || h || 'Link').replace(/^./, (c) => c.toUpperCase())
      : kind === 'app' || kind === 'path' || kind === 'script' ? value.split(/[\\/]/).pop().replace(/\.[^.]+$/, '') || OWN[kind].title : OWN[kind].title;
    label = label.replace(/^./, (c) => c.toUpperCase());
    const T = f.closest('.sb2w') ? edT : phoneT;
    closeSheets();
    addItem(T, { t: 'app', k: 'own', own: { kind, value, label: label.slice(0, 24) } });
  });
  document.addEventListener('input', (ev) => {
    const f = ev.target.closest('[data-ownf]'); if (!f) return;
    $('[data-own-prev]', f).innerHTML = ownIcon({ kind: f.dataset.ownf, value: f.elements['value'].value.trim(), label: f.elements['label'].value.trim() });
  });
  document.addEventListener('change', (ev) => {
    const inp = ev.target.closest('[data-photo]');
    if (!inp || !inp.files[0]) return;
    const fr = new FileReader();
    fr.onload = () => {
      // shrink the photo so it is quick to draw and fits in browser storage
      const img = new Image();
      img.onload = () => {
        const c = document.createElement('canvas'); const s = Math.min(1, 1600 / img.width);
        c.width = img.width * s; c.height = img.height * s; c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
        photo = c.toDataURL('image/jpeg', .85);
        try { localStorage.setItem('deskmat-sb2-photo', photo); } catch (e) { /* too big to keep */ }
        M.wall = 'own'; save(); measurePhoto(); walls(); refreshSheets();
      };
      img.src = fr.result;
    };
    fr.readAsDataURL(inp.files[0]);
  });
  document.addEventListener('input', (ev) => {
    const rv = ev.target.closest('[data-reval]');
    if (rv) { const f = find(edT.sel); if (f && f.it.own) { f.it.own.value = rv.value.trim(); save(); } return; }
    const n = ev.target.closest('[data-rename]');
    if (!n) return;
    const f = find(edT.sel); if (!f) return;
    f.it.name = n.value.trim() || undefined;
    targets.forEach(syncTarget); save();
    const h = $('[data-insp] .ih b', win); if (h) h.textContent = nameOf(f.it);
  });
  addEventListener('keydown', (ev) => {
    if (ev.key !== 'Escape') return;
    if ($('[data-sheet].show,[data-wmodal].show')) closeSheets();
    else if (phoneT && phoneT.editing) setEditing(phoneT, false);
  });

  // ---- Windows: inspector and page picker -----------------------------------------------------------------
  function wpages() {
    const box = $('[data-wpages]', win); if (!box) return;
    box.innerHTML = M.pages.map((_, i) => `<button class="${i === edT.cur ? 'cur' : ''}" data-wpage="${i}">Page ${i + 1}</button>`).join('') +
      `<button class="np2" data-wpage="new" aria-label="Add a page">${D.MS.add}</button>`;
  }
  function inspector() {
    const box = $('[data-insp]', win); if (!box) return;
    if (document.activeElement && document.activeElement.matches('[data-rename],[data-reval]') && box.contains(document.activeElement)) return;
    const f = edT.sel && find(edT.sel);
    if (!f) {
      box.innerHTML = `<div class="empty">${D.MS.open_with}<b>Pick something on the deck</b><span>Then change its name, size and what it does here.</span>
        <button class="pill" data-wed="add">${D.MS.add}Add to the deck</button></div>`;
      return;
    }
    const it = f.it, m = it.t === 'app' ? metaOf(it) : null;
    const kind = m ? (m.kind === 'br' ? `${m.label} button` : m.kind === 'art' ? 'Scene button' : 'Button') : 'Widget';
    const where = f.page < 0 ? 'In the dock' : `Page ${f.page + 1} · row ${it.r + 1}, column ${it.c + 1}`;
    const sizes = f.page < 0 ? '<div class="gr"><span>Size</span><em>Dock icons are small</em></div>'
      : `<div class="gr szs">${SIZES[it.t].map(([w, h, n]) => `<button class="${w === it.w && h === it.h ? 'cur' : ''}" data-sz="${w}x${h}">${glyph(w, h)}${n}</button>`).join('')}</div>`;
    const tap = m ? (m.toggle ? `Switch · ${m.toggle.split('|')[0]}` : (m.press || `Open ${m.label}`)) : { np: 'Play, pause, next song', sys: 'Shows CPU, GPU and memory', focus: 'Starts a 25 minute timer', vol: 'Drag to set the volume' }[it.t];
    box.innerHTML = `<div class="ih"><span class="big">${bigIcon(it)}</span><div><b>${esc(nameOf(it))}</b><span>${kind}</span></div></div>
      <div class="grp"><div class="gr"><span>Name</span><input class="nmi" data-rename value="${esc(nameOf(it))}" aria-label="Name"></div>
        ${it.k === 'own' ? `<div class="gr"><span>${OWN[it.own.kind].field}</span><input class="nmi" data-reval value="${esc(it.own.value)}" aria-label="${OWN[it.own.kind].field}"></div>` : ''}
        <div class="gr"><span>Where</span><em>${where}</em></div></div>
      <p class="gh">Size</p><div class="grp">${sizes}</div>
      <p class="gh">What it does</p>
      <div class="grp"><div class="gr"><span class="gi" style="background:#0a84ff">${D.MS.open_with}</span><span>Tap</span><em>${esc(tap)}</em></div>
        ${m ? `<div class="gr"><span class="gi" style="background:#ff9f0a">${D.MS.drag_pan}</span><span>Hold</span><em>Nothing</em></div>` : ''}</div>
      <div class="ibtns">${m ? '<button class="pill" data-try>Try it</button>' : ''}<button class="pill ghost" data-remove>Remove</button></div>`;
  }

  // ---- start ------------------------------------------------------------------------------------------------
  if (edT) edT.sel = (M.pages[0].find((x) => x.k === 'discord') || M.pages[0][0] || {}).id || null;
  if (M.wall === 'own') measurePhoto();
  syncAll();
})();
