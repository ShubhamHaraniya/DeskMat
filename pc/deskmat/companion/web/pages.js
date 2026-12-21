// The Phones, Plugins, Log and Settings pages.
import { isDirty, reload as reloadDeck } from './deck.js';
import { api, areaRow, button, confirmBox, dialog, download, fill, guarded, h, iconButton, numberRow, pickFile, selectRow, switchRow, textRow, toast } from './ui.js';

const ago = (s) => {
  const m = Math.round((Date.now() / 1000 - s) / 60);
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 2880 ? `${Math.round(m / 60)} h ago` : new Date(s * 1000).toLocaleDateString();
};
const openOnPc = (what) => guarded(() => api('POST', 'open', { what }));
const sheet = (title, ...kids) => h('div.sheet', {}, h('h1', {}, title), kids);

// ---- phones -------------------------------------------------------------------------------
export const phones = {
  pairing: null,
  open(main, app) {
    this.status = h('p.status');
    this.approvals = h('div');
    this.list = h('div');
    this.box = h('div');
    this.wifi = h('div');
    this.setup = h('div');
    main.replaceChildren(sheet('Phones', this.status, this.wifi, this.approvals, this.list, this.box, this.setup));
    this.known = null;
    this.knownApprovals = null;
    this.drawSetup(app);
    this.update(app);
  },
  update(app) {
    this.app = app;
    if (this.drawnAdb !== undefined && this.drawnAdb !== app.adb) this.drawSetup(app);
    this.status.textContent = app.settings.lan_enabled
      ? `Phones connect over Wi-Fi${app.discovery ? ' and find this PC even when its address changes' : ''}. A USB cable works too${app.usb === 'off' ? ' once you switch it on in Settings' : ''}.`
      : `Wi-Fi is off, so phones can only connect with a USB cable (${app.usb === 'off' ? 'switched off in Settings' : app.usb}).`;
    this.drawWifi(app);
    const approvalsKey = JSON.stringify(app.approvals);
    if (approvalsKey !== this.knownApprovals) {
      this.knownApprovals = approvalsKey;
      fill(this.approvals, app.approvals.map((a) => h('div.card.approval', {},
        h('b', {}, `${a.deviceName} wants to change the deck`),
        h('p.hint', {}, `${ago(a.time)}. The change adds buttons that run things on this PC:`),
        h('ul', {}, a.changes.slice(0, 12).map((c) => h('li', {}, c)), a.changes.length > 12 && h('li', {}, `…and ${a.changes.length - 12} more`)),
        h('div.inline', {},
          button('Allow the change', guarded(async () => { await api('POST', `approvals/${a.id}`, { approve: true }); toast('Saved. Every phone has it now.'); }), 'primary'),
          button('Turn it down', guarded(async () => { await api('POST', `approvals/${a.id}`, { approve: false }); toast('Turned down. The phone was told.'); }))))));
    }
    const key = JSON.stringify([app.phones, app.roles]);
    if (key !== this.known) {
      if (this.known && this.pairing && app.pairing === 0) {
        const old = JSON.parse(this.known).map((p) => p.id + p.created);
        const fresh = app.phones.find((p) => !old.includes(p.id + p.created));
        if (fresh) { toast(`Paired with ${fresh.name}.`); this.pairing = null; }
      }
      this.known = key;
      fill(this.list, app.phones.length ? h('ul.cards', {}, app.phones.map((p) => h('li.card.line', {},
        h(`span.dot${p.online ? '.on' : ''}`), h('div.grow', {}, h('b', {}, p.name), h('p.hint', {}, p.online ? 'Connected' : `Last connected ${ago(p.lastSeen)}`)),
        (() => {
          const sel = h('select', { 'aria-label': `What ${p.name} may do`, 'data-k': `role-${p.id}`, title: 'What this phone may do',
            onchange: guarded(async (e) => { await api('PUT', `phones/${encodeURIComponent(p.id)}`, { role: e.target.value }); toast(`${p.name}: ${app.roles[e.target.value]}.`); }) },
          Object.entries(app.roles ?? {}).map(([v, text]) => h('option', { value: v }, text)));
          sel.value = p.role ?? 'full';
          return sel;
        })(),
        button('Rename', guarded(async () => {
          const name = await dialog('Rename the phone', (close) => {
            const i = h('input', { type: 'text', value: p.name, maxlength: 64, autofocus: true });
            return [h('form', { onsubmit: (e) => { e.preventDefault(); close(i.value.trim()); } }, i),
              h('div.actions', {}, button('Cancel', () => close()), button('Rename', () => close(i.value.trim()), 'primary'))];
          });
          if (name) await api('PUT', `phones/${encodeURIComponent(p.id)}`, { name });
        }), 'quiet'),
        button('Unpair', guarded(async () => {
          if (!(await confirmBox(`Unpair ${p.name}?`, 'It can’t control this PC any more until you pair it again.', 'Unpair', true))) return;
          await api('DELETE', `phones/${encodeURIComponent(p.id)}`);
          toast(`${p.name} is unpaired.`);
        }), 'danger')))) : h('p', {}, 'No phone is paired yet. Put the phone on the same Wi-Fi as this PC, open DeskMat on it, then click Pair a phone.'));
    }
    if (this.pairing && app.pairing === 0 && Date.now() > this.pairing.until - 1000) this.pairing = null;
    this.drawPairing(app);
  },
  async pair() {
    const r = await api('POST', 'pair');
    this.pairing = { ...r, until: Date.now() + r.seconds * 1000 };
    this.drawPairing(this.app);
  },
  async install() {
    this.installing = true;
    this.drawPairing(this.app);
    try {
      await api('POST', 'phone-app');
      toast('DeskMat is installed on the phone.');
    } finally {
      this.installing = false;
      this.drawPairing(this.app);
    }
  },
  drawWifi(app) {
    const key = `${app.settings.lan_enabled}|${app.firewall}|${!!this.fixing}`;
    if (key === this.drawnWifi) return;
    this.drawnWifi = key;
    if (!app.settings.lan_enabled) {
      fill(this.wifi, h('div.card.note', {},
        h('div.grow', {}, h('b', {}, 'Wi-Fi is off'), h('p.hint', {}, 'Switch it on so the phone connects without a cable, encrypted and only to phones you paired.')),
        button('Use Wi-Fi', guarded(async () => {
          Object.assign(app.settings, await api('PUT', 'settings', { lan_enabled: true }));
          toast('Wi-Fi is on.');
          this.update(app);
        }), 'primary')));
    } else if (app.firewall === 'missing') {
      fill(this.wifi, h('div.card.note', {},
        h('div.grow', {}, h('b', {}, 'Let phones in through Windows Firewall'),
          h('p.hint', {}, 'Windows may block phones on your Wi-Fi until DeskMat is allowed. Only devices on your own network get in. Windows asks you to confirm.')),
        button(this.fixing ? 'Waiting for Windows…' : 'Allow on this network', guarded(async (e) => {
          this.fixing = true;
          this.drawWifi(app);
          try {
            const r = await api('POST', 'firewall');
            app.firewall = r.firewall;
            toast(r.firewall === 'ok' ? 'Done. Phones can connect over Wi-Fi now.' : 'Windows didn’t confirm the change.');
          } finally {
            this.fixing = false;
            this.drawWifi(app);
          }
        }), 'primary', { disabled: !!this.fixing })));
    } else {
      fill(this.wifi);
    }
  },
  drawSetup(app) {
    this.drawnAdb = app.adb;
    const s = app.settings;
    const wireless = { address: '', code: '' };
    fill(this.setup, h('details.card', { open: !s.lan_enabled && !app.adb && s.adb_reverse },
      h('summary', {}, h('b', {}, 'Connect with a USB cable instead'), h('span.hint', {}, '  Optional. Wi-Fi is enough.')),
      h('ol.steps', {},
        h('li', {}, app.adb ? ['Android platform-tools: found (', h('code', {}, app.adb), ').']
          : ['DeskMat needs Google’s Android platform-tools to talk to the phone. ',
            button('Download them from Google', guarded(async (e) => {
              e.target.disabled = true;
              e.target.textContent = 'Downloading…';
              try { await api('POST', 'adb/download'); toast('Downloaded. USB starts working in a few seconds.'); } finally { e.target.disabled = false; e.target.textContent = 'Download them from Google'; }
            }), 'primary'),
            h('p.hint', {}, 'About 7 MB from dl.google.com, under Google’s licence for Android SDK Platform-Tools. Or extract them yourself to C:\\platform-tools.')]),
        h('li', {}, 'On the phone: Settings > About phone > tap ', h('b', {}, 'Build number'), ' 7 times. Then in Developer options switch on ', h('b', {}, 'USB debugging'), '.'),
        h('li', {}, 'Plug the phone in and allow USB debugging on it. Then ', h('b', {}, 'Pair a phone'), ' above.'),
        h('li', {}, h('b', {}, 'No cable? '), 'Android 11 and newer: Developer options > ', h('b', {}, 'Wireless debugging'), ' > Pair device with pairing code, and type what it shows:',
          h('div.two', {}, textRow('Address and port', '', (v) => { wireless.address = v; }, { placeholder: '192.168.1.20:37099', k: 'waddr' }),
            textRow('Pairing code', '', (v) => { wireless.code = v; }, { placeholder: '123456', k: 'wcode' })),
          h('div.inline', {}, button('Pair', guarded(async () => {
            await api('POST', 'adb/wireless', { op: 'pair', address: wireless.address, code: wireless.code });
            toast('Paired. Now enter the address shown at the top of Wireless debugging and press Connect.');
          })), button('Connect', guarded(async () => {
            await api('POST', 'adb/wireless', { op: 'connect', address: wireless.address });
            toast('Connected without a cable. Keep Wireless debugging on.');
          }))),
          h('p.hint', {}, 'Pair uses the address in the pairing box; Connect uses the one at the top of the Wireless debugging screen.')))));
  },
  drawPairing(app) {
    const p = this.pairing;
    if (!p) {
      fill(this.box, h('div.inline', {}, button('Pair a phone', guarded(() => this.pair()), 'primary', { 'data-k': 'pair' }),
        app?.phoneApp && button('Install the app on the phone', guarded(() => this.install()), '', { 'data-k': 'install', disabled: !!this.installing })),
      this.installing ? h('p.hint', { role: 'status' }, 'Installing… Keep the phone unlocked and allow it there if it asks.')
        : app?.phoneApp && h('p.hint', {}, 'Installs or updates DeskMat on the phone that is plugged in. Pairing is kept.'));
      return;
    }
    const left = h('p.hint', {}, `The code works for ${Math.max(0, Math.round((p.until - Date.now()) / 1000))} more seconds.`);
    fill(this.box, h('div.card.pair', {},
      h('img', { alt: 'Pairing QR code', src: `data:image/png;base64,${p.qr}` }),
      h('div', {}, h('p', {}, 'In DeskMat on the phone, tap ', h('b', {}, 'Scan QR code'), '. Or enter this code by hand:'),
        h('p.code', {}, p.code), h('p.hint', {}, `Address ${p.hosts.join(' or ')}, port ${p.port}`),
        h('p.hint', {}, 'Fingerprint ', h('code', {}, p.fingerprint.match(/.{4}/g).join(' '))), left,
        button('Stop pairing', guarded(async () => { await api('DELETE', 'pair'); this.pairing = null; this.drawPairing(this.app); }), '', { 'data-k': 'stop' }))));
  },
};

