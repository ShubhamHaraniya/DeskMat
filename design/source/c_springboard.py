"""Concept B: Springboard. After iOS and macOS: glossy app icons, widgets, a dock, grouped settings."""
from assets import brand, emo, hexof, ms

NAME = "Springboard"
REF = "Apple iOS and macOS"


def app(label, slug=None, e=None, toggle=None, on_label=None, press=None, cls="", size=""):
    inner = brand(slug) if slug else emo(e)
    style = f'style="--b:{hexof(slug)}"' if slug else ""
    kind = "br" if slug else "em"
    act = f'data-toggle="{toggle}"' if toggle else f'data-press="{press or label + " ran on Studio PC"}"'
    lab = f'<span class="al" data-on="{on_label}" data-off="{label}">{label}</span>' if on_label else f'<span class="al">{label}</span>'
    return (f'<button class="sapp {cls}" {act} data-select data-name="{label}" data-kind="{slug.title() if slug else "DeskMat"}">'
            f'<span class="ico sq {kind} {size}" {style}>{inner}<b class="badge">{ms("mic_off", True)}</b></span>{lab}</button>')


def np_widget():
    return f'''<div class="w np" data-np>
  <span class="blur art a-cover1" data-np-art></span>
  <div class="np-in"><span class="cov art a-cover1" data-np-art></span>
    <div class="meta"><span class="src">{brand("spotify")}Spotify</span><b data-np-title>Midnight Glow</b><span data-np-artist>Saanvi &amp; the Satellites</span></div></div>
  <div class="bar"><i></i></div>
  <div class="ctl"><button data-next="-1">{ms("skip_previous", True)}</button><button class="pp" data-play>{ms("pause", True, "pa")}{ms("play_arrow", True, "pl")}</button>
    <button data-next="1">{ms("skip_next", True)}</button><button data-press="Liked on Spotify">{ms("favorite")}</button></div>
</div>'''


def rings():
    def ring(r, c, v, cls=""):
        L = 2 * 3.14159 * r
        return (f'<circle cx="50" cy="50" r="{r}" stroke="{c}" opacity=".22"/>'
                f'<circle class="{cls}" cx="50" cy="50" r="{r}" stroke="{c}" stroke-dasharray="{L}" style="--L:{L}" stroke-dashoffset="calc({L} - {L} * var(--v) / 100)"/>')
    return f'''<div class="w sys" data-cpu data-v="23" style="--v:23">
  <svg viewBox="0 0 100 100">{ring(42, "#ff375f", 23, "cpu")}<g style="--v:61">{ring(31, "#a3f700", 61)}</g><g style="--v:48">{ring(20, "#30d8ff", 48)}</g></svg>
  <div class="leg"><span><i style="background:#ff375f"></i>CPU <b data-cpu-text>23</b>%</span><span><i style="background:#a3f700"></i>GPU <b>61</b>°</span><span><i style="background:#30d8ff"></i>RAM <b>48</b>%</span></div>
</div>'''


def focus():
    return f'''<button class="w foc" data-timer="1500" data-select data-name="Focus" data-kind="Timer">{emo("hourglass")}<b data-time>25:00</b><span>Focus</span></button>'''


def grid():
    apps = [app("Spotify", "spotify", press="Opened Spotify"), app("Discord", "discord", toggle="Discord muted|Discord unmuted", on_label="Muted", cls="mutable"),
            app("OBS", "obsstudio", toggle="You are live|Stream ended", on_label="Live", cls="live"), app("Twitch", "twitch", press="Marker added"),
            app("Steam", "steam", press="Opened Steam"),
            app("Chrome", "googlechrome", press="Opened Chrome"), app("Figma", "figma", press="Opened Figma", cls="dark"),
            app("Screenshot", e="camera", press="Screenshot saved"), app("Lights", e="bulb", toggle="Key light on|Key light off", on_label="On", cls="glowon"),
            app("Deploy", e="rocket", press="Deploy started")]
    return '<div class="sgrid">' + "".join(apps) + "</div>"


def dock():
    items = [app("Mic", e="mic", toggle="Microphone muted|Microphone on", on_label="Muted", cls="mutable"),
             app("Headset", e="headphones", press="Switched to the headset"), app("Volume", e="speaker", press="Volume 62 %"),
             app("Hype", e="party", press="Played the hype sound"), app("Lock", e="lock", press="Studio PC locked")]
    return '<div class="dock">' + "".join(items) + "</div>"


