"""Concept E: Prism. Light and airy: floating cards, gradient orbs with depth, colour that glows."""
from assets import brand, ms

NAME = "Prism"
REF = "Colour gradient icons"

G = {"coral": ("#ff8a65", "#ff3d77"), "indigo": ("#8b7bff", "#4f46e5"), "fire": ("#ffb347", "#ff4e2a"), "sun": ("#ffe259", "#ffa751"),
     "mint": ("#5ef2c2", "#0fb5a5"), "sky": ("#7dd3fc", "#3b82f6"), "grape": ("#d18bff", "#8b3dff"), "berry": ("#ff9ad5", "#e0368a")}


def orb(g, icon, is_brand=False, size=""):
    a, b = G[g]
    ic = brand(icon) if is_brand else ms(icon, True)
    return f'<span class="orb {size}" style="--a:{a};--c:{b}">{ic}</span>'


def card(label, g, icon, sub="", toggle=None, on_sub=None, press=None, is_brand=False, cls=""):
    act = f'data-toggle="{toggle}"' if toggle else f'data-press="{press or label + " ran on Studio PC"}"'
    s = f'<span class="cs" data-on="{on_sub}" data-off="{sub}">{sub}</span>' if on_sub else f'<span class="cs">{sub}</span>'
    return (f'<button class="pc {cls}" {act} data-select data-name="{label}" data-kind="{icon}" style="--a:{G[g][0]};--c:{G[g][1]}">'
            f'<span class="ico">{orb(g, icon, is_brand)}</span><b>{label}</b>{s}</button>')


def phone(full=False):
    return f'''<div class="scr prism pp" style="width:880px;height:410px">
  <div class="ptop"><span class="pcn"><i></i>Studio PC</span><div class="ptabs"><button class="cur">Main</button><button>Stream</button><button>Apps</button></div><b data-clock>21:42</b></div>
  <div class="pgrid">
    <div class="pc hero" data-np><span class="glow art a-cover1" data-np-art></span><span class="cov art a-cover1" data-np-art></span>
      <div class="hm"><span class="src">{brand("spotify")}Spotify</span><b data-np-title>Midnight Glow</b><span data-np-artist>Saanvi &amp; the Satellites</span>
        <div class="pbar"><i></i></div>
        <div class="hc"><button data-next="-1">{ms("skip_previous", True)}</button><button class="big" data-play>{ms("pause", True, "pa")}{ms("play_arrow", True, "pl")}</button><button data-next="1">{ms("skip_next", True)}</button></div></div></div>
    {card("Mic", "coral", "mic", "Listening", "Microphone muted|Microphone on", "Muted", cls="m")}
    {card("Discord", "indigo", "discord", "In voice", "Discord muted|Discord unmuted", "Muted", is_brand=True, cls="m")}
    {card("Go live", "fire", "radio_button_checked", "Offline", "You are live|Stream ended", "Live 00:42", cls="live")}
    {card("Key light", "sun", "lightbulb", "Off", "Key light on|Key light off", "On · 70 %", cls="light")}
    <div class="pc wide vol" data-slider="h" style="--v:62">{orb("grape", "volume_up")}<div class="vt"><b>Volume</b><span data-val>62%</span></div>
      <div class="vtrack" data-track><i></i></div></div>
    <div class="pc stat" data-cpu data-v="23" style="--v:23">{orb("mint", "speed")}<b><span data-cpu-text>23</span><small>%</small></b><span class="cs">CPU</span>
      <svg viewBox="0 0 100 30" preserveAspectRatio="none"><defs><linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="#5ef2c2"/><stop offset="1" stop-color="#3b82f6"/></linearGradient></defs>
        <path d="M0 22 L12 18 L22 24 L34 12 L46 16 L58 8 L70 14 L82 6 L100 10" fill="none" stroke="url(#sg)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
    <button class="pc tm" data-timer="1500" style="--a:#7dd3fc;--c:#3b82f6">{orb("sky", "timer")}<b data-time>25:00</b><span class="cs">Focus</span></button>
  </div>
</div>'''


