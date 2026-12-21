"""Concept D: Fluent. After Windows 11: Mica and acrylic, Quick Settings tiles, the Settings app's cards."""
from assets import brand, emo, hexof, ms

NAME = "Fluent"
REF = "Windows 11"


def qs(label, e, toggle, on_label=None, on=False):
    lab = f'<span data-on="{on_label or label}" data-off="{label}">{on_label if on and on_label else label}</span>'
    return (f'<div class="qs"><button class="qt{" on" if on else ""}" data-toggle="{toggle}" data-select data-name="{label}" data-kind="Toggle">'
            f'<span class="ico">{emo(e)}</span></button>{lab}</div>')


def slider(e, name, v):
    return (f'<div class="fs" data-slider="h" style="--v:{v}"><span class="fi">{emo(e)}</span><div class="ftrack" data-track><i></i><b></b></div>'
            f'<em data-val>{v}%</em></div>')


def pin(label, slug=None, e=None, press=None):
    ic = f'<span class="pb" style="--b:{hexof(slug)}">{brand(slug)}</span>' if slug else emo(e)
    return f'<button class="pin" data-press="{press or "Opened " + label}" data-select data-name="{label}" data-kind="App">{ic}<span>{label}</span></button>'


def phone(full=False):
    return f'''<div class="scr fluent fp" style="width:880px;height:410px">
  <span class="wall art a-wall-bloom"></span>
  <div class="ftop"><div class="pivot"><button class="cur">Main</button><button>Stream</button><button>Apps</button></div><span class="sp"></span>
    <span class="fpc">{ms("usb")}Studio PC</span><b data-clock>21:42</b></div>
  <div class="fgrid">
    <div class="acr left">
      <div class="media" data-np><span class="cov art a-cover1" data-np-art></span>
        <div class="mm"><span class="app">{brand("spotify")}Spotify</span><b data-np-title>Midnight Glow</b><span data-np-artist>Saanvi &amp; the Satellites</span></div>
        <div class="mc"><button data-next="-1">{ms("skip_previous", True)}</button><button class="pp" data-play>{ms("pause", True, "pa")}{ms("play_arrow", True, "pl")}</button><button data-next="1">{ms("skip_next", True)}</button></div></div>
      {slider("speaker", "Volume", 62)}{slider("mic", "Mic", 80)}{slider("sun", "Brightness", 70)}
    </div>
    <div class="acr right">
      <div class="qgrid">{qs("Mic", "mic", "Microphone muted|Microphone on", "Muted")}{qs("Discord", "headphones", "Discord muted|Discord unmuted", "Muted")}
        {qs("Go live", "red", "You are live|Stream ended", "Live", on=False)}{qs("Focus", "hourglass", "Focus on for 25 minutes|Focus off", "25:00")}
        {qs("Key light", "bulb", "Key light on|Key light off", "Light on", on=True)}{qs("Do not disturb", "moon", "Notifications silenced|Notifications back", "Silenced")}</div>
      <div class="pins"><p>Pinned</p><div class="pgrid">{pin("Spotify", "spotify")}{pin("OBS", "obsstudio")}{pin("Twitch", "twitch")}{pin("Steam", "steam")}
        {pin("Screenshot", e="camera", press="Screenshot saved")}{pin("Lock", e="lock", press="Studio PC locked")}</div></div>
    </div>
  </div>
</div>'''


def card(icon, title, desc, ctl, cls=""):
    return f'<div class="sc {cls}"><span class="si">{icon}</span><div class="st"><b>{title}</b><span>{desc}</span></div>{ctl}</div>'


def combo(text):
    return f'<button class="combo">{text}{ms("keyboard_arrow_down")}</button>'


def toggle(on):
    return f'<button class="ftog{" on" if on else ""}" data-toggle><i></i></button><span class="tl">{"On" if on else "Off"}</span>'