def phone(full=False):
    return f'''<div class="scr spring sp-phone" style="width:880px;height:410px">
  <span class="wall art a-wall-spring"></span>
  <div class="sbar"><b data-clock>21:42</b><span class="sp"></span><span class="pc">{ms("usb")}Studio PC</span>{ms("wifi", True)}{ms("battery_full", True)}</div>
  <div class="sp-main"><div class="wcol">{np_widget()}<div class="wrow">{rings()}{focus()}</div></div>{grid()}</div>
  <div class="pdots"><i class="cur"></i><i></i><i></i></div>
  {dock()}
</div>'''


def side(cur="deck"):
    rows = [("deck", "grid_view", "#0a84ff", "Deck"), ("phones", "mobile", "#30d158", "Phones"), ("store", "extension", "#bf5af2", "Plugins"),
            ("history", "history", "#ff9f0a", "History"), ("settings", "settings", "#8e8e93", "Settings")]
    nav = "".join(f'<button class="srow{" cur" if k == cur else ""}" data-tab="{k}" data-tabgroup="w"><span class="ci" style="background:{c}">{ms(i, True)}</span>{n}'
                  f'{"<em>1</em>" if k == "phones" else ""}</button>' for k, i, c, n in rows)
    prof = (f'<button class="srow"><span class="ci em">{emo("home")}</span>Everyday</button>'
            f'<button class="srow"><span class="ci" style="background:#302e31">{brand("obsstudio")}</span>Streaming<span class="auto">Auto</span></button>'
            f'<button class="srow"><span class="ci" style="background:#181717">{brand("github")}</span>Coding</button>')
    return f'''<aside class="sside"><div class="ssearch">{ms("search")}Search</div>{nav}<p class="shead">Profiles</p>{prof}
  <div class="sdev"><span class="ci em">{emo("phone")}</span><div><b>Pixel 7</b><span><i></i>Connected over USB</span></div></div></aside>'''


def inspector():
    return f'''<aside class="sinsp">
  <div class="ih"><span data-sel-icon class="big"><span class="ico sq br" style="--b:#5865F2">{brand("discord")}</span></span>
    <div><b data-sel-name>Discord</b><span><span data-sel-kind>Discord</span> · two looks</span></div></div>
  <div class="grp"><div class="gr"><span>Name</span><em data-sel-name>Discord</em></div>
    <div class="gr"><span>Icon</span><em>Brand logo</em>{ms("chevron_right")}</div>
    <div class="gr"><span>Label</span><em>Below the icon</em>{ms("chevron_right")}</div></div>
  <p class="gh">Actions</p>
  <div class="grp"><div class="gr"><span class="gi" style="background:#5865F2">{brand("discord")}</span><span>Tap</span><em>Mute</em>{ms("chevron_right")}</div>
    <div class="gr"><span class="gi" style="background:#ff9f0a">{ms("touch_app", True)}</span><span>Hold</span><em>Deafen</em>{ms("chevron_right")}</div>
    <div class="gr"><span class="gi" style="background:#30d158">{ms("double_arrow", True)}</span><span>Double tap</span><em>None</em>{ms("chevron_right")}</div></div>
  <div class="grp"><div class="gr"><span>Ask before running</span><button class="sw" data-toggle><i></i></button></div>
    <div class="gr"><span>Keep in the dock</span><button class="sw on" data-toggle><i></i></button></div></div>
  <div class="ibtns"><button class="pill" data-press="Discord muted on Studio PC">{ms("play_arrow", True)}Try it</button><button class="pill ghost" data-press="Deleted. Ctrl+Z brings it back">Delete</button></div>
</aside>'''


