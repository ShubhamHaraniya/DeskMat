"""Concept A: Keylight. After Elgato Stream Deck: every key is a little screen with a full picture."""
from assets import brand, emo, hexof, ms

NAME = "Keylight"
REF = "Elgato Stream Deck +"


def key_brand(slug, label, toggle=None, extra="", on_label=None, cls=""):
    t = f'data-toggle="{toggle}"' if toggle else f'data-press="{label} ran on Studio PC"'
    lab = f'<span class="t" data-on="{on_label}" data-off="{label}">{label}</span>' if on_label else f'<span class="t">{label}</span>'
    return (f'<button class="k br {cls}" style="--b:{hexof(slug)}" {t} data-select data-name="{label}" data-kind="{slug.title()}">'
            f'<span class="ico">{brand(slug)}</span>{extra}{lab}</button>')


def key_emo(e, label, press=None, toggle=None, on_label=None, cls="", extra=""):
    t = f'data-toggle="{toggle}"' if toggle else f'data-press="{press or label + " ran on Studio PC"}"'
    lab = f'<span class="t" data-on="{on_label}" data-off="{label}">{label}</span>' if on_label else f'<span class="t">{label}</span>'
    return f'<button class="k em {cls}" {t} data-select data-name="{label}" data-kind="DeskMat"><span class="ico">{emo(e)}</span>{extra}{lab}</button>'


def key_img(art, label, group=None, on=False, badge=""):
    g = f'data-toggle="Switched to {label}|" data-group="{group}"' if group else f'data-press="{label}"'
    return (f'<button class="k img{" on" if on else ""}" {g} data-select data-name="{label}" data-kind="OBS Studio">'
            f'<span class="ico art a-{art}"></span>{badge}<span class="onair">On air</span><span class="t">{label}</span></button>')


def key_sym(name, label, cls="", attr=""):
    return (f'<button class="k sy {cls}" {attr} data-select data-name="{label}" data-kind="Media">'
            f'<span class="ico">{ms(name, True)}</span><span class="t">{label}</span></button>')


def deck(size="phone"):
    np = (f'<button class="k np" data-np data-play data-select data-name="Now playing" data-kind="Spotify">'
          f'<span class="ico art a-cover1" data-np-art></span><span class="sp">{brand("spotify")}</span>'
          f'<span class="eq"><i></i><i></i><i></i></span><span class="prog"><i></i></span></button>')
    row1 = [np,
            key_sym("play_pause", "Play", attr='data-play'),
            key_sym("skip_next", "Next", attr='data-next="1"'),
            key_brand("discord", "Mute", toggle="Discord muted|Discord unmuted", on_label="Muted", cls="slash"),
            key_brand("obsstudio", "Go live", toggle="You are live|Stream ended", on_label="Live 00:42", cls="live",
                      extra='<span class="livepill">LIVE</span>'),
            key_brand("twitch", "Marker", extra=""),
            key_emo("bulb", "Key light", toggle="Key light on|Key light off", on_label="Light on", cls="hue"),
            key_emo("folder", "Apps", press="Opened the Apps folder")]
    row2 = [key_img("scene-camera", "Camera", "scene", on=True),
            key_img("scene-screen", "Screen", "scene"),
            key_img("scene-brb", "Be right back", "scene", badge=emo("coffee", "badge")),
            key_emo("mic", "Mic", toggle="Microphone muted|Microphone on", on_label="Muted", cls="mute"),
            key_emo("camera", "Screenshot", press="Screenshot saved to Pictures"),
            f'<button class="k em tm" data-timer="1500" data-select data-name="Focus" data-kind="Timer"><span class="ico">{emo("hourglass")}</span>'
            f'<span class="big" data-time>25:00</span><span class="t">Focus</span></button>',
            f'<button class="k em ct" data-counter data-select data-name="Deaths" data-kind="Counter"><span class="ico">{emo("skull")}</span>'
            f'<span class="big" data-count>3</span><span class="t">Deaths</span></button>',
            key_emo("party", "Hype", press="Played the hype sound")]
    row3 = [f'<button class="k img game" data-press="Opened Steam: Sky Harbor" data-select data-name="Sky Harbor" data-kind="Steam">'
            f'<span class="ico art a-game"></span><span class="corner" style="--b:#1b2838">{brand("steam")}</span><span class="t">Sky Harbor</span></button>',
            key_brand("youtube", "YouTube"), key_brand("googlechrome", "Chrome"), key_brand("github", "GitHub"),
            key_brand("figma", "Figma", cls="figma"), key_brand("notion", "Notion", cls="light"),
            key_emo("lock", "Lock PC", press="Studio PC locked"), key_emo("rocket", "Deploy", press="Deploy started: 3 steps")]
    return f'<div class="kl-grid">{"".join(row1 + row2 + row3)}</div>'


