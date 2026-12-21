// DeskMat island: the overlay's one capsule. Island.show(state, data) morphs it; events go to Island.on*.
(function () {
  const ICONS = {
    mic: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    cross: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    volume: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M4 9h3l5-4v14l-5-4H4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18 6a8.5 8.5 0 0 1 0 12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    sun: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4" fill="currentColor"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    kbd: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="2" y="6" width="20" height="12" rx="3"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/></svg>',
    open: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4-4"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M7 5v14l12-7z"/></svg>',
    power: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 3v8M6.3 6.8a8 8 0 1 0 11.4 0"/></svg>',
    screen: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
    timer: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M9 2h6"/></svg>',
    lock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="5" y="11" width="14" height="10" rx="2" fill="currentColor"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2l1.8 6.2L20 10l-6.2 1.8L12 18l-1.8-6.2L4 10l6.2-1.8z"/></svg>',
    window: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 9h18"/><circle cx="6.5" cy="6.5" r=".6" fill="currentColor"/><circle cx="9" cy="6.5" r=".6" fill="currentColor"/></svg>',
    cursor: '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M5 3l14 7-6 2-2 6z"/></svg>',
    target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/><path d="M12 1.5v3M12 19.5v3M1.5 12h3M19.5 12h3"/></svg>',
    globe: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.8 3 2.8 15 0 18M12 3c-2.8 3-2.8 15 0 18"/></svg>',
  };
  const TINT = { volume: '#0A84FF', sun: '#FF9F0A', kbd: '#BF5AF2', open: '#30D158', search: '#64D2FF', play: '#FF375F',
    power: '#FF453A', screen: '#0A84FF', folder: '#FFD60A', timer: '#FFD60A', lock: '#8E8E93', spark: '#BF5AF2',
    window: '#5E5CE6', cursor: '#0A84FF', target: '#FF9F0A', globe: '#64D2FF' };

  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const keys = (cls = '') => `<span class="keys ${cls}"><i></i><i></i><i></i><i></i></span>`;

  const I = {
    el: null, faces: {}, state: 'closed', ctx: null, sugs: [], levelTimer: null, lifeTimer: null, timerTick: null,
    onSubmit: () => {}, onMic: () => {}, onAnswer: () => {}, onClose: () => {}, onTimer: () => {},

    mount(host) {
      host.classList.add('island-host');
      host.innerHTML = `<div class="island" data-s="closed" role="dialog" aria-label="DeskMat">
        <div class="face f-type" data-f="type"></div>
        <div class="face f-line" data-f="line"></div>
        <div class="face f-reply" data-f="reply"></div>
        <div class="face f-ask" data-f="ask"></div>
        <div class="face f-timer" data-f="timer"></div></div>`;
      I.el = host.firstElementChild;
      I.el.querySelectorAll('.face').forEach((f) => { I.faces[f.dataset.f] = f; });
      I.el.addEventListener('mouseenter', () => I.el.classList.add('hover'));
      I.el.addEventListener('mouseleave', () => I.el.classList.remove('hover'));
      addEventListener('keydown', (e) => { if (e.key === 'Escape' && I.state !== 'closed' && I.state !== 'timer') I.close(); });
    },

    _face(name, html, s) {
      Object.entries(I.faces).forEach(([k, f]) => { f.classList.toggle('on', k === name); if (k === name) f.style.width = ''; });
      if (html != null) I.faces[name].innerHTML = html;
      I.el.dataset.s = s;
      I.el.style.height = '';
      I.el.classList.add('on');
      I.state = s;
      clearInterval(I.levelTimer); clearTimeout(I.lifeTimer);
    },

    type(text = '') {
      const ctx = I.ctx ? `<span class="ctx" title="The app in front"><span class="app" style="background:${I.ctx.color}"></span><b>${esc(I.ctx.app)}</b>${I.ctx.title ? '<em>' + esc(I.ctx.title) + '</em>' : ''}</span>` : '';
      I._face('type', `<div class="row">${keys('still small')}<input placeholder="Ask DeskMat…" value="${esc(text)}" maxlength="500" aria-label="Ask DeskMat">${ctx}<button class="mic" title="Talk">${ICONS.mic}</button></div>
        <div class="sugs">${I.sugs.map((s) => `<button class="sug">${esc(s)}</button>`).join('')}</div>`, 'type');
      I._fit('type');
      const inp = I.faces.type.querySelector('input');
      setTimeout(() => inp.focus(), 60);
      inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && inp.value.trim()) I.onSubmit(inp.value.trim()); });
      I.faces.type.querySelector('.mic').onclick = () => I.onMic();
      I.faces.type.querySelectorAll('.sug').forEach((b) => { b.onclick = () => I.onSubmit(b.textContent); });
    },

    listen(text = '') {
      I._face('line', `<canvas class="wave"></canvas>${keys()}<span class="t ${text ? '' : 'dim'}">${esc(text || 'Listening…')}</span><span class="hint">${I.holding ? 'release to send' : 'click when done'}</span>`, 'listen');
      I.faces.line.onclick = () => { if (I.state === 'listen') I.onCancel?.(); };
      const bars = [...I.faces.line.querySelectorAll('.keys i')];
      const w = I._wave(I.faces.line.querySelector('.wave'));
      I.level = (v) => {
        w.level(v);
        bars.forEach((b, i) => { b.style.height = (6 + Math.max(0, Math.min(1, v * (0.7 + 0.6 * Math.abs(Math.sin(Date.now() / 140 + i * 1.7))))) * 18) + 'px'; });
      };
    },

    // The listening wave: five glowing ribbons in DeskMat's colours that swell with your voice and settle when
    // you stop. Drawn on a canvas behind the words, added together so where they cross they glow brighter.
    _wave(canvas) {
      const g = canvas.getContext('2d');
      const COL = [[10, 132, 255], [142, 108, 247], [255, 79, 139], [255, 159, 10], [100, 210, 255]];
      let amp = 0.18, target = 0.18, W = 0, H = 0;
      const t0 = performance.now();
      const size = () => {
        const r = canvas.getBoundingClientRect(), d = devicePixelRatio || 1;
        W = r.width; H = r.height;
        canvas.width = Math.max(1, W * d); canvas.height = Math.max(1, H * d);
        g.setTransform(d, 0, 0, d, 0, 0);
      };
      const frame = (now) => {
        if (!canvas.isConnected || I.state !== 'listen') return;
        const r = canvas.getBoundingClientRect();
        if (Math.abs(r.width - W) > 1 || Math.abs(r.height - H) > 1) size();
        amp += (target - amp) * 0.16;
        target = Math.max(0.18, target * 0.94);
        const t = (now - t0) / 1000, mid = H / 2;
        g.clearRect(0, 0, W, H);
        g.globalCompositeOperation = 'lighter';
        COL.forEach(([cr, cg, cb], k) => {
          const freq = 1.1 + k * 0.38, speed = 1.3 + k * 0.33, phase = k * 1.7;
          const a = amp * (0.55 + 0.45 * Math.sin(t * 1.1 + k * 2.1)) * H * 0.48;
          g.beginPath();
          for (let x = 0; x <= W; x += 2) {
            const u = x / W, env = Math.pow(Math.sin(Math.PI * u), 2);
            const y = mid + Math.sin(u * Math.PI * 2 * freq + t * speed + phase) * a * env;
            if (x === 0) g.moveTo(x, y); else g.lineTo(x, y);
          }
          const line = g.createLinearGradient(0, 0, W, 0);
          line.addColorStop(0, `rgba(${cr},${cg},${cb},0)`);
          line.addColorStop(0.5, `rgba(${cr},${cg},${cb},.95)`);
          line.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
          g.lineWidth = 2.2; g.strokeStyle = line; g.shadowColor = `rgba(${cr},${cg},${cb},.9)`; g.shadowBlur = 10;
          g.stroke(); g.shadowBlur = 0;
          g.lineTo(W, mid); g.lineTo(0, mid); g.closePath();
          const fill = g.createLinearGradient(0, mid - a, 0, mid + a);
          fill.addColorStop(0, `rgba(${cr},${cg},${cb},.30)`);
          fill.addColorStop(0.5, `rgba(${cr},${cg},${cb},.04)`);
          fill.addColorStop(1, `rgba(${cr},${cg},${cb},.30)`);
          g.fillStyle = fill; g.fill();
        });
        requestAnimationFrame(frame);
      };
      requestAnimationFrame(() => { size(); requestAnimationFrame(frame); });
      return { level: (v) => { target = Math.max(target, Math.min(1, 0.18 + v * 1.4)); } };
    },
    transcript(text) {                 // long sentences: the latest words stay in view
      const t = I.faces.line.querySelector('.t');
      if (!t) return;
      t.textContent = text.length > 52 ? '\u2026' + text.slice(-50).replace(/^\S*\s/, '') : text;
      t.classList.remove('dim');
    },

    think(text = 'Working on it', hint = '') {
      I._face('line', `${keys('press')}<span class="t shimmer">${esc(text)}</span>${hint ? `<span class="hint">${esc(hint)}</span>` : ''}`, 'think');
    },

    scan() {
      I._face('line', `${keys('press')}<span class="t shimmer">Reading your screen</span><span class="hint">${I.ctx ? esc(I.ctx.app) : ''}</span>`, 'scan');
    },

    reply({ heard = '', say = '', actions = [], card = null, by = '', copy = false, stay = false } = {}) {
      const acts = actions.length ? `<div class="acts">${actions.map((a) => `
        <div class="act ${a.ok === false ? 'bad' : ''}"><span class="ic" style="background:${TINT[a.icon] || '#8E8E93'}26;color:${TINT[a.icon] || '#fff'}">${ICONS[a.icon] || ICONS.spark}</span>
          <span class="tx">${esc(a.text)}</span>${a.level != null ? `<span class="lv"><i style="width:0%" data-w="${a.level}"></i></span>` : ''}
          <span class="ok">${a.ok === false ? ICONS.cross : ICONS.check}</span></div>`).join('')}</div>` : '';
      const cardHtml = card ? `<div class="card">${card.title ? `<h4>${esc(card.title)}</h4>` : ''}${esc(card.body).replace(/\n/g, '<br>')}</div>` : '';
      const foot = (by || copy) ? `<div class="foot"><span class="by">${by === 'ai' ? ICONS.spark.replace('<svg', '<svg width="12" height="12"') + ' ' + esc(I.aiName || 'Answered by the AI on this PC') : esc(by)}</span>${copy ? '<button class="btn" data-copy>Copy</button>' : ''}<button class="btn" data-close>Done</button></div>` : '';
      I._face('reply', `${heard ? `<div class="heard">${keys('still small')}<span>${esc(heard)}</span></div>` : ''}
        <div class="say">${esc(say)}</div>${acts}${cardHtml}${foot}`, 'reply');
      const f = I.faces.reply;
      I._fit('reply');
      requestAnimationFrame(() => {
        f.querySelectorAll('.lv i').forEach((b) => setTimeout(() => { b.style.width = b.dataset.w + '%'; }, 250));
      });
      f.querySelector('[data-close]')?.addEventListener('click', () => I.close());
      f.querySelector('[data-copy]')?.addEventListener('click', (e) => { navigator.clipboard?.writeText(card?.body || say); e.target.textContent = 'Copied'; });
      if (!stay) I._life(card ? 12000 : 6000);
    },

    // Measured at the width the capsule is growing to, so text wraps as it will when it gets there.
    _fit(name) {
      const f = I.faces[name], w = { type: 640, reply: 600, ask: 500 }[name];
      if (w) f.style.width = w + 'px';
      I.el.style.height = f.offsetHeight + 'px';
    },

    _life(ms) {                        // closes by itself, later while the pointer is on it
      let left = ms, last = performance.now();
      const shown = I.faces.reply.innerHTML;
      const step = (now) => {
        if (I.state !== 'reply' || I.faces.reply.innerHTML !== shown) return;
        if (!I.el.classList.contains('hover')) left -= now - last;
        last = now;
        if (left <= 0) return I.close();
        requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    },

    ask({ title, detail = '', yes = 'Confirm', no = 'Cancel', icon = 'power', calm = false }) {
      I.faces.ask.classList.toggle('calm', calm);
      I._face('ask', `<div class="q"><span class="ic">${ICONS[icon]}</span><div><b>${esc(title)}</b>${detail ? `<span>${esc(detail)}</span>` : ''}</div></div>
        <div class="row"><button class="btn" data-no>${esc(no)}</button><button class="btn ${calm ? 'accent' : 'danger'}" data-yes>${esc(yes)}</button></div>`, 'ask');
      I._fit('ask');
      I.faces.ask.querySelector('[data-yes]').onclick = () => I.onAnswer(true);
      I.faces.ask.querySelector('[data-no]').onclick = () => I.onAnswer(false);
    },

    timer({ label = 'Timer', seconds = 300 }) {
      clearInterval(I.timerTick);
      const total = seconds; let left = seconds; const C = 2 * Math.PI * 10;
      I._face('timer', `<svg class="ring" viewBox="0 0 26 26"><circle class="bg" cx="13" cy="13" r="10"/><circle class="fg" cx="13" cy="13" r="10" stroke-dasharray="${C}" stroke-dashoffset="0"/></svg>
        <span class="lab">${esc(label)}</span><span class="time"></span>`, 'timer');
      const fg = I.faces.timer.querySelector('.fg'), tm = I.faces.timer.querySelector('.time');
      const paint = () => { const h = Math.floor(left / 3600), m = Math.floor(left % 3600 / 60), sec = String(left % 60).padStart(2, '0');
        tm.textContent = h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`; fg.style.strokeDashoffset = C * (1 - left / total); };
      paint();
      I.timerTick = setInterval(() => { left = Math.max(0, left - 1); paint(); if (left <= 0) { clearInterval(I.timerTick); I.onTimer(label); } }, 1000);
      I.faces.timer.onclick = () => I.onTimerClick?.(label, left);
      I.timerLeft = () => left;
    },

    close() {
      clearInterval(I.levelTimer); clearInterval(I.timerTick); clearTimeout(I.lifeTimer);
      I.el.classList.remove('on'); I.el.dataset.s = 'closed'; I.el.style.height = '';
      Object.values(I.faces).forEach((f) => f.classList.remove('on'));
      I.state = 'closed'; I.onClose();
    },
    ICONS,
  };
  window.Island = I;
})();
