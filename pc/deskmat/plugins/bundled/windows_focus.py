"""Quiet time on Windows: notification banners on or off, and Focus.

Windows has no official switch that other programs may flip for "Do not disturb", so this plugin turns
the setting "Notifications from apps and other senders" (Settings > System > Notifications) on and off,
which silences the same banners. "Open Focus" opens the Focus page, where a focus session starts with
one click.
"""
import sys

from deskmat.plugin import Plugin, PluginError, choice

KEY = r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"
VALUE = "ToastEnabled"

plugin = Plugin("Windows Focus", description="Notification banners on/off, and the Focus settings.",
                author="DeskMat")


def _winreg():
    if sys.platform != "win32":
        raise PluginError("this works on Windows only")
    import winreg
    return winreg


def banners_on() -> bool:
    winreg = _winreg()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return bool(winreg.QueryValueEx(k, VALUE)[0])
    except FileNotFoundError:
        return True


def set_banners(on: bool) -> None:
    winreg = _winreg()
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, VALUE, 0, winreg.REG_DWORD, 1 if on else 0)
    import ctypes
    # Tell running programs that a setting changed (the notification service reads it again).
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Notifications", 0x0002, 1000, None)


@plugin.action("notifications", "Windows: notification banners",
               hint="If banners still show, some PCs notice the change only after signing out and in again.", fields=[
    choice("do", "Do", [("toggle", "Switch on/off"), ("off", "Off (quiet)"), ("on", "On")])])
def notifications(args, ctx):
    on = {"on": True, "off": False}.get(args["do"], not banners_on())
    set_banners(on)
    return "Notifications on" if on else "Notifications off"


@plugin.action("focus", "Windows: open Focus")
def focus(args, ctx):
    ctx.run({"type": "open_url", "url": "ms-settings:focus"})


@plugin.status("quiet", "Windows: notifications off?", every=5)
def quiet(args, ctx):
    off = not banners_on()
    return {"on": off, "sub": "quiet" if off else "notifications on"}