// ---- plugins ------------------------------------------------------------------------------
export const plugins = {
  async open(main) {
    this.list = h('div');
    main.replaceChildren(sheet('Plugins',
      h('p.status', {}, 'Plugins add actions and live values. A plugin that is on shows up in the action list here and on the phone.'),
      h('div.inline', {}, button('New plugin', guarded(async () => {
        this.draw(await api('POST', 'plugins/new'));
        toast('Created a plugin file you can edit. Switch it on to try it.');
      })), button('Open plugins folder', openOnPc('plugins')), button('Reload', guarded(async () => {
        this.draw(await api('POST', 'plugins/reload'));
        toast('Plugins reloaded.');
      }))), this.list));
    this.draw(await api('GET', 'plugins'));
  },
  update() {},
  draw({ plugins: all }) {
    const order = [...all].sort((a, b) => a.bundled - b.bundled || a.name.localeCompare(b.name));
    fill(this.list, h('ul.cards', {}, order.map((p) => this.card(p))));
  },
  card(p) {
    const put = async (body) => this.draw(await api('PUT', `plugins/${encodeURIComponent(p.id)}`, body));
    const id = `pl-${p.id.replace(/\W/g, '')}`;
    const toggle = h('input.toggle', { id, type: 'checkbox', role: 'switch', checked: p.enabled, disabled: !p.usable, 'data-k': id, 'aria-label': `${p.name} on`,
      onchange: async (e) => {
        const on = e.target.checked;
        try {
          if (on && !p.bundled && !(await confirmBox(`Switch on ${p.name}?`,
            'A plugin is a program: it can do anything on this PC that you can. Only switch on plugins you wrote or trust.', 'Switch on'))) { e.target.checked = false; return; }
          await put({ enabled: on });
        } catch (err) { e.target.checked = !on; toast(err.message, 'error'); }
      } });
    return h('li.card', {},
      h('div.line', {}, h('div.grow', {}, h('b', {}, p.name), ' ', h('span.tag', {}, p.bundled ? 'Built in' : `Yours: ${p.file.split(/[\\/]/).pop()}`),
        p.description && h('p', {}, p.description)), toggle),
      p.error && h('p.error', { role: 'alert' }, p.error, ' The Log page has the details.'),
      p.loaded && p.actions.length > 0 && h('p.hint', {}, `Actions: ${p.actions.join(', ')}`),
      p.loaded && p.metrics.length > 0 && h('p.hint', {}, `Live values: ${p.metrics.join(', ')}`),
      p.loaded && p.settings.length > 0 && this.settings(p, put));
  },
  settings(p, put) {
    const values = { ...p.values };
    for (const f of p.settings) if (f.kind === 'secret') values[f.key] = null;      // null = keep what is saved
    const set = (k) => (v) => { values[k] = v; };
    return h('form.settings', { onsubmit: guarded(async (e) => { e.preventDefault(); await put({ settings: values }); toast(`${p.name} settings saved.`); }) },
      p.settings.map((f) => {
        const o = { hint: f.hint, k: `${p.id}.${f.key}` };
        switch (f.kind) {
          case 'switch': return switchRow(f.label, values[f.key], set(f.key), o);
          case 'number': return numberRow(f.label, values[f.key], set(f.key), { ...o, min: f.min, max: f.max, step: 'any' });
          case 'choice': return selectRow(f.label, values[f.key], f.options, set(f.key), o);
          case 'multiline': return areaRow(f.label, values[f.key], set(f.key), o);
          case 'secret': return textRow(f.label, '', set(f.key), { ...o, type: 'password', placeholder: p.values[f.key] ? 'Saved. Type to replace it.' : '' });
          default: return textRow(f.label, values[f.key], set(f.key), o);
        }
      }), h('button', { type: 'submit' }, 'Save settings'));
  },
};

