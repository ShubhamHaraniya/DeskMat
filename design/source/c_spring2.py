"""Springboard v2: one grid where any icon or widget can be moved anywhere and resized, a wallpaper picker,
light and dark Windows app, and the phone and the Windows editor sharing one live layout."""
import json

from assets import brand, emo, hexof, ms
import c_springboard as v1

WALLS = [("spring", "Spring", False), ("bloom", "Bloom", True), ("sunset", "Sunset", False), ("ocean", "Ocean", True),
         ("mint", "Mint", False), ("graphite", "Graphite", True), ("nebula", "Nebula", True)]

# key: (label, kind, source, extra)
BUTTONS = {
    "spotify": ("Spotify", "br", "spotify", {}), "discord": ("Discord", "br", "discord", {"toggle": "Discord muted|Discord unmuted", "onl": "Muted", "cls": "mutable"}),
    "obs": ("Go live", "br", "obsstudio", {"toggle": "You are live|Stream ended", "onl": "Live", "cls": "live", "dark": 1}),
    "twitch": ("Twitch", "br", "twitch", {"press": "Stream marker added"}), "steam": ("Steam", "br", "steam", {}),
    "chrome": ("Chrome", "br", "googlechrome", {}), "figma": ("Figma", "br", "figma", {"dark": 1}), "github": ("GitHub", "br", "github", {"dark": 1}),
    "youtube": ("YouTube", "br", "youtube", {}), "notion": ("Notion", "br", "notion", {"light": 1}),
    "shot": ("Screenshot", "em", "camera", {"press": "Screenshot saved"}), "lights": ("Lights", "em", "bulb", {"toggle": "Key light on|Key light off", "onl": "On", "cls": "glowon"}),
    "deploy": ("Deploy", "em", "rocket", {"press": "Deploy started"}), "hype": ("Hype", "em", "party", {"press": "Played the hype sound"}),
    "lock": ("Lock PC", "em", "lock", {"press": "Studio PC locked"}), "coffee": ("Break", "em", "coffee", {"press": "Break mode: mic muted, BRB scene on"}),
    "folder": ("Projects", "em", "folder", {"press": "Opened Projects"}), "sleep": ("Sleep", "em", "moon", {"press": "Studio PC is going to sleep"}),
    "mic": ("Mic", "em", "mic", {"toggle": "Microphone muted|Microphone on", "onl": "Muted", "cls": "mutable"}),
    "headset": ("Headset", "em", "headphones", {"press": "Switched to the headset"}), "speaker": ("Speakers", "em", "speaker", {"press": "Switched to the speakers"}),
    "cam": ("Camera", "art", "scene-camera", {"toggle": "Camera scene on air|Camera scene off", "onl": "On air", "cls": "onair", "group": "scene"}),
    "screen": ("Screen", "art", "scene-screen", {"toggle": "Screen scene on air|Screen scene off", "onl": "On air", "cls": "onair", "group": "scene"}),
    "brb": ("Be right back", "art", "scene-brb", {"toggle": "BRB scene on air|BRB scene off", "onl": "On air", "cls": "onair", "group": "scene"}),
    "game": ("Play game", "art", "game", {"press": "Launching the game"}),
}
WIDGETS = {"np": "Now playing", "sys": "PC stats", "focus": "Focus timer", "vol": "Volume"}


def icon_html(key):
    label, kind, src, x = BUTTONS[key]
    if kind == "br":
        return f'<span class="ico sq br{" dk" if x.get("dark") else ""}{" lt" if x.get("light") else ""}" style="--b:{hexof(src)}">{brand(src)}<b class="badge">{ms("mic_off", True)}</b></span>'
    if kind == "em":
        return f'<span class="ico sq em">{emo(src)}<b class="badge">{ms("mic_off", True)}</b></span>'
    return f'<span class="ico sq ar art a-{src}"><b class="badge">{ms("mic_off", True)}</b></span>'


