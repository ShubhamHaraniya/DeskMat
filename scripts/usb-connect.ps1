# Manually sets up the USB tunnel (the PC app normally does this by itself every 3 seconds).
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\usb-connect.ps1 [-Port 8765]
param([int]$Port = 8765)

$adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
if (-not $adb) {
    $candidate = Join-Path $env:LOCALAPPDATA "Android\Sdk\platform-tools\adb.exe"
    if (Test-Path $candidate) { $adb = $candidate }
}
if (-not $adb) {
    Write-Host "adb not found. Install Android platform-tools and add the folder to PATH." -ForegroundColor Red
    exit 1
}

& $adb devices
& $adb reverse "tcp:$Port" "tcp:$Port"
if ($LASTEXITCODE -eq 0) {
    Write-Host "USB tunnel ready: the phone's 127.0.0.1:$Port now reaches this PC." -ForegroundColor Green
    & $adb reverse --list
} else {
    Write-Host "adb reverse failed. Is the phone plugged in with USB debugging allowed?" -ForegroundColor Yellow
}
