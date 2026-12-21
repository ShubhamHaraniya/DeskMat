// The island in DeskMat: listens to DeskMat's events and shows them; sends what you type back.
(function () {
  const I = window.Island;
  const key = new URLSearchParams(location.hash.slice(1)).get('key') || '';
  const WIDTH = { type: 640, listen: 460, think: 320, reply: 600, ask: 500, scan: 360, timer: 236 };
  const HEIGHT = { listen: 78, think: 48, scan: 48, timer: 40 };
  const APP_COLOR = {
    Chrome: 'linear-gradient(135deg,#34a853,#fbbc05 50%,#ea4335)', Edge: 'linear-gradient(135deg,#0c59a4,#33c481)',
    Firefox: 'linear-gradient(135deg,#ff980e,#e31587)', 'VS Code': '#0a84ff', Spotify: '#1db954', WhatsApp: '#25d366',
    Word: '#2b579a', Excel: '#217346', PowerPoint: '#d24726', Outlook: '#0078d4', Notepad: '#64d2ff',
    'File Explorer': '#ffd60a', Discord: '#5865f2', Slack: '#4a154b', Teams: '#5b5fc7', Terminal: '#8e8e93',
  };
  let bridge = null, sounds = true, heard = '', size = [0, 0], shrinkTimer = null, hideTimer = null;
  const timers = new Map();           // id -> {label, ends}

  const note = (m) => { try { bridge?.log(m); } catch { /* old window */ } console.log('[island]', m); };
  const api = (method, path, body) => fetch(path, {
    method, headers: { 'X-DeskMat-Key': key, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  }).then((r) => r.json()).catch(() => ({}));

  // ---- the window IS the capsule: give it the size and roundness of the new state ----
  const RADIUS = { type: 28, reply: 30, ask: 30, listen: 30, think: 24, scan: 24, timer: 20 };
  function measure(s) {
    if (HEIGHT[s]) return HEIGHT[s];
    const face = I.faces[s === 'type' ? 'type' : s === 'ask' ? 'ask' : 'reply'];
    face.style.width = `${WIDTH[s]}px`;
    const h = face.offsetHeight;
    face.style.width = '';
    return Math.max(48, Math.min(h, 520));
  }
  function fit(focus = false) {
    if (!bridge) return;
    clearTimeout(hideTimer);
    const s = I.state;
    if (s === 'closed') return;
    const w = s === 'think' && I.faces.line?.querySelector('.hint') ? 440 : WIDTH[s] || 640, h = measure(s);
    size = [w, h];
    Promise.resolve(bridge.place(w, h, focus, RADIUS[s] || 24)).then(glass).catch((err) => note(`place failed: ${err}`));
  }
  ['type', 'listen', 'think', 'scan', 'reply', 'ask', 'timer'].forEach((name) => {
    const orig = I[name].bind(I);
    I[name] = (...args) => { const r = orig(...args); requestAnimationFrame(() => fit(name === 'type')); return r; };
  });

  I.onClose = () => {
    const next = soonest();
    if (next) return setTimeout(() => I.timer({ label: next.label, seconds: Math.max(1, Math.round((next.ends - Date.now() / 1000))) }), 280);
    size = [0, 0];
    hideTimer = setTimeout(() => bridge?.hide(), 180);
  };

  // ---- the glass: a blurred picture of what's behind the island, taken by the window as it appears ----
  function glass(r) {
    const bd = r && r.backdrop, root = document.documentElement;
    if (!bd) { if (r && r.ok && !root.style.getPropertyValue('--bd')) root.classList.add('nobd'); return; }
    root.style.setProperty('--bd', `url("${bd.url}")`);
    root.style.setProperty('--bdw', `${bd.w}px`);
    root.style.setProperty('--bdh', `${bd.h}px`);
    root.style.setProperty('--bdtop', `${bd.top}px`);
    root.classList.remove('nobd');
  }

  // ---- sounds: soft, short, made here (no files) ----
  let audio = null;
  function chime(up = true) {
    if (!sounds) return;
    try {
      audio = audio || new AudioContext();
      const now = audio.currentTime;
      (up ? [660, 990] : [880, 587]).forEach((f, i) => {
        const o = audio.createOscillator(), g = audio.createGain();
        o.type = 'sine'; o.frequency.value = f;
        g.gain.setValueAtTime(0, now + i * 0.07); g.gain.linearRampToValueAtTime(0.06, now + i * 0.07 + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.07 + 0.22);
        o.connect(g).connect(audio.destination); o.start(now + i * 0.07); o.stop(now + i * 0.07 + 0.25);
      });
    } catch { /* no sound device */ }
  }

  // ---- showing DeskMat's answers ----
  function show(out, said) {
    if (!out) return;
    if (out.confirm) {
      I._token = out.confirm.token;
      const t = out.confirm.text || 'Are you sure?';
      const word = /restart/i.test(t) ? 'Restart' : /shut ?down/i.test(t) ? 'Shut down' : /sleep/i.test(t) ? 'Sleep'
        : /^send/i.test(t) ? 'Send' : /^click/i.test(t) ? 'Click' : 'Yes';
      const detail = /shut ?down|restart/i.test(t) ? 'Unsaved work in open apps may be lost.'
        : /^(send|click)/i.test(t) ? 'DeskMat asks before anything that sends, buys, deletes or posts.'
        : /^close/i.test(t) ? 'Apps may ask to save first.' : '';
      const calm = /^(send|click|close \d)/i.test(t);
      return I.ask({ title: t, detail, yes: /^close/i.test(t) ? 'Close' : word, calm,
        icon: /sleep/i.test(t) ? 'lock' : /^send/i.test(t) ? 'kbd' : /^click/i.test(t) ? 'cursor' : /^close/i.test(t) ? 'window' : 'power' });
    }
    const by = out.by === 'ai' ? 'ai' : out.by === 'routine' ? 'Routine' : '';
    const acts = out.acts || [];
    let say = out.say || (out.ok ? 'Done.' : 'That didn\u2019t work.');
    if (acts.length >= 3 && acts.every((a) => a.ok !== false) && !out.card && say.length > 50) say = 'All done.';
    I.reply({ heard: said || heard || '', say,
      actions: (out.acts || []).slice(0, 6), card: out.card || null, by, copy: !!out.copy, stay: !!out.card });
    heard = '';
    if (out.timer) timers.set(out.timer.id, { label: out.timer.label, ends: out.timer.ends });
  }

  function soonest() {
    let best = null;
    for (const t of timers.values()) if (t.ends * 1000 > Date.now() && (!best || t.ends < best.ends)) best = t;
    return best;
  }

  const handlers = {
    hello() {},
    ping() {},
    type(e) {
      I.ctx = e.ctx && e.ctx.app ? { app: e.ctx.app, title: e.ctx.title || '', color: APP_COLOR[e.ctx.app] || '#8e8e93' } : null;
      I.sugs = e.sugs || [];
      if (I.state === 'type') return I.close();
      I.type();
    },
    listen(e) { if (e.sound !== false) chime(true); I.holding = !!e.hold; I.listen(); },
    level(e) { if (I.state === 'listen') I.level(e.v); },
    partial(e) { if (I.state === 'listen') I.transcript(e.text); },
    think(e) { if (I.state === 'listen') chime(false); I.think(); },
    heard(e) { heard = e.text; if (I.state !== 'think') I.think(); },
    scan() { I.scan(); },
    step(e) { if (I.state !== 'listen' && I.state !== 'type') I.think(e.text || 'Working on it', 'Esc Esc stops'); },
    reply(e) { if (I.state === 'listen') chime(false); show(e.out, e.heard); },
    timer(e) { timers.set(e.id, { label: e.label, ends: e.ends }); if (I.state === 'closed') I.timer({ label: e.label, seconds: e.left || e.seconds }); },
    timer_cancel(e) { timers.delete(e.id); if (I.state === 'timer') I.close(); },
    timer_done(e) {
      timers.delete(e.id); chime(true); setTimeout(() => chime(true), 400);
      I.reply({ say: `\u23F0 ${e.label === 'Timer' ? 'Time\u2019s up.' : e.label}`, actions: [{ icon: 'timer', text: 'Timer done', ok: true }], stay: true, by: ' ' });
    },
    close() { I.close(); },
  };
  I.onTimer = () => {};                                  // the countdown on screen; DeskMat says when it's really done
  I.onTimerClick = (label, left) => I.reply({ say: `${label}: ${Math.floor(left / 60)} min ${left % 60} s left.`,
    actions: [{ icon: 'timer', text: 'Say \u201Ccancel the timer\u201D to stop it', ok: true }] });

  // ---- what you do on the island ----
  I.onSubmit = (text) => { heard = text; I.think(); bridge?.release(); api('POST', '/api/island/ask', { text }); };
  I.onMic = () => { bridge?.release(); api('POST', '/api/island/mic'); };
  I.onCancel = () => { chime(false); I.think(); api('POST', '/api/island/stop'); };   // click while listening: send it now
  I.onAnswer = (yes) => { I.think(yes ? 'Working on it' : 'Cancelling'); api('POST', '/api/island/confirm', { token: I._token, yes }); };
  addEventListener('blur', () => { if (I.state === 'type') I.close(); });
  addEventListener('island-focus', () => document.querySelector('.f-type input')?.focus());     // clicked elsewhere: like Spotlight
  addEventListener('keydown', (e) => { if (e.key === 'Escape') bridge?.release(); });

  // ---- DeskMat's events: one JSON per line, reconnecting if DeskMat restarts ----
  async function listen() {
    let wait = 500;
    for (;;) {
      try {
        const r = await fetch('/api/island/events', { headers: { 'X-DeskMat-Key': key } });
        if (!r.ok || !r.body) throw new Error(String(r.status));
        note('connected to DeskMat');
        wait = 500;
        const reader = r.body.getReader(), dec = new TextDecoder();
        let buf = '';
        for (;;) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, i); buf = buf.slice(i + 1);
            if (!line.trim()) continue;
            try {
              const e = JSON.parse(line);
              if (!['level', 'partial', 'ping'].includes(e.t)) note(`event ${e.t}`);
              (handlers[e.t] || (() => {}))(e);
            } catch (err) { note(`event failed: ${err}`); }
          }
        }
      } catch (err) { note(`events: ${err}`); }
      await new Promise((res) => setTimeout(res, wait));
      wait = Math.min(wait * 2, 8000);
    }
  }

  async function start() {
    I.mount(document.getElementById('host'));
    bridge = window.pywebview && window.pywebview.api;
    note(`page up (${bridge ? 'in the island window' : 'in a browser'})`);
    if (bridge) {
      let hwnd = 0;
      try { hwnd = await bridge.hello(); } catch (err) { note(`hello failed: ${err}`); }
      const s = await api('POST', '/api/island/hello', { hwnd });
      sounds = s.sounds !== false;
      bridge.hide();
    }
    listen();
  }
  if (window.pywebview) start();
  else addEventListener('pywebviewready', start, { once: true });
  setTimeout(() => { if (!bridge && !I.el) start(); }, 1500);   // opened in a normal browser (for testing)
})();