// ---- history and variables -----------------------------------------------------------------
const clock = (s) => new Date(s * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
export const historyPage = {
  async open(main) {
    this.table = h('div');
    this.vars = h('div');
    main.replaceChildren(sheet('History',
      h('p.status', {}, 'The last 500 presses from phones and PC shortcuts, newest first.'),
      h('div.inline', {}, button('Stop everything that runs', guarded(async () => {
        const r = await api('POST', 'stop-all');
        toast(r.stopped ? `Stopped ${r.stopped}.` : 'Nothing was running.');
      })), button('Clear the history', guarded(async () => {
        if (!(await confirmBox('Clear the history?', 'The list of past presses is deleted.', 'Clear', true))) return;
        await api('DELETE', 'history');
        await this.update();
      }))),
      this.table, h('h2', {}, 'Variables'),
      h('p.hint', {}, 'Buttons set them with “Set a variable” and test them with “If … then … else”. A label with {name} shows one.'),
      this.vars));
    await this.update();
  },
  async update() {
    const [hist, vars] = await Promise.all([api('GET', 'history'), api('GET', 'variables')]);
    const key = JSON.stringify([hist.items[0], hist.items.length, vars]);
    if (key === this.key) return;
    this.key = key;
    fill(this.table, hist.items.length ? h('table.history', {},
      h('thead', {}, h('tr', {}, ['Time', 'From', 'Button', 'Did', 'Result'].map((x) => h('th', {}, x)))),
      h('tbody', {}, hist.items.map((i) => h('tr', {}, h('td', { title: new Date(i.time * 1000).toLocaleString() }, clock(i.time)), h('td', {}, i.device),
        h('td', {}, i.label, i.trigger !== 'press' && h('span.tag', {}, i.trigger === 'hold' ? 'long press' : 'double tap')), h('td', {}, i.type),
        h(`td${i.ok ? '' : '.bad'}`, {}, i.ok ? `OK, ${i.ms} ms` : i.error))))) : h('p', {}, 'Nothing pressed yet.'));
    const names = Object.keys(vars.variables).sort();
    fill(this.vars, names.length ? h('ul.cards', {}, names.map((n) => h('li.card.line', {}, h('code.grow', {}, n),
      h('span', {}, String(vars.variables[n])),
      button('Change', guarded(async () => {
        const v = await dialog(`Change ${n}`, (close) => {
          const i = h('input', { type: 'text', value: String(vars.variables[n]), autofocus: true });
          return [h('form', { onsubmit: (e) => { e.preventDefault(); close(i.value); } }, i),
            h('div.actions', {}, button('Cancel', () => close()), button('Save', () => close(i.value), 'primary'))];
        });
        if (v === undefined) return;
        const num = Number(v);
        await api('PUT', `variables/${encodeURIComponent(n)}`, { value: v.trim() !== '' && Number.isFinite(num) ? num : v });
        await this.update();
      }), 'quiet'),
      iconButton('delete', `Forget ${n}`, guarded(async () => { await api('DELETE', `variables/${encodeURIComponent(n)}`); await this.update(); })))))
      : h('p.hint', {}, 'No variables yet.'));
  },
};

// ---- log ----------------------------------------------------------------------------------
const LINE = /^(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d),\d+ (\w+)\s+([\w.]+): (.*)$/;
const RANK = { DEBUG: 0, INFO: 1, WARNING: 2, ERROR: 3, CRITICAL: 3 };
export const logPage = {
  async open(main) {
    Object.assign(this, { pos: '', entries: [], min: this.min ?? 0, query: this.query ?? '' });
    this.view = h('div.log', { tabindex: 0, 'aria-label': 'Log' });
    main.replaceChildren(h('div.sheet.full', {}, h('h1', {}, 'Log'), h('div.inline', {},
      h('input', { type: 'search', placeholder: 'Filter', 'aria-label': 'Filter the log', value: this.query, oninput: (e) => { this.query = e.target.value; this.draw(); } }),
      (() => {
        const s = h('select', { 'aria-label': 'Show', onchange: (e) => { this.min = Number(e.target.value); this.draw(); } },
          h('option', { value: 0 }, 'Everything'), h('option', { value: 2 }, 'Warnings and errors'), h('option', { value: 3 }, 'Errors only'));
        s.value = this.min;
        return s;
      })(),
      button('Open the file', openOnPc('log'))), this.view));
    await this.tick();
  },
  update() { return this.tick(); },
  async tick() {
    if (this.busy) return;
    this.busy = true;
    try {
      const view = this.view;
      const r = await api('GET', `log?pos=${this.pos}`);
      if (view !== this.view) return;               // the page was reopened meanwhile
      if (r.restarted) this.entries = [];
      this.pos = r.pos;
      for (const text of r.text.split(/\r?\n/)) {
        const m = LINE.exec(text);
        if (m) this.entries.push({ day: m[1], time: m[2], level: m[3], from: m[4].replace(/^deskmat\./, ''), text: m[5] });
        else if (text && this.entries.length) this.entries.at(-1).text += `\n${text}`;     // a traceback belongs to its line
      }
      this.entries = this.entries.slice(-3000);
      if (r.text || r.restarted) this.draw();
    } finally { this.busy = false; }
  },
  draw() {
    const q = this.query.trim().toLowerCase();
    const end = this.view.scrollHeight - this.view.scrollTop - this.view.clientHeight < 40;
    const rows = this.entries.filter((e) => (RANK[e.level] ?? 1) >= this.min && (!q || `${e.from} ${e.text}`.toLowerCase().includes(q)));
    this.view.replaceChildren(...(rows.length ? rows.map((e) => h(`div.${e.level.toLowerCase()}`, {}, h('time', { title: e.day }, e.time), h('span.from', {}, e.from), h('span.text', {}, e.text)))
      : [h('p.hint', {}, 'Nothing matches.')]));
    if (end) this.view.scrollTop = this.view.scrollHeight;
  },
};

// ---- settings -----------------------------------------------------------------------------
export const settings = {
  open(main, app) {
    const s = app.settings;
    const put = async (values) => { Object.assign(s, await api('PUT', 'settings', values)); };
    const now = (key) => async (v, e) => {
      try { await put({ [key]: v }); toast('Saved.'); } catch (err) { toast(err.message, 'error'); this.open(main, { ...app, settings: s }); }
      return e;
    };
    const form = { ...s };
    main.replaceChildren(sheet('Settings',
      h('section', {}, h('h2', {}, 'General'),
        app.autostart.supported && switchRow('Start with Windows', app.autostart.enabled, guarded(async (v) => {
          app.autostart.enabled = (await api('PUT', 'autostart', { enabled: v })).enabled;
          toast(v ? 'DeskMat starts when you sign in.' : 'DeskMat no longer starts by itself.');
        }))),
      app.update && h('section', {}, h('h2', {}, 'Updates'), this.updates(app, s, now)),
      h('section', {}, h('h2', {}, 'Connection'),
        switchRow('Connect over USB', s.adb_reverse, now('adb_reverse')),
        switchRow('Connect over Wi-Fi', s.lan_enabled, now('lan_enabled'), { hint: 'Paired phones on the same network connect without a cable, encrypted. A phone paired over USB finds this PC on the Wi-Fi by itself.' }),
        switchRow('Phones may use the trackpad and keyboard', s.trackpad ?? true, now('trackpad'), { hint: 'The Trackpad screen on the phone moves the pointer, clicks, scrolls and types here. Phones set to “Press, but no programs or scripts” or “Look only” can’t use it.' }),
        switchRow('Phones may edit the deck', s.phone_edit, now('phone_edit'), { hint: 'Whoever edits the deck decides what its buttons run on this PC. Switch this off if other people use the phone.' }),
        switchRow('Ask me here before a phone’s edit can run new things', s.approve_phone_edits, now('approve_phone_edits'), { hint: 'New scripts, programs, typing or power buttons made on a phone wait until you allow them on the Phones page. Media and volume buttons don’t.' }),
        h('form', { onsubmit: guarded(async (e) => {
          e.preventDefault();
          const moved = form.port !== s.port;
          if (moved && !(await confirmBox('Change the port?', 'Phones remember the old port, so you have to pair them again.', 'Change port'))) return;
          const { port, adb_path, vitals_interval_ms, lhm_url, action_timeout } = form;
          await put({ port, adb_path, vitals_interval_ms, lhm_url, action_timeout });
          toast('Saved.');
        }) },
        numberRow('Port', s.port, (v) => { form.port = v; }, { min: 1024, max: 65535 }),
        textRow('Path to adb', s.adb_path, (v) => { form.adb_path = v.trim().replace(/^"(.*)"$/, '$1'); }, { hint: 'Only needed when USB shows “adb not found”. The file adb.exe or the folder it is in.' }),
        numberRow('A press may run at most (seconds)', s.action_timeout, (v) => { form.action_timeout = v; }, { min: 5, max: 3600, hint: 'Longer macros, scripts and plugins are stopped then. Pressing a running button again also stops it.' }),
        h('h2', {}, 'PC vitals'),
        numberRow('Measure every (milliseconds)', s.vitals_interval_ms, (v) => { form.vitals_interval_ms = v; }, { min: 250, max: 10000, hint: 'Only while a phone shows live values.' }),
        textRow('LibreHardwareMonitor address', s.lhm_url, (v) => { form.lhm_url = v.trim(); }, { hint: 'For CPU temperature. In LibreHardwareMonitor, switch on Options > Remote Web Server.' }),
        h('button.primary', { type: 'submit' }, 'Save'))),
      h('section', {}, h('h2', {}, 'Backup'),
        h('p.hint', {}, 'A backup holds all profiles, the style and your pictures, but no paired phones or plugin settings. Before you share one, check that no button contains something private, such as a key in a web request.'),
        h('div.inline', {}, button('Save a backup', guarded(async () => {
          download(await api('GET', 'backup', undefined, 'blob'), `deskmat-${new Date().toLocaleDateString('sv')}.zip`);
        })), button('Restore or import…', guarded(restore)), button('Import a Stream Deck profile…', guarded(streamDeck)))),
      h('section', {}, h('h2', {}, 'Pictures'),
        h('p.hint', {}, 'An icon pack is a .zip of pictures (PNG, JPEG, GIF, WebP, BMP or ICO). Its pictures show up in the icon picker.'),
        h('div.inline', {}, button('Import an icon pack…', guarded(async () => {
          const file = await pickFile('.zip');
          if (!file) return;
          const r = await api('POST', `icon-packs?name=${encodeURIComponent(file.name.replace(/\.zip$/i, ''))}`, file);
          toast(`Icon pack “${r.name}”: ${r.added} pictures${r.skipped ? `, ${r.skipped} skipped` : ''}.`);
        })), button('Delete unused pictures…', guarded(async () => {
          const { count } = await api('GET', 'icons-unused');
          if (!count) { toast('Every picture is in use.'); return; }
          if (!(await confirmBox(`Delete ${count} unused pictures?`, 'Pictures no button and no icon pack uses are deleted from this PC. Save the deck first if you just removed a picture.', 'Delete', true))) return;
          toast(`Deleted ${(await api('POST', 'icons-unused/remove')).removed} pictures.`);
        })))),
      h('section', {}, h('h2', {}, 'Files'),
        h('div.inline', {}, button('Open the data folder', openOnPc('data')), button('Open config.json', openOnPc('config')))),
      h('p.hint', {}, `DeskMat ${app.version} on ${app.pc}`)));
  },
  updates(app, s, now) {
    const box = h('div');
    const draw = (u, checked) => {
      const a = u.available;
      fill(box, a ? h('div.card', {}, h('b', {}, `Version ${a.version} is available`), a.notes && h('p.notes', {}, a.notes),
        u.canInstall ? button('Install and restart', guarded(async () => {
          if (isDirty() && !(await confirmBox('Install now?', 'You have unsaved changes on the Deck page. They will be lost.', 'Install', true))) return;
          toast('Downloading. DeskMat restarts by itself when it is done.');
          await api('POST', 'update/install');
        }), 'primary') : h('p.hint', {}, `Download it from ${u.page}`))
        : h('p.hint', {}, checked ? `${app.version} is the newest version.` : `You have version ${app.version}.`));
    };
    draw(app.update);
    return [switchRow('Look for updates once a day', s.update_check, now('update_check'), { hint: 'Asks GitHub whether there is a new version. Apart from your own buttons and plugins, DeskMat uses the internet for nothing else.' }),
      box, button('Check now', guarded(async () => draw(await api('POST', 'update/check'), true)))];
  },
  update() {},
};

async function streamDeck() {
  const file = await pickFile('.streamDeckProfile,.zip');
  if (!file) return;
  if (isDirty() && !(await confirmBox('Import now?', 'You have unsaved changes on the Deck page. They will be lost.', 'Import', true))) return;
  const r = await api('POST', 'streamdeck', file);
  await reloadDeck();
  toast(`Added a profile with ${r.pages} pages and ${r.tiles} buttons${r.notImported ? `. ${r.notImported} buttons need an action: they say “not imported”` : ''}.`);
}

async function restore() {
  const file = await pickFile('.zip');
  if (!file) return;
  const d = await api('POST', 'backup/check', file);
  const n = (count, one, many) => count && `${count} ${count > 1 ? many : one}`;
  const runs = [n(d.scripts, 'script', 'scripts'), n(d.launches, 'button that opens a program or file', 'buttons that open programs or files'),
    n(d.power, 'power button (sleep, restart, shut down…)', 'power buttons (sleep, restart, shut down…)'), n(d.typing, 'button that types or presses keys', 'buttons that type or press keys'),
    n(d.links, 'link to another program', 'links to other programs'), n(d.shortcuts, 'PC keyboard shortcut', 'PC keyboard shortcuts')].filter(Boolean).join(', ');
  const mode = await dialog('Use this backup?', (close) => [
    h('p', {}, `${d.profiles.length === 1 ? 'Profile' : 'Profiles'} ${d.profiles.join(', ')} with ${d.tiles} buttons and ${d.icons} pictures.`),
    runs && h('p.warn', {}, `It contains ${runs}. If it isn’t your own backup, look at those buttons before you press them.`),
    d.plugins.length > 0 && h('p', {}, `It uses these plugins: ${d.plugins.join(', ')}.`),
    isDirty() && h('p.warn', {}, 'You have unsaved changes on the Deck page. They will be lost.'),
    h('div.actions', {}, button('Cancel', () => close()), button('Replace my whole deck', () => close('replace'), 'danger'), button('Add its profiles', () => close('add'), 'primary'))]);
  if (!mode) return;
  await api('POST', `backup/restore?mode=${mode}`, file);
  await reloadDeck();
  toast(mode === 'add' ? 'The profiles were added.' : 'Your deck was replaced by the backup.');
}