def strip():
    segs = [(emo("speaker"), "Volume", 62), (emo("mic"), "Mic gain", 80),
            (f'<span class="sbr" style="--b:#1ED760">{brand("spotify")}</span>', "Spotify", 45), (emo("bulb"), "Key light", 70)]
    return '<div class="kl-strip">' + "".join(
        f'<div class="seg" data-slider="h" style="--v:{v}"><span class="si">{i}</span><span class="sl"><b>{n}</b><em data-val>{v}%</em></span>'
        f'<span class="bar" data-track><i></i></span></div>' for i, n, v in segs) + "</div>"


def phone(full=False):
    return f'''<div class="scr keylight kl-phone" style="width:880px;height:410px">
  <div class="kl-top"><span class="pc"><i class="led"></i>Studio PC<em>USB</em></span>
    <button class="prof">{brand("obsstudio")}Streaming{ms("keyboard_arrow_down")}</button>
    <span class="pages"><i class="cur"></i><i></i><i></i></span>
    <button class="gear" data-press="Settings">{ms("tune")}</button></div>
  {deck()}
  {strip()}
</div>'''


LIB = [
    ("spotify", "Spotify", ["Play / Pause", "Next song", "Like song", "Volume (dial)", "Now playing"]),
    ("obsstudio", "OBS Studio", ["Scene", "Go live", "Record", "Mute a source", "Replay buffer"]),
    ("discord", "Discord", ["Mute", "Deafen", "Push to talk"]),
    ("twitch", "Twitch", ["Marker", "Clip", "Run an ad", "Chat message"]),
    ("philipshue", "Philips Hue", ["Light on / off", "Brightness (dial)", "Scene"]),
]
SYSTEM = [("keyboard", "Shortcut"), ("desktop", "Open an app"), ("globe", "Website"), ("clipboard", "Type text"),
          ("bolt", "Multi action"), ("speaker", "Volume"), ("lock", "Lock PC"), ("folder", "Folder"), ("hourglass", "Timer")]


def library():
    rows = []
    for slug, title, acts in LIB:
        items = "".join(f'<button class="li" data-lib="{title}: {a}"><span class="lb" style="--b:{hexof(slug)}">{brand(slug)}</span>{a}</button>' for a in acts)
        rows.append(f'<details class="cat" {"open" if slug in ("spotify", "discord") else ""}><summary><span class="lb" style="--b:{hexof(slug)}">{brand(slug)}</span>'
                    f'<b>{title}</b><em>{len(acts)}</em>{ms("keyboard_arrow_down", False, "chev")}</summary>{items}</details>')
    sys_items = "".join(f'<button class="li" data-lib="{n}">{emo(e, "le")}{n}</button>' for e, n in SYSTEM)
    rows.append(f'<details class="cat" open><summary><span class="lb sysb">{emo("gear")}</span><b>System</b><em>{len(SYSTEM)}</em>{ms("keyboard_arrow_down", False, "chev")}</summary>{sys_items}</details>')
    return "".join(rows)


def inspector():
    icons = "".join(f'<button class="pick">{emo(e)}</button>' for e in ["mic", "headphones", "speaker", "mute", "bulb", "camera", "fire", "rocket", "party", "coffee", "game", "lock"])
    return f'''<div class="insp">
  <div class="ihead"><div class="ipre"><button class="k em mute on"><span class="ico">{emo("mic")}</span><span class="t">Muted</span></button></div>
    <div><h3 data-sel-name>Mic</h3><p><span data-sel-kind>DeskMat</span> &nbsp;·&nbsp; Toggle with two looks</p></div>
    <div class="istate"><button class="cur">Off look</button><button>On look</button></div></div>
  <div class="icols">
    <div class="icol"><label>Title</label><input value="Mic"><label>Title position</label>
      <div class="segc"><button>Top</button><button>Middle</button><button class="cur">Bottom</button><button>Hidden</button></div></div>
    <div class="icol wide"><label>Icon</label>
      <div class="segc"><button>Picture</button><button>Brand logo</button><button class="cur">3D icon</button><button>Symbol</button></div>
      <div class="picks">{icons}</div></div>
    <div class="icol"><label>When pressed</label><div class="ksel">{emo("mic", "le")}Mute the microphone{ms("keyboard_arrow_down")}</div>
      <label>When held</label><div class="ksel">{emo("speech", "le")}Push to talk{ms("keyboard_arrow_down")}</div>
      <label class="chk"><span class="box on">{ms("check")}</span>Follow the real mute state</label></div>
  </div></div>'''


