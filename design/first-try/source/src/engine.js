/* DeskMat UI prototype engine. One instance draws either the phone deck or the Windows app,
   in any of the five concepts (the look comes from the theme class on the root). */
(function () {
  const ic = (name, fill, cls) => {
    const p = (ICONS[name] || ICONS.apps)[fill ? 1 : 0];
    return `<svg class="i${cls ? ' ' + cls : ''}" viewBox="0 -960 960 960" aria-hidden="true"><path d="${p}"/></svg>`;
  };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const two = (n) => String(n).padStart(2, '0');

  const SONGS = [
    { t: 'Midnight City', a: 'M83', c: ['#ff7a59', '#6b4cff'] },
    { t: 'Breathe', a: 'Télépopmusik', c: ['#2dd4bf', '#1e3a8a'] },
    { t: 'Nightcall', a: 'Kavinsky', c: ['#f472b6', '#312e81'] },
  ];

  // The deck. cat = what kind of button it is (colours in some concepts).
  const PAGES = [
    { id: 'main', name: 'Main', rows: 3, cols: 5, tiles: [
      { id: 'np', r: 0, c: 0, cs: 2, kind: 'now', cat: 'media' },
      { id: 'play', r: 0, c: 2, kind: 'play', icon: 'play_arrow', label: 'Play', cat: 'media' },
      { id: 'next', r: 0, c: 3, kind: 'next', icon: 'skip_next', label: 'Next', cat: 'media' },
      { id: 'vol', r: 0, c: 4, rs: 2, kind: 'slider', label: 'Volume', cat: 'media' },
      { id: 'mic', r: 1, c: 0, kind: 'toggle', icon: 'mic', iconOn: 'mic_off', label: 'Mic', labelOn: 'Muted', cat: 'system', accent: true },
      { id: 'disc', r: 1, c: 1, kind: 'toggle', icon: 'headphones', iconOn: 'volume_off', label: 'Discord', labelOn: 'Deafened', cat: 'apps' },
      { id: 'shot', r: 1, c: 2, kind: 'key', icon: 'screenshot_monitor', label: 'Screenshot', cat: 'system', say: 'Screenshot saved to Pictures' },
      { id: 'lock', r: 1, c: 3, kind: 'key', icon: 'lock', label: 'Lock PC', cat: 'system', say: 'Studio PC locked' },
      { id: 'code', r: 2, c: 0, kind: 'key', icon: 'code', label: 'VS Code', cat: 'apps', say: 'Opened VS Code' },
      { id: 'web', r: 2, c: 1, kind: 'key', icon: 'public', label: 'Browser', cat: 'apps', say: 'Opened the browser' },
      { id: 'cpu', r: 2, c: 2, kind: 'gauge', label: 'CPU', cat: 'live' },
      { id: 'focus', r: 2, c: 3, kind: 'timer', label: 'Focus', cat: 'live', secs: 1500 },
      { id: 'clock', r: 2, c: 4, kind: 'clock', cat: 'live' },
    ], portrait: { rows: 5, cols: 3, place: {
      np: [0, 0, 1, 3], play: [1, 0], next: [1, 1], vol: [1, 2, 2, 1], mic: [2, 0], disc: [2, 1],
      shot: [3, 0], lock: [3, 1], cpu: [3, 2], code: [4, 0], web: [4, 1], focus: [4, 2] } } },
    { id: 'stream', name: 'Stream', rows: 3, cols: 5, tiles: [
      { id: 'live', r: 0, c: 0, cs: 2, kind: 'toggle', icon: 'radio_button_checked', iconOn: 'stop', label: 'Go live', labelOn: 'Live 00:42', cat: 'stream', accent: true },
      { id: 'cam', r: 0, c: 2, kind: 'scene', icon: 'videocam', label: 'Camera', cat: 'stream' },
      { id: 'scr', r: 0, c: 3, kind: 'scene', icon: 'desktop_windows', label: 'Screen', cat: 'stream' },
      { id: 'brb', r: 0, c: 4, kind: 'scene', icon: 'coffee', label: 'Be right back', cat: 'stream' },
      { id: 'mic2', r: 1, c: 0, kind: 'toggle', icon: 'mic', iconOn: 'mic_off', label: 'Mic', labelOn: 'Muted', cat: 'system' },
      { id: 'desk', r: 1, c: 1, cs: 2, kind: 'slider', label: 'Desktop audio', cat: 'media' },
      { id: 'chat', r: 1, c: 3, kind: 'key', icon: 'forum', label: 'Chat', cat: 'apps', say: 'Opened Twitch chat' },
      { id: 'clip', r: 1, c: 4, kind: 'key', icon: 'photo_camera', label: 'Clip', cat: 'stream', say: 'Clip saved (last 30 s)' },
      { id: 'gpu', r: 2, c: 0, kind: 'gauge', label: 'GPU', unit: '°C', cat: 'live' },
      { id: 'deaths', r: 2, c: 1, kind: 'counter', icon: 'sports_esports', label: 'Deaths', cat: 'live' },
      { id: 'mark', r: 2, c: 2, kind: 'key', icon: 'bolt', label: 'Marker', cat: 'stream', say: 'Marker added at 00:42' },
      { id: 'light', r: 2, c: 3, kind: 'toggle', icon: 'nightlight', iconOn: 'bedtime', label: 'Key light', labelOn: 'Light off', cat: 'apps' },
      { id: 'scene', r: 2, c: 4, kind: 'key', icon: 'auto_awesome', label: 'Hype', cat: 'stream', say: 'Played the hype sound' },
    ] },
  ];

  const ICON_CHOICES = ['play_arrow', 'skip_next', 'volume_up', 'mic', 'headphones', 'videocam', 'screenshot_monitor', 'lock', 'code',
    'public', 'timer', 'forum', 'photo_camera', 'bolt', 'coffee', 'sports_esports', 'nightlight', 'music_note', 'keyboard', 'mouse',
    'content_paste', 'brightness_6', 'power_settings_new', 'folder', 'graphic_eq', 'auto_awesome', 'desktop_windows', 'home'];
  const ACTIONS = [
    ['keyboard', 'Shortcut', 'Press keys, like Ctrl + Shift + M'],
    ['apps', 'Open an app', 'Or a file, folder or website'],
    ['music_note', 'Media', 'Play, pause, next, volume'],
    ['content_paste', 'Type or paste', 'Text, or the clipboard'],
    ['mouse', 'Mouse', 'Click, move, scroll'],
    ['code', 'Run a script', 'PowerShell, cmd or Python'],
    ['extension', 'From a plugin', 'OBS, Spotify, Hue, Twitch…'],
    ['timer', 'On this phone', 'Timer, stopwatch, counter'],
  ];

  class Deck {
    constructor(root, opts) {
      this.root = root;
      this.o = Object.assign({ view: 'phone', theme: 'porcelain', nav: 'sidebar', upright: false, full: true }, opts);
      this.s = {
        page: 0, profile: 'Everyday', pc: 'Studio PC', on: { disc: false, live: false, light: true }, mic: false,
        playing: true, song: 0, vol: 62, desk: 80, scene: 'cam', cpu: 23, gpu: 61, deaths: 3,
        timer: { left: 1500, run: false, at: 0 }, sheet: null, edit: false, sel: 'mic', win: 'deck',
        idle: false, toast: null, approved: false, idleMin: 5, idleMode: 'clock', charge: true, wifi: true,
        ask: true, perm: 'full', iconQ: '', action: 'keyboard', saved: true,
      };
      this.labels = {};
      root.classList.add('dm', 't-' + this.o.theme, 'nav-' + this.o.nav);
      root.addEventListener('click', (e) => this.click(e));
      root.addEventListener('pointerdown', (e) => this.down(e));
      root.addEventListener('input', (e) => this.input(e));
      this.render();
      this.tick = setInterval(() => this.everySecond(), 1000);
    }

    page() { return PAGES[this.s.page]; }
    tile(id) { for (const p of PAGES) for (const t of p.tiles) if (t.id === id) return t; return null; }
    label(t) { return this.labels[t.id] ?? t.label; }

    // ---- tiles ------------------------------------------------------------------------------
    tileHtml(t, place) {
      const s = this.s;
      const [r, c, rs, cs] = place || [t.r, t.c, t.rs || 1, t.cs || 1];
      const pos = `grid-row:${r + 1}/span ${rs || 1};grid-column:${c + 1}/span ${cs || 1}`;
      const wide = (cs || 1) > (rs || 1);
      let on = false, inner = '';
      const lab = (x) => `<span class="lbl">${esc(x)}</span>`;
      switch (t.kind) {
        case 'now': {
          const g = SONGS[s.song];
          on = s.playing;
          inner = `<span class="cover" style="--c1:${g.c[0]};--c2:${g.c[1]}">${ic('music_note', true)}</span>
            <span class="np"><span class="lbl">${esc(g.t)}</span><span class="sub">${esc(g.a)}</span>
            <span class="eq${s.playing ? ' play' : ''}"><i></i><i></i><i></i><i></i></span></span>`;
          break;
        }
        case 'play': inner = ic(s.playing ? 'pause' : 'play_arrow', true) + lab(s.playing ? 'Pause' : 'Play'); break;
        case 'toggle': {
          on = t.id === 'mic' || t.id === 'mic2' ? s.mic : !!s.on[t.id];
          inner = ic(on ? t.iconOn : t.icon, true) + lab(on ? t.labelOn : this.label(t));
          break;
        }
        case 'scene': on = s.scene === t.id; inner = ic(t.icon, true) + lab(this.label(t)); break;
        case 'slider': {
          const v = t.id === 'vol' ? s.vol : s.desk;
          inner = `<span class="sl-head"><span class="lbl">${esc(this.label(t))}</span><b>${v}%</b></span>
            <span class="track ${wide ? 'h' : 'v'}" data-slide="${t.id}"><span class="fill" style="--v:${v}%"></span><span class="knob" style="--v:${v}%"></span></span>`;
          break;
        }
        case 'gauge': {
          const v = t.id === 'cpu' ? s.cpu : s.gpu;
          const max = t.unit ? 100 : 100;
          const frac = Math.min(1, v / max);
          const L = 2 * Math.PI * 40 * 0.75;
          const warn = t.unit ? v >= 75 : v >= 80;
          inner = `<svg class="gauge${warn ? ' warn' : ''}" viewBox="0 0 100 100"><circle class="g-track" cx="50" cy="50" r="40" stroke-dasharray="${L} 999" />
            <circle class="g-fill" cx="50" cy="50" r="40" stroke-dasharray="${L * frac} 999" /></svg>
            <span class="g-num"><b>${v}</b>${t.unit || '%'}</span>${lab(this.label(t))}`;
          break;
        }
        case 'timer': {
          const left = this.timerLeft();
          on = s.timer.run;
          inner = `<span class="big">${Math.floor(left / 60)}:${two(left % 60)}</span>${lab(left === 0 ? 'Done' : this.label(t))}`;
          break;
        }
        case 'clock': {
          const d = new Date();
          inner = `<span class="big">${two(d.getHours())}:${two(d.getMinutes())}</span><span class="lbl">${d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })}</span>`;
          break;
        }
        case 'counter': inner = `<span class="big">${s.deaths}</span>${lab(this.label(t))}`; break;
        default: inner = ic(t.icon, true) + lab(this.label(t));
      }
      const cls = ['key', 'k-' + t.kind, 'cat-' + t.cat, t.accent ? 'accent' : '', on ? 'on' : '',
        wide ? 'wide' : '', (rs || 1) > 1 ? 'tall' : '', this.s.edit && this.o.view === 'phone' ? 'editing' : '',
        this.o.view === 'windows' && this.s.sel === t.id ? 'sel' : ''].filter(Boolean).join(' ');
      const tag = t.kind === 'slider' || t.kind === 'clock' || t.kind === 'gauge' ? 'div' : 'button';
      return `<${tag} class="${cls}" style="${pos}" data-tile="${t.id}" ${tag === 'button' ? `aria-pressed="${on}"` : ''}>${inner}</${tag}>`;
    }

    gridHtml(p, upright) {
      let rows = p.rows, cols = p.cols, tiles = p.tiles.map((t) => this.tileHtml(t));
      if (upright && p.portrait) {
        rows = p.portrait.rows; cols = p.portrait.cols;
        tiles = p.tiles.filter((t) => p.portrait.place[t.id]).map((t) => {
          const [r, c, rs, cs] = p.portrait.place[t.id];
          return this.tileHtml(t, [r, c, rs || 1, cs || 1]);
        });
      } else if (upright) { rows = 5; cols = 3; tiles = p.tiles.slice(0, 15).map((t, i) => this.tileHtml(t, [Math.floor(i / 3), i % 3, 1, 1])); }
      return `<div class="grid" style="--rows:${rows};--cols:${cols}">${tiles.join('')}</div>`;
    }

    timerLeft() {
      const t = this.s.timer;
      if (!t.run) return t.left;
      return Math.max(0, t.left - Math.floor((Date.now() - t.at) / 1000));
    }

    // ---- phone --------------------------------------------------------------------------------
    phoneHtml() {
      const s = this.s, p = this.page();
      const dots = PAGES.map((q, i) => `<button class="dot${i === s.page ? ' cur' : ''}" data-page="${i}" aria-label="${q.name}"></button>`).join('');
      return `<div class="phone${this.o.upright ? ' upright' : ''}${s.edit ? ' is-edit' : ''}">
        <header class="bar">
          <button class="pc" data-act="sheet:settings"><span class="led ok"></span><span class="pcname">${esc(s.pc)}</span><span class="via">USB</span></button>
          <div class="tabs" role="tablist">${PAGES.map((q, i) => `<button role="tab" class="tab${i === s.page ? ' cur' : ''}" data-page="${i}">${esc(q.name)}</button>`).join('')}</div>
          <button class="chip" data-act="sheet:profile">${ic('auto_awesome')}${esc(s.profile)}${ic('keyboard_arrow_down', false, 'chev')}</button>
          <button class="ib${s.edit ? ' cur' : ''}" data-act="edit" aria-label="Edit layout">${ic(s.edit ? 'check' : 'edit')}</button>
          <button class="ib" data-act="sheet:settings" aria-label="Settings">${ic('settings')}</button>
        </header>
        <div class="deck" data-swipe>${this.gridHtml(p, this.o.upright)}</div>
        <footer class="dots">${dots}</footer>
        ${s.edit && !s.sheet ? `<div class="edit-hint">${ic('touch_app')}Tap a button to change it. Drag to move it.</div>` : ''}
        ${this.sheetHtml()}
        ${s.idle ? this.idleHtml() : ''}
        ${s.toast ? `<div class="toast">${s.toast}</div>` : ''}
      </div>`;
    }

    idleHtml() {
      const d = new Date();
      const x = (d.getMinutes() * 37) % 60, y = (d.getMinutes() * 53) % 50;
      if (this.s.idleMode === 'dim') return `<div class="idle dim" data-act="wake"></div>`;
      return `<div class="idle" data-act="wake"><div class="idle-clock" style="left:${10 + x}%;top:${15 + y}%">
        <b>${two(d.getHours())}:${two(d.getMinutes())}</b><span>${d.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}</span><small>Touch to wake</small></div></div>`;
    }

    sheetHtml() {
      const s = this.s;
      if (!s.sheet) return '';
      let body = '';
      if (s.sheet === 'profile') {
        body = `<h3>Profiles</h3><p class="hint">Switches by itself when the app on the PC changes.</p>
          ${['Everyday', 'Streaming', 'Coding'].map((n, i) => `<button class="row${n === s.profile ? ' cur' : ''}" data-profile="${n}">
            ${ic(['home', 'videocam', 'code'][i])}<span><b>${n}</b><small>${['Default', 'When OBS is in front', 'When VS Code is in front'][i]}</small></span>${n === s.profile ? ic('check', false, 'end') : ''}</button>`).join('')}`;
      } else if (s.sheet === 'settings') {
        body = `<h3>Settings</h3>
          <div class="group"><div class="gh">Your PCs</div>
            ${['Studio PC', 'Work laptop'].map((n, i) => `<button class="row${n === s.pc ? ' cur' : ''}" data-pc="${n}">${ic(i ? 'wifi' : 'usb')}
              <span><b>${n}</b><small>${n === s.pc ? 'Connected over ' + (i ? 'Wi-Fi' : 'USB') : 'Tap to switch'}</small></span>${n === s.pc ? ic('check_circle', true, 'end') : ''}</button>`).join('')}
            <button class="row add" data-act="toast:Scan the QR code shown on the other PC">${ic('add')}<span><b>Pair another PC</b></span></button></div>
          <div class="group"><div class="gh">This phone may</div><div class="kv">${ic('shield')}<span>Press and edit<small>Set on the PC under Phones</small></span></div></div>
          <div class="group"><div class="gh">When nobody touches the deck</div>
            <div class="seg">${[0, 1, 5, 15, 30].map((m) => `<button class="${m === s.idleMin ? 'cur' : ''}" data-idle="${m}">${m ? m + ' min' : 'Never'}</button>`).join('')}</div>
            <div class="seg">${[['clock', 'Moving clock'], ['dim', 'Just dim']].map(([k, n]) => `<button class="${k === s.idleMode ? 'cur' : ''}" data-idlemode="${k}">${n}</button>`).join('')}</div>
            <button class="link" data-act="idle">${ic('bedtime')}See it now</button></div>
          <div class="group">${this.sw('charge', 'Battery reminders', 'Unplug at 80 %, charge at 20 %', s.charge)}
            ${this.sw('haptic', 'Vibrate on press', '', true)}
            <div class="kv">${ic('bolt')}<span>Quick Settings button<small>Presses “Mic”</small></span><button class="pill" data-act="toast:Pick any button for the Quick Settings panel">Change</button></div></div>
          <button class="danger" data-act="toast:Studio PC forgot this phone">Unpair from ${esc(s.pc)}</button>`;
      } else if (s.sheet === 'tile') {
        body = this.inspectorHtml(true);
      }
      return `<div class="scrim" data-act="close"></div><section class="sheet" role="dialog" aria-label="${s.sheet}">
        <div class="grab"></div><button class="ib close" data-act="close" aria-label="Close">${ic('close')}</button>${body}</section>`;
    }

    sw(key, title, sub, on) {
      return `<label class="kv sw"><span>${esc(title)}${sub ? `<small>${esc(sub)}</small>` : ''}</span>
        <input type="checkbox" data-sw="${key}" ${on ? 'checked' : ''}><i></i></label>`;
    }

    // ---- inspector (phone sheet and Windows side panel) -------------------------------------------------
    inspectorHtml(compact) {
      const s = this.s, t = this.tile(s.sel) || PAGES[0].tiles[4];
      const q = s.iconQ.trim().toLowerCase();
      const icons = ICON_CHOICES.filter((n) => !q || n.includes(q)).slice(0, compact ? 14 : 21);
      return `<div class="insp">
        <div class="insp-head"><div class="preview">${this.tileHtml(Object.assign({}, t, { r: 0, c: 0, rs: 1, cs: 1 }))}</div>
          <div><h3>${esc(this.label(t) || 'Now playing')}</h3><p class="hint">${esc({ media: 'Media', system: 'System', apps: 'Apps', live: 'Live', stream: 'Streaming' }[t.cat])} button</p></div></div>
        <label class="field"><span>Name</span><input data-label="${t.id}" value="${esc(this.label(t) || '')}" placeholder="No name"></label>
        <div class="field"><span>Icon</span><div class="search">${ic('search')}<input data-iconq placeholder="Search icons" value="${esc(s.iconQ)}"></div>
          <div class="icons">${icons.map((n) => `<button class="${t.icon === n ? 'cur' : ''}" data-icon="${n}" aria-label="${n}">${ic(n, true)}</button>`).join('')}</div></div>
        <div class="field"><span>When pressed</span><div class="acts">${ACTIONS.map(([i, n, d]) => `<button class="act${s.action === i ? ' cur' : ''}" data-action="${i}">${ic(i)}<b>${n}</b><small>${d}</small></button>`).join('')}</div></div>
        ${s.action === 'keyboard' ? `<div class="field"><span>Shortcut</span><div class="keys"><kbd>Ctrl</kbd><kbd>Shift</kbd><kbd>M</kbd><button class="pill" data-act="toast:Press the keys on the PC to record them">${ic('keyboard')}Record</button></div></div>` : ''}
        <div class="insp-foot"><button class="btn" data-act="toast:${esc(this.label(t) || 'Button')} ran on Studio PC">${ic('play_arrow', true)}Try it</button>
          <button class="btn ghost" data-act="toast:Moved to the clipboard — paste it on any cell">${ic('content_paste')}Copy</button>
          <button class="btn ghost danger" data-act="toast:Deleted. Undo with Ctrl+Z">${ic('delete')}</button></div>
      </div>`;
    }

    // ---- Windows app --------------------------------------------------------------------------
    windowsHtml() {
      const s = this.s;
      const NAV = [['deck', 'grid_view', 'Deck'], ['phones', 'mobile', 'Phones'], ['plugins', 'extension', 'Plugins'],
        ['history', 'history', 'History'], ['settings', 'settings', 'Settings']];
      const nav = NAV.map(([k, i, n]) => `<button class="nv${s.win === k ? ' cur' : ''}" data-win="${k}">${ic(i, s.win === k)}<span>${n}</span>${k === 'phones' && !s.approved ? '<em>1</em>' : ''}</button>`).join('');
      let main = '';
      if (s.win === 'deck') main = this.winDeck();
      else if (s.win === 'phones') main = this.winPhones();
      else if (s.win === 'plugins') main = this.winPlugins();
      else if (s.win === 'history') main = this.winHistory();
      else main = this.winSettings();
      return `<div class="win">
        <div class="titlebar"><span class="mark"><i></i><i></i><i></i><i class="amb"></i><i></i><i></i></span><span class="wt">DeskMat</span>
          <span class="conn"><span class="led ok"></span>Pixel 7 connected</span>
          <span class="caps"><b>—</b><b>▢</b><b class="x">✕</b></span></div>
        <div class="wbody"><nav class="rail">${nav}<div class="rail-foot">${ic('mobile')}<span>1 phone</span></div></nav>
          <main class="wmain">${main}</main></div>
        ${s.toast ? `<div class="toast">${s.toast}</div>` : ''}
      </div>`;
    }

    winDeck() {
      const s = this.s;
      return `<div class="wd">
        <div class="wd-top">
          <button class="chip" data-act="toast:Profiles: Everyday, Streaming, Coding">${ic('auto_awesome')}${esc(s.profile)}${ic('keyboard_arrow_down', false, 'chev')}</button>
          <div class="tabs">${PAGES.map((q, i) => `<button class="tab${i === s.page ? ' cur' : ''}" data-page="${i}">${esc(q.name)}</button>`).join('')}<button class="tab add" data-act="toast:New page added">${ic('add')}</button></div>
          <span class="grow"></span>
          <button class="ib" aria-label="Undo" data-act="toast:Undone">${ic('undo')}</button>
          <button class="ib" aria-label="Upright layout" data-act="toast:Upright layout: drag buttons into a 3 × 5 grid">${ic('mobile_rotate')}</button>
          <button class="btn${s.saved ? ' ghost' : ''}" data-act="save">${ic(s.saved ? 'check' : 'sync')}${s.saved ? 'Saved' : 'Save'}</button>
        </div>
        <div class="wd-body"><div class="canvas"><div class="deckframe">${this.gridHtml(this.page(), false)}</div>
          <p class="hint">Click a button to change it. Drag to move, drag a corner to resize.</p></div>
          <aside class="panel">${this.inspectorHtml(false)}</aside></div></div>`;
    }

    winPhones() {
      const s = this.s;
      const perms = [['full', 'Press and edit'], ['press', 'Press only'], ['safe', 'No programs'], ['view', 'Look only']];
      return `<div class="page"><div class="ph"><h2>Phones</h2><button class="btn" data-act="toast:Scan the code with DeskMat on the phone">${ic('add')}Pair a phone</button></div>
        ${s.approved ? '' : `<div class="card ask">${ic('shield', true, 'big-ic')}<div><b>Pixel 7 wants to add a button</b>
          <p>“Backup” runs a PowerShell script: <code>robocopy Documents D:\\Backup /MIR</code></p>
          <div class="row-btns"><button class="btn" data-act="approve">Allow</button><button class="btn ghost" data-act="approve">Turn down</button></div></div></div>`}
        <div class="card dev">${ic('mobile', true, 'big-ic')}<div class="grow"><b>Pixel 7</b><p><span class="led ok"></span>Connected over USB, battery 82 %</p>
          <div class="seg">${perms.map(([k, n]) => `<button class="${s.perm === k ? 'cur' : ''}" data-perm="${k}">${n}</button>`).join('')}</div></div>
          <button class="ib" aria-label="More">${ic('more_horiz')}</button></div>
        <div class="card dev">${ic('mobile', false, 'big-ic')}<div class="grow"><b>Old Galaxy (desk)</b><p><span class="led"></span>Last seen yesterday, 21:40</p>
          <div class="seg">${perms.map(([k, n]) => `<button class="${k === 'press' ? 'cur' : ''}">${n}</button>`).join('')}</div></div>
          <button class="ib" aria-label="More">${ic('more_horiz')}</button></div>
        <details class="card help"><summary>${ic('usb')}<b>Set up USB or wireless debugging</b>${ic('keyboard_arrow_down', false, 'chev')}</summary>
          <ol><li>Download Android platform-tools from Google (7 MB). <button class="pill" data-act="toast:Downloading platform-tools…">Download</button></li>
          <li>On the phone: tap Build number 7 times, then switch on USB debugging.</li><li>Plug the phone in and allow it.</li></ol></details></div>`;
    }

    winPlugins() {
      const list = [['videocam', 'OBS Studio', 'Scenes, recording, sources', true], ['music_note', 'Spotify', 'Play, like, now playing', true],
        ['mic_off', 'Meetings', 'Mute in Teams, Zoom and Discord', true], ['nightlight', 'Philips Hue', 'Lights and scenes', false],
        ['sports_esports', 'Twitch', 'Markers, clips, ads', false], ['home', 'Home Assistant', 'Any entity', false],
        ['bedtime', 'Windows Focus', 'Do not disturb', true], ['public', 'Web requests', 'Call any URL', false]];
      return `<div class="page"><div class="ph"><h2>Plugins</h2><button class="btn ghost" data-act="toast:my_plugin.py created in the plugins folder">${ic('add')}New plugin</button></div>
        <div class="plist">${list.map(([i, n, d, on]) => `<div class="card pl">${ic(i, true, 'big-ic')}<div class="grow"><b>${n}</b><p>${d}</p></div>
          <label class="sw-only"><input type="checkbox" ${on ? 'checked' : ''}><i></i></label></div>`).join('')}</div></div>`;
    }

    winHistory() {
      const rows = [['21:42:10', 'Pixel 7', 'Mic', 'ok', '0.4 ms'], ['21:41:55', 'Pixel 7', 'Screenshot', 'ok', '62 ms'],
        ['21:40:02', 'Old Galaxy', 'Backup', 'no', 'This phone may not run scripts'], ['21:38:47', 'PC shortcut', 'Next', 'ok', '0.3 ms'],
        ['21:35:12', 'Pixel 7', 'VS Code', 'ok', '180 ms']];
      return `<div class="page"><div class="ph"><h2>History</h2><button class="btn ghost" data-act="toast:Stopped 1 running button">${ic('stop', true)}Stop everything</button></div>
        <div class="card tbl">${rows.map(([t, w, b, ok, r]) => `<div class="tr"><span class="t">${t}</span><span>${w}</span><b>${b}</b>
          <span class="res ${ok}">${ic(ok === 'ok' ? 'check_circle' : 'error', true)}${r}</span></div>`).join('')}</div></div>`;
    }

    winSettings() {
      const s = this.s;
      return `<div class="page"><div class="ph"><h2>Settings</h2></div>
        <div class="cols"><div class="card set"><h4>${ic('wifi')}Connection</h4>${this.sw('wifi', 'Allow Wi-Fi', 'Phones on your network can connect after pairing', s.wifi)}
          <div class="kv"><span>Port<small>8765</small></span></div></div>
        <div class="card set"><h4>${ic('shield')}Safety</h4>${this.sw('ask', 'Ask before phones add programs or scripts', 'Changes wait under Phones', s.ask)}
          <div class="kv"><span>Stop a button after<small>120 seconds</small></span></div></div>
        <div class="card set"><h4>${ic('folder')}Backup</h4><div class="row-btns"><button class="btn ghost" data-act="toast:Backup saved">Save a backup</button><button class="btn ghost" data-act="toast:Pick a .deskmat file">Restore</button></div>
          <p class="hint">Bring over a Stream Deck profile, or start from a ready-made page.</p></div>
        <div class="card set"><h4>${ic('power_settings_new')}Start-up</h4>${this.sw('start', 'Start with Windows', '', true)}${this.sw('upd', 'Look for updates once a day', '', false)}</div></div></div>`;
    }

    // ---- drawing --------------------------------------------------------------------------------
    render() {
      const keepScroll = this.root.querySelector('.panel, .sheet');
      const st = keepScroll ? keepScroll.scrollTop : 0;
      this.root.innerHTML = this.o.view === 'phone' ? this.phoneHtml() : this.windowsHtml();
      const again = this.root.querySelector('.panel, .sheet');
      if (again) again.scrollTop = st;
    }

    say(text) {
      this.s.toast = text;
      clearTimeout(this.toastT);
      this.toastT = setTimeout(() => { this.s.toast = null; this.render(); }, 2200);
      this.render();
    }

    everySecond() {
      if (!this.root.isConnected) { clearInterval(this.tick); return; }
      if (this.dragging || this.s.sheet === 'tile' || document.activeElement?.closest?.('.dm input')) return;
      const s = this.s;
      s.cpu = Math.max(4, Math.min(97, s.cpu + Math.round((Math.random() - 0.5) * 12)));
      s.gpu = Math.max(40, Math.min(84, s.gpu + Math.round((Math.random() - 0.5) * 4)));
      if (s.timer.run && this.timerLeft() === 0) { s.timer = { left: 0, run: false, at: 0 }; this.say('Focus timer is done'); return; }
      this.render();
    }

    // ---- input ------------------------------------------------------------------------------------
    press(t) {
      const s = this.s;
      if (this.o.view === 'windows') { s.sel = t.id; s.iconQ = ''; this.render(); return; }
      if (s.edit) { s.sel = t.id; s.sheet = 'tile'; s.iconQ = ''; this.render(); return; }
      if (navigator.vibrate) navigator.vibrate(8);
      switch (t.kind) {
        case 'play': case 'now': s.playing = !s.playing; break;
        case 'next': s.song = (s.song + 1) % SONGS.length; s.playing = true; break;
        case 'toggle':
          if (t.id === 'mic' || t.id === 'mic2') s.mic = !s.mic; else s.on[t.id] = !s.on[t.id];
          break;
        case 'scene': s.scene = t.id; break;
        case 'counter': s.deaths += 1; break;
        case 'timer': {
          const left = this.timerLeft();
          s.timer = s.timer.run ? { left, run: false, at: 0 } : { left: left === 0 ? t.secs : left, run: true, at: Date.now() };
          break;
        }
        default: if (t.say) return this.say(t.say);
      }
      this.render();
    }

    click(e) {
      const s = this.s;
      if (this.swiped) { this.swiped = false; return; }
      const el = e.target.closest('[data-act],[data-page],[data-tile],[data-profile],[data-pc],[data-idle],[data-idlemode],[data-win],[data-icon],[data-action],[data-perm]');
      if (!el || !this.root.contains(el)) return;
      const d = el.dataset;
      if (d.act) {
        const [a, arg] = d.act.split(/:(.*)/);
        if (a === 'sheet') s.sheet = arg;
        else if (a === 'close') s.sheet = null;
        else if (a === 'edit') { s.edit = !s.edit; s.sheet = null; if (!s.edit) return this.say('Saved to Studio PC'); }
        else if (a === 'toast') return this.say(arg);
        else if (a === 'idle') { s.sheet = null; s.idle = true; }
        else if (a === 'wake') s.idle = false;
        else if (a === 'approve') { s.approved = true; return this.say('Done. Pixel 7 has been told.'); }
        else if (a === 'save') { s.saved = true; return this.say('Saved. Phones update right away.'); }
      } else if (d.page !== undefined) s.page = +d.page;
      else if (d.tile) { if (this.longFired) { this.longFired = false; return; } const t = this.tile(d.tile); if (t && !['slider', 'clock'].includes(t.kind)) return this.press(t); if (t && (this.o.view === 'windows' || s.edit)) return this.press(Object.assign({}, t, { kind: 'key' })); return; }
      else if (d.profile) { s.profile = d.profile; s.sheet = null; }
      else if (d.pc) { s.pc = d.pc; s.sheet = null; return this.say('Showing the deck of ' + d.pc); }
      else if (d.idle !== undefined) s.idleMin = +d.idle;
      else if (d.idlemode) s.idleMode = d.idlemode;
      else if (d.win) s.win = d.win;
      else if (d.icon) { const t = this.tile(s.sel); if (t) t.icon = d.icon; s.saved = false; }
      else if (d.action) s.action = d.action;
      else if (d.perm) { s.perm = d.perm; return this.say('Pixel 7 may now: ' + el.textContent); }
      this.render();
    }

    input(e) {
      const t = e.target, s = this.s;
      if (t.dataset.label) { this.labels[t.dataset.label] = t.value; s.saved = false; this.refreshPreview(); }
      else if (t.dataset.iconq !== undefined) { s.iconQ = t.value; const pos = t.selectionStart; this.render(); const n = this.root.querySelector('[data-iconq]'); n.focus(); n.setSelectionRange(pos, pos); }
      else if (t.dataset.sw) { if (t.dataset.sw in s) s[t.dataset.sw] = t.checked; }
    }

    refreshPreview() {
      // Update the tile on the canvas and in the preview without losing the text field's focus.
      const t = this.tile(this.s.sel);
      this.root.querySelectorAll(`[data-tile="${t.id}"] .lbl`).forEach((n) => { n.textContent = this.label(t); });
      const h = this.root.querySelector('.insp-head h3');
      if (h) h.textContent = this.label(t) || 'No name';
    }

    down(e) {
      const tr = e.target.closest('[data-slide]');
      if (tr && this.o.view === 'phone' && !this.s.edit) return this.slide(e, tr);
      const tileEl = e.target.closest('[data-tile]');
      if (tileEl && this.o.view === 'phone' && !this.s.edit) {
        const t = this.tile(tileEl.dataset.tile);
        if (t && (t.kind === 'timer' || t.kind === 'counter')) {
          clearTimeout(this.longT);
          this.longT = setTimeout(() => {
            this.longFired = true;
            if (t.kind === 'timer') this.s.timer = { left: t.secs, run: false, at: 0 }; else this.s.deaths = 0;
            if (navigator.vibrate) navigator.vibrate(20);
            this.say(t.kind === 'timer' ? 'Timer reset' : 'Counter reset');
          }, 550);
          const stop = () => clearTimeout(this.longT);
          window.addEventListener('pointerup', stop, { once: true });
        }
      }
      const sw = e.target.closest('[data-swipe]');
      if (sw && this.o.view === 'phone' && !tr) {
        const x0 = e.clientX, y0 = e.clientY;
        const up = (ev) => {
          window.removeEventListener('pointerup', up);
          const dx = ev.clientX - x0, dy = ev.clientY - y0;
          if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) {
            this.swiped = true; clearTimeout(this.longT);
            this.s.page = Math.max(0, Math.min(PAGES.length - 1, this.s.page + (dx < 0 ? 1 : -1)));
            this.render();
            setTimeout(() => { this.swiped = false; }, 50);
          }
        };
        window.addEventListener('pointerup', up);
      }
    }

    slide(e, track) {
      e.preventDefault();
      this.dragging = true;
      const id = track.dataset.slide, horiz = track.classList.contains('h');
      const key = id === 'vol' ? 'vol' : 'desk';
      const fill = track.querySelector('.fill'), knob = track.querySelector('.knob'), num = track.parentElement.querySelector('.sl-head b');
      const at = (ev) => {
        const r = track.getBoundingClientRect();
        const f = horiz ? (ev.clientX - r.left) / r.width : 1 - (ev.clientY - r.top) / r.height;
        const v = Math.round(Math.max(0, Math.min(1, f)) * 100);
        this.s[key] = v;
        fill.style.setProperty('--v', v + '%'); knob.style.setProperty('--v', v + '%'); num.textContent = v + '%';
      };
      at(e);
      track.setPointerCapture?.(e.pointerId);
      const move = (ev) => at(ev);
      const up = () => { this.dragging = false; track.removeEventListener('pointermove', move); track.removeEventListener('pointerup', up); track.removeEventListener('pointercancel', up); };
      track.addEventListener('pointermove', move);
      track.addEventListener('pointerup', up);
      track.addEventListener('pointercancel', up);
    }

    set(opts) { Object.assign(this.o, opts); this.root.className = `dm t-${this.o.theme} nav-${this.o.nav}`; this.render(); }
  }

  window.DeskMatDeck = Deck;
})();