def windows(pane="deck"):
    return f'''<div class="scr spring sp-win" style="width:1280px;height:800px" data-tabroot>
  <span class="wall art a-wall-spring"></span>
  <div class="stitle"><span class="logo"><i></i><i></i><i></i><i class="a"></i><i></i><i></i></span><b>DeskMat</b><span class="sp"></span>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="sbody">{side()}
    <main class="smain">
      <section class="pane show" data-pane="deck" data-panegroup="w">
        <div class="shd"><h1>Deck</h1><span class="sp"></span>
          <div class="sseg"><button class="cur">Main</button><button>Stream</button><button>Apps</button></div>
          <button class="rb">{ms("add")}</button><button class="rb">{ms("ios_share")}</button></div>
        <div class="scanvas"><div class="mini" data-edit>{phone()}</div><p>Click an icon or widget to edit it. Drag to rearrange, like on a phone.</p></div>
      </section>
      {panes() if pane == "all" else ""}
    </main>
    {inspector()}
  </div>
</div>'''


def panes():
    def grp(rows):
        return '<div class="grp">' + "".join(rows) + "</div>"
    phones = f'''<section class="pane spage" data-pane="phones" data-panegroup="w"><div class="shd"><h1>Phones</h1><span class="sp"></span><button class="pill" data-press="Scan the code with DeskMat on the phone">{ms("qr_code_2")}Pair a phone</button></div>
      <div class="alert"><span class="ci em">{emo("shield")}</span><div><b>Pixel 7 wants to add “Backup”</b><span>It runs a PowerShell script on this PC.</span></div>
        <button class="pill" data-press="Allowed">Allow</button><button class="pill ghost" data-press="Turned down">Don’t allow</button></div>
      <p class="gh">This PC</p>''' + grp([
        f'<div class="gr tall"><span class="ci em">{emo("phone")}</span><div><b>Pixel 7</b><span>Connected over USB · 82 %</span></div><em>Press and edit</em>{ms("chevron_right")}</div>',
        f'<div class="gr tall"><span class="ci em">{emo("phone")}</span><div><b>Old Galaxy</b><span>Last seen yesterday</span></div><em>Press only</em>{ms("chevron_right")}</div>']) + "</section>"
    store = '<section class="pane spage" data-pane="store" data-panegroup="w"><div class="shd"><h1>Plugins</h1></div><div class="tiles">' + "".join(
        f'<div class="tile"><span class="ico sq br" style="--b:{hexof(s)}">{brand(s)}</span><b>{n}</b><span>{d}</span>'
        f'<button class="pill{" ghost" if on else ""}" data-toggle="{n} on|{n} off">{"Open" if on else "Get"}</button></div>'
        for s, n, d, on in [("spotify", "Spotify", "Music controls", True), ("obsstudio", "OBS Studio", "Scenes and live", True),
                            ("discord", "Discord", "Mute and deafen", True), ("twitch", "Twitch", "Markers and clips", False),
                            ("philipshue", "Philips Hue", "Lights", False), ("homeassistant", "Home Assistant", "Your home", False)]) + "</div></section>"
    hist = '<section class="pane spage" data-pane="history" data-panegroup="w"><div class="shd"><h1>History</h1></div><p class="gh">Today</p>' + grp([
        f'<div class="gr tall"><span class="ci em">{emo(e)}</span><div><b>{k}</b><span>{w} · {t}</span></div><em class="{c}">{r}</em></div>'
        for e, k, w, t, r, c in [("mic", "Mic", "Pixel 7", "21:42", "Muted", ""), ("camera", "Screenshot", "Pixel 7", "21:41", "Saved", ""),
                                 ("rocket", "Deploy", "Old Galaxy", "21:40", "Not allowed", "red"), ("note", "Next song", "PC shortcut", "21:38", "Done", "")]]) + "</section>"
    sets = '<section class="pane spage" data-pane="settings" data-panegroup="w"><div class="shd"><h1>Settings</h1></div>' + grp([
        f'<div class="gr"><span class="gi" style="background:{c}">{ms(i, True)}</span><span>{n}</span><button class="sw{" on" if on else ""}" data-toggle><i></i></button></div>'
        for i, c, n, on in [("wifi", "#0a84ff", "Allow Wi-Fi", True), ("shield", "#30d158", "Ask before phones add scripts", True),
                            ("rocket_launch", "#ff9f0a", "Start with Windows", True), ("update", "#8e8e93", "Look for updates", False)]]) + grp([
        f'<div class="gr"><span class="gi" style="background:{c}">{ms(i, True)}</span><span>{n}</span><em>{v}</em>{ms("chevron_right")}</div>'
        for i, c, n, v in [("cloud_upload", "#5e5ce6", "Backup", "Weekly"), ("dark_mode", "#1c1c1e", "Idle phones", "Dim after 5 min"), ("timer", "#ff375f", "Stop a button after", "120 s")]]) + "</section>"
    return phones + store + hist + sets