def windows(pane="deck"):
    return f'''<div class="scr keylight kl-win" style="width:1280px;height:800px" data-tabroot>
  <div class="kw-title"><span class="logo"><i></i><i></i><i></i><i class="a"></i><i></i><i></i></span><b>DeskMat</b>
    <button class="chip">{ms("mobile")}Pixel 7 <em>8 × 3</em>{ms("keyboard_arrow_down")}</button>
    <button class="chip">{brand("obsstudio")}Streaming{ms("keyboard_arrow_down")}</button>
    <span class="kw-pages"><button class="cur">1</button><button>2</button><button>3</button><button>{ms("add")}</button></span>
    <span class="sp"></span>
    <nav class="kw-nav">
      <button class="cur" data-tab="deck" data-tabgroup="w">{ms("grid_view", True)}Deck</button>
      <button data-tab="phones" data-tabgroup="w">{ms("mobile")}Phones<em>1</em></button>
      <button data-tab="store" data-tabgroup="w">{ms("extension")}Plugins</button>
      <button data-tab="history" data-tabgroup="w">{ms("history")}History</button>
      <button data-tab="settings" data-tabgroup="w">{ms("settings")}Settings</button></nav>
    <span class="caps"><i>{ms("remove")}</i><i>{ms("crop_square")}</i><i class="x">{ms("close")}</i></span></div>
  <div class="kw-body">
    <section class="pane show" data-pane="deck" data-panegroup="w">
      <div class="kw-main"><div class="kw-stage"><div class="device" data-edit>{deck()}{strip()}</div>
        <p class="tip">{ms("drag_indicator")}Drag an action from the right onto a key, or click a key and then an action.</p></div>
        {inspector()}</div>
      <aside class="kw-lib"><div class="search">{ms("search")}<input placeholder="Search 214 actions"></div>{library()}
        <button class="more">{ms("storefront")}More plugins</button></aside>
    </section>
    {panes() if pane == "all" else ""}
  </div>
</div>'''


def panes():
    phones = f'''<section class="pane kw-page" data-pane="phones" data-panegroup="w"><h2>Phones</h2>
      <div class="kcard warn"><span class="kci">{emo("shield")}</span><div><b>Pixel 7 wants to add a key that runs a script</b>
        <p>“Backup” runs PowerShell: <code>robocopy Documents D:\\Backup /MIR</code></p></div>
        <button class="kbtn" data-press="Allowed">Allow</button><button class="kbtn ghost" data-press="Turned down">Turn down</button></div>
      <div class="kgrid2">
        <div class="kcard dev"><span class="kci">{emo("phone")}</span><div><b>Pixel 7</b><p><i class="led"></i>USB · battery 82 %</p></div>
          <div class="segc"><button class="cur">Press and edit</button><button>Press only</button><button>No programs</button><button>Look only</button></div></div>
        <div class="kcard dev"><span class="kci">{emo("phone")}</span><div><b>Old Galaxy</b><p><i class="led off"></i>Last seen yesterday 21:40</p></div>
          <div class="segc"><button>Press and edit</button><button class="cur">Press only</button><button>No programs</button><button>Look only</button></div></div></div>
      <button class="kbtn big" data-press="Scan the code with DeskMat on the phone">{ms("qr_code_2")}Pair a phone</button></section>'''
    store = '<section class="pane kw-page" data-pane="store" data-panegroup="w"><h2>Plugins</h2><div class="kstore">' + "".join(
        f'<div class="kcard pl"><span class="lb xl" style="--b:{hexof(s)}">{brand(s)}</span><div><b>{n}</b><p>{d}</p></div>'
        f'<button class="kbtn {"ghost" if on else ""}" data-toggle="{n} on|{n} off">{"On" if on else "Turn on"}</button></div>'
        for s, n, d, on in [("spotify", "Spotify", "Play, like, volume dial, now playing", True), ("obsstudio", "OBS Studio", "Scenes, live, record", True),
                            ("discord", "Discord", "Mute, deafen, push to talk", True), ("twitch", "Twitch", "Markers, clips, ads", False),
                            ("philipshue", "Philips Hue", "Lights and scenes", False), ("homeassistant", "Home Assistant", "Any device at home", False),
                            ("zoom", "Zoom", "Mute, camera, leave", True), ("youtube", "YouTube", "Play and skip in the browser", False)]) + "</div></section>"
    rows = [("21:42", "Pixel 7", "mic", "Mic", "Muted", True), ("21:41", "Pixel 7", "camera", "Screenshot", "Saved", True),
            ("21:40", "Old Galaxy", "rocket", "Deploy", "This phone may not run scripts", False), ("21:38", "PC shortcut", "note", "Next", "Done", True)]
    hist = '<section class="pane kw-page" data-pane="history" data-panegroup="w"><h2>History</h2><div class="kcard tbl">' + "".join(
        f'<div class="tr"><span class="tt">{t}</span><span>{w}</span><span class="tk">{emo(e, "le")}{k}</span><span class="{"ok" if ok else "bad"}">{r}</span></div>'
        for t, w, e, k, r, ok in rows) + "</div></section>"
    sets = '<section class="pane kw-page" data-pane="settings" data-panegroup="w"><h2>Settings</h2><div class="kgrid2">' + "".join(
        f'<div class="kcard set"><span class="kci">{emo(e)}</span><div><b>{n}</b><p>{d}</p></div><button class="tog {"on" if on else ""}" data-toggle><i></i></button></div>'
        for e, n, d, on in [("globe", "Allow Wi-Fi", "Phones on your network can connect after pairing", True),
                            ("shield", "Ask before phones add scripts", "Changes wait under Phones", True),
                            ("rocket", "Start with Windows", "DeskMat waits in the tray", True), ("bell", "Look for updates", "Once a day", False),
                            ("floppy", "Back up every week", "To Documents\\DeskMat", False), ("moon", "Dim idle phones", "After 5 minutes", True)]) + "</div></section>"
    return phones + store + hist + sets