def windows(pane="deck"):
    nav = [("deck", "Deck"), ("phones", "Phones"), ("store", "Plugins"), ("history", "History"), ("settings", "Settings")]
    navh = "".join(f'<button class="{"cur" if k == "deck" else ""}" data-tab="{k}" data-tabgroup="w">{n}{"<em>1</em>" if k == "phones" else ""}</button>' for k, n in nav)
    sw = "".join(f'<button class="swc{" cur" if k == "indigo" else ""}" style="--a:{a};--c:{c}"></button>' for k, (a, c) in G.items())
    icons = "".join(f'<button class="ip">{ms(i, True)}</button>' for i in ["mic", "headphones", "volume_up", "videocam", "lightbulb", "timer", "lock", "bolt", "favorite", "photo_camera", "sports_esports", "rocket_launch"])
    return f'''<div class="scr prism pw" style="width:1280px;height:800px" data-tabroot>
  <div class="pwt"><span class="logo"><i></i><i></i><i></i><i class="a"></i><i></i><i></i></span><b>DeskMat</b>
    <nav class="pnav">{navh}</nav><span class="pcn"><i></i>Pixel 7</span>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="pwb">
    <aside class="fl pages"><p>Pages</p>
      <button class="pg cur"><span class="th t1"></span><b>Main</b><span>9 buttons</span></button>
      <button class="pg"><span class="th t2"></span><b>Stream</b><span>12 buttons</span></button>
      <button class="pg"><span class="th t3"></span><b>Apps</b><span>8 buttons</span></button>
      <button class="addp">{ms("add")}New page</button>
      <div class="prof"><span>Profile</span><b>{brand("obsstudio")}Streaming</b><small>Switches with OBS</small></div></aside>
    <section class="pane show" data-pane="deck" data-panegroup="w"><div class="pmini" data-edit>{phone()}</div><p class="ptip">Click a card to change it. Drag cards to rearrange.</p></section>
    <aside class="fl pinsp"><div class="ihd">{orb("indigo", "discord", True, "xl")}<div><b data-sel-name>Discord</b><span>Toggle, two looks</span></div></div>
      <p>Colour</p><div class="sws">{sw}</div>
      <p>Icon</p><div class="ips">{icons}</div>
      <p>When tapped</p><div class="chips"><button class="cur">{brand("discord")}Mute</button><button>Deafen</button><button>Push to talk</button></div>
      <button class="go" data-press="Discord muted on Studio PC">{ms("play_arrow", True)}Try it</button></aside>
  </div>
</div>'''