def windows(pane="deck"):
    nav = [("deck", "grid_view", "Deck"), ("phones", "mobile", "Phones"), ("store", "extension", "Plugins"), ("history", "history", "History"), ("settings", "settings", "Settings")]
    navh = "".join(f'<button class="fn{" cur" if k == "deck" else ""}" data-tab="{k}" data-tabgroup="w">{ms(i)}{n}{"<em>1</em>" if k == "phones" else ""}</button>' for k, i, n in nav)
    return f'''<div class="scr fluent fw" style="width:1280px;height:800px" data-tabroot>
  <span class="wall art a-wall-bloom"></span>
  <div class="fwt"><span class="logo"><i></i><i></i><i></i><i class="a"></i><i></i><i></i></span><span>DeskMat</span>
    <div class="fsearch">{ms("search")}<span>Search buttons, actions and settings</span><kbd>Ctrl K</kbd></div>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="fwb">
    <nav class="fnav"><div class="acct">{emo("phone", "big")}<div><b>Pixel 7</b><span>Connected over USB</span></div></div>{navh}</nav>
    <section class="fcont pane show" data-pane="deck" data-panegroup="w">
      <h1>Deck <span>{ms("chevron_right")}</span> Main</h1>
      <div class="sc deckcard"><div class="fmini" data-edit>{phone()}</div>
        <div class="dside"><p class="lbl">Profile</p>{combo(brand("obsstudio") + "Streaming")}
          <p class="lbl">Page</p><div class="segf"><button class="cur">Main</button><button>Stream</button><button>Apps</button></div>
          <button class="accent">{ms("add")}Add a button</button></div></div>
      <div class="exp open"><div class="sc head">{emo("headphones", "si2")}<div class="st"><b data-sel-name>Discord</b><span>Toggle, selected on the deck</span></div>
          <button class="ghost" data-press="Discord muted on Studio PC">Try it</button>{ms("keyboard_arrow_up")}</div>
        <div class="rows">
          <div class="row"><span>When tapped</span>{combo(brand("discord") + "Discord: mute")}</div>
          <div class="row"><span>When held</span>{combo(brand("discord") + "Discord: deafen")}</div>
          <div class="row"><span>Look while on</span>{combo("Accent colour")}</div>
          <div class="row"><span>Ask before running</span><div class="tw">{toggle(False)}</div></div></div></div>
      {card(emo("phone"), "Upright layout", "Arrange this page for a phone held upright", ms("chevron_right", False, "chev"))}
      {card(emo("sparkles"), "Switch profile automatically", "Show Streaming while OBS is in front", '<div class="tw">' + toggle(True) + "</div>")}
    </section>
  </div>
</div>'''


