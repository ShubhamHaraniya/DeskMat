/* Shared behaviour for every concept screen: fit-to-box scaling, presses, toggles, sliders,
   tabs, now playing, timers and toasts. Everything is driven by data- attributes. */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const two = (n) => String(n).padStart(2, '0');

  // ---- scale fixed-size screens to their box ---------------------------------------------------------
  function fit(box) {
    const scr = box.firstElementChild;
    if (!scr) return;
    const w = +box.dataset.w, h = +box.dataset.h;
    const fill = box.hasAttribute('data-fill');
    const k = Math.min(+(box.dataset.max || 1), box.clientWidth / w, fill ? box.clientHeight / h : 99);
    scr.style.transform = `translateX(-50%) scale(${k})`;
    if (fill) scr.style.top = Math.max(0, (box.clientHeight - h * k) / 2) + 'px';
    else box.style.height = Math.ceil(h * k) + 'px';
  }
  const ro = new ResizeObserver((es) => es.forEach((e) => fit(e.target)));
  window.DMfit = (box) => { ro.observe(box); fit(box); };
  $$('.fit').forEach((b) => window.DMfit(b));

  // ---- toasts ---------------------------------------------------------------------------------------
  function say(el, text) {
    const scr = el.closest('.scr');
    if (!scr || !text) return;
    let t = $('.toast', scr);
    if (!t) { t = document.createElement('div'); t.className = 'toast'; scr.appendChild(t); }
    t.textContent = text;
    t.classList.remove('show'); void t.offsetWidth; t.classList.add('show');
    clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('show'), 2000);
  }
  window.DMsay = say;

  // ---- press feedback ---------------------------------------------------------------------------------
  document.addEventListener('pointerdown', (e) => {
    const k = e.target.closest('[data-press],[data-toggle],[data-play],[data-next],[data-timer],[data-counter],[data-select]');
    if (!k) return;
    k.classList.add('down');
    const up = () => { k.classList.remove('down'); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); };
    addEventListener('pointerup', up); addEventListener('pointercancel', up);
    if (navigator.vibrate) navigator.vibrate(6);
    if (k.closest('.scr')?.classList.contains('glyph')) { k.classList.remove('glow'); void k.offsetWidth; k.classList.add('glow'); }
  });

  // ---- clicks ------------------------------------------------------------------------------------
  const outer = (el) => { let s = el.closest('.scr'), up; while (s && (up = s.parentElement?.closest('.scr'))) s = up; return s; };
  document.addEventListener('click', (e) => {
    const t = e.target;
    // On the deck preview in the Windows app a click picks the button to edit; it doesn't press it.
    const editing = t.closest('[data-edit]');
    if (editing) {
      const sel = t.closest('[data-select]');
      if (sel) pick(sel);
      return;
    }
    // Segmented controls, tabs and swatches: the clicked one becomes current.
    const segBtn = t.closest('.segc > button, .sseg > button, .segf > button, .pivot > button, .ptabs > button, .kw-pages > button:not(:last-child), .istate > button, .chips > button, .sws > button, .picks > button, .ips > button');
    if (segBtn) {
      Array.from(segBtn.parentElement.children).forEach((b) => b.classList.toggle('cur', b === segBtn));
    }
    const tog = t.closest('[data-toggle]');
    if (tog) {
      const on = tog.classList.toggle('on');
      $$('[data-on]', tog).forEach((n) => { n.textContent = on ? n.dataset.on : n.dataset.off; });
      if (tog.dataset.toggle) say(tog, on ? tog.dataset.toggle.split('|')[0] : tog.dataset.toggle.split('|')[1]);
      const grp = tog.dataset.group;
      if (grp && on) $$(`[data-group="${grp}"]`, tog.closest('.scr')).forEach((o) => { if (o !== tog) o.classList.remove('on'); });
      return;
    }
    const pr = t.closest('[data-press]');
    if (pr) { say(pr, pr.dataset.press); }
    const play = t.closest('[data-play]');
    if (play) { const np = play.closest('.scr'); $$('[data-np]', np).forEach((n) => n.classList.toggle('paused')); }
    const nx = t.closest('[data-next]');
    if (nx) nextSong(nx.closest('.scr'), +nx.dataset.next || 1);
    const tm = t.closest('[data-timer]');
    if (tm) timer(tm);
    const ct = t.closest('[data-counter]');
    if (ct) { const n = $('[data-count]', ct); n.textContent = +n.textContent + 1; }
    const tab = t.closest('[data-tab]');
    if (tab) {
      const root = tab.closest('[data-tabroot]') || tab.closest('.scr');
      const grp = tab.dataset.tabgroup || 'main';
      $$(`[data-tab][data-tabgroup="${grp}"], [data-tab]:not([data-tabgroup])`, root).filter((b) => (b.dataset.tabgroup || 'main') === grp)
        .forEach((b) => b.classList.toggle('cur', b.dataset.tab === tab.dataset.tab));
      $$(`[data-pane]`, root).filter((p) => (p.dataset.panegroup || 'main') === grp)
        .forEach((p) => p.classList.toggle('show', p.dataset.pane === tab.dataset.tab));
      if (grp === 'w') root.dataset.pane = tab.dataset.tab;
    }

    const lib = t.closest('[data-lib]');
    if (lib) {
      const scr = outer(lib);
      $$('[data-lib]', scr).forEach((r) => r.classList.toggle('cur', r === lib));
      $$('[data-sel-kind]', scr).forEach((n) => { n.textContent = lib.dataset.lib; });
      say(lib, '“' + lib.dataset.lib + '” set on the selected key');
    }
  });

  function pick(sel) {
    const scr = outer(sel);
    $$('[data-select]', scr).forEach((k) => k.classList.toggle('sel', k === sel));
    $$('[data-sel-name]', scr).forEach((n) => { n.textContent = sel.dataset.name || ''; });
    const ico = $('.ico', sel);
    $$('[data-sel-icon]', scr).forEach((n) => { if (ico) n.innerHTML = ico.outerHTML; });
    $$('[data-sel-kind]', scr).forEach((n) => { n.textContent = sel.dataset.kind || ''; });
  }

  // ---- now playing ---------------------------------------------------------------------------------
  const SONGS = [['Midnight Glow', 'Saanvi & the Satellites', 'cover1'], ['Tide Lines', 'Arjun Rao', 'cover2'], ['Prism Run', 'Neon Ghats', 'cover3']];
  function nextSong(scr, step) {
    const i = ((+scr.dataset.song || 0) + step + SONGS.length) % SONGS.length;
    scr.dataset.song = i;
    const [title, artist, art] = SONGS[i];
    $$('[data-np-title]', scr).forEach((n) => { n.textContent = title; });
    $$('[data-np-artist]', scr).forEach((n) => { n.textContent = artist; });
    $$('[data-np-art]', scr).forEach((n) => { n.classList.remove('a-cover1', 'a-cover2', 'a-cover3'); n.classList.add('a-' + art); });
    $$('[data-np]', scr).forEach((n) => n.classList.remove('paused'));
  }

  // ---- timers ------------------------------------------------------------------------------------------
  function timer(el) {
    const out = $('[data-time]', el);
    if (el._run) { clearInterval(el._run); el._run = null; el.classList.remove('on'); return; }
    let left = el._left ?? +el.dataset.timer;
    el.classList.add('on');
    el._run = setInterval(() => {
      left = Math.max(0, left - 1); el._left = left;
      out.textContent = `${Math.floor(left / 60)}:${two(left % 60)}`;
      if (!left) { clearInterval(el._run); el._run = null; el.classList.remove('on'); el._left = +el.dataset.timer; say(el, 'Focus time is over'); }
    }, 1000);
  }

  // ---- sliders and dials ---------------------------------------------------------------------------------
  document.addEventListener('pointerdown', (e) => {
    const s = e.target.closest('[data-slider]');
    if (!s || e.target.closest('[data-edit]')) return;
    e.preventDefault();
    const vert = s.dataset.slider === 'v';
    const dial = s.dataset.slider === 'dial';
    const track = $('[data-track]', s) || s;
    const y0 = e.clientY, v0 = +getComputedStyle(s).getPropertyValue('--v') || 0;
    const set = (ev) => {
      let v;
      if (dial) v = v0 + (y0 - ev.clientY) * 0.6;
      else {
        const r = track.getBoundingClientRect();
        v = vert ? (1 - (ev.clientY - r.top) / r.height) * 100 : ((ev.clientX - r.left) / r.width) * 100;
      }
      v = Math.round(Math.max(0, Math.min(100, v)));
      s.style.setProperty('--v', v);
      $$('[data-val]', s).forEach((n) => { n.textContent = v + (n.dataset.val || '%'); });
    };
    if (!dial) set(e);
    s.setPointerCapture?.(e.pointerId);
    const mv = (ev) => set(ev);
    const up = () => { s.removeEventListener('pointermove', mv); s.removeEventListener('pointerup', up); };
    s.addEventListener('pointermove', mv); s.addEventListener('pointerup', up);
  });

  // ---- live numbers and clocks -------------------------------------------------------------------------------
  setInterval(() => {
    const d = new Date();
    $$('[data-clock]').forEach((n) => { n.textContent = n.dataset.clock === 's' ? `${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}` : `${two(d.getHours())}:${two(d.getMinutes())}`; });
    $$('[data-cpu]').forEach((n) => {
      const v = Math.max(5, Math.min(95, (+n.dataset.v || 23) + Math.round((Math.random() - 0.5) * 10)));
      n.dataset.v = v;
      n.style.setProperty('--v', v);
      $$('[data-cpu-text]', n).forEach((t) => { t.textContent = v; });
    });
  }, 1000);
})();
