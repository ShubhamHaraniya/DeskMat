// Draws tiles the way the phone does (TileView.kt, VitalWidget.kt, Theme.kt). Sizes are in the
// phone's dp, multiplied by `px` (screen pixels per dp in the preview).
import { cssColor, format, level, scaleMax } from './model.js';
import { emoji3d, glyph, h, imageUrl, pack } from './ui.js';

const THEMES = {
  amoled: { background: '#000000', tile: '#1C1C1E', text: '#FFFFFF', accent: '#0A84FF' },
  dark: { background: '#151517', tile: '#2C2C2E', text: '#FFFFFF', accent: '#0A84FF' },
  light: { background: '#F2F2F7', tile: '#FFFFFF', text: '#1C1C1E', accent: '#007AFF' },
};

export function themeColors(theme) {
  if (theme.mode === 'custom') {
    const c = theme.custom ?? {};
    return Object.fromEntries(Object.entries(THEMES.amoled).map(([k, v]) => [k, cssColor(c[k]) ?? v]));
  }
  return THEMES[theme.mode] ?? THEMES.dark;      // "dynamic" takes its colours from the phone's wallpaper
}

/** A brand logo ("si:spotify") as an SVG in one colour. */
export function brandLogo(slug, size, color) {
  const b = pack.brands[slug];
  if (!b) return h('span', { style: { fontSize: `${size * 0.6}px`, color } }, '?');
  return h('svg', { viewBox: '0 0 24 24', width: size, height: size, style: { fill: color, flex: 'none' }, 'aria-hidden': 'true' }, h('path', { d: b.d }));
}
export const emoji3dImg = (k, size) => h('img', { src: `e3d/e3d_${k}.webp`, alt: '', draggable: 'false', style: { width: `${size}px`, height: `${size}px` } });

export function drawIcon(icon, size, color, { threeD = false } = {}) {
  if (icon.startsWith('si:')) return brandLogo(icon.slice(3), size, color);
  if (threeD && !icon.includes(':')) { const k = emoji3d(icon); if (k) return emoji3dImg(k, size * 1.12); }
  if (icon.startsWith('mi:')) {
    const name = icon.slice(3);
    if (!pack.icons[name]) return h('span', { style: { fontSize: `${size * 0.8}px`, color } }, '?');
    const g = glyph(name, size);
    g.style.fill = color;
    return g;
  }
  if (icon.startsWith('img:')) {
    const img = h('img', { alt: '', draggable: 'false', style: { width: `${size}px`, height: `${size}px`, objectFit: 'contain' } });
    imageUrl(icon.slice(4)).then((u) => { img.src = u; }, () => { img.alt = '?'; });
    return img;
  }
  return h('span.emoji', { style: { fontSize: `${size * 0.85}px`, color } }, icon);
}

const two = (n) => String(n).padStart(2, '0');
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** The clock widget's text, for the formats the phone knows (VitalWidget.kt). */
export function clockText(format, d = new Date()) {
  const H = d.getHours();
  switch (format) {
    case 'HH:mm:ss': return `${two(H)}:${two(d.getMinutes())}:${two(d.getSeconds())}`;
    case 'h:mm a': return `${H % 12 || 12}:${two(d.getMinutes())} ${H < 12 ? 'AM' : 'PM'}`;
    case 'EEE d MMM': return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;
    default: return `${two(H)}:${two(d.getMinutes())}`;
  }
}

