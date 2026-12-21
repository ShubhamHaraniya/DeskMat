# Writing a DeskMat plugin

A plugin is one Python file. It can add actions (things a button does), live values (numbers for gauge, bar, graph and
number tiles) and statuses (a button's label, icon, colour or on/off look, kept up to date). Both appear in the PC window and in the phone's editor, with a form built from the fields you list.

> A plugin runs with your full Windows rights. Only switch on plugins you wrote or trust.

## Quick start

1. Open DeskMat from the tray and go to **Plugins → New plugin**. This creates `my_plugin.py` in
   `%APPDATA%\DeskMat\plugins`.
2. Switch it on. Go to **Deck**, pick a button, and choose "Say hello" under **Action**. Press **Test on this PC**.
3. Edit the file, then press **Reload** on the Plugins page.

## Example

```python
"""dice.py"""
import random
from deskmat.plugin import Plugin, PluginError, number, switch

plugin = Plugin("Dice", description="Roll dice from your deck", version="1.0", author="You",
                settings=[switch("loud", "Shout the result")])


@plugin.action("roll", "Roll dice", fields=[number("sides", "Sides", default=6, min=2, max=100)])
def roll(args, ctx):
    result = random.randint(1, int(args["sides"]))
    ctx.log.info("rolled %s", result)
    if result == 1:
        raise PluginError("You rolled a 1!")            # the button fails, and the phone shows this text
    return f"{result}{'!!!' if ctx.settings['loud'] else ''}"   # a returned string is shown on the phone


@plugin.metric("luck", "Today's luck", unit="%", max=100, every=5)
def luck(settings):
    return random.random() * 100
```

The file name is the plugin's id, so this action has the type `dice.roll` and the live value has the key `dice.luck`.
In `config.json` the action looks like `{"type": "dice.roll", "sides": 20}`.

## Reference

**`Plugin(name, description="", version="1.0", author="", settings=())`**: create exactly one, called `plugin`.
Write the name and description as plain strings. DeskMat reads them without running the file while the plugin is off.

**`@plugin.action(name, label, fields=(), hint="")`**: the function receives `(args, ctx)`.
- `args` holds every field, already checked and filled in with defaults.
- Return a string to show it on the phone, or nothing.
- Raise `PluginError("…")` for expected problems. Any other exception also fails the button, and its traceback goes to the Log page.
- It runs on a worker thread, so waiting for a network reply is fine. Always set timeouts.

**`ctx`**

| | |
|---|---|
| `ctx.settings` | The plugin's settings, with defaults filled in |
| `ctx.log` | A standard Python logger; its output is on the Log page |
| `ctx.run(action)` | Runs any other action, e.g. `ctx.run({"type": "media", "op": "next"})` |
| `ctx.device` | The id of the phone that pressed the button |
| `ctx.platform` | Keyboard, mouse, clipboard, volume, brightness and window functions; see `pc/deskmat/platform/base.py` |
| `ctx.variables` | The deck's variables: `.get(name)`, `.set(name, value)` (shown on buttons as `{name}`) |
| `ctx.sleep(seconds)` | Waits, but ends at once when the press is stopped (pressed again, Stop everything, or the time limit) |
| `ctx.save_setting(key, value)` | Changes and saves one of the plugin's own settings, e.g. a token received after signing in (secrets stay encrypted) |

**`@plugin.metric(name, label, unit="", max=0, every=2)`**: the function receives the settings and returns a number, or `None`
for "no value". It is called every `every` seconds in the background, and only while something shows live values.
`max=0` means there is no natural maximum.

**`@plugin.status(name, label, fields=(), every=5, hint="")`**: the function receives `(args, ctx)` and returns a label, or a
dict with any of `label`, `sub`, `icon`, `bg`, `fg`, `on`. A tile uses it with `"live": {"source": "<plugin>.<name>",
"args": {…}}`; it runs every `every` seconds while a phone is connected. In `ctx` here, `run` and `device` are not available.

```python
@plugin.status("unread", "Unread mail", every=60)
def unread(args, ctx):
    n = check_mail(ctx.settings)          # your code
    return {"label": f"{n} unread", "on": n > 0}
```

**Fields**: the first two arguments are always the key and the label.

| Field | Extra arguments | Value |
|---|---|---|
| `text`, `multiline` | `default`, `hint`, `required` | string |
| `number` | `default`, `min`, `max`, `hint` | int or float |
| `choice` | `options=[("value", "Shown text"), …]`, `default`, `hint` | string |
| `switch` | `default`, `hint` | bool |
| `secret` | `hint` | string; only allowed in `settings` |

## Good to know

- **Secrets** are encrypted with your Windows account in `%APPDATA%\DeskMat\plugins.json` (on other systems they are plain text). They are not sent to phones, shown again in the
  window, or put in backups. Action fields, however, are part of the deck, so phones and backups do contain them.
- **Names** use letters, digits and `_`, for the file as well as for actions and live values.
- **Third-party packages** work only when you run DeskMat from source, with the package installed in the same Python environment.
  The installed app has Python's standard library (without tkinter) and what DeskMat itself uses, such as `aiohttp`.
- **Time limit**: a press is stopped after `server.action_timeout` seconds (default 120). Long work should call
  `ctx.sleep()` or check in between, so stopping it works at once.
- **Loading** has 10 seconds. Don't connect to anything at import time; do it in the action.
- **Dry run** (`--dry-run`) only replaces keyboard, volume and app control. Plugin code really runs.
- A button that uses a plugin which is off or missing shows an error when pressed. Nothing else breaks.

The built-in plugins in `pc/deskmat/plugins/bundled/` are good examples: `http_request.py` (short), `home_assistant.py`
(settings and a live value), `obs.py` (a WebSocket connection), `spotify.py` (signing in with `save_setting`, and a status),
`meetings.py` (mute in Teams, Zoom and Discord), `hue.py`, `twitch.py` and `windows_focus.py`.