CSS = r"""
.spring { font-family: 'Inter Variable', -apple-system, 'Segoe UI Variable', system-ui, sans-serif; font-size: 13px; color: #fff; letter-spacing: -.005em; }
:where(.spring) button { font: inherit; color: inherit; border: 0; padding: 0; background: none; cursor: pointer; }
.spring .ms { width: 1.2em; height: 1.2em; fill: currentColor; flex: none; }
.spring .bl { fill: currentColor; flex: none; }
.spring .wall { position: absolute; inset: 0; }
.sp-phone { overflow: hidden; }
.sp-phone .wall::after { content: ""; position: absolute; inset: 0; background: radial-gradient(80% 70% at 50% 0%, transparent, rgba(0,0,0,.25)); }
.sbar { position: relative; height: 32px; display: flex; align-items: center; gap: 6px; padding: 0 26px; font-size: 13.5px; }
.sbar b { font-weight: 650; } .sbar .sp { flex: 1; } .sbar .pc { display: flex; align-items: center; gap: 4px; font-weight: 600; margin-right: 6px; } .sbar .ms { width: 17px; height: 17px; }
.sp-main { position: relative; display: flex; gap: 30px; padding: 6px 26px 0; }
.wcol { width: 352px; display: flex; flex-direction: column; gap: 12px; }
.w { position: relative; border-radius: 24px; overflow: hidden; box-shadow: 0 10px 30px -12px rgba(0,0,0,.5); }
.np { height: 158px; padding: 16px; display: flex; flex-direction: column; gap: 10px; color: #fff; }
.np .blur { position: absolute; inset: -30px; filter: blur(28px) saturate(1.4); transform: scale(1.1); }
.np::before { content: ""; position: absolute; inset: 0; background: rgba(0,0,0,.28); }
.np > *:not(.blur) { position: relative; }
.np-in { display: flex; gap: 14px; align-items: center; }
.np .cov { width: 66px; height: 66px; border-radius: 12px; box-shadow: 0 8px 18px -6px rgba(0,0,0,.6); flex: none; }
.np .meta { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.np .meta b { font-size: 17px; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.np .meta > span:last-child { opacity: .75; font-size: 13px; }
.np .src { display: flex; align-items: center; gap: 5px; font-size: 11px; font-weight: 600; opacity: .85; margin-bottom: 3px; } .np .src .bl { width: 13px; height: 13px; }
.np .bar { height: 4px; border-radius: 2px; background: rgba(255,255,255,.28); } .np .bar i { display: block; height: 100%; width: 40%; border-radius: 2px; background: #fff; animation: sprog 40s linear infinite; }
.np.paused .bar i { animation-play-state: paused; } @keyframes sprog { to { width: 100%; } }
.np .ctl { display: flex; justify-content: space-around; align-items: center; margin-top: -2px; } .np .ctl .ms { width: 26px; height: 26px; }
.np .ctl .pp .ms { width: 32px; height: 32px; } .np .pl { display: none; } .np.paused .pl { display: block; } .np.paused .pa { display: none; }
.np .ctl button { transition: transform .15s; } .np .ctl button:active { transform: scale(.85); }
.wrow { display: flex; gap: 12px; }
.sys { width: 196px; height: 106px; background: #0b0b0c; display: flex; align-items: center; gap: 10px; padding: 0 12px; }
.sys svg { width: 84px; height: 84px; transform: rotate(-90deg); flex: none; } .sys circle { fill: none; stroke-width: 9; stroke-linecap: round; }
.sys .cpu { transition: stroke-dashoffset .8s; }
.sys .leg { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: #c7c7cc; } .sys .leg i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 5px; } .sys .leg b { color: #fff; font-weight: 650; }
.foc { width: 144px; height: 106px; background: linear-gradient(180deg, #ffffff, #f0f0f5); color: #1c1c1e; display: flex; flex-direction: column; align-items: flex-start; justify-content: flex-end; padding: 12px 14px; }
.foc .emo { position: absolute; top: 10px; left: 12px; width: 34px; height: 34px; } .foc b { font-size: 26px; font-weight: 700; letter-spacing: -.02em; font-variant-numeric: tabular-nums; } .foc span { font-size: 12px; color: #6e6e73; font-weight: 600; }
.foc.on { box-shadow: inset 0 0 0 2.5px #30d158, 0 10px 30px -12px rgba(0,0,0,.5); } .foc.down { transform: scale(.96); }
.sgrid { display: grid; grid-template-columns: repeat(5, 80px); grid-auto-rows: 96px; column-gap: 14px; row-gap: 6px; align-content: start; padding-top: 4px; }
.sapp { display: flex; flex-direction: column; align-items: center; gap: 6px; }
.sq { position: relative; width: 64px; height: 64px; border-radius: 15px; display: grid; place-items: center; overflow: hidden; flex: none;
  box-shadow: 0 8px 16px -8px rgba(0,0,0,.55), inset 0 0 0 .5px rgba(255,255,255,.25); transition: transform .15s, filter .15s; }
.sq::after { content: ""; position: absolute; inset: 0; border-radius: inherit; background: linear-gradient(180deg, rgba(255,255,255,.32), rgba(255,255,255,.04) 48%, transparent 52%); pointer-events: none; }
.sq.br { background: linear-gradient(180deg, color-mix(in srgb, var(--b) 72%, #fff), var(--b) 55%, color-mix(in srgb, var(--b) 80%, #000)); color: #fff; }
.sq.br .bl { width: 56%; height: 56%; filter: drop-shadow(0 2px 3px rgba(0,0,0,.25)); }
.sapp.dark .sq.br { background: linear-gradient(180deg, #3a3a3c, #1c1c1e); } .sapp.dark .sq.br .bl { color: #fff; }
.sq.em { background: linear-gradient(180deg, #ffffff, #e9e9ef); }
.sq.em .emo { width: 70%; height: 70%; filter: drop-shadow(0 4px 5px rgba(0,0,0,.25)); }
.sq .badge { display: none; position: absolute; z-index: 2; right: 3px; top: 3px; width: 22px; height: 22px; border-radius: 50%; background: #ff3b30; color: #fff; place-items: center; box-shadow: 0 2px 6px rgba(0,0,0,.35); }
.sq .badge .ms { width: 14px; height: 14px; }
.sapp.mutable.on .badge { display: grid; } .sapp.mutable.on .sq { filter: saturate(.4) brightness(.85); }
.sapp.live.on .sq { box-shadow: 0 0 0 3px #ff3b30, 0 0 24px rgba(255,59,48,.7); } .sapp.glowon.on .sq { box-shadow: 0 0 0 3px #ffd60a, 0 0 28px rgba(255,214,10,.8); }
.sapp.down .sq { transform: scale(.9); filter: brightness(.85); }
.al { font-size: 11.5px; font-weight: 550; text-shadow: 0 1px 4px rgba(0,0,0,.6); white-space: nowrap; }
.pdots { position: absolute; left: 50%; bottom: 92px; transform: translateX(-50%); display: flex; gap: 7px; padding: 5px 8px; border-radius: 10px; background: rgba(0,0,0,.12); }
.pdots i { width: 7px; height: 7px; border-radius: 50%; background: rgba(255,255,255,.4); } .pdots i.cur { background: #fff; }
.dock { position: absolute; left: 50%; bottom: 10px; transform: translateX(-50%); display: flex; gap: 22px; padding: 10px 18px; border-radius: 30px;
  background: rgba(255,255,255,.2); backdrop-filter: blur(30px) saturate(1.6); -webkit-backdrop-filter: blur(30px) saturate(1.6); box-shadow: inset 0 0 0 .5px rgba(255,255,255,.35), 0 10px 30px -10px rgba(0,0,0,.35); }
.dock .al { display: none; } .dock .sq { width: 58px; height: 58px; border-radius: 14px; }

/* ---- Windows ---- */
.sp-win { color: #1c1c1e; display: flex; flex-direction: column; overflow: hidden; }
.sp-win .wall { filter: blur(50px) saturate(1.3); transform: scale(1.2); }
.sp-win .wall::after { content: ""; position: absolute; inset: 0; background: rgba(246,246,250,.62); }
.stitle { position: relative; height: 44px; display: flex; align-items: center; gap: 9px; padding-left: 18px; font-size: 13px; }
.stitle .sp { flex: 1; }
.stitle .logo { display: grid; grid-template-columns: repeat(3, 5px); gap: 2px; padding: 5px; border-radius: 7px; background: #0f766e; box-shadow: 0 2px 6px rgba(15,118,110,.4); }
.stitle .logo i { width: 5px; height: 4px; border-radius: 1px; background: #fff; } .stitle .logo i.a { background: #fbbf24; }
.sp-win .caps { display: flex; height: 100%; } .sp-win .caps i { width: 46px; display: grid; place-items: center; color: #3a3a3c; } .sp-win .caps i .ms { width: 16px; height: 16px; } .sp-win .caps i.x:hover { background: #c42b1c; color: #fff; }
.sbody { position: relative; flex: 1; display: flex; min-height: 0; padding: 0 12px 12px; gap: 12px; }
.sside { width: 236px; flex: none; display: flex; flex-direction: column; gap: 2px; padding: 8px; border-radius: 18px; background: rgba(255,255,255,.45); backdrop-filter: blur(30px); box-shadow: inset 0 0 0 .5px rgba(0,0,0,.08); }
.ssearch { display: flex; align-items: center; gap: 6px; height: 32px; padding: 0 9px; border-radius: 9px; background: rgba(118,118,128,.12); color: #8e8e93; margin-bottom: 8px; }
.srow { display: flex; align-items: center; gap: 10px; height: 36px; padding: 0 8px; border-radius: 9px; font-size: 13.5px; font-weight: 500; text-align: left; }
.srow.cur { background: #0a84ff; color: #fff; } .srow:not(.cur):hover { background: rgba(0,0,0,.05); }
.srow em { margin-left: auto; font-style: normal; min-width: 20px; height: 20px; border-radius: 10px; background: #ff3b30; color: #fff; font-size: 11.5px; font-weight: 650; display: grid; place-items: center; }
.srow .auto { margin-left: auto; font-size: 11px; color: #8e8e93; font-weight: 600; } .srow.cur .auto { color: #fff; }
.ci { width: 26px; height: 26px; border-radius: 7px; display: grid; place-items: center; color: #fff; flex: none; box-shadow: inset 0 0 0 .5px rgba(0,0,0,.1); }
.ci .ms { width: 17px; height: 17px; } .ci .bl { width: 15px; height: 15px; } .ci.em { background: #fff; } .ci.em .emo { width: 20px; height: 20px; }
.shead { margin: 14px 8px 4px !important; font-size: 11.5px; font-weight: 650; color: #8e8e93; }
.sdev { margin-top: auto; display: flex; gap: 10px; align-items: center; padding: 10px; border-radius: 12px; background: rgba(255,255,255,.6); }
.sdev b { display: block; font-size: 13px; } .sdev div span { font-size: 11.5px; color: #6e6e73; display: flex; align-items: center; gap: 5px; } .sdev div span i { width: 6px; height: 6px; border-radius: 50%; background: #30d158; }
.smain { flex: 1; min-width: 0; border-radius: 18px; background: rgba(255,255,255,.72); backdrop-filter: blur(30px); box-shadow: inset 0 0 0 .5px rgba(0,0,0,.08), 0 20px 50px -30px rgba(0,0,0,.35); display: flex; overflow: hidden; }
.sp-win .pane { display: none; flex: 1; flex-direction: column; min-width: 0; } .sp-win .pane.show { display: flex; }
.shd { display: flex; align-items: center; gap: 10px; padding: 22px 26px 10px; }
.shd h1 { margin: 0; font-size: 30px; font-weight: 750; letter-spacing: -.025em; } .shd .sp { flex: 1; }
.sseg { display: flex; padding: 2px; border-radius: 9px; background: rgba(118,118,128,.14); }
.sseg button { height: 28px; padding: 0 14px; border-radius: 7px; font-size: 12.5px; font-weight: 600; } .sseg button.cur { background: #fff; box-shadow: 0 2px 6px rgba(0,0,0,.12); }
.rb { width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; background: rgba(118,118,128,.14); color: #0a84ff; } .rb .ms { width: 19px; height: 19px; }
.scanvas { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; padding-bottom: 20px; }
.scanvas .mini { width: 616px; height: 287px; position: relative; border-radius: 30px; overflow: hidden; box-shadow: 0 0 0 7px #1c1c1e, 0 0 0 8px #3a3a3c, 0 30px 60px -20px rgba(0,0,0,.5); }
.scanvas .mini > .scr { transform: scale(.7); transform-origin: top left; position: absolute; }
.scanvas .mini .sapp.sel .sq { outline: 3px solid #0a84ff; outline-offset: 3px; }
.scanvas p { font-size: 12.5px; color: #6e6e73; }
.sp-win[data-pane]:not([data-pane=deck]) .sinsp { display: none; }
.sinsp { width: 300px; flex: none; display: flex; flex-direction: column; gap: 10px; padding: 18px 14px; border-radius: 18px; background: rgba(242,242,247,.86); backdrop-filter: blur(30px); box-shadow: inset 0 0 0 .5px rgba(0,0,0,.08); overflow-y: auto; }
.ih { display: flex; gap: 12px; align-items: center; padding: 4px 4px 8px; } .ih b { display: block; font-size: 18px; font-weight: 700; letter-spacing: -.01em; } .ih span { color: #6e6e73; font-size: 12.5px; }
.ih .big .sq { width: 58px; height: 58px; } .ih .big .badge { display: none !important; }
.grp { border-radius: 12px; background: #fff; overflow: hidden; box-shadow: 0 0 0 .5px rgba(0,0,0,.06); }
.gr { display: flex; align-items: center; gap: 10px; min-height: 42px; padding: 0 12px; font-size: 13.5px; }
.gr + .gr { box-shadow: inset 0 .5px 0 rgba(60,60,67,.18); }
.gr em { margin-left: auto; font-style: normal; color: #8e8e93; } .gr > .ms { color: #c7c7cc; width: 18px; height: 18px; } .gr em.red { color: #ff3b30; }
.gr.tall { min-height: 58px; } .gr.tall b { display: block; font-size: 14px; } .gr.tall div span { font-size: 12px; color: #8e8e93; }
.gi { width: 26px; height: 26px; border-radius: 7px; display: grid; place-items: center; color: #fff; flex: none; } .gi .ms, .gi .bl { width: 16px; height: 16px; }
.gh { margin: 6px 12px 0 !important; font-size: 12px; color: #6e6e73; font-weight: 500; }
.sw { margin-left: auto; width: 46px; height: 28px; border-radius: 14px; background: #e5e5ea; position: relative; transition: background .2s; }
.sw i { position: absolute; left: 2px; top: 2px; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 2px 5px rgba(0,0,0,.2); transition: transform .2s; }
.sw.on { background: #30d158; } .sw.on i { transform: translateX(18px); }
.ibtns { display: flex; gap: 8px; margin-top: auto; }
.pill { height: 36px; padding: 0 16px; border-radius: 18px; background: #0a84ff; color: #fff !important; font-weight: 600; font-size: 13.5px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.pill.ghost { background: rgba(118,118,128,.14); color: #0a84ff !important; } .ibtns .pill { flex: 1; } .ibtns .pill:last-child { color: #ff3b30 !important; }
.spage { padding-bottom: 20px; overflow-y: auto; } .spage > .grp, .spage > .tiles, .spage > .alert { margin: 0 26px 14px; } .spage > .gh { margin: 4px 38px 6px !important; }
.alert { display: flex; align-items: center; gap: 12px; padding: 14px 16px; border-radius: 14px; background: #fff7e6; box-shadow: inset 0 0 0 1px #ffd79a; }
.alert > div { flex: 1; } .alert b { display: block; } .alert span { color: #6e6e73; font-size: 12.5px; }
.tiles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.tile { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; padding: 16px; border-radius: 16px; background: #fff; box-shadow: 0 0 0 .5px rgba(0,0,0,.06); }
.tile .sq { width: 54px; height: 54px; border-radius: 13px; margin-bottom: 6px; } .tile b { font-size: 14.5px; } .tile > span:not(.sq) { color: #8e8e93; font-size: 12.5px; margin-bottom: 8px; } .tile .pill { height: 30px; padding: 0 16px; }
"""
