# DeskMat: build both apps, install them, and start everything - one script.
#   Right-click > "Run with PowerShell", or in a terminal in the DeskMat folder:
#   powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1              build, install, start
#   powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1 -SkipBuild   install what is already in dist\
#   powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1 -NoPhone     leave the phone alone
# 1. builds the phone app (.apk) and the Windows app (Setup.exe)         (scripts\run.ps1 apps)
# 2. closes DeskMat and takes the old Edge "DeskMat" pin off the taskbar
# 3. installs the Windows app (quietly; Windows may ask once for the Wi-Fi firewall rule)
# 4. installs the phone app on a phone plugged in with USB debugging (or on Wi-Fi debugging)
# 5. gets the assistant ready (scripts\start-assistant.ps1: Ollama on the GPU) and opens the DeskMat window
# Your deck, pairing and settings live in %APPDATA%\DeskMat and are not touched.
param([switch]$SkipBuild, [switch]$NoPhone)
$root = Split-Path -Parent $PSScriptRoot          # the DeskMat folder (this script is in scripts\)
function Say($text, $color = "Cyan") { Write-Host $text -ForegroundColor $color }
function Fail($text) { Write-Host "`n$text" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

$version = [regex]::Match((Get-Content (Join-Path $root "pc\deskmat\__init__.py") -Raw), '\d+\.\d+\.\d+').Value
$dist = Join-Path $root "dist"
$setup = Join-Path $dist "DeskMat-$version-Setup.exe"
$apk = Join-Path $dist "DeskMat-$version.apk"
$installed = Join-Path $env:LOCALAPPDATA "Programs\DeskMat\DeskMat.exe"
Say "DeskMat $version`n"

# ---- 1. build ---------------------------------------------------------------------------------------------
if ($SkipBuild) {
    Say "[1/5] Skipping the build (using dist\)."
} else {
    Say "[1/5] Building the phone app and the Windows app (several minutes the first time)..."
    $env:DESKMAT_NO_OPEN = "1"
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run.ps1") apps
    $code = $LASTEXITCODE
    Remove-Item Env:DESKMAT_NO_OPEN -ErrorAction SilentlyContinue
    if ($code) { Fail "The build stopped (see above). Copy the red lines and send them to Claude." }
}
if (-not (Test-Path $setup)) {
    Fail "dist\DeskMat-$version-Setup.exe isn't there. Install Inno Setup 6 (free, https://jrsoftware.org/isdl.php) and run this again."
}
Say "     OK" "Green"

# ---- 2. close DeskMat, unpin the old Edge window ----------------------------------------------------------
Say "`n[2/5] Closing DeskMat and taking the old Edge pin off the taskbar..."
if (Test-Path $installed) {
    $q = Start-Process $installed -ArgumentList "--quit" -PassThru -ErrorAction SilentlyContinue
    if ($q) { $q | Wait-Process -Timeout 15 -ErrorAction SilentlyContinue }
}
Get-Process -Name DeskMat -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match '-m deskmat' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
# Edge windows of the old DeskMat page (they belong to DeskMat's old way of opening, not to your browsing).
Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match '--app=http://127\.0\.0\.1:87' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

$pins = Join-Path $env:APPDATA "Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar"
$leftPinned = $false
if (Test-Path $pins) {
    $ws = New-Object -ComObject WScript.Shell
    $shell = New-Object -ComObject Shell.Application
    Get-ChildItem $pins -Filter *.lnk | ForEach-Object {
        $lnk = $ws.CreateShortcut($_.FullName)
        $old = ($lnk.TargetPath -match 'msedge\.exe$') -and ($lnk.Arguments -match '127\.0\.0\.1:87|DeskMat' -or $_.BaseName -match 'DeskMat')
        if ($old) {
            $item = $shell.Namespace($pins).ParseName($_.Name)
            $verb = $item.Verbs() | Where-Object { ($_.Name -replace '&', '') -match 'Unpin from taskbar' } | Select-Object -First 1
            if ($verb) { $verb.DoIt(); Start-Sleep -Milliseconds 500 }
            if (Test-Path $_.FullName) { $leftPinned = $true }
            else { Say "     Unpinned the old Edge one ($($_.BaseName))." "Green" }
        }
    }
}
if ($leftPinned) { Say "     The old Edge pin is still there: right-click it > Unpin from taskbar." "Yellow" }
Say "     OK" "Green"

# ---- 3. install the Windows app -----------------------------------------------------------------------------
Say "`n[3/5] Installing DeskMat $version on this PC..."
$p = Start-Process $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS" -Wait -PassThru
if ($p.ExitCode -ne 0 -or -not (Test-Path $installed)) { Fail "The installer stopped (code $($p.ExitCode)). Run dist\DeskMat-$version-Setup.exe yourself to see why." }
Say "     Installed in $([IO.Path]::GetDirectoryName($installed))" "Green"

# ---- 4. the phone app -----------------------------------------------------------------------------------------
Say "`n[4/5] The phone app..."
if ($NoPhone) {
    Say "     Skipped (-NoPhone)."
} elseif (-not (Test-Path $apk)) {
    Say "     dist\DeskMat-$version.apk isn't there: install it from the DeskMat window > Phones later." "Yellow"
} else {
    $adb = @("C:\platform-tools\adb.exe", (Join-Path $env:LOCALAPPDATA "Android\Sdk\platform-tools\adb.exe")) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $adb) { $adb = (Get-Command adb -ErrorAction SilentlyContinue).Source }
    if (-not $adb) {
        Say "     adb wasn't found: install it from the DeskMat window > Phones > Install the app on the phone." "Yellow"
    } else {
        $phones = (& $adb devices) | Where-Object { $_ -match "`tdevice$" }
        if (-not $phones) {
            Say "     No phone is connected (USB debugging on, or Wireless debugging): install it later from the DeskMat window > Phones." "Yellow"
        } else {
            $out = (& $adb install -r $apk 2>&1) -join " "
            if ($out -match "Success") { Say "     Installed on the phone." "Green" }
            elseif ($out -match "UPDATE_INCOMPATIBLE|signatures do not match") {
                Say "     The phone has DeskMat signed by another PC. Uninstall it on the phone (you'll pair again), then run: .\scripts\build-and-install.ps1 -SkipBuild" "Yellow"
            } else { Say "     The phone said: $out" "Yellow" }
        }
    }
}

# ---- 5. the assistant, and the window ---------------------------------------------------------------------
Say "`n[5/5] Getting the assistant ready and starting DeskMat..."
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "start-assistant.ps1") -NoPause
Start-Sleep -Seconds 3
Start-Process $installed                     # DeskMat is running: this opens its window

Say "`nAll done." "Green"
Say "Pin it: right-click DeskMat's button on the taskbar > Pin to taskbar (Windows doesn't let scripts pin)."
Say "Then: Ctrl+Space anywhere for the assistant (tap to type, hold to talk)."
Read-Host "`nPress Enter to close"