/** live: { values, metas, history(metric, seconds) } */
function widget(tile, w, fg, theme, side, label, showLabel, live, width, height, over) {
  if (w.type === 'slider' || w.type === 'clock') return control(tile, w, fg, theme, side, label, showLabel, width, height, over);
  const meta = live.metas.get(w.metric);
  const v = live.values[w.metric];
  const points = w.type === 'graph' ? live.history(w.metric, w.span ?? 60) : [];
  const max = scaleMax(w.max, meta?.max, v == null ? points.map((p) => p[1]) : [v, ...points.map((p) => p[1])]);
  const normal = cssColor(w.color) ?? theme.accent;
  const color = [normal, '#FFB74D', '#EF5350'][level(v, w.warn, w.crit)];
  const text = format(v, meta?.unit ?? '', w.metric);
  const name = showLabel ? tile.label || meta?.label || w.metric : '';
  const part = v == null ? 0 : Math.min(1, Math.max(0, v / max));
  const faint = `color-mix(in srgb, ${fg} 15%, transparent)`;
  const small = `${label}px`;
  if (w.type === 'bar') {
    return h('div.w-bar', { style: { padding: `0 ${side * 0.1}px`, fontSize: small } },
      h('div', { style: { display: 'flex', marginBottom: `${side * 0.06}px` } }, h('span.grow', {}, name), h('b', {}, text)),
      h('div', { style: { height: `${side * 0.14}px`, borderRadius: '99px', background: faint, overflow: 'hidden' } },
        h('div', { style: { height: '100%', width: `${part * 100}%`, background: color, borderRadius: '99px' } })));
  }
  if (w.type === 'graph') {
    const top = side * 0.32;
    const gh = Math.max(1, height - top - side * 0.06);
    const seconds = w.span ?? 60;
    const xy = points.map(([age, y]) => [width * (1 - age / seconds), gh * (1 - Math.min(1, Math.max(0, y / max)))]);
    const line = xy.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('');
    return h('div.w-graph', {},
      h('div', { style: { display: 'flex', padding: `${side * 0.06}px ${side * 0.08}px`, fontSize: small } },
        h('span.grow', { style: { opacity: 0.8 } }, name), h('b', { style: { fontSize: `${label * 1.25}px` } }, text)),
      xy.length > 1 && h('svg', { width, height: gh, style: { position: 'absolute', left: 0, top: `${top}px` } },
        h('path', { d: `${line}L${xy.at(-1)[0]} ${gh}L${xy[0][0]} ${gh}Z`, fill: color, opacity: 0.22 }),
        h('path', { d: line, fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linecap': 'round' })));
  }
  const big = side * 0.22;
  if (w.type === 'value') {
    return h('div.w-value', {},
      h('b', { style: { fontSize: `${big * 1.1}px`, color: color === normal ? fg : color } }, text),
      name && h('span.clip', { style: { fontSize: small, opacity: 0.75 } }, name));
  }
  const arc = 2 * Math.PI * 35.75;          // a 270° gauge on a 100x100 canvas
  const ring = (c, share) => h('circle', { cx: 50, cy: 50, r: 35.75, fill: 'none', stroke: c, 'stroke-width': 8.5,
    'stroke-linecap': 'round', 'stroke-dasharray': `${arc * 0.75 * share} ${arc}`, transform: 'rotate(135 50 50)' });
  return h('div.w-gauge', {},
    h('svg', { viewBox: '0 0 100 100', width: side, height: side }, ring(faint, 1), part > 0 && ring(color, part)),
    h('b', { style: { fontSize: `${big}px` } }, text),
    name && h('span.clip', { style: { fontSize: `${label * 0.9}px`, opacity: 0.75, position: 'absolute', bottom: `${side * 0.05}px` } }, name));
}

const CONTROL_NAMES = { volume: 'Volume', mic: 'Microphone', app_volume: 'App volume', brightness: 'Brightness' };

function control(tile, w, fg, theme, side, label, showLabel, width, height, over) {
  if (w.type === 'clock') {
    return h('div.w-value', {},
      h('b', { style: { fontSize: `${Math.min(height * 0.42, width / 4.2)}px`, color: fg } }, clockText(w.format)),
      showLabel && tile.label && h('span.clip', { style: { fontSize: `${label}px`, opacity: 0.75 } }, tile.label));
  }
  const v = over?.value;
  const part = v == null ? 0 : v / 100;
  const color = cssColor(w.color) ?? theme.accent;
  const wide = width >= height;
  const name = showLabel ? (tile.label || CONTROL_NAMES[w.control] || '') : '';
  const track = h('div.w-track', { style: { [wide ? 'height' : 'width']: `${side * 0.16}px`,
    background: `color-mix(in srgb, ${fg} 15%, transparent)` } },
  h('div', { style: { [wide ? 'width' : 'height']: `${part * 100}%`, background: color } }));
  return h(`div.w-slider${wide ? '' : '.tall'}`, { style: { fontSize: `${label}px` } },
    h('div.line', {}, h('span.grow.clip', {}, name), h('b', {}, v == null ? '—' : `${Math.round(v)}%`)), track);
}

/** The inside and look of one tile, width x height pixels. `on` = draw a toggle's "on" look.
 * over: what the PC shows on it right now (label, sub, icon, bg, fg, on, value), for live tiles. */
export function drawFace(el, tile, deck, theme, width, height, px, live, on = false, over = null) {
  if (over) {
    tile = { ...tile, ...Object.fromEntries(['label', 'icon', 'bg', 'fg'].filter((k) => over[k] != null).map((k) => [k, over[k]])) };
    if (over.on != null) on = over.on;
  }
  const custom = on && (tile.onLabel || tile.onIcon || tile.onBg);
  const t = custom ? { ...tile, label: tile.onLabel || tile.label, icon: tile.onIcon || tile.icon,
    bg: tile.onBg || tile.bg, bg2: tile.onBg ? '' : tile.bg2 } : tile;
  if (deck.look !== 'classic') { drawSpring(el, t, deck, theme, width, height, px, live, on && !custom, over); return; }
  el.className = 'face';
  const bg = cssColor(t.bg) ?? theme.tile;
  const bg2 = cssColor(t.bg2);
  const fg = cssColor(t.fg) ?? theme.text;
  const side = Math.min(width, height);
  const labelSize = Math.max(side * deck.labelScale, 8 * px);
  const line = on && !custom ? `${3 * px}px solid ${theme.accent}`
    : t.borderWidth > 0 ? `${t.borderWidth * px}px solid ${cssColor(t.border) ?? theme.accent}` : 'none';
  Object.assign(el.style, {
    borderRadius: `${Math.min(deck.tileRadius * px, side / 2)}px`, color: fg,
    background: bg2 ? `linear-gradient(${bg}, ${bg2})` : bg,
  });
  const border = line !== 'none' && h('span.edge', { style: { border: line } });
  const pos = t.labelPos ?? 'bottom';
  const roomy = side >= 36 * px;
  if (t.widget) {
    el.replaceChildren(widget(t, t.widget, fg, theme, side, labelSize, deck.showLabels && pos !== 'hidden' && roomy,
      live, width, height, over), ...(border ? [border] : []));
    return;
  }
  const showIcon = t.icon && pos !== 'only';
  const showLabel = t.label && (pos === 'only' ? !showIcon : deck.showLabels && pos !== 'hidden' && roomy);
  const sub = over?.sub && deck.showLabels && pos !== 'hidden' && roomy
    && h('span.label.sub', { style: { fontSize: `${labelSize * 0.8}px`, opacity: 0.75 } }, over.sub);
  const label = showLabel && h('span.label', { style: { fontSize: `${labelSize}px`, fontWeight: t.bold ? 700 : 500 } }, t.label);
  const icon = showIcon && drawIcon(t.icon, side * (t.iconScale ?? deck.iconScale), fg);
  el.replaceChildren(...[...(pos === 'top' ? [label, sub, icon] : [icon, label, sub]), border].filter(Boolean));
}


// ---- the Springboard look (SpringFace.kt) ---------------------------------------------------
// Glossy rounded-square icons with their names under them; two cells wide = a frosted bar;
// widgets on frosted cards.
const ICON_PALETTE = ['#0A84FF', '#30D158', '#FF9F0A', '#FF375F', '#BF5AF2', '#5E5CE6', '#64D2FF', '#FF453A', '#32ADE6', '#AC8E68'];
/** Same as Kotlin's String.hashCode, so an icon gets the same colour here and on the phone. */
function javaHash(s) { let x = 0; for (let i = 0; i < s.length; i++) x = (Math.imul(31, x) + s.charCodeAt(i)) | 0; return x; }
const clampN = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const luminance = (hex) => {
  const m = /^#?([0-9a-f]{2})?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex ?? '');
  if (!m) return 0.5;
  const [r, g, b] = [m[2], m[3], m[4]].map((x) => parseInt(x, 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const isEmoji = (icon) => !!icon && !icon.includes(':');

export function iconPaint(t) {
  const icon = t.icon ?? '';
  // Emoji, 3D or not, sit on white, like apps on a phone's home screen.
  if (isEmoji(icon)) return ['linear-gradient(#FFFFFF, #E9E9EF)', '#1C1C1E'];
  const brand = icon.startsWith('si:') ? pack.brands[icon.slice(3)] : null;
  const bg = cssColor(t.bg) ?? brand?.hex;
  if (bg) {
    const bg2 = cssColor(t.bg2);
    const fg = cssColor(t.fg) ?? (luminance(bg) > 0.6 ? '#1C1C1E' : '#FFFFFF');
    return [`linear-gradient(color-mix(in srgb, ${bg} 78%, white), ${bg} 55%, ${bg2 ?? `color-mix(in srgb, ${bg} 82%, black)`})`, fg];
  }
  if ((t.icon ?? '').startsWith('mi:')) {
    const c = ICON_PALETTE[(javaHash(t.icon) & 0x7fffffff) % ICON_PALETTE.length];
    return [`linear-gradient(color-mix(in srgb, ${c} 75%, white), ${c} 55%, color-mix(in srgb, ${c} 85%, black))`, cssColor(t.fg) ?? '#FFFFFF'];
  }
  return ['linear-gradient(#FFFFFF, #E9E9EF)', cssColor(t.fg) ?? '#1C1C1E'];
}

// The shown profile's pages by id, so a folder button can draw its contents in small (like an iPhone folder).
let FOLDER_PAGES = new Map();
export function setFolderPages(pages) { FOLDER_PAGES = new Map((pages ?? []).map((p) => [p.id, p])); }

/** An iPhone folder: a frosted rounded square with up to 9 of its buttons in small, 3 across. */
export function folderIcon(tiles, size, ring = null) {
  const pad = size * 0.13, gap = size * 0.055, mini = (size - 2 * pad - 2 * gap) / 3;
  const shown = tiles.filter((x) => x.action || x.icon).sort((a, b) => a.row - b.row || a.col - b.col).slice(0, 9);
  const cells = Array.from({ length: 9 }, (_, i) => shown[i]
    ? squircle({ ...shown[i], widget: null }, mini)
    : h('span', { style: { width: `${mini}px`, height: `${mini}px` } }));
  cells.forEach((c) => c.classList?.add('flat'));
  return h('span.fold', { style: { width: `${size}px`, height: `${size}px`, padding: `${pad}px`, gap: `${gap}px`,
    gridTemplateColumns: `repeat(3, ${mini}px)`, gridTemplateRows: `repeat(3, ${mini}px)`,
    boxShadow: ring ? `0 0 0 ${Math.max(2, size * 0.045)}px ${ring}` : undefined } }, ...cells);
}

/** A button's icon: its folder's contents for a folder button, else its own squircle. */
export function buttonIcon(t, size, ring = null) {
  const p = t.action?.type === 'folder' && !(t.icon ?? '').startsWith('img:') ? FOLDER_PAGES.get(t.action.page) : null;
  return p ? folderIcon(p.tiles ?? [], size, ring) : squircle(t, size, ring);
}

/** Brands the icon set has no logo for: their own colour and lettering (SpringFace.kt's Monograms). */
const MONOGRAMS = { linkedin: ['in', '#0A66C2'], 'microsoft teams': ['T', '#5B5FC7'], teams: ['T', '#5B5FC7'], outlook: ['O', '#0F6CBD'],
  excel: ['X', '#107C41'], word: ['W', '#185ABD'], powerpoint: ['P', '#C43E1C'] };
function monogram(t) {
  const icon = t.icon ?? '';
  if (icon.startsWith('img:') || (icon.startsWith('si:') && pack.brands[icon.slice(3)])) return null;
  return MONOGRAMS[(t.label ?? '').trim().toLowerCase()] ?? null;
}

export function squircle(t, size, ring = null) {
  const mono = monogram(t);
  if (mono) {
    const [text, c] = mono;
    return h('span.sq', { style: { width: `${size}px`, height: `${size}px`,
      background: `linear-gradient(color-mix(in srgb, ${c} 82%, white), ${c} 55%, color-mix(in srgb, ${c} 82%, black))`,
      boxShadow: ring ? `0 0 0 ${Math.max(2, size * 0.045)}px ${ring}, 0 0 ${size * 0.3}px ${ring}` : undefined } },
    h('b', { style: { fontSize: `${size * (text.length > 1 ? 0.46 : 0.5)}px`, color: '#fff', fontWeight: 900, letterSpacing: '-0.02em' } }, text));
  }
  const [bg, fg] = iconPaint(t);
  const icon = t.icon ?? '';
  const inner = icon.startsWith('img:') ? drawIcon(icon, size * 0.72, fg)
    : icon.startsWith('mi:') || icon.startsWith('si:') ? drawIcon(icon, size * 0.56, fg)
      : icon ? drawIcon(icon, size * 0.66, fg, { threeD: true })
        : h('b', { style: { fontSize: `${size * 0.42}px`, color: fg } }, (t.label || '•').slice(0, 1).toUpperCase());
  return h('span.sq', { style: { width: `${size}px`, height: `${size}px`, background: bg,
    boxShadow: ring ? `0 0 0 ${Math.max(2, size * 0.045)}px ${ring}, 0 0 ${size * 0.3}px ${ring}` : undefined } }, inner);
}

function drawSpring(el, t, deck, theme, width, height, px, live, on, over) {
  const onWall = deck.wallpaper !== 'none';
  const ink = onWall ? '#FFFFFF' : theme.text;
  const side = Math.min(width, height);
  const dp = side / px;
  const showName = deck.showLabels && t.label && t.labelPos !== 'hidden' && dp >= 40;
  const nameSize = clampN(dp * 0.115, 10, 15) * px;
  const pad = clampN(dp * 0.05, 3, 7) * px;
  const radius = clampN(dp * 0.2, 14, 26) * px;
  const ring = on ? theme.accent : null;
  Object.assign(el.style, { borderRadius: '0', background: 'none', color: ink });
  el.className = `face spring${onWall ? ' wall' : ''}`;
  const card = (kids, extra = {}) => h('span.glass', { style: { inset: `${pad}px`, borderRadius: `${radius}px`,
    background: ring ? `color-mix(in srgb, ${ring} 45%, transparent)` : onWall ? undefined : theme.tile,
    boxShadow: ring ? `0 0 0 ${3 * px}px ${ring}` : undefined, ...extra } }, kids);
  const special = springSpecial(t, width, height, px, pad, radius, live, on, over);
  if (special) { el.replaceChildren(special); return; }
  if (t.widget) {
    const inner = side - 2 * pad;
    const fg = cssColor(t.fg) ?? (onWall || t.bg ? '#FFFFFF' : theme.text);
    const label = clampN(inner / px * 0.12, 9, 15) * px;
    const box = card(widget(t, t.widget, fg, theme, inner, label, deck.showLabels && t.labelPos !== 'hidden' && dp >= 40,
      live, width - 2 * pad, height - 2 * pad, over), { background: t.bg ? cssColor(t.bg) : onWall ? undefined : theme.tile, color: fg });
    el.replaceChildren(box);
    return;
  }
  const onlyName = t.labelPos === 'only' && t.label;
  // two or more cells wide and only one high: a frosted bar with the icon and the name side by side
  if ((t.colSpan ?? 1) > (t.rowSpan ?? 1) || onlyName) {
    const sub = over?.sub && h('small', {}, over.sub);
    const iconSize = Math.min(height - 6 * pad, 60 * px);
    // the longest word must fit its column: shrink the name a little rather than cut "Manager" in half
    const room = width - 2 * pad - 4 * pad - (onlyName ? 0 : iconSize + 2 * pad);
    const longest = Math.max(1, ...(t.label ?? '').split(/\s+/).map((w) => w.length));
    const fs = Math.max(9 * px, Math.min(nameSize * 1.15, room / (longest * 0.7)));
    const name = (showName || onlyName) && h('b', { style: { fontSize: `${fs}px` } }, t.label);
    const icon = !onlyName && squircle(t, iconSize);
    el.replaceChildren(card(h('span.barin', { style: { gap: `${pad * 2}px`, padding: `0 ${pad * 2}px`,
      justifyContent: onlyName ? 'center' : 'flex-start', color: ink } }, icon, h('span.txt', { style: { textAlign: onlyName ? 'center' : 'left' } }, name, sub))));
    return;
  }
  const nameH = showName ? nameSize * 1.45 + 5 * px : 0;
  const size = clampN(Math.min(width * 0.8, (height - nameH) * 0.88), 24 * px, (dp > 150 ? 220 : 84) * px);
  const name = showName && h('span.nm', { style: { fontSize: `${nameSize}px`, color: ink } },
    over?.sub && dp >= 90 ? `${t.label} · ${over.sub}` : t.label);
  el.replaceChildren(...[t.labelPos === 'top' && name, buttonIcon(t, size, ring), t.labelPos !== 'top' && name].filter(Boolean));
}


// ---- the prototype's cards: now playing, PC rings, focus timer, volume, clock ----------------
const FULL_DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const FULL_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

/** A dark analog clock face as an SVG (VitalWidget.kt's AnalogClock with dark = true). */
function analogClock(size, d = new Date()) {
  const kids = [h('circle', { cx: 50, cy: 50, r: 50, fill: '#1C1C1E' })];
  for (let i = 0; i < 60; i++) {
    const a = (i * 6 - 90) * Math.PI / 180, long = i % 5 === 0, o = 47, n = long ? 43 : 45;
    kids.push(h('line', { x1: 50 + n * Math.cos(a), y1: 50 + n * Math.sin(a), x2: 50 + o * Math.cos(a), y2: 50 + o * Math.sin(a),
      stroke: long ? '#fff' : '#5A5A60', 'stroke-width': long ? 1.25 : 0.6 }));
  }
  for (let n = 1; n <= 12; n++) {
    const a = (n * 30 - 90) * Math.PI / 180;
    kids.push(h('text', { x: 50 + 35 * Math.cos(a), y: 50 + 35 * Math.sin(a), fill: '#fff', 'font-size': 8.5, 'font-weight': 600,
      'text-anchor': 'middle', 'dominant-baseline': 'central' }, String(n)));
  }
  const sec = d.getSeconds(), min = d.getMinutes() + sec / 60, hr = (d.getHours() % 12) + min / 60;
  const hand = (turns, len, w, c, back = 0) => {
    const a = (turns * 360 - 90) * Math.PI / 180;
    return h('line', { x1: 50 - Math.cos(a) * back, y1: 50 - Math.sin(a) * back, x2: 50 + Math.cos(a) * len, y2: 50 + Math.sin(a) * len,
      stroke: c, 'stroke-width': w, 'stroke-linecap': 'round' });
  };
  kids.push(hand(hr / 12, 25, 3.5, '#fff'), hand(min / 60, 39, 2.5, '#fff'), hand(sec / 60, 42, 0.9, '#FF9500', 8),
    h('circle', { cx: 50, cy: 50, r: 2.25, fill: '#FF9500' }), h('circle', { cx: 50, cy: 50, r: 0.9, fill: '#1C1C1E' }));
  return h('svg', { viewBox: '0 0 100 100', width: size, height: size, style: { flex: 'none' } }, kids);
}

const RING_METRICS = [['cpu.usage', 'CPU', '#FF375F', '%'], ['gpu.usage', 'GPU', '#A3F700', '%'], ['ram.usage', 'RAM', '#30D8FF', '%']];

function springSpecial(t, width, height, px, pad, radius, live, on, over) {
  const W = width - 2 * pad;
  const H = height - 2 * pad;
  const box = (cls, kids, style = {}) => h(`span.card.${cls}`, { style: { inset: `${pad}px`, borderRadius: `${radius * 1.05}px`, ...style } }, kids);
  // now playing: cover art, song, artist and the three buttons
  if (t.live?.source === 'now_playing' && (t.colSpan ?? 1) >= 2 && (t.colSpan ?? 1) >= (t.rowSpan ?? 1) && H / px >= 60) {
    const brand = (t.icon ?? '').startsWith('si:') ? pack.brands[t.icon.slice(3)] : null;
    const art = over?.icon?.startsWith('img:') ? over.icon.slice(4) : null;
    const playing = over?.on ?? false;
    const cs = Math.min(H * (H / px < 135 ? 0.66 : 0.42), 68 * px);
    const cover = h('span.cov', { style: { width: `${cs}px`, height: `${cs}px` } }, art ? null : squircle(t, cs));
    const blur = h('span.blur', { style: { background: brand ? `linear-gradient(135deg, ${brand.hex}, #1c1c1e)` : 'linear-gradient(135deg, #5e5ce6, #ff375f)' } });
    if (art) imageUrl(art).then((u) => { cover.style.backgroundImage = `url(${u})`; blur.style.backgroundImage = `url(${u})`; }, () => {});
    const btn = (n, s) => h('span.b', {}, glyph(n, s * px));
    const compact = H / px < 135;
    const ctl = h('span.ctl', {}, btn('skip_previous', 26), btn(playing ? 'pause' : 'play_arrow', 32), btn('skip_next', 26));
    return box(`np${compact ? '.compact' : ''}`, [blur, h('span.shade'),
      h('span.top', {}, cover, h('span.meta', {},
        h('span.src', { style: { fontSize: `${11 * px}px` } }, brand && brandLogo(brand ? t.icon.slice(3) : '', 13 * px, '#fff'), brand?.title ?? 'Now playing'),
        h('b', { style: { fontSize: `${17 * px}px` } }, over?.label || 'Nothing playing'),
        h('span', { style: { fontSize: `${13 * px}px` } }, over?.sub || (over ? '' : 'Plays on this PC'))), compact && ctl),
      H / px >= 140 && h('span.bar', { style: { height: `${4 * px}px` } }, h('i', { style: { width: playing ? '40%' : '0%' } })),
      !compact && ctl]);
  }
  // the clock: a dark card with the face; wide, the day and date fill the rest
  if (t.widget?.type === 'clock' && (t.colSpan ?? 1) >= 2 && (t.rowSpan ?? 1) >= 2) {
    const d = new Date();
    if (W < H * 1.4) return box('clock', [analogClock(Math.min(W, H) - 20 * px, d)], { justifyContent: 'center' });
    return box('clock', [analogClock(Math.min(H - 28 * px, W * 0.46), d), h('span.cd', {},
      h('small', { style: { fontSize: `${13 * px}px` } }, FULL_DAYS[d.getDay()].toUpperCase()),
      h('b', { style: { fontSize: `${clampN(H / px * 0.36, 30, 64) * px}px` } }, String(d.getDate())),
      h('span', { style: { fontSize: `${14 * px}px` } }, `${FULL_MONTHS[d.getMonth()]} ${d.getFullYear()}`))],
    { gap: `${18 * px}px`, padding: `0 ${14 * px}px` });
  }
  // PC rings: CPU, GPU and memory as rings, like the Fitness app
  if (t.widget?.type === 'rings') {
    const size = Math.min(H * 0.84, W * 0.48);
    const rings = RING_METRICS.map(([m, , c], i) => {
      const r = 42 - i * 11;
      const L = 2 * Math.PI * r;
      const v = Math.max(0, Math.min(100, live.values?.[m] ?? 0));
      return [h('circle', { cx: 50, cy: 50, r, stroke: c, opacity: 0.22, fill: 'none', 'stroke-width': 9 }),
        h('circle', { cx: 50, cy: 50, r, stroke: c, fill: 'none', 'stroke-width': 9, 'stroke-linecap': 'round', 'stroke-dasharray': L, 'stroke-dashoffset': L - (L * v) / 100 })];
    }).flat();
    // wide: each reading in large type, spread over the card (no empty half)
    const wideLeg = W / px > 250;
    const leg = wideLeg
      ? RING_METRICS.map(([m, n, c]) => h('span.st', {}, h('small', { style: { color: c, fontSize: `${11 * px}px` } }, n),
        h('b', { style: { fontSize: `${clampN(H / px * 0.24, 18, 30) * px}px` } }, live.values?.[m] == null ? '–' : String(Math.round(live.values[m])),
          h('em', { style: { fontSize: `${13 * px}px` } }, '%'))))
      : RING_METRICS.map(([m, n, c]) => h('span', {}, h('i', { style: { background: c } }), `${n} `, h('b', {}, live.values?.[m] == null ? '–' : `${Math.round(live.values[m])}%`)));
    return box(`rings${wideLeg ? '.wide' : ''}`, [h('svg', { viewBox: '0 0 100 100', width: size, height: size, style: { rotate: '-90deg', flex: 'none' } }, rings),
      h('span.leg', { style: { fontSize: `${11.5 * px}px` } }, leg)], { gap: `${14 * px}px`, padding: `0 ${12 * px}px` });
  }
  // a focus timer at least two cells wide: a white card with the time
  if (t.action?.type === 'timer' && (t.colSpan ?? 1) > (t.rowSpan ?? 1)) {
    const sec = t.action.seconds ?? 300;
    const time = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
    const k = emoji3d(t.icon || '⏳');
    return box('focus', [k ? emoji3dImg(k, Math.min(H * 0.5, 44 * px)) : drawIcon(t.icon || '⏳', H * 0.4, '#1c1c1e'),
      h('span.ft', {}, h('b', { style: { fontSize: `${Math.min(H * 0.34, 28 * px)}px` } }, time), h('span', { style: { fontSize: `${12 * px}px` } }, t.label || 'Timer'))],
    { gap: `${12 * px}px`, padding: `0 ${16 * px}px`, boxShadow: on ? '0 0 0 3px #30d158' : undefined });
  }
  // a volume (or other) slider: frosted bar with a white fill
  if (t.widget?.type === 'slider' && (t.colSpan ?? 1) > (t.rowSpan ?? 1)) {
    const v = over?.value ?? 62;
    const name = { mic: v <= 0 ? 'mic_off' : 'mic', brightness: 'light_mode', app_volume: 'graphic_eq' }[t.widget.control]
      ?? (v <= 0 ? 'volume_off' : v < 40 ? 'volume_down' : 'volume_up');
    const sym = glyph(name, Math.min(H * 0.42, 28 * px));
    sym.style.fill = '#fff';
    return box('vol', [sym,
      h('span.vt', { style: { height: `${Math.min(H * 0.40, 30 * px)}px` } }, h('i', { style: { width: `${v}%` } })),
      W / px > 220 && h('b', { style: { fontSize: `${15 * px}px`, width: `${42 * px}px`, textAlign: 'right' } }, `${v}%`)],
    { gap: `${12 * px}px`, padding: `0 ${16 * px}px` });
  }
  return null;
}