CSS = r"""
.fluent { --acc: #60cdff; font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter Variable', system-ui, sans-serif; font-size: 13px; color: #fff; }
:where(.fluent) button { font: inherit; color: inherit; border: 0; padding: 0; background: none; cursor: pointer; }
.fluent .ms { width: 1.15em; height: 1.15em; fill: currentColor; flex: none; } .fluent .bl { fill: currentColor; flex: none; }
.fluent .wall { position: absolute; inset: 0; }
.fp .wall::after { content: ""; position: absolute; inset: 0; background: rgba(20,20,22,.35); }
.ftop { position: relative; height: 46px; display: flex; align-items: center; gap: 14px; padding: 0 22px; font-size: 13px; }
.pivot { display: flex; gap: 4px; } .pivot button { position: relative; height: 34px; padding: 0 14px; border-radius: 6px; color: #cfcfcf; font-weight: 600; }
.pivot button.cur { color: #fff; } .pivot button.cur::after { content: ""; position: absolute; left: 50%; bottom: 2px; width: 16px; height: 3px; border-radius: 2px; background: var(--acc); transform: translateX(-50%); }
.ftop .sp { flex: 1; } .fpc { display: flex; gap: 5px; align-items: center; color: #d6d6d6; } .ftop b { font-weight: 600; }
.fgrid { position: relative; display: grid; grid-template-columns: 372px 1fr; gap: 12px; padding: 0 18px 18px; height: calc(100% - 46px); }
.acr { border-radius: 10px; background: rgba(44,44,48,.62); backdrop-filter: blur(40px) saturate(1.3); -webkit-backdrop-filter: blur(40px) saturate(1.3);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.08), inset 0 1px 0 rgba(255,255,255,.06), 0 18px 40px -18px rgba(0,0,0,.6); padding: 14px; }
.left { display: flex; flex-direction: column; gap: 6px; } .left .media { margin-bottom: 8px; }
.media { display: grid; grid-template-columns: 92px 1fr; grid-template-rows: auto auto; gap: 10px 14px; padding: 12px; border-radius: 8px; background: rgba(255,255,255,.05); box-shadow: inset 0 0 0 1px rgba(255,255,255,.06); }
.media .cov { width: 92px; height: 92px; border-radius: 6px; grid-row: span 2; box-shadow: 0 6px 14px -6px #000; }
.mm { display: flex; flex-direction: column; min-width: 0; } .mm .app { display: flex; gap: 6px; align-items: center; font-size: 11.5px; color: #cfcfcf; margin-bottom: 4px; } .mm .app .bl { width: 14px; height: 14px; color: #1ed760; }
.mm b { font-size: 15px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; } .mm > span:last-child { color: #cfcfcf; font-size: 12.5px; }
.mc { display: flex; gap: 6px; } .mc button { width: 36px; height: 32px; border-radius: 6px; display: grid; place-items: center; } .mc button:hover { background: rgba(255,255,255,.08); }
.mc .pp { background: rgba(255,255,255,.08); } .mc .ms { width: 20px; height: 20px; } .media .pl { display: none; } .media.paused .pl { display: block; } .media.paused .pa { display: none; }
.fs { --v: 50; display: flex; align-items: center; gap: 12px; height: 46px; touch-action: none; cursor: pointer; }
.fs .fi .emo { width: 28px; height: 28px; } .fs em { font-style: normal; width: 38px; text-align: right; color: #d6d6d6; font-variant-numeric: tabular-nums; }
.ftrack { position: relative; flex: 1; height: 4px; border-radius: 2px; background: rgba(255,255,255,.35); }
.ftrack i { position: absolute; left: 0; top: 0; bottom: 0; width: calc(var(--v) * 1%); border-radius: 2px; background: var(--acc); }
.ftrack b { position: absolute; top: 50%; left: calc(var(--v) * 1%); width: 20px; height: 20px; margin: -10px 0 0 -10px; border-radius: 50%; background: #454545; box-shadow: 0 0 0 1px rgba(255,255,255,.1), 0 2px 4px rgba(0,0,0,.4); }
.ftrack b::after { content: ""; position: absolute; inset: 5px; border-radius: 50%; background: var(--acc); transition: inset .1s; } .fs:active .ftrack b::after { inset: 4px; }
.right { display: flex; flex-direction: column; justify-content: space-between; gap: 12px; }
.qgrid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px 12px; }
.qs { display: flex; flex-direction: column; align-items: center; gap: 6px; font-size: 12px; color: #e6e6e6; }
.qt { width: 100%; height: 54px; border-radius: 6px; background: rgba(255,255,255,.07); box-shadow: inset 0 0 0 1px rgba(255,255,255,.07); display: grid; place-items: center; transition: background .15s; }
.qt .emo { width: 30px; height: 30px; filter: drop-shadow(0 3px 4px rgba(0,0,0,.4)); } .qt.down { transform: scale(.97); }
.qt.on { background: var(--acc); box-shadow: none; } .qt.on .emo { filter: drop-shadow(0 3px 4px rgba(0,60,100,.4)); }
.pins p { margin: 0 0 8px; font-weight: 600; font-size: 13px; } .fp .pgrid { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 4px; }
.pin { display: flex; flex-direction: column; align-items: center; gap: 5px; padding: 6px 0 4px; border-radius: 6px; font-size: 11px; min-width: 0; color: #e6e6e6; }
.pin:hover { background: rgba(255,255,255,.06); } .pin .emo { width: 38px; height: 38px; }
.pb { width: 38px; height: 38px; border-radius: 8px; display: grid; place-items: center; color: #fff; background: linear-gradient(160deg, color-mix(in srgb, var(--b) 75%, #fff), var(--b) 60%, color-mix(in srgb, var(--b) 80%, #000)); box-shadow: 0 3px 8px -3px rgba(0,0,0,.6); }
.pb .bl { width: 20px; height: 20px; } .pin.down .pb, .pin.down .emo { transform: scale(.9); }

/* ---- Windows ---- */
.fw { display: flex; flex-direction: column; overflow: hidden; }
.fw .wall { filter: blur(60px); transform: scale(1.2); } .fw .wall::after { content: ""; position: absolute; inset: 0; background: rgba(32,32,32,.86); }
.fwt { position: relative; height: 48px; display: flex; align-items: center; gap: 12px; padding-left: 16px; font-size: 12px; }
.fwt .logo { display: grid; grid-template-columns: repeat(3, 4px); gap: 1.5px; padding: 4px; border-radius: 5px; background: #0f766e; } .fwt .logo i { width: 4px; height: 3.5px; border-radius: 1px; background: #fff; } .fwt .logo i.a { background: #fbbf24; }
.fsearch { margin: 0 auto; width: 420px; height: 32px; border-radius: 6px; background: rgba(255,255,255,.06); box-shadow: inset 0 -1px 0 rgba(255,255,255,.14), inset 0 0 0 1px rgba(255,255,255,.06); display: flex; align-items: center; gap: 10px; padding: 0 12px; color: #b8b8b8; }
.fsearch span { flex: 1; } .fsearch kbd { font: inherit; font-size: 11px; padding: 1px 6px; border-radius: 4px; background: rgba(255,255,255,.08); }
.fw .caps { display: flex; height: 100%; } .fw .caps i { width: 46px; display: grid; place-items: center; color: #d6d6d6; } .fw .caps .ms { width: 16px; height: 16px; } .fw .caps i.x:hover { background: #c42b1c; }
.fwb { position: relative; flex: 1; display: flex; min-height: 0; }
.fnav { width: 290px; padding: 6px 12px; display: flex; flex-direction: column; gap: 3px; }
.acct { display: flex; align-items: center; gap: 12px; padding: 12px 8px 18px; } .acct .big { width: 56px; height: 56px; } .acct b { display: block; font-size: 15px; font-weight: 600; } .acct span { color: #c5c5c5; font-size: 12.5px; }
.fn { position: relative; display: flex; align-items: center; gap: 14px; height: 38px; padding: 0 14px; border-radius: 5px; font-size: 14px; color: #fff; }
.fn .ms { width: 18px; height: 18px; } .fn:hover { background: rgba(255,255,255,.05); } .fn.cur { background: rgba(255,255,255,.07); }
.fn.cur::before { content: ""; position: absolute; left: 0; top: 50%; width: 3px; height: 16px; margin-top: -8px; border-radius: 2px; background: var(--acc); }
.fn em { margin-left: auto; font-style: normal; font-size: 11px; font-weight: 700; min-width: 18px; height: 18px; border-radius: 9px; display: grid; place-items: center; background: var(--acc); color: #000; }
.fw .pane { display: none; } .fw .pane.show { display: flex; }
.fcont > * { flex: none; }
.fcont { flex: 1; flex-direction: column; gap: 4px; padding: 6px 40px 24px 10px; overflow-y: auto; min-width: 0; }
.fcont h1 { margin: 2px 0 14px; font: 600 28px 'Segoe UI Variable Display', 'Segoe UI', 'Inter Variable', sans-serif; display: flex; align-items: center; gap: 8px; letter-spacing: -.01em; }
.fcont h1 span { color: #9a9a9a; display: flex; } .fcont h1 .ms { width: 22px; height: 22px; }
.sc { display: flex; align-items: center; gap: 16px; min-height: 66px; padding: 12px 18px; border-radius: 6px; background: rgba(255,255,255,.05); box-shadow: inset 0 0 0 1px rgba(255,255,255,.055); }
.sc .si .emo, .si2 { width: 30px; height: 30px; } .st { flex: 1; display: flex; flex-direction: column; } .st b { font-weight: 400; font-size: 14px; } .st span { font-size: 12px; color: #c5c5c5; }
.sc .chev { color: #c5c5c5; }
.deckcard { align-items: stretch; padding: 16px; gap: 18px; margin-bottom: 4px; }
.fmini { width: 616px; height: 287px; position: relative; border-radius: 10px; overflow: hidden; box-shadow: 0 0 0 1px rgba(255,255,255,.08); flex: none; }
.fmini > .scr { position: absolute; transform: scale(.7); transform-origin: top left; }
.fmini .qt.sel, .fmini .pin.sel { outline: 2px solid #fff; outline-offset: 2px; }
.dside { flex: 1; display: flex; flex-direction: column; gap: 6px; } .dside .lbl { margin: 4px 0 0; font-size: 12px; color: #c5c5c5; }
.combo { height: 32px; padding: 0 10px; border-radius: 5px; background: rgba(255,255,255,.06); box-shadow: inset 0 -1px 0 rgba(255,255,255,.1), inset 0 0 0 1px rgba(255,255,255,.06); display: flex; align-items: center; gap: 8px; min-width: 190px; font-size: 13px; }
.combo .ms { margin-left: auto; color: #c5c5c5; } .combo .bl { width: 15px; height: 15px; }
.segf { display: flex; padding: 2px; border-radius: 5px; background: rgba(255,255,255,.05); } .segf button { flex: 1; height: 28px; border-radius: 4px; font-size: 12.5px; color: #c5c5c5; } .segf button.cur { background: rgba(255,255,255,.1); color: #fff; }
.accent { margin-top: auto; height: 32px; border-radius: 5px; background: var(--acc); color: #000 !important; font-weight: 600; display: flex; align-items: center; justify-content: center; gap: 6px; }
.ghost { height: 32px; padding: 0 14px; border-radius: 5px; background: rgba(255,255,255,.08); box-shadow: inset 0 0 0 1px rgba(255,255,255,.06); }
.exp { border-radius: 6px; overflow: hidden; box-shadow: inset 0 0 0 1px rgba(255,255,255,.055); }
.exp .head { border-radius: 0; box-shadow: none; } .exp .rows { background: rgba(255,255,255,.025); }
.exp .row { display: flex; align-items: center; justify-content: space-between; min-height: 52px; padding: 0 18px 0 64px; box-shadow: inset 0 1px 0 rgba(0,0,0,.25); font-size: 13.5px; }
.tw { display: flex; align-items: center; gap: 10px; } .tl { font-size: 13px; min-width: 22px; }
.ftog { width: 40px; height: 20px; border-radius: 10px; box-shadow: inset 0 0 0 1px #9a9a9a; position: relative; }
.ftog i { position: absolute; left: 4px; top: 4px; width: 12px; height: 12px; border-radius: 50%; background: #d0d0d0; transition: transform .15s; }
.ftog.on { background: var(--acc); box-shadow: none; } .ftog.on i { background: #000; transform: translateX(20px); }
"""
