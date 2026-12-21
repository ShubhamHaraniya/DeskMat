"""Concept C: Glyph. After Nothing OS: black, white, one red; dot-matrix type; round keys that light up."""
from assets import brand, ms

NAME = "Glyph"
REF = "Nothing OS"


def rb(label, icon, toggle=None, on_label=None, press=None, cls="", is_brand=False):
    ic = brand(icon) if is_brand else ms(icon, True)
    act = f'data-toggle="{toggle}"' if toggle else f'data-press="{press or label + " ran on Studio PC"}"'
    lab = f'<span class="gl" data-on="{on_label}" data-off="{label}">{label}</span>' if on_label else f'<span class="gl">{label}</span>'
    return (f'<button class="gb {cls}" {act} data-select data-name="{label}" data-kind="{icon}"><span class="ico">{ic}</span>'
            f'<i class="ring"></i></button>{lab}')


def keys():
    items = [rb("discord", "discord", "Discord muted|Discord unmuted", "muted", cls="red", is_brand=True),
             rb("obs", "obsstudio", "You are live|Stream ended", "live", cls="red", is_brand=True),
             rb("mic", "mic", "Microphone muted|Microphone on", "muted", cls="red"),
             rb("twitch", "twitch", press="Marker added", is_brand=True),
             rb("shot", "photo_camera", press="Screenshot saved"),
             rb("light", "lightbulb", "Key light on|Key light off", "on", cls="white"),
             rb("steam", "steam", press="Opened Steam", is_brand=True),
             rb("lock", "lock", press="Studio PC locked")]
    return '<div class="gkeys">' + "".join(f'<div class="gk">{k}</div>' for k in items) + "</div>"


def phone(full=False):
    return f'''<div class="scr glyph gp" style="width:880px;height:410px">
  <div class="gtop"><b class="dot" data-clock>21:42</b><span class="gpages"><i class="cur"></i><i></i><i></i></span><span class="gpc">studio pc <i></i> usb</span></div>
  <div class="gmain">
    <div class="disc" data-np><button class="vinyl" data-play><span class="art a-cover1" data-np-art></span><span class="dots"></span>
        <svg class="arc" viewBox="0 0 100 100"><circle cx="50" cy="50" r="48"/></svg><span class="hub">{ms("pause", True, "pa")}{ms("play_arrow", True, "pl")}</span></button>
      <div class="dmeta"><b class="dot" data-np-title>Midnight Glow</b><span data-np-artist>Saanvi &amp; the Satellites</span></div>
      <div class="dctl"><button data-next="-1">{ms("skip_previous", True)}</button><button data-next="1">{ms("skip_next", True)}</button></div></div>
    {keys()}
    <div class="gside">
      <div class="gvol" data-slider="v" style="--v:62"><div class="track" data-track><i></i></div><b class="dot" data-val>62%</b><span>volume</span></div>
      <div class="gcol">
        <div class="gcard cpu" data-cpu data-v="23" style="--v:23"><b class="dot"><span data-cpu-text>23</span>%</b><span>cpu</span><div class="bars">{"<i></i>" * 12}</div></div>
        <button class="gcard tm" data-timer="1500"><b class="dot" data-time>25:00</b><span>focus</span></button></div>
    </div>
  </div>
</div>'''


def windows(pane="deck"):
    nav = [("deck", "Deck"), ("phones", "Phones"), ("store", "Plugins"), ("history", "History"), ("settings", "Settings")]
    navh = "".join(f'<button class="gn{" cur" if k == "deck" else ""}" data-tab="{k}" data-tabgroup="w"><i></i>{n}{"<em>1</em>" if k == "phones" else ""}</button>' for k, n in nav)
    return f'''<div class="scr glyph gw" style="width:1280px;height:800px" data-tabroot>
  <div class="gwt"><b class="dot">deskmat</b><span class="sp"></span><span class="gpc">pixel 7 <i></i> connected</span>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="gwb"><nav class="gnav">{navh}<div class="gprof"><span>profile</span><b class="dot">streaming</b><small>follows obs</small></div></nav>
    <section class="pane show" data-pane="deck" data-panegroup="w"><div class="gcanvas">
      <div class="ghd"><b class="dot">main</b><span class="pg">01 / 03</span><span class="sp"></span><button class="gbtn">{ms("add")}page</button><button class="gbtn w">save</button></div>
      <div class="gmini" data-edit>{phone()}</div>
      <div class="ginsp">
        <div class="gic"><span class="pre"><span class="gb on red"><span class="ico">{brand("discord")}</span></span></span>
          <div><b class="dot" data-sel-name>discord</b><span>toggle · lights red while muted</span></div></div>
        <div class="gfields">
          <label><span>tap</span><b>mute</b></label><label><span>hold</span><b>deafen</b></label><label><span>double tap</span><b>none</b></label>
          <label><span>light when on</span><b class="red">red</b></label><label><span>ask first</span><b>off</b></label></div>
        <button class="gbtn w" data-press="Discord muted on Studio PC">try it</button></div>
    </div></section>
  </div>
</div>'''


