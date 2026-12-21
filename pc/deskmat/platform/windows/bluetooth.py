"""Bluetooth on or off, through Windows' radio switch (the same one as in Quick Settings).

Python has no Windows Runtime built in, so this asks Windows PowerShell 5.1, which has. Each call
takes a second or so; callers keep the answer for a while.
"""
from __future__ import annotations

import subprocess

_NO_WINDOW = 0x08000000

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) {
  $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
[Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Radios.RadioState, Windows.System.Devices, ContentType = WindowsRuntime] | Out-Null
Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
$radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$bt = $radios | Where-Object { $_.Kind -eq 'Bluetooth' } | Select-Object -First 1
if (-not $bt) { 'none'; exit }
$want = 'WANT'
if ($want -ne '') {
  Await ($bt.SetStateAsync([Windows.Devices.Radios.RadioState]::$want)) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
  Start-Sleep -Milliseconds 300
}
[string]$bt.State
"""


def run(on: bool | None = None, timeout: float = 20.0) -> bool | None:
    """Switches Bluetooth on or off ([on] None = only ask). Returns whether it is on now; None when the
    PC has no Bluetooth or Windows didn't answer."""
    script = _SCRIPT.replace("WANT", "" if on is None else ("On" if on else "Off"))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                           capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    state = (r.stdout or "").strip().splitlines()[-1:] or [""]
    state = state[0].strip().lower()
    if state == "on":
        return True
    if state in ("off", "disabled"):
        return False
    return None
