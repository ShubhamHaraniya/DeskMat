"""Master volume and microphone mute through Windows Core Audio (IAudioEndpointVolume).

The COM interfaces are declared here directly with comtypes, so DeskMat does not depend
on a third-party wrapper whose API changes between versions.
"""
from __future__ import annotations

import ctypes
from ctypes import HRESULT, POINTER, Structure, c_float, c_ushort, c_void_p, c_wchar_p
from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPWSTR, UINT

import comtypes
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, IUnknown

E_RENDER, E_CAPTURE = 0, 1
E_CONSOLE = 0


class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(UINT), "pnChannelCount")),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel",
                  (["in"], c_float, "fLevelDB"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar",
                  (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float), "pfLevelDB")),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevel",
                  (["in"], UINT, "nChannel"), (["in"], c_float, "fLevelDB"),
                  (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar",
                  (["in"], UINT, "nChannel"), (["in"], c_float, "fLevel"),
                  (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevel",
                  (["in"], UINT, "nChannel"), (["out"], POINTER(c_float), "pfLevelDB")),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar",
                  (["in"], UINT, "nChannel"), (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL, "bMute"), (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL), "pbMute")),
        COMMETHOD([], HRESULT, "GetVolumeStepInfo",
                  (["out"], POINTER(UINT), "pnStep"), (["out"], POINTER(UINT), "pnStepCount")),
        COMMETHOD([], HRESULT, "VolumeStepUp", (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "VolumeStepDown", (["in"], POINTER(GUID), "pguidEventContext")),
        COMMETHOD([], HRESULT, "QueryHardwareSupport", (["out"], POINTER(DWORD), "pdwHardwareSupportMask")),
        COMMETHOD([], HRESULT, "GetVolumeRange",
                  (["out"], POINTER(c_float), "pflVolumeMindB"), (["out"], POINTER(c_float), "pflVolumeMaxdB"),
                  (["out"], POINTER(c_float), "pflVolumeIncrementdB")),
    ]


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", DWORD)]


class PROPVARIANT(Structure):
    # vt, three reserved words, then the value (a string pointer for VT_LPWSTR) and padding to 24 bytes on x64.
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                ("pwszVal", c_wchar_p), ("pad", c_void_p)]


class IPropertyStore(IUnknown):
    _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(DWORD), "cProps")),
        COMMETHOD([], HRESULT, "GetAt", (["in"], DWORD, "iProp"), (["out"], POINTER(PROPERTYKEY), "pkey")),
        COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY), "key"), (["out"], POINTER(PROPVARIANT), "pv")),
        COMMETHOD([], HRESULT, "SetValue", (["in"], POINTER(PROPERTYKEY), "key"), (["in"], POINTER(PROPVARIANT), "pv")),
        COMMETHOD([], HRESULT, "Commit"),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Activate",
                  (["in"], POINTER(GUID), "iid"), (["in"], DWORD, "dwClsCtx"),
                  (["in"], c_void_p, "pActivationParams"), (["out"], POINTER(POINTER(IUnknown)), "ppInterface")),
        COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD, "stgmAccess"),
                  (["out"], POINTER(POINTER(IPropertyStore)), "ppProperties")),
        COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR), "ppstrId")),
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD), "pdwState")),
    ]