def widget_html(t):
    if t == "np":
        return f'''<div class="wbody np" data-np>
  <span class="blur art a-cover1" data-np-art></span>
  <div class="np-in"><span class="cov art a-cover1" data-np-art></span>
    <div class="meta"><span class="src">{brand("spotify")}Spotify</span><b data-np-title>Midnight Glow</b><span data-np-artist>Saanvi &amp; the Satellites</span></div></div>
  <div class="bar"><i></i></div>
  <div class="ctl"><button data-next="-1" aria-label="Previous song">{ms("skip_previous", True)}</button><button class="pp" data-play aria-label="Play or pause">{ms("pause", True, "pa")}{ms("play_arrow", True, "pl")}</button>
    <button data-next="1" aria-label="Next song">{ms("skip_next", True)}</button><button class="lk" data-press="Liked on Spotify" aria-label="Like">{ms("favorite")}</button></div>
</div>'''
    if t == "sys":
        def ring(r, c, v, cls=""):
            L = 2 * 3.14159 * r
            sty = f' style="--v:{v}"' if v is not None else ""
            return (f'<g{sty}><circle cx="50" cy="50" r="{r}" stroke="{c}" opacity=".22"/>'
                    f'<circle class="{cls}" cx="50" cy="50" r="{r}" stroke="{c}" stroke-dasharray="{L:.1f}" stroke-dashoffset="calc({L:.1f} - {L:.1f} * var(--v) / 100)"/></g>')
        return f'''<div class="wbody sys" data-cpu data-v="23" style="--v:23">
  <svg viewBox="0 0 100 100"><g class="cpu">{ring(42, "#ff375f", None)}</g>{ring(31, "#a3f700", 61)}{ring(20, "#30d8ff", 48)}</svg>
  <div class="leg"><span><i style="background:#ff375f"></i>CPU <b data-cpu-text>23</b>%</span><span><i style="background:#a3f700"></i>GPU <b>61</b>°</span><span><i style="background:#30d8ff"></i>RAM <b>48</b>%</span></div>
</div>'''
    if t == "focus":
        return f'''<div class="wbody foc" data-timer="1500">{emo("hourglass")}<div class="ft"><b data-time>25:00</b><span>Focus</span></div></div>'''
    if t == "vol":
        return f'''<div class="wbody vol" data-slider="h" style="--v:62">{emo("speaker")}<div class="vt" data-track><i></i></div><b data-val>62%</b></div>'''


def data_js():
    icons = {k: icon_html(k) for k in BUTTONS}
    meta = {k: {"label": v[0], "kind": v[1], "src": v[2], **v[3]} for k, v in BUTTONS.items()}
    widgets = {k: widget_html(k) for k in WIDGETS}
    walls = [{"k": k, "name": n, "dark": d} for k, n, d in WALLS]
    return (f"window.SB2 = {{ICONS: {json.dumps(icons)}, META: {json.dumps(meta)}, WIDGETS: {json.dumps(widgets)}, "
            f"WNAMES: {json.dumps(WIDGETS)}, WALLS: {json.dumps(walls)}, "
            f"MS: {json.dumps({n: ms(n, True) for n in ['chevron_left', 'remove', 'check', 'add', 'wallpaper', 'edit', 'close', 'photo', 'open_with', 'drag_pan', 'restart_alt']})}}};\n")


def phone():
    return f'''<div class="scr spring sp-phone sb2" style="width:880px;height:410px" data-deck="phone">
  <span class="wall art a-wall-spring" data-wall></span>
  <div class="sbar"><b data-clock>21:42</b><span class="sp"></span><span class="pc">{ms("usb")}Studio PC</span>{ms("wifi", True)}{ms("battery_full", True)}
    <button class="pen" data-ed="edit" aria-label="Edit the deck">{ms("edit", True)}</button></div>
  <div class="ebar"><button class="eb" data-ed="add">{ms("add", True)}Add</button><button class="eb" data-ed="wall">{ms("wallpaper", True)}Wallpaper</button>
    <span class="hint">Drag to move · Pull the corner to resize</span><span class="sp"></span><button class="eb done" data-ed="done">Done</button></div>
  <div class="grid" data-grid></div>
  <div class="pdots" data-dots></div>
  <div class="dock" data-dock></div>
  <div class="sizebar" data-sizebar></div>
  <div class="sheet" data-sheet><div class="sh-in" data-sheet-in></div></div>
</div>'''


def windows():
    side = v1.side()
    return f'''<div class="scr spring sp-win sb2w" style="width:1280px;height:800px" data-tabroot>
  <span class="wall art a-wall-spring" data-wall></span>
  <div class="stitle"><span class="logo"><i></i><i></i><i></i><i class="a"></i><i></i><i></i></span><b>DeskMat</b><span class="sp"></span>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="sbody">{side}
    <main class="smain">
      <section class="pane show" data-pane="deck" data-panegroup="w">
        <div class="shd"><h1>Deck</h1><span class="sp"></span>
          <div class="sseg pgs" data-wpages></div>
          <button class="pill ghost" data-wed="wall">{ms("wallpaper", True)}Wallpaper</button><button class="pill" data-wed="add">{ms("add", True)}Add</button></div>
        <div class="scanvas"><div class="mini" data-edit><div class="scr spring sp-phone sb2 ed" style="width:880px;height:410px" data-deck="editor">
            <span class="wall art a-wall-spring" data-wall></span>
            <div class="sbar"><b data-clock>21:42</b><span class="sp"></span><span class="pc">{ms("usb")}Studio PC</span>{ms("wifi", True)}{ms("battery_full", True)}</div>
            <div class="grid" data-grid></div><div class="pdots" data-dots></div><div class="dock" data-dock></div></div></div>
          <p>Drag anything to move it. Pull the blue corner to resize. Your phone updates as you go.</p></div>
      </section>
      {v1.panes().replace('<section class="pane spage" data-pane="settings" data-panegroup="w"><div class="shd"><h1>Settings</h1></div>', settings_head())}
    </main>
    <aside class="sinsp" data-insp></aside>
  </div>
  <div class="wmodal" data-wmodal><div class="wm-in" data-wmodal-in></div></div>
</div>'''