CSS = r"""
.prism { font-family: 'Outfit Variable', 'Segoe UI Variable', system-ui, sans-serif; font-size: 13px; color: #1d1a33;
  background: radial-gradient(40% 60% at 8% 10%, #ffd9cc, transparent 70%), radial-gradient(40% 60% at 95% 15%, #d9d4ff, transparent 70%),
    radial-gradient(50% 60% at 70% 100%, #c9f1ff, transparent 70%), radial-gradient(40% 50% at 20% 100%, #ffe7b8, transparent 70%), #f6f4fb; }
:where(.prism) button { font: inherit; color: inherit; border: 0; padding: 0; background: none; cursor: pointer; }
.prism .ms { width: 1.2em; height: 1.2em; fill: currentColor; flex: none; } .prism .bl { fill: currentColor; flex: none; }
.orb { position: relative; width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; color: #fff; flex: none;
  background: radial-gradient(circle at 32% 26%, rgba(255,255,255,.55), transparent 42%), linear-gradient(145deg, var(--a), var(--c));
  box-shadow: 0 10px 20px -8px var(--c), inset 0 -4px 8px rgba(0,0,0,.12), inset 0 2px 2px rgba(255,255,255,.4); }
.orb .ms, .orb .bl { width: 24px; height: 24px; filter: drop-shadow(0 2px 3px rgba(0,0,0,.2)); }
.orb.xl { width: 64px; height: 64px; } .orb.xl .bl, .orb.xl .ms { width: 32px; height: 32px; }
.pp { padding: 12px 20px 18px; display: flex; flex-direction: column; gap: 10px; }
.ptop { display: flex; align-items: center; gap: 12px; height: 34px; }
.pcn { display: flex; align-items: center; gap: 7px; font-weight: 600; } .pcn i { width: 8px; height: 8px; border-radius: 50%; background: linear-gradient(145deg, #5ef2c2, #0fb5a5); box-shadow: 0 0 8px #0fb5a5; }
.ptabs { margin: 0 auto; display: flex; padding: 4px; border-radius: 999px; background: rgba(255,255,255,.6); box-shadow: 0 4px 14px -6px rgba(80,60,140,.25); }
.ptabs button { height: 28px; padding: 0 16px; border-radius: 999px; font-weight: 600; color: #6b6585; } .ptabs button.cur { color: #fff; background: linear-gradient(135deg, #8b7bff, #e0368a); box-shadow: 0 6px 14px -6px #8b3dff; }
.ptop b { font-weight: 600; color: #6b6585; }
.pgrid { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.1fr 1.1fr 1fr 1fr; grid-template-rows: repeat(3, minmax(0, 1fr)); gap: 12px; }
.pgrid > .m:nth-of-type(2) { grid-area: 1 / 3; } .pgrid > .m:nth-of-type(3) { grid-area: 1 / 4; } .pgrid > .live { grid-area: 2 / 3; } .pgrid > .light { grid-area: 2 / 4; }
.pgrid > .wide { grid-area: 3 / 1 / 4 / 3; } .pgrid > .stat { grid-area: 3 / 3; } .pgrid > .tm { grid-area: 3 / 4; }
.pp .orb { width: 40px; height: 40px; } .pp .orb .ms, .pp .orb .bl { width: 21px; height: 21px; } .pp .pc { padding: 12px 14px; border-radius: 22px; }
.pc { position: relative; border-radius: 24px; background: rgba(255,255,255,.72); backdrop-filter: blur(20px); -webkit-backdrop-filter: blur(20px);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.9), 0 14px 30px -18px rgba(70,50,140,.35); display: flex; flex-direction: column; align-items: flex-start; justify-content: space-between; padding: 14px; text-align: left; transition: transform .15s, box-shadow .2s; }
.pc.down { transform: scale(.96); }
.pc b { font-size: 15px; font-weight: 600; } .pc .cs { font-size: 12px; color: #7b7596; margin-top: -2px; }
.pc.m, .pc.live, .pc.light { justify-content: space-between; }
.pc.on { background: linear-gradient(145deg, var(--a), var(--c)); color: #fff; box-shadow: 0 18px 30px -14px var(--c); }
.pc.on .cs { color: rgba(255,255,255,.85); } .pc.on .orb { background: rgba(255,255,255,.25); box-shadow: inset 0 0 0 1px rgba(255,255,255,.4); }
.hero { grid-column: 1 / span 2; grid-row: 1 / span 2; flex-direction: row; align-items: center; gap: 18px; padding: 18px; overflow: hidden; }
.hero .glow { position: absolute; left: 10px; top: 30px; width: 180px; height: 180px; filter: blur(40px) saturate(1.6); opacity: .55; border-radius: 50%; }
.hero .cov { position: relative; width: 168px; height: 168px; border-radius: 22px; flex: none; box-shadow: 0 18px 30px -14px rgba(60,20,90,.6); }
.hm { position: relative; flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.hm .src { display: flex; gap: 6px; align-items: center; font-size: 12px; font-weight: 600; color: #1db954; margin-bottom: 4px; } .hm .src .bl { width: 15px; height: 15px; }
.hm b { font-size: 21px; font-weight: 650; letter-spacing: -.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .hm > span:not(.src) { color: #7b7596; }
.pbar { height: 6px; border-radius: 3px; background: #ebe8f5; margin: 14px 0 10px; } .pbar i { display: block; width: 40%; height: 100%; border-radius: 3px; background: linear-gradient(90deg, #ff8a65, #e0368a); animation: pprog 40s linear infinite; }
.hero.paused .pbar i { animation-play-state: paused; } @keyframes pprog { to { width: 100%; } }
.hc { display: flex; align-items: center; gap: 16px; } .hc button { color: #3b3555; } .hc .ms { width: 26px; height: 26px; }
.hc .big { width: 50px; height: 50px; border-radius: 50%; display: grid; place-items: center; color: #fff; background: radial-gradient(circle at 32% 26%, rgba(255,255,255,.5), transparent 42%), linear-gradient(145deg, #ff8a65, #e0368a); box-shadow: 0 12px 22px -8px #e0368a; }
.hero .pl { display: none; } .hero.paused .pl { display: block; } .hero.paused .pa { display: none; }
.wide { grid-column: 1 / span 2; flex-direction: row; align-items: center; gap: 14px; cursor: ew-resize; touch-action: none; --v: 50; }
.vt { display: flex; flex-direction: column; min-width: 70px; } .vt span { font-size: 22px; font-weight: 650; font-variant-numeric: tabular-nums; }
.vtrack { flex: 1; height: 14px; border-radius: 7px; background: #ebe8f5; position: relative; overflow: hidden; } .vtrack i { position: absolute; left: 0; top: 0; bottom: 0; width: calc(var(--v) * 1%); border-radius: 7px; background: linear-gradient(90deg, #d18bff, #8b3dff); box-shadow: 0 0 12px #8b3dff; }
.stat b { font-size: 26px; font-weight: 650; } .stat b small { font-size: 14px; color: #7b7596; } .stat svg { position: absolute; left: 14px; right: 14px; bottom: 14px; width: calc(100% - 28px); height: 30px; opacity: .9; }
.stat .orb { position: absolute; right: 14px; top: 14px; width: 36px; height: 36px; } .stat .orb .ms { width: 20px; height: 20px; }
.stat { justify-content: flex-start; gap: 2px; }
.tm b { font-size: 24px; font-variant-numeric: tabular-nums; }

/* ---- Windows ---- */
.pw { display: flex; flex-direction: column; }
.pwt { height: 64px; display: flex; align-items: center; gap: 10px; padding-left: 22px; }
.pwt .logo { display: grid; grid-template-columns: repeat(3, 5px); gap: 2px; padding: 5px; border-radius: 7px; background: #0f766e; } .pwt .logo i { width: 5px; height: 4px; border-radius: 1px; background: #fff; } .pwt .logo i.a { background: #fbbf24; }
.pwt > b { font-size: 15px; font-weight: 650; }
.pnav { margin: 0 auto; display: flex; gap: 2px; padding: 5px; border-radius: 999px; background: rgba(255,255,255,.7); box-shadow: 0 10px 30px -14px rgba(70,50,140,.35), inset 0 0 0 1px #fff; }
.pnav button { position: relative; height: 34px; padding: 0 18px; border-radius: 999px; font-weight: 600; font-size: 13.5px; color: #6b6585; }
.pnav button.cur { color: #fff; background: linear-gradient(135deg, #8b7bff, #e0368a); box-shadow: 0 8px 16px -8px #8b3dff; }
.pnav em { position: absolute; top: 2px; right: 6px; font-style: normal; font-size: 9.5px; font-weight: 700; width: 15px; height: 15px; border-radius: 50%; display: grid; place-items: center; color: #fff; background: #ff3d77; }
.pw .caps { display: flex; height: 100%; } .pw .caps i { width: 46px; display: grid; place-items: center; color: #6b6585; } .pw .caps .ms { width: 16px; height: 16px; } .pw .caps i.x:hover { background: #c42b1c; color: #fff; }
.pwb { flex: 1; display: flex; gap: 18px; padding: 6px 22px 22px; min-height: 0; }
.fl { border-radius: 28px; background: rgba(255,255,255,.72); backdrop-filter: blur(20px); box-shadow: inset 0 0 0 1px #fff, 0 20px 40px -24px rgba(70,50,140,.4); padding: 18px; display: flex; flex-direction: column; gap: 8px; }
.fl > p { margin: 6px 4px 2px; font-size: 12px; font-weight: 600; color: #7b7596; }
.pages { width: 220px; flex: none; }
.pg { display: grid; grid-template-columns: 58px 1fr; grid-template-rows: auto auto; column-gap: 12px; align-items: center; padding: 8px; border-radius: 18px; text-align: left; }
.pg.cur { background: #fff; box-shadow: 0 8px 20px -12px rgba(70,50,140,.4); } .pg b { font-size: 14px; font-weight: 600; } .pg > span:last-child { font-size: 12px; color: #7b7596; }
.th { grid-row: span 2; width: 58px; height: 38px; border-radius: 10px; } .t1 { background: linear-gradient(135deg, #ff8a65, #8b3dff); } .t2 { background: linear-gradient(135deg, #ffb347, #ff3d77); } .t3 { background: linear-gradient(135deg, #5ef2c2, #3b82f6); }
.addp { display: flex; align-items: center; gap: 8px; height: 40px; padding: 0 12px; border-radius: 14px; color: #8b3dff; font-weight: 600; box-shadow: inset 0 0 0 1.5px #e4dcff; }
.prof { margin-top: auto; padding: 14px; border-radius: 18px; background: linear-gradient(135deg, #f3efff, #ffeef6); } .prof span, .prof small { display: block; font-size: 11.5px; color: #7b7596; } .prof b { display: flex; gap: 7px; align-items: center; font-size: 15px; font-weight: 600; margin: 2px 0; } .prof .bl { width: 16px; height: 16px; }
.pw .pane { display: none; flex: 1; min-width: 0; flex-direction: column; align-items: center; justify-content: center; gap: 14px; } .pw .pane.show { display: flex; }
.pmini { width: 704px; height: 328px; position: relative; border-radius: 34px; overflow: hidden; box-shadow: 0 0 0 8px #fff, 0 30px 60px -30px rgba(70,50,140,.6); }
.pmini > .scr { position: absolute; transform: scale(.8); transform-origin: top left; } .pmini .pc.sel { outline: 3px solid #8b3dff; outline-offset: 2px; }
.ptip { color: #7b7596; font-size: 12.5px; }
.pinsp { width: 300px; flex: none; }
.ihd { display: flex; gap: 14px; align-items: center; margin-bottom: 6px; } .ihd b { display: block; font-size: 20px; font-weight: 650; } .ihd span { color: #7b7596; font-size: 12.5px; }
.sws { display: grid; grid-template-columns: repeat(8, 1fr); gap: 6px; } .swc { aspect-ratio: 1; border-radius: 50%; background: linear-gradient(145deg, var(--a), var(--c)); box-shadow: 0 6px 12px -6px var(--c); }
.swc.cur { box-shadow: 0 0 0 2px #fff, 0 0 0 4px #8b3dff; }
.ips { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; } .ip { aspect-ratio: 1; border-radius: 12px; background: #f3f1fa; display: grid; place-items: center; color: #4f46e5; } .ip:hover { background: #ebe6ff; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; } .chips button { height: 32px; padding: 0 12px; border-radius: 16px; background: #f3f1fa; display: flex; align-items: center; gap: 6px; font-weight: 600; color: #4b4566; }
.chips button.cur { background: linear-gradient(135deg, #8b7bff, #4f46e5); color: #fff; } .chips .bl { width: 15px; height: 15px; }
.go { margin-top: auto; height: 46px; border-radius: 23px; color: #fff !important; font-weight: 650; font-size: 14.5px; display: flex; align-items: center; justify-content: center; gap: 6px; background: linear-gradient(135deg, #8b7bff, #e0368a); box-shadow: 0 14px 24px -12px #8b3dff; }
"""