CSS = r"""
.glyph { --red: #ff2d2d; font-family: 'Space Grotesk Variable', 'Segoe UI Variable', system-ui, sans-serif; font-size: 13px; color: #f2f2f2; background: #000; }
.glyph .dot { font-family: 'Doto Variable', monospace; font-weight: 800; letter-spacing: .02em; }
:where(.glyph) button { font: inherit; color: inherit; border: 0; padding: 0; background: none; cursor: pointer; }
.glyph .ms { width: 1.2em; height: 1.2em; fill: currentColor; flex: none; } .glyph .bl { fill: currentColor; flex: none; }
.gp { padding: 14px 26px; display: flex; flex-direction: column; gap: 12px; }
.gtop { display: flex; align-items: center; gap: 14px; height: 24px; }
.gtop .dot { font-size: 22px; }
.gpages { display: flex; gap: 6px; margin: 0 auto; } .gpages i { width: 6px; height: 6px; border-radius: 50%; background: #3a3a3a; } .gpages i.cur { background: #fff; }
.gpc { display: flex; align-items: center; gap: 8px; color: #8c8c8c; font-size: 12px; } .gpc i { width: 6px; height: 6px; border-radius: 50%; background: #fff; }
.gmain { flex: 1; display: grid; grid-template-columns: 250px 1fr 210px; gap: 24px; align-items: center; }
.disc { display: flex; flex-direction: column; align-items: center; gap: 10px; }
.vinyl { position: relative; width: 236px; height: 236px; border-radius: 50%; overflow: hidden; display: block; }
.vinyl .art { position: absolute; inset: 0; filter: grayscale(1) contrast(1.4) brightness(.9); border-radius: 50%; animation: spin 18s linear infinite; }
.disc.paused .vinyl .art { animation-play-state: paused; }
@keyframes spin { to { transform: rotate(360deg); } }
.vinyl .dots { position: absolute; inset: 0; border-radius: 50%; background: radial-gradient(circle, transparent 38%, #000 40%) 0 0 / 7px 7px; opacity: .85; }
.vinyl .arc { position: absolute; inset: 0; transform: rotate(-90deg); } .vinyl .arc circle { fill: none; stroke: #fff; stroke-width: 1.4; stroke-dasharray: 120 400; stroke-linecap: round; }
.vinyl .hub { position: absolute; left: 50%; top: 50%; width: 64px; height: 64px; transform: translate(-50%, -50%); border-radius: 50%; background: #fff; color: #000; display: grid; place-items: center; box-shadow: 0 0 0 8px #000; }
.vinyl .hub .ms { width: 30px; height: 30px; } .disc .pl { display: none; } .disc.paused .pl { display: block; } .disc.paused .pa { display: none; }
.dmeta { text-align: center; } .dmeta b { display: block; font-size: 19px; } .dmeta span { color: #8c8c8c; font-size: 12px; }
.dctl { display: none; }
.gkeys { display: grid; grid-template-columns: repeat(4, 1fr); row-gap: 14px; justify-items: center; }
.gk { display: flex; flex-direction: column; align-items: center; gap: 7px; }
.gb { position: relative; width: 78px; height: 78px; border-radius: 50%; background: #141414; box-shadow: inset 0 0 0 1px #262626; display: grid; place-items: center; transition: transform .12s, background .2s; }
.gb .ico .bl, .gb .ico .ms { width: 30px; height: 30px; } .gb.down { transform: scale(.92); }
.gb.red.on { background: var(--red); box-shadow: 0 0 0 1px var(--red), 0 0 26px rgba(255,45,45,.55); }
.gb.white.on { background: #fff; color: #000; box-shadow: 0 0 30px rgba(255,255,255,.45); }
.gb .ring { position: absolute; inset: -2px; border-radius: 50%; box-shadow: 0 0 0 2px #fff; opacity: 0; pointer-events: none; }
.gb.glow .ring { animation: glyph .7s ease-out; } @keyframes glyph { 0% { opacity: .9; transform: scale(1); } 100% { opacity: 0; transform: scale(1.35); } }
.gl { font-family: 'Doto Variable', monospace; font-weight: 800; font-size: 13px; color: #bdbdbd; }
.gside { display: flex; gap: 12px; height: 100%; padding: 8px 0; }
.gvol { --v: 50; position: relative; width: 74px; border-radius: 37px; background: #141414; box-shadow: inset 0 0 0 1px #262626; display: flex; flex-direction: column; align-items: center; justify-content: flex-start; padding: 16px 0 14px; gap: 2px; cursor: ns-resize; touch-action: none; overflow: hidden; }
.gvol .track { position: absolute; inset: 0; }
.gvol .track i { position: absolute; left: 0; right: 0; bottom: 0; height: calc(var(--v) * 1%); background: radial-gradient(circle, #fff 45%, transparent 50%) 0 0 / 6px 6px, #3a3a3a; }
.gvol b { position: relative; font-size: 18px; color: #fff; text-shadow: 0 0 6px #000, 0 0 2px #000; } .gvol span { position: relative; font-size: 11px; color: #bdbdbd; text-shadow: 0 0 4px #000; }
.gcol { flex: 1; display: flex; flex-direction: column; gap: 12px; }
.gcard { flex: 1; border-radius: 26px; background: #141414; box-shadow: inset 0 0 0 1px #262626; padding: 14px 16px; display: flex; flex-direction: column; justify-content: flex-end; text-align: left; }
.gcard b { font-size: 32px; line-height: 1; } .gcard > span { color: #8c8c8c; font-size: 11.5px; margin-top: 4px; }
.gcard .bars { display: flex; gap: 3px; margin-top: 10px; } .gcard .bars i { flex: 1; height: 6px; border-radius: 3px; background: #2e2e2e; }
.gcard.cpu .bars i:nth-child(-n+3) { background: #fff; }
.gcard.tm.on { background: #fff; color: #000; } .gcard.tm.on span { color: #555; }

/* ---- Windows ---- */
.gw { display: flex; flex-direction: column; background: #000 radial-gradient(circle, #1d1d1d 1px, transparent 1.5px) 0 0 / 18px 18px; }
.gwt { height: 46px; display: flex; align-items: center; gap: 12px; padding-left: 22px; } .gwt .dot { font-size: 20px; } .gwt .sp { flex: 1; }
.gw .caps { display: flex; height: 100%; margin-left: 10px; } .gw .caps i { width: 46px; display: grid; place-items: center; color: #8c8c8c; } .gw .caps .ms { width: 16px; height: 16px; } .gw .caps i.x:hover { background: var(--red); color: #fff; }
.gwb { flex: 1; display: flex; gap: 18px; padding: 8px 22px 22px; min-height: 0; }
.gnav { width: 180px; display: flex; flex-direction: column; gap: 4px; padding-top: 10px; }
.gn { display: flex; align-items: center; gap: 12px; height: 40px; font-size: 15px; color: #8c8c8c; text-align: left; }
.gn i { width: 7px; height: 7px; border-radius: 50%; background: transparent; box-shadow: inset 0 0 0 1px #4a4a4a; } .gn.cur { color: #fff; } .gn.cur i { background: #fff; box-shadow: none; }
.gn em { margin-left: auto; font-style: normal; font-family: 'Doto Variable'; font-weight: 800; color: var(--red); font-size: 15px; }
.gprof { margin-top: auto; padding: 16px; border-radius: 22px; background: #111; box-shadow: inset 0 0 0 1px #222; display: flex; flex-direction: column; gap: 2px; }
.gprof span, .gprof small { color: #8c8c8c; font-size: 11.5px; } .gprof b { font-size: 20px; }
.gw .pane { display: none; flex: 1; min-width: 0; } .gw .pane.show { display: flex; }
.gcanvas { flex: 1; display: grid; grid-template-columns: 1fr 300px; grid-template-rows: auto 1fr; gap: 18px; }
.ghd { grid-column: 1 / -1; display: flex; align-items: center; gap: 14px; } .ghd .dot { font-size: 34px; } .ghd .pg { color: #8c8c8c; font-family: 'Doto Variable'; font-weight: 800; font-size: 15px; } .ghd .sp { flex: 1; }
.gbtn { height: 38px; padding: 0 18px; border-radius: 19px; box-shadow: inset 0 0 0 1px #3a3a3a; font-size: 13.5px; display: inline-flex; align-items: center; gap: 6px; color: #f2f2f2; }
.gbtn.w { background: #fff; color: #000; box-shadow: none; font-weight: 600; }
.gmini { position: relative; border-radius: 30px; overflow: hidden; box-shadow: 0 0 0 1px #262626; align-self: center; justify-self: center; width: 704px; height: 328px; }
.gmini > .scr { position: absolute; transform: scale(.8); transform-origin: top left; }
.gmini .gb.sel { box-shadow: 0 0 0 2px #fff, 0 0 0 5px #000, 0 0 0 6px #fff; }
.ginsp { border-radius: 30px; background: #0c0c0c; box-shadow: inset 0 0 0 1px #222; padding: 20px; display: flex; flex-direction: column; gap: 18px; }
.gic { display: flex; align-items: center; gap: 14px; } .gic .pre .gb { width: 64px; height: 64px; } .gic b { display: block; font-size: 22px; } .gic span { color: #8c8c8c; font-size: 12px; }
.gfields { display: flex; flex-direction: column; } .gfields label { display: flex; justify-content: space-between; padding: 13px 0; box-shadow: inset 0 -1px 0 #1f1f1f; font-size: 13.5px; }
.gfields span { color: #8c8c8c; } .gfields b { font-weight: 500; } .gfields b.red { color: var(--red); }
.ginsp .gbtn { margin-top: auto; justify-content: center; }
"""