class IMMDeviceCollection(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(UINT), "pcDevices")),
        COMMETHOD([], HRESULT, "Item", (["in"], UINT, "nDevice"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
    ]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], DWORD, "dataFlow"), (["in"], DWORD, "dwStateMask"),
                  (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices")),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], DWORD, "dataFlow"), (["in"], DWORD, "role"),
                  (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint")),
        COMMETHOD([], HRESULT, "GetDevice", (["in"], LPCWSTR, "pwstrId"),
                  (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
        COMMETHOD([], HRESULT, "RegisterEndpointNotificationCallback", (["in"], c_void_p, "pClient")),
        COMMETHOD([], HRESULT, "UnregisterEndpointNotificationCallback", (["in"], c_void_p, "pClient")),
    ]


CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")


def endpoint_volume(flow: int = E_RENDER) -> IAudioEndpointVolume:
    """The default speaker (E_RENDER) or microphone (E_CAPTURE). Looked up on every call
    so that switching the default device in Windows is picked up immediately."""
    enumerator = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)
    device = enumerator.GetDefaultAudioEndpoint(flow, E_CONSOLE)
    unk = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return unk.QueryInterface(IAudioEndpointVolume)


def get_volume() -> int:
    return round(endpoint_volume().GetMasterVolumeLevelScalar() * 100)


def set_volume(percent: int, unmute: bool = True, flow: int = E_RENDER) -> int:
    level = max(0, min(100, int(percent)))
    ev = endpoint_volume(flow)
    ev.SetMasterVolumeLevelScalar(level / 100.0, None)
    if unmute and level > 0 and ev.GetMute():
        ev.SetMute(False, None)
    return level


def change_volume(delta: int) -> int:
    # Turning the volume down while muted keeps it muted; turning it up unmutes.
    return set_volume(get_volume() + delta, unmute=delta > 0)


def get_level(flow: int = E_RENDER) -> int:
    return round(endpoint_volume(flow).GetMasterVolumeLevelScalar() * 100)


def set_mute(muted: bool | None, flow: int = E_RENDER) -> bool:
    """muted=None toggles. Returns the new mute state."""
    ev = endpoint_volume(flow)
    new = (not bool(ev.GetMute())) if muted is None else bool(muted)
    ev.SetMute(new, None)
    return new


# ---- choosing the default speaker / microphone ------------------------------------------------------
DEVICE_STATE_ACTIVE = 0x1
STGM_READ = 0
PKEY_Device_FriendlyName = PROPERTYKEY(GUID("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)
_ole32 = ctypes.OleDLL("ole32")


def _enumerator() -> IMMDeviceEnumerator:
    return comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)


def _friendly_name(device) -> str:
    try:
        store = device.OpenPropertyStore(STGM_READ)
        pv = store.GetValue(ctypes.byref(PKEY_Device_FriendlyName))
        try:
            return pv.pwszVal or ""
        finally:
            _ole32.PropVariantClear(ctypes.byref(pv))
    except comtypes.COMError:
        return ""


def list_devices(flow: int) -> list[dict]:
    e = _enumerator()
    try:
        default_id = e.GetDefaultAudioEndpoint(flow, E_CONSOLE).GetId()
    except comtypes.COMError:
        default_id = None
    coll = e.EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE)
    out = []
    for i in range(coll.GetCount()):
        d = coll.Item(i)
        dev_id = d.GetId()
        out.append({"id": dev_id, "name": _friendly_name(d) or dev_id, "default": dev_id == default_id})
    return out


class IPolicyConfig(IUnknown):
    """Undocumented, but the interface Windows' own Sound settings use to change the default device."""
    _iid_ = GUID("{F8679F50-850A-41CF-9C72-430F290290C8}")
    _methods_ = [COMMETHOD([], HRESULT, f"_unused{i}") for i in range(10)] + [
        COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], LPCWSTR, "wszDeviceId"), (["in"], DWORD, "eRole")),
        COMMETHOD([], HRESULT, "SetEndpointVisibility", (["in"], LPCWSTR, "wszDeviceId"), (["in"], BOOL, "bVisible")),
    ]


CLSID_PolicyConfigClient = GUID("{870AF99C-171D-4F9E-AF0D-E63DF40C2BC9}")


def set_default_device(device_id: str) -> None:
    policy = comtypes.CoCreateInstance(CLSID_PolicyConfigClient, IPolicyConfig, CLSCTX_ALL)
    for role in (0, 1, 2):          # console, multimedia, communications
        policy.SetDefaultEndpoint(device_id, role)


# ---- one app's volume (audio sessions) ------------------------------------------------------------
class ISimpleAudioVolume(IUnknown):
    _iid_ = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
    _methods_ = [
        COMMETHOD([], HRESULT, "SetMasterVolume", (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "ctx")),
        COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL, "bMute"), (["in"], POINTER(GUID), "ctx")),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL), "pbMute")),
    ]


class IAudioSessionControl2(IUnknown):
    _iid_ = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
    # IAudioSessionControl's nine methods first (not called here), then IAudioSessionControl2's.
    _methods_ = [COMMETHOD([], HRESULT, f"_ctl{i}") for i in range(9)] + [
        COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(LPWSTR), "id")),
        COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(LPWSTR), "id")),
        COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD), "pid")),
        COMMETHOD([], HRESULT, "IsSystemSoundsSession"),
        COMMETHOD([], HRESULT, "SetDuckingPreference", (["in"], BOOL, "optOut")),
    ]


class IAudioSessionEnumerator(IUnknown):
    _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(ctypes.c_int), "count")),
        COMMETHOD([], HRESULT, "GetSession", (["in"], ctypes.c_int, "n"), (["out"], POINTER(POINTER(IUnknown)), "session")),
    ]


class IAudioSessionManager2(IUnknown):
    _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetAudioSessionControl", (["in"], c_void_p, "guid"), (["in"], DWORD, "flags"),
                  (["out"], POINTER(c_void_p), "ctl")),
        COMMETHOD([], HRESULT, "GetSimpleAudioVolume", (["in"], c_void_p, "guid"), (["in"], DWORD, "flags"),
                  (["out"], POINTER(c_void_p), "vol")),
        COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(IAudioSessionEnumerator)), "e")),
    ]


def app_sessions(exe: str, exe_of_pid) -> list:
    """The ISimpleAudioVolume of every sound session of the app on the default speakers."""
    device = _enumerator().GetDefaultAudioEndpoint(E_RENDER, E_CONSOLE)
    mgr = device.Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None).QueryInterface(IAudioSessionManager2)
    sessions = mgr.GetSessionEnumerator()
    out = []
    for i in range(sessions.GetCount()):
        s = sessions.GetSession(i)
        try:
            pid = s.QueryInterface(IAudioSessionControl2).GetProcessId()
        except comtypes.COMError:
            continue
        if pid and exe_of_pid(pid) == exe:
            out.append(s.QueryInterface(ISimpleAudioVolume))
    return out