CSS = r"""
.keylight { --kf: 'Inter Tight Variable', 'Segoe UI Variable', system-ui, sans-serif; font-family: var(--kf); font-size: 13px; color: #f4f4f6; background: #050506; }
.keylight .ms { width: 1.2em; height: 1.2em; fill: currentColor; flex: none; }
.keylight .bl { width: 1em; height: 1em; fill: currentColor; flex: none; }
.kl-phone { background: radial-gradient(90% 120% at 50% -20%, #1a1b20, #050506 60%); display: flex; flex-direction: column; align-items: center; padding: 10px 54px 14px; gap: 10px; }
.kl-top { width: 772px; height: 30px; display: flex; align-items: center; gap: 12px; font-size: 12px; color: #9b9ba6; }
.kl-top .pc { display: flex; align-items: center; gap: 7px; font-weight: 600; color: #d6d6dc; }
.kl-top .pc em { font-style: normal; color: #6c6c76; font-weight: 500; }
.keylight .led { width: 7px; height: 7px; border-radius: 50%; background: #30d158; box-shadow: 0 0 8px #30d158; display: inline-block; }
.keylight .led.off { background: #55555e; box-shadow: none; }
.kl-top .prof { margin-left: auto; display: flex; gap: 7px; align-items: center; padding: 5px 9px 5px 11px; border-radius: 999px; background: #17171b; color: #ececf0; font-weight: 600; font-size: 12px; box-shadow: inset 0 0 0 1px #26262c; }
.kl-top .prof .bl { width: 14px; height: 14px; }
.kl-top .pages { display: flex; gap: 5px; margin-right: auto; margin-left: 14px; }
.kl-top .pages i { width: 6px; height: 6px; border-radius: 3px; background: #3a3a42; } .kl-top .pages i.cur { width: 16px; background: #f4f4f6; }
.kl-top .gear { width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center; color: #9b9ba6; }
.kl-grid { display: grid; grid-template-columns: repeat(8, 86px); grid-auto-rows: 86px; gap: 12px; }
:where(.keylight) button { font: inherit; color: inherit; border: 0; padding: 0; background: none; cursor: pointer; }
.k { position: relative; border-radius: 15px; overflow: hidden; display: block; background: radial-gradient(130% 100% at 25% 0%, #2c2d33, #131316 72%);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.055), inset 0 1px 0 rgba(255,255,255,.07), 0 8px 16px -8px #000; transition: transform .12s, filter .12s; }
.k::after { content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none; background: linear-gradient(158deg, rgba(255,255,255,.13), rgba(255,255,255,0) 34%); }
.k.down { transform: scale(.93); filter: brightness(1.2); }
.k .t { position: absolute; left: 4px; right: 4px; bottom: 7px; font-size: 10.5px; font-weight: 650; text-align: center; color: #fff; text-shadow: 0 1px 3px rgba(0,0,0,.85); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; letter-spacing: .01em; }
.k.em .ico { position: absolute; left: 50%; top: 11px; transform: translateX(-50%); }
.k.em .ico .emo { width: 46px; height: 46px; filter: drop-shadow(0 6px 8px rgba(0,0,0,.55)); }
.k.sy .ico { position: absolute; inset: 0 0 18px; display: grid; place-items: center; }
.k.sy .ms { width: 38px; height: 38px; color: #fff; filter: drop-shadow(0 2px 6px rgba(0,0,0,.6)); }
.k.br { background: radial-gradient(120% 110% at 28% 8%, color-mix(in srgb, var(--b) 70%, #fff), var(--b) 52%, color-mix(in srgb, var(--b) 62%, #000)); }
.k.br .ico { position: absolute; inset: 0 0 16px; display: grid; place-items: center; color: #fff; }
.k.br .ico .bl { width: 36px; height: 36px; filter: drop-shadow(0 3px 6px rgba(0,0,0,.35)); }
.k.br.light { --b: #f1f1f1 !important; } .k.br.light .ico { color: #111; } .k.br.light .t { color: #111; text-shadow: none; }
.k.br.figma { --b: #1e1e1e !important; } .k.br.figma .ico { color: #a259ff; }
.k.br[style*="#302E31"] .ico { color: #fff; }
.k.img .ico { position: absolute; inset: 0; }
.k.img::before { content: ""; position: absolute; inset: 0; background: linear-gradient(transparent 45%, rgba(0,0,0,.75)); z-index: 1; }
.k.img .t { z-index: 2; }
.k.img .badge { position: absolute; width: 38px; height: 38px; left: 50%; top: 14px; transform: translateX(-50%); z-index: 1; filter: drop-shadow(0 6px 8px rgba(0,0,0,.5)); }
.k.img .onair { position: absolute; z-index: 2; top: 7px; left: 7px; display: none; align-items: center; gap: 4px; font-size: 9px; font-weight: 700; padding: 2px 6px 2px 5px; border-radius: 6px; background: #ff3b30; color: #fff; }
.k.img .onair::before { content: ""; width: 5px; height: 5px; border-radius: 50%; background: #fff; }
.k.img.on .onair { display: flex; }
.k.img.on { box-shadow: inset 0 0 0 2px #fff, 0 0 0 1px #ff3b30, 0 8px 18px -6px rgba(255,59,48,.6); }
.k.game .corner { position: absolute; z-index: 2; top: 7px; right: 7px; width: 22px; height: 22px; border-radius: 6px; display: grid; place-items: center; background: #171a21; color: #fff; }
.k.game .corner .bl { width: 14px; height: 14px; }
.k.np { grid-column: span 1; }
.k.np .ico { position: absolute; inset: 0; transition: transform .4s; }
.k.np .sp { position: absolute; right: 6px; top: 6px; width: 20px; height: 20px; border-radius: 50%; background: #000; color: #1ed760; display: grid; place-items: center; z-index: 2; }
.k.np .sp .bl { width: 20px; height: 20px; }
.k.np .prog { position: absolute; left: 8px; right: 8px; bottom: 8px; height: 3px; border-radius: 2px; background: rgba(255,255,255,.3); z-index: 2; }
.k.np .prog i { display: block; width: 38%; height: 100%; border-radius: 2px; background: #fff; animation: prog 30s linear infinite; }
.k.np.paused .prog i { animation-play-state: paused; }
@keyframes prog { to { width: 100%; } }
.k.np .eq { position: absolute; left: 8px; bottom: 16px; display: flex; gap: 2px; align-items: flex-end; height: 14px; z-index: 2; }
.k.np .eq i { width: 3px; background: #fff; border-radius: 2px; animation: eq .8s ease-in-out infinite alternate; height: 40%; }
.k.np .eq i:nth-child(2) { animation-delay: -.3s; } .k.np .eq i:nth-child(3) { animation-delay: -.55s; }
.k.np.paused .eq i { animation: none; height: 25%; }
@keyframes eq { from { height: 25%; } to { height: 100%; } }
.k.slash.on::before { content: ""; position: absolute; inset: 0; z-index: 1; background: linear-gradient(135deg, transparent 47%, #ff3b30 47% 53%, transparent 53%), rgba(0,0,0,.35); }
.k.slash.on .t { z-index: 2; }
.k.mute.on { background: radial-gradient(120% 100% at 30% 0%, #ff6b5f, #d70015 70%); }
.k.live .livepill { position: absolute; z-index: 2; top: 7px; left: 50%; transform: translateX(-50%); font-size: 9px; font-weight: 800; padding: 2px 7px; border-radius: 5px; background: #ff3b30; color: #fff; display: none; letter-spacing: .06em; }
.k.live.on .livepill { display: block; } .k.live.on { box-shadow: inset 0 0 0 2px #ff3b30, 0 0 22px -4px rgba(255,59,48,.8); animation: pulse 1.6s infinite; }
@keyframes pulse { 50% { box-shadow: inset 0 0 0 2px #ff3b30, 0 0 6px -2px rgba(255,59,48,.4); } }
.k.hue.on { background: radial-gradient(90% 90% at 50% 30%, #ffe08a, #f59e0b 60%, #b45309); }
.k.hue.on .t { color: #3b2400; text-shadow: none; }
.k.tm .ico, .k.ct .ico { top: 8px; } .k.tm .emo, .k.ct .emo { width: 26px !important; height: 26px !important; }
.k .big { position: absolute; left: 0; right: 0; top: 36px; text-align: center; font-size: 21px; font-weight: 750; font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.k.tm.on { box-shadow: inset 0 0 0 2px #30d158, 0 8px 18px -8px rgba(48,209,88,.6); }
.kl-strip { width: 772px; height: 54px; border-radius: 15px; display: grid; grid-template-columns: repeat(4, 1fr); background: linear-gradient(#0f0f12, #0a0a0c); box-shadow: inset 0 0 0 1px #1f1f24, inset 0 1px 0 rgba(255,255,255,.04); overflow: hidden; }
.kl-strip .seg { --v: 50; position: relative; display: grid; grid-template-columns: 34px 1fr; align-items: center; column-gap: 8px; padding: 0 14px; cursor: ew-resize; touch-action: none; }
.kl-strip .seg + .seg { box-shadow: inset 1px 0 0 #1f1f24; }
.kl-strip .si .emo { width: 30px; height: 30px; filter: drop-shadow(0 3px 5px rgba(0,0,0,.6)); }
.kl-strip .sbr { width: 26px; height: 26px; border-radius: 50%; background: #000; color: var(--b); display: grid; place-items: center; margin-left: 2px; }
.kl-strip .sbr .bl { width: 26px; height: 26px; }
.kl-strip .sl { display: flex; justify-content: space-between; font-size: 11.5px; } .kl-strip .sl b { font-weight: 650; } .kl-strip .sl em { font-style: normal; color: #9b9ba6; font-variant-numeric: tabular-nums; }
.kl-strip .bar { grid-column: 2; height: 4px; border-radius: 2px; background: #26262c; margin-top: 6px; }
.kl-strip .bar i { display: block; height: 100%; width: calc(var(--v) * 1%); border-radius: 2px; background: linear-gradient(90deg, #8e8e9a, #fff); }

/* ---- Windows ---- */
.kl-win { background: #0b0b0d; display: flex; flex-direction: column; }
.kw-title { height: 52px; flex: none; display: flex; align-items: center; gap: 10px; padding-left: 16px; background: #111114; box-shadow: inset 0 -1px 0 #1e1e23; font-size: 13px; }
.kw-title .logo { display: grid; grid-template-columns: repeat(3, 5px); gap: 2px; padding: 5px; border-radius: 6px; background: #0f766e; }
.kw-title .logo i { width: 5px; height: 4px; background: #fff; border-radius: 1px; } .kw-title .logo i.a { background: #fbbf24; }
.kw-title > b { font-weight: 700; margin-right: 8px; }
.kw-title .chip { display: flex; align-items: center; gap: 7px; height: 32px; padding: 0 10px; border-radius: 9px; background: #1a1a1f; box-shadow: inset 0 0 0 1px #26262c; font-weight: 600; font-size: 12.5px; }
.kw-title .chip em { font-style: normal; color: #7b7b86; font-weight: 500; } .kw-title .chip .bl { width: 15px; height: 15px; } .kw-title .chip .ms { color: #7b7b86; }
.kw-pages { display: flex; gap: 3px; padding: 3px; border-radius: 10px; background: #18181c; }
.kw-pages button { width: 28px; height: 26px; border-radius: 7px; font-weight: 650; font-size: 12px; color: #8a8a95; display: grid; place-items: center; }
.kw-pages button.cur { background: #2a2a31; color: #fff; }
.kw-title .sp { flex: 1; }
.kw-nav { display: flex; gap: 2px; }
.kw-nav button { position: relative; height: 34px; padding: 0 12px; border-radius: 9px; display: flex; align-items: center; gap: 7px; color: #9a9aa5; font-weight: 600; font-size: 12.5px; }
.kw-nav button.cur { color: #fff; background: #212127; }
.kw-nav em { font-style: normal; font-size: 10px; font-weight: 800; background: #ff3b30; color: #fff; border-radius: 8px; padding: 1px 5px; }
.caps { display: flex; height: 100%; margin-left: 8px; } .caps i { width: 46px; display: grid; place-items: center; color: #8a8a95; } .caps i .ms { width: 16px; height: 16px; } .caps i.x:hover { background: #c42b1c; color: #fff; }
.kw-body { flex: 1; display: flex; min-height: 0; }
.kl-win .pane { display: none; flex: 1; min-width: 0; } .kl-win .pane.show { display: flex; }
.kw-main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.kw-stage { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; background: radial-gradient(70% 90% at 50% 40%, #18181d, #0b0b0d 70%); }
.kw-stage .device { padding: 18px; border-radius: 28px; background: #050506; box-shadow: 0 0 0 1px #1e1e24, 0 40px 80px -30px #000, inset 0 1px 0 rgba(255,255,255,.05); display: flex; flex-direction: column; gap: 10px; transform: scale(.9); transform-origin: center; margin: -18px 0; }
.kw-stage .k { cursor: pointer; } .kw-stage .k.sel { outline: 2px solid #0a84ff; outline-offset: 3px; }
.kw-stage .tip { margin: 0; display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: #77777f; }
.insp { height: 248px; flex: none; background: #111114; box-shadow: inset 0 1px 0 #1e1e23; padding: 16px 20px; display: flex; flex-direction: column; gap: 12px; }
.ihead { display: flex; align-items: center; gap: 14px; }
.ipre .k { width: 60px; height: 60px; border-radius: 12px; } .ipre .k .emo { width: 32px !important; height: 32px !important; } .ipre .k.em .ico { top: 7px; } .ipre .k .t { font-size: 9px; bottom: 4px; }
.ipre [data-sel-icon] .bl { width: 30px; height: 30px; }
.ihead h3 { margin: 0; font-size: 17px; } .ihead p { margin: 2px 0 0; color: #8a8a95; font-size: 12.5px; }
.istate { margin-left: auto; display: flex; padding: 3px; border-radius: 10px; background: #1b1b20; }
.istate button, .segc button { height: 28px; padding: 0 12px; border-radius: 7px; font-size: 12px; font-weight: 600; color: #8f8f9a; white-space: nowrap; }
.istate button.cur, .segc button.cur { background: #2c2c33; color: #fff; }
.icols { display: grid; grid-template-columns: 1fr 1.5fr 1.2fr; gap: 22px; }
.icol { display: flex; flex-direction: column; gap: 7px; }
.icol label { font-size: 11.5px; font-weight: 600; color: #8a8a95; } .icol label + * { margin-bottom: 4px; }
.icol input, .ksel { height: 34px; border-radius: 9px; border: 0; background: #1b1b20; box-shadow: inset 0 0 0 1px #2a2a31; color: #fff; padding: 0 11px; font: inherit; font-size: 13px; outline: none; display: flex; align-items: center; gap: 8px; }
.ksel .ms { margin-left: auto; color: #7b7b86; } .le { width: 18px; height: 18px; }
.segc { display: flex; padding: 3px; border-radius: 10px; background: #1b1b20; gap: 2px; } .segc button { flex: 1; padding: 0 6px; }
.picks { display: grid; grid-template-columns: repeat(6, 1fr); gap: 6px; }
.picks .pick { height: 38px; border-radius: 9px; background: #1b1b20; display: grid; place-items: center; } .picks .pick:hover { background: #26262d; } .picks .emo { width: 26px; height: 26px; }
.chk { display: flex; align-items: center; gap: 8px; font-size: 12.5px !important; color: #d0d0d6 !important; font-weight: 500 !important; }
.chk .box { width: 18px; height: 18px; border-radius: 5px; background: #0a84ff; display: grid; place-items: center; } .chk .box .ms { width: 14px; height: 14px; color: #fff; }
.kw-lib { width: 320px; flex: none; background: #0f0f12; box-shadow: inset 1px 0 0 #1e1e23; display: flex; flex-direction: column; overflow-y: auto; padding: 12px; gap: 4px; scrollbar-width: thin; scrollbar-color: #2a2a31 transparent; }
.kw-lib .search { display: flex; align-items: center; gap: 8px; height: 36px; padding: 0 11px; border-radius: 10px; background: #1a1a1f; color: #7b7b86; margin-bottom: 6px; }
.kw-lib .search input { flex: 1; border: 0; background: none; color: #fff; font: inherit; font-size: 13px; outline: none; }
.cat summary { list-style: none; display: flex; align-items: center; gap: 10px; height: 40px; padding: 0 8px; border-radius: 10px; cursor: pointer; font-size: 13.5px; }
.cat summary::-webkit-details-marker { display: none; }
.cat summary:hover { background: #18181c; } .cat summary em { font-style: normal; color: #6c6c76; font-size: 12px; margin-left: auto; }
.cat .chev { color: #6c6c76; transition: transform .2s; } .cat[open] .chev { transform: rotate(180deg); }
.lb { width: 24px; height: 24px; border-radius: 7px; display: grid; place-items: center; color: #fff; flex: none;
  background: radial-gradient(120% 110% at 28% 8%, color-mix(in srgb, var(--b) 70%, #fff), var(--b) 55%, color-mix(in srgb, var(--b) 65%, #000)); }
.lb .bl { width: 14px; height: 14px; } .lb.sysb { background: #24242a; } .lb.sysb .emo { width: 17px; height: 17px; }
.lb.xl { width: 44px; height: 44px; border-radius: 12px; } .lb.xl .bl { width: 26px; height: 26px; }
.li { display: flex; align-items: center; gap: 10px; width: 100%; height: 34px; padding: 0 8px 0 18px; border-radius: 9px; font-size: 13px; color: #c9c9d1; text-align: left; }
.li .lb { width: 20px; height: 20px; border-radius: 6px; } .li .lb .bl { width: 12px; height: 12px; }
.li:hover { background: #18181c; color: #fff; } .li.cur { background: #0a84ff22; color: #fff; box-shadow: inset 0 0 0 1px #0a84ff88; }
.kw-lib .more { margin-top: 8px; height: 38px; border-radius: 10px; background: #18181c; display: flex; align-items: center; justify-content: center; gap: 8px; font-size: 13px; font-weight: 600; color: #c9c9d1; }
.kw-page { flex-direction: column; gap: 14px; padding: 26px 34px; overflow-y: auto; }
.kw-page h2 { margin: 0 0 4px; font-size: 26px; letter-spacing: -.02em; }
.kcard { display: flex; align-items: center; gap: 14px; padding: 16px 18px; border-radius: 16px; background: #131316; box-shadow: inset 0 0 0 1px #212127; }
.kcard b { font-size: 14.5px; } .kcard p { margin: 3px 0 0; color: #8a8a95; font-size: 13px; display: flex; align-items: center; gap: 7px; }
.kcard > div { flex: 1; min-width: 0; }
.kcard.warn { box-shadow: inset 0 0 0 1px #ff9f0a88; background: linear-gradient(90deg, #2a1d0b, #131316 60%); }
.kci .emo { width: 42px; height: 42px; filter: drop-shadow(0 6px 8px rgba(0,0,0,.5)); }
.kcard code { font-size: 12px; background: #1f1f25; padding: 2px 6px; border-radius: 6px; color: #e5e5ea; }
.kbtn { height: 36px; padding: 0 16px; border-radius: 10px; background: #0a84ff; color: #fff !important; font-weight: 650; font-size: 13px; display: inline-flex; align-items: center; gap: 8px; }
.kbtn.ghost { background: #222228; } .kbtn.big { align-self: flex-start; height: 42px; }
.kgrid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; } .kcard.dev { flex-wrap: wrap; } .kcard.dev .segc { flex: 1 1 100%; }
.kstore { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.kcard.tbl { flex-direction: column; align-items: stretch; gap: 0; padding: 6px 18px; }
.tr { display: grid; grid-template-columns: 70px 130px 160px 1fr; align-items: center; padding: 12px 0; font-size: 13.5px; box-shadow: inset 0 -1px 0 #212127; }
.tr:last-child { box-shadow: none; } .tt { color: #77777f; font-variant-numeric: tabular-nums; } .tk { display: flex; gap: 8px; align-items: center; font-weight: 600; }
.tr .ok { color: #30d158; } .tr .bad { color: #ff6961; }
.kcard.set .tog { width: 46px; height: 28px; border-radius: 14px; background: #2c2c33; position: relative; } .kcard.set .tog i { position: absolute; left: 3px; top: 3px; width: 22px; height: 22px; border-radius: 50%; background: #fff; transition: transform .2s; }
.kcard.set .tog.on { background: #30d158; } .kcard.set .tog.on i { transform: translateX(18px); }
"""