def settings_head():
    return f'''<section class="pane spage" data-pane="settings" data-panegroup="w"><div class="shd"><h1>Settings</h1></div>
  <div class="grp"><div class="gr"><span class="gi" style="background:#5e5ce6">{ms("dark_mode", True)}</span><span>Appearance</span>
      <div class="sseg app" data-appear><button data-ap="light">Light</button><button data-ap="dark">Dark</button><button data-ap="auto" class="cur">Match wallpaper</button></div></div>
    <div class="gr"><span class="gi" style="background:#ff9f0a">{ms("wallpaper", True)}</span><span>Wallpaper</span><em data-wall-name>Spring</em><button class="pill ghost sm" data-wed="wall">Change</button></div>
    <div class="gr"><span class="gi" style="background:#30d158">{ms("label", True)}</span><span>Show names under icons</span><button class="sw on" data-labels><i></i></button></div>
    <div class="gr"><span class="gi" style="background:#8e8e93">{ms("restart_alt", True)}</span><span>Start the layout over</span><button class="pill ghost sm red" data-reset>Reset</button></div></div>'''


CSS = v1.CSS + r"""
/* ---- v2: one grid, edit mode, sheets ---- */
.sb2 .sbar { z-index: 3; transition: opacity .2s; }
.sb2 .pen { width: 30px; height: 30px; margin-left: 8px; border-radius: 50%; display: grid; place-items: center; background: rgba(255,255,255,.2); backdrop-filter: blur(20px); }
.sb2 .pen .ms { width: 16px; height: 16px; }
.sb2 .ebar { position: absolute; z-index: 4; left: 18px; right: 18px; top: 4px; height: 30px; display: flex; align-items: center; gap: 8px; opacity: 0; pointer-events: none; transform: translateY(-6px); transition: .2s; }
.sb2.editing .ebar { opacity: 1; pointer-events: auto; transform: none; } .sb2.editing .sbar { opacity: 0; pointer-events: none; }
.sb2 .ebar .sp { flex: 1; } .sb2 .ebar .hint { font-size: 12px; font-weight: 550; opacity: .85; text-shadow: 0 1px 4px rgba(0,0,0,.5); margin-left: 6px; }
.eb { height: 28px; padding: 0 12px 0 9px; border-radius: 14px; display: inline-flex; align-items: center; gap: 4px; font-weight: 650 !important; font-size: 13px !important;
  background: rgba(255,255,255,.24); backdrop-filter: blur(20px) saturate(1.5); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.35); }
.eb .ms { width: 17px; height: 17px; } .eb.done { padding: 0 16px; background: #fff; color: #0a84ff !important; }
.sb2 .grid { position: absolute; left: 24px; top: 36px; width: 832px; height: 270px; touch-action: none; }
.it { position: absolute; padding: 0; transition: left .28s cubic-bezier(.3,1.3,.5,1), top .28s cubic-bezier(.3,1.3,.5,1), width .28s, height .28s, opacity .2s; }
.it.off { opacity: 0; pointer-events: none; visibility: hidden; transition: none; }
.it.drag { transition: none; z-index: 20; } .it.spill { opacity: .25; transform: scale(.85); }
.sb2 .toast { bottom: auto; top: 3px; padding: 7px 14px; transform: translate(-50%, -16px); } .sb2 .toast.show { transform: translate(-50%, 0); } .it.drag > .tap, .it.drag > .wbody { transform: scale(1.06); filter: drop-shadow(0 18px 24px rgba(0,0,0,.4)); }
.it > .tap { width: 100%; height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; transition: transform .2s; }
.it > .wbody { position: absolute; inset: 6px; border-radius: 24px; overflow: hidden; box-shadow: 0 10px 30px -12px rgba(0,0,0,.5); transition: transform .2s; }
.it .sq { width: 62px; height: 62px; }
.sq.ar { background-color: #222; } .sq.ar::after { background: linear-gradient(180deg, rgba(255,255,255,.22), transparent 45%); }
.sq.br.dk { background: linear-gradient(180deg, #3a3a3c, #1c1c1e); } .sq.br.lt { background: linear-gradient(180deg, #fff, #ececf1); color: #111; }
.it.on.onair .sq { box-shadow: 0 0 0 3px #ff3b30, 0 0 22px rgba(255,59,48,.6); }
.it.on.mutable .badge { display: grid; } .it.on.mutable .sq { filter: saturate(.4) brightness(.85); }
.it.on.live .sq { box-shadow: 0 0 0 3px #ff3b30, 0 0 24px rgba(255,59,48,.7); } .it.on.glowon .sq { box-shadow: 0 0 0 3px #ffd60a, 0 0 28px rgba(255,214,10,.8); }
.it.down > .tap .sq, .it.down > .wbody { transform: scale(.92); }
.it .al .ol { display: none; } .it.on .al .ol { display: inline; } .it.on .al .nl { display: none; }
/* app: wide */
.it.t-app.s-2x1 > .tap { flex-direction: row; justify-content: flex-start; gap: 12px; margin: 6px; width: calc(100% - 12px); height: calc(100% - 12px); padding: 0 12px; border-radius: 22px;
  background: rgba(255,255,255,.2); backdrop-filter: blur(24px) saturate(1.5); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.35), 0 10px 26px -14px rgba(0,0,0,.45); }
.it.t-app.s-2x1 .sq { width: 54px; height: 54px; border-radius: 14px; } .it.t-app.s-2x1 .al { font-size: 14px; font-weight: 650; display: flex; flex-direction: column; text-align: left; }
.it.t-app.s-2x1 .al small { font-size: 11.5px; font-weight: 500; opacity: .8; } .it.t-app.s-2x1.on.live > .tap, .it.t-app.s-2x1.on.onair > .tap { background: rgba(255,59,48,.5); }
.it.t-app .al small { display: none; } .it.t-app.s-2x1 .al small { display: block; }
/* app: big */
.it.t-app.s-2x2 .sq { width: 140px; height: 140px; border-radius: 34px; } .it.t-app.s-2x2 .sq.br .bl { width: 52%; height: 52%; } .it.t-app.s-2x2 .al { font-size: 13px; }
.it.t-app.s-2x2 .badge { width: 34px; height: 34px; right: 8px; top: 8px; } .it.t-app.s-2x2 .badge .ms { width: 20px; height: 20px; }
/* now playing sizes */
.it .np { height: auto; padding: 16px; }
.it.s-4x1 .np { flex-direction: row; align-items: center; padding: 10px 16px; gap: 14px; } .it.s-4x1 .np .bar { display: none; }
.it.s-4x1 .np .cov { width: 56px; height: 56px; } .it.s-4x1 .np-in { flex: 1; min-width: 0; } .it.s-4x1 .np .ctl { gap: 10px; margin: 0; } .it.s-4x1 .np .lk { display: none; } .it.s-4x1 .np .src { display: none; }
.it.s-2x2 .np { padding: 14px; gap: 8px; } .it.s-2x2 .np-in { flex-direction: column; align-items: flex-start; gap: 8px; } .it.s-2x2 .np .cov { width: 64px; height: 64px; }
.it.s-2x2 .np .src, .it.s-2x2 .np .lk, .it.s-2x2 .np .bar { display: none; } .it.s-2x2 .np .meta b { font-size: 15px; max-width: 170px; } .it.s-2x2 .np .meta > span:last-child { font-size: 12px; }
.it.s-2x2 .np .ctl { justify-content: space-between; margin-top: auto; }
/* stats sizes */
.it .sys { width: auto; height: auto; padding: 0 14px; }
.it.s-2x2 .sys { flex-direction: column; justify-content: center; gap: 8px; } .it.s-2x2 .sys svg { width: 118px; height: 118px; } .it.s-2x2 .sys .leg { flex-direction: row; gap: 10px; }
.it .sys .cpu circle:last-child { transition: stroke-dashoffset .8s; }
/* focus sizes */
.it .foc { width: auto; height: auto; flex-direction: row; align-items: center; justify-content: flex-start; gap: 12px; padding: 0 16px; }
.it .foc .emo { position: static; width: 42px; height: 42px; } .foc .ft { display: flex; flex-direction: column; }
.it.s-2x1 .sys svg { width: 66px; height: 66px; } .it.s-2x2 .np .cov { width: 54px; height: 54px; }
.it.s-1x1 .wbody.foc { inset: 8px 12px 6px; border-radius: 22px; align-items: center; justify-content: center; padding: 0; } .it.s-1x1 .foc .emo { position: static; width: 28px; height: 28px; }
.it.s-1x1 .foc b { font-size: 16px; } .it.s-1x1 .foc span { display: none; }
.it.s-2x2 .foc { flex-direction: column; justify-content: center; align-items: center; gap: 0; } .it.s-2x2 .foc .ft { align-items: center; } .it.s-2x2 .foc .emo { position: static; width: 64px; height: 64px; margin-bottom: 6px; } .it.s-2x2 .foc b { font-size: 40px; }
.it .foc.on { box-shadow: inset 0 0 0 3px #30d158, 0 10px 30px -12px rgba(0,0,0,.5); }
/* volume */
.vol { display: flex; align-items: center; gap: 12px; padding: 0 16px; background: rgba(255,255,255,.22); backdrop-filter: blur(24px) saturate(1.5); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.35) !important; touch-action: none; }
.vol .emo { width: 36px; height: 36px; } .vol .vt { flex: 1; height: 34px; border-radius: 17px; background: rgba(255,255,255,.28); overflow: hidden; position: relative; }
.vol .vt i { position: absolute; left: 0; top: 0; bottom: 0; width: calc(var(--v) * 1%); background: #fff; border-radius: 17px; }
.vol b { font-size: 15px; font-weight: 700; min-width: 42px; text-align: right; font-variant-numeric: tabular-nums; }
.it.s-2x1 .vol b { display: none; }
/* edit mode */
.sb2.editing .it:not(.drag) > .tap, .sb2.editing .it:not(.drag) > .wbody { animation: jig .26s ease-in-out infinite alternate; }
.sb2.editing .it:nth-child(2n) > .tap, .sb2.editing .it:nth-child(2n) > .wbody { animation-delay: -.13s; animation-direction: alternate-reverse; }
@keyframes jig { from { rotate: -1.1deg; } to { rotate: 1.1deg; } }
.it .rm { display: none; position: absolute; z-index: 3; left: 4px; top: 2px; width: 24px; height: 24px; border-radius: 50%; background: rgba(60,60,67,.72); backdrop-filter: blur(10px); color: #fff; place-items: center;
  box-shadow: 0 2px 6px rgba(0,0,0,.3), inset 0 0 0 .5px rgba(255,255,255,.3); cursor: pointer; }
.it .rm .ms { width: 16px; height: 16px; } .it.t-app.s-1x1 .rm { left: 14px; top: 4px; }
.sb2.editing .it .rm, .sb2.ed .it.sel .rm { display: grid; }
.it .rz { display: none; position: absolute; z-index: 3; right: 2px; bottom: 2px; width: 26px; height: 26px; border-radius: 50%; background: #0a84ff; border: 3px solid #fff; box-shadow: 0 3px 8px rgba(0,0,0,.35); cursor: nwse-resize; touch-action: none; }
.sb2.editing .it.sel .rz, .sb2.ed .it.sel .rz { display: block; }
.it.sel::before { content: ""; position: absolute; inset: 2px; border-radius: 26px; border: 2.5px solid rgba(255,255,255,.9); box-shadow: 0 0 0 1px rgba(10,132,255,.6); pointer-events: none; }
.sb2.ed .it.sel::before { border-color: #0a84ff; box-shadow: none; }
.dghost { position: absolute; border-radius: 24px; background: rgba(255,255,255,.18); box-shadow: inset 0 0 0 2px rgba(255,255,255,.7); pointer-events: none; transition: left .12s, top .12s, width .12s, height .12s; }
.dghost.bad { background: rgba(255,59,48,.22); box-shadow: inset 0 0 0 2px rgba(255,90,80,.9); }
.sb2.editing .grid::before, .sb2.ed .grid::before { content: ""; position: absolute; inset: 0; border-radius: 18px; pointer-events: none;
  background-image: radial-gradient(circle, rgba(255,255,255,.35) 1.5px, transparent 2px); background-size: 104px 90px; background-position: -52px -45px; opacity: .8; }
.sb2 .dock { bottom: 8px; touch-action: none; gap: 18px; min-width: 120px; min-height: 78px; justify-content: center; transition: box-shadow .2s; z-index: 2; }
.sb2 .dock .it { position: relative; width: 58px; height: 58px; left: auto !important; top: auto !important; }
.sb2 .dock .it > .tap { gap: 0; } .sb2 .dock .al { display: none; } .sb2 .dock .sq { width: 58px; height: 58px; border-radius: 14px; } .sb2 .dock .it .rm { left: -8px; top: -8px; }
.sb2 .dock.hot { box-shadow: inset 0 0 0 2px #fff, 0 10px 30px -10px rgba(0,0,0,.35); }
.sb2 .pdots { bottom: auto; top: 308px; padding: 2px 6px; z-index: 2; } .sb2 .pdots i { cursor: pointer; transition: width .2s; } .sb2 .pdots i.cur { width: 18px; border-radius: 4px; }
.sb2 .grid .edge { position: absolute; top: 0; bottom: 0; width: 26px; border-radius: 14px; background: rgba(255,255,255,.22); opacity: 0; transition: opacity .2s; }
.sb2 .grid .edge.l { left: -20px; } .sb2 .grid .edge.r { right: -20px; } .sb2 .grid .edge.hot { opacity: 1; }
.sb2.nolabels .it.t-app.s-1x1 .al, .sb2.nolabels .it.t-app.s-2x2 .al { visibility: hidden; }
.sizebar { position: absolute; z-index: 6; left: 50%; bottom: 10px; transform: translate(-50%, 120%); display: flex; align-items: center; gap: 4px; padding: 6px; border-radius: 22px;
  background: rgba(30,30,34,.72); backdrop-filter: blur(30px) saturate(1.6); box-shadow: 0 14px 40px -10px rgba(0,0,0,.6), inset 0 0 0 .5px rgba(255,255,255,.2); transition: transform .3s cubic-bezier(.3,1.3,.5,1); }
.sizebar.show { transform: translate(-50%, 0); }
.sizebar .nm { display: flex; align-items: center; gap: 8px; padding: 0 10px 0 4px; font-weight: 650; font-size: 13.5px; } .sizebar .nm .sq { width: 32px; height: 32px; border-radius: 8px; } .sizebar .nm .sq .badge { display: none !important; }
.sizebar .nm { white-space: nowrap; } .sizebar .nm .wi { width: 32px; height: 32px; border-radius: 9px; background: rgba(255,255,255,.18); display: grid; place-items: center; } .sizebar .nm .wi .emo { width: 22px; height: 22px; }
.sizebar button.sz { height: 36px; padding: 0 12px; border-radius: 15px; display: flex; align-items: center; gap: 7px; font-size: 12.5px; font-weight: 600; color: rgba(255,255,255,.85) !important; }
.sizebar button.sz.cur { background: #fff; color: #111 !important; }
.sizebar .gl { display: grid; gap: 1.5px; } .sizebar .gl i { display: block; width: 6px; height: 6px; border-radius: 1.5px; background: currentColor; opacity: .9; }
.sizebar .x { width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; margin-left: 4px; background: rgba(255,255,255,.14); } .sizebar .x .ms { width: 18px; height: 18px; }
.sheet { position: absolute; inset: 0; z-index: 8; background: rgba(0,0,0,.0); pointer-events: none; transition: background .25s; }
.sheet.show { background: rgba(0,0,0,.35); pointer-events: auto; }
.sh-in { position: absolute; left: 70px; right: 70px; bottom: 0; height: 330px; border-radius: 28px 28px 0 0; background: rgba(28,28,32,.82); backdrop-filter: blur(40px) saturate(1.6);
  box-shadow: inset 0 .5px 0 rgba(255,255,255,.25); transform: translateY(105%); transition: transform .32s cubic-bezier(.3,1.15,.5,1); padding: 14px 22px 18px; display: flex; flex-direction: column; color: #fff; }
.sheet.show .sh-in { transform: none; }
.sh-h { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; } .sh-h b { font-size: 19px; font-weight: 700; letter-spacing: -.01em; } .sh-h .sp { flex: 1; }
.sh-h .x { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: rgba(255,255,255,.14); } .sh-h .x .ms { width: 17px; height: 17px; }
.sh-sc { overflow-y: auto; flex: 1; margin: 0 -6px; padding: 0 6px; scrollbar-width: none; }
.sh-l { font-size: 12px; font-weight: 650; color: rgba(255,255,255,.55); margin: 4px 2px 8px; }
.wgal { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin-bottom: 16px; }
.wg { height: 74px; border-radius: 18px; display: flex; align-items: center; gap: 10px; padding: 0 12px; text-align: left; background: rgba(255,255,255,.1); font-weight: 600; font-size: 13px; }
.wg:hover { background: rgba(255,255,255,.16); } .wg .wi { width: 46px; height: 46px; border-radius: 13px; display: grid; place-items: center; flex: none; } .wg .wi .emo { width: 34px; height: 34px; }
.wg small { display: block; font-weight: 500; color: rgba(255,255,255,.55); font-size: 11.5px; }
.bgal { display: grid; grid-template-columns: repeat(9, 1fr); gap: 14px 6px; }
.bg { display: flex; flex-direction: column; align-items: center; gap: 5px; font-size: 11px; font-weight: 550; } .bg .sq { width: 52px; height: 52px; border-radius: 13px; } .bg .badge { display: none !important; }
.bg:active .sq { transform: scale(.9); }
.own6 { grid-template-columns: repeat(6, 1fr); } .own6 .wg { height: 62px; padding: 0 10px; font-size: 12.5px; line-height: 1.2; } .own6 .wi { width: 40px; height: 40px; border-radius: 12px; } .own6 .wi .emo { width: 28px; height: 28px; }
.own-link { background: #0a84ff; } .own-app { background: #5e5ce6; } .own-path { background: #ff9f0a; } .own-keys { background: #8e8e93; } .own-text { background: #30d158; } .own-script { background: #1c1c1e; }
.sq.own { background: linear-gradient(160deg, var(--g1), var(--g2)); } .sq.own .lt { font-size: 30px; font-weight: 750; color: #fff; text-shadow: 0 2px 6px rgba(0,0,0,.2); }
.it.t-app.s-2x2 .sq.own .lt { font-size: 64px; } .sizebar .sq.own .lt, .bg .sq.own .lt { font-size: 16px; }
.ownf { display: flex; gap: 22px; align-items: flex-start; padding: 6px 4px; }
.ownf .prev .sq { width: 96px; height: 96px; border-radius: 24px; } .ownf .prev .sq.own .lt { font-size: 46px; } .ownf .prev .badge { display: none !important; }
.ownf .flds { flex: 1; display: flex; flex-direction: column; gap: 12px; }
.ownf label { display: flex; flex-direction: column; gap: 5px; font-size: 12px; font-weight: 650; opacity: .9; }
.ownf input { height: 40px; border-radius: 11px; border: 0; padding: 0 12px; font: 500 14px 'Inter Variable', system-ui, sans-serif; color: inherit; background: rgba(255,255,255,.12); outline: none; box-shadow: inset 0 0 0 .5px rgba(255,255,255,.2); }
.ownf input:focus { box-shadow: inset 0 0 0 2px #0a84ff; } .ownf .pill { align-self: flex-start; border: 0; cursor: pointer; } .ownf .pill .ms { width: 18px; height: 18px; }
.wm-in .ownf input { background: #fff; box-shadow: inset 0 0 0 .5px rgba(0,0,0,.15); } .sb2w.dark .wm-in .ownf input { background: #2c2c2e; box-shadow: none; }
.walls { display: grid; grid-template-columns: repeat(8, 1fr); gap: 10px; }
.wp { display: flex; flex-direction: column; gap: 6px; align-items: center; font-size: 11.5px; font-weight: 600; }
.wp .th { width: 100%; aspect-ratio: 2.1; border-radius: 12px; box-shadow: inset 0 0 0 .5px rgba(255,255,255,.3); position: relative; overflow: hidden; }
.wp.cur .th { box-shadow: 0 0 0 2.5px #0a84ff, inset 0 0 0 .5px rgba(255,255,255,.3); }
.wp .th.own { display: grid; place-items: center; background: rgba(255,255,255,.1); } .wp .th.own .ms { width: 22px; height: 22px; }
.wopts { display: flex; gap: 10px; margin-top: 16px; }
.wopt { flex: 1; display: flex; align-items: center; gap: 10px; height: 48px; padding: 0 14px; border-radius: 14px; background: rgba(255,255,255,.1); font-size: 13.5px; font-weight: 550; }
.wopt .sw { margin-left: auto; } .wopt.btn { flex: none; justify-content: center; }
.sb2 .sw:not(.on) { background: rgba(255,255,255,.22); }

/* ---- Windows v2 ---- */
.sb2w .scanvas .mini { width: 651px; height: 303px; }
.sb2w .scanvas .mini > .scr { transform: scale(.74); }
.sb2w .mini .wall { filter: none; transform: none; }
.sb2w .mini .wall::after, .sb2w.dark .mini .wall::after { background: radial-gradient(80% 70% at 50% 0%, transparent, rgba(0,0,0,.25)); }
.sb2w .shd .pill { height: 32px; padding: 0 14px 0 10px; font-size: 13px; } .sb2w .shd .pill .ms { width: 18px; height: 18px; }
.sb2w .pgs button { min-width: 64px; } .sb2w .pgs .np2 { min-width: 30px; padding: 0 8px; display: grid; place-items: center; } .sb2w .pgs .np2 .ms { width: 16px; height: 16px; }
.sinsp .ih .big .sq { width: 58px; height: 58px; } .sinsp .ih .wi { width: 58px; height: 58px; border-radius: 15px; display: grid; place-items: center; background: #fff; box-shadow: 0 0 0 .5px rgba(0,0,0,.08); }
.sinsp .ih .wi .emo { width: 40px; height: 40px; }
.sinsp .nmi { flex: 1; text-align: right; border: 0; background: none; font: inherit; color: #8e8e93; outline: none; min-width: 0; } .sinsp .nmi:focus { color: #0a84ff; }
.szs { display: flex; gap: 6px; padding: 10px 12px !important; flex-wrap: wrap; }
.szs button { flex: 1; min-width: 72px; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 10px 4px 8px; border-radius: 10px; background: rgba(118,118,128,.1); font-size: 12px; font-weight: 600; color: #3a3a3c; }
.szs button.cur { background: #0a84ff; color: #fff; } .szs .gl { display: grid; gap: 2px; } .szs .gl i { display: block; width: 9px; height: 9px; border-radius: 2.5px; background: currentColor; opacity: .85; }
.sinsp .empty { margin: auto; text-align: center; color: #8e8e93; display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 20px; }
.sinsp .empty .ms { width: 34px; height: 34px; color: #c7c7cc; }
.pill.sm { height: 28px; padding: 0 12px; font-size: 12.5px; margin-left: 8px; } .pill.red { color: #ff3b30 !important; }
.sseg.app { margin-left: auto; } .sseg.app button { height: 26px; padding: 0 10px; font-size: 12px; }
.wmodal { position: absolute; inset: 0; z-index: 30; display: grid; place-items: center; background: rgba(0,0,0,0); pointer-events: none; transition: background .2s; }
.wmodal.show { background: rgba(0,0,0,.28); pointer-events: auto; }
.wm-in { width: 760px; max-height: 600px; border-radius: 20px; background: rgba(250,250,252,.92); backdrop-filter: blur(40px) saturate(1.6); box-shadow: 0 40px 100px -20px rgba(0,0,0,.45), inset 0 0 0 .5px rgba(0,0,0,.1);
  padding: 18px 22px 22px; display: flex; flex-direction: column; transform: scale(.96); opacity: 0; transition: .2s; }
.wmodal.show .wm-in { transform: none; opacity: 1; }
.wm-in .sh-h b { font-size: 22px; } .wm-in .sh-h .x { background: rgba(118,118,128,.14); } .wm-in .sh-l { color: #8e8e93; }
.wm-in .wg { background: #fff; box-shadow: 0 0 0 .5px rgba(0,0,0,.08); } .wm-in .wg:hover { background: #f2f2f7; } .wm-in .wg small { color: #8e8e93; }
.wm-in .wopt { background: #fff; box-shadow: 0 0 0 .5px rgba(0,0,0,.08); } .wm-in .wp .th { box-shadow: inset 0 0 0 .5px rgba(0,0,0,.12); } .wm-in .wp.cur .th { box-shadow: 0 0 0 2.5px #0a84ff; }
.wm-in .sh-sc { overflow-y: auto; } .wm-in .bgal { grid-template-columns: repeat(10, 1fr); } .wm-in .wp .th.own { background: #fff; }
.wm-in .sw:not(.on) { background: #e5e5ea; }

/* ---- Windows dark ---- */
.sb2w.dark { color: #f2f2f7; }
.sb2w.dark .wall::after { background: rgba(18,18,22,.66); }
.sb2w.dark .caps i { color: #d1d1d6; }
.sb2w.dark .sside { background: rgba(40,40,46,.55); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.08); }
.sb2w.dark .ssearch { background: rgba(118,118,128,.24); color: #98989f; }
.sb2w.dark .srow:not(.cur):hover { background: rgba(255,255,255,.06); }
.sb2w.dark .sdev { background: rgba(255,255,255,.08); } .sb2w.dark .sdev div span, .sb2w.dark .ih span, .sb2w.dark .scanvas p, .sb2w.dark .gh { color: #98989f; }
.sb2w.dark .ci.em, .sb2w.dark .sinsp .ih .wi { background: #3a3a3c; }
.sb2w.dark .smain { background: rgba(30,30,34,.74); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.08), 0 20px 50px -30px rgba(0,0,0,.6); }
.sb2w.dark .sseg { background: rgba(118,118,128,.24); } .sb2w.dark .sseg button.cur { background: #636366; box-shadow: none; }
.sb2w.dark .sinsp { background: rgba(28,28,32,.8); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.08); }
.sb2w.dark .grp, .sb2w.dark .tile { background: #2c2c2e; box-shadow: none; } .sb2w.dark .gr + .gr { box-shadow: inset 0 .5px 0 rgba(84,84,88,.6); }
.sb2w.dark .gr > .ms { color: #636366; } .sb2w.dark .szs button { background: rgba(118,118,128,.24); color: #e5e5ea; } .sb2w.dark .szs button.cur { background: #0a84ff; color: #fff; }
.sb2w.dark .pill.ghost, .sb2w.dark .rb { background: rgba(118,118,128,.24); color: #409cff !important; } .sb2w.dark .pill.red { color: #ff453a !important; }
.sb2w.dark .alert { background: #3a2f17; box-shadow: inset 0 0 0 1px #6b5222; } .sb2w.dark .alert span { color: #c7c7cc; }
.sb2w.dark .sw:not(.on) { background: #39393d; }
.sb2w.dark .wm-in { background: rgba(36,36,40,.92); box-shadow: 0 40px 100px -20px rgba(0,0,0,.7), inset 0 0 0 .5px rgba(255,255,255,.1); }
.sb2w.dark .wm-in .wg, .sb2w.dark .wm-in .wopt, .sb2w.dark .wm-in .wp .th.own { background: #2c2c2e; box-shadow: none; } .sb2w.dark .wm-in .wg:hover { background: #3a3a3c; }
.sb2w.dark .scanvas .mini { box-shadow: 0 0 0 7px #000, 0 0 0 8px #48484a, 0 30px 60px -20px rgba(0,0,0,.7); }
"""
