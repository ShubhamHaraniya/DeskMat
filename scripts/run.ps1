# DeskMat: one script for everything you run day to day.
#   Right-click this file > "Run with PowerShell", or in a terminal in the DeskMat folder:
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1            (shows a menu)
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1 pc         (or: design, phone, test, apps)
param([string]$Task = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot          # the DeskMat folder (this script is in scripts\)
$venv = Join-Path $root "pc\.venv"
$py = Join-Path $venv "Scripts\python.exe"

function Say($text, $color = "Cyan") { Write-Host $text -ForegroundColor $color }
function Fail($text) { Write-Host "`n$text" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

function Open-Design {
    $file = Join-Path $root "design\prototype-springboard-v2.html"
    if (-not (Test-Path $file)) { Fail "Not found: $file" }
    Say "Opening the Springboard prototype in your browser..."
    Start-Process $file
}

function Get-Python {
    if (Test-Path $py) {
        # A new version can need new packages: install them when requirements.txt changed since the last time.
        $req = Join-Path $root "pc\requirements.txt"
        $stamp = Join-Path $venv ".requirements-hash"
        $hash = (Get-FileHash $req).Hash
        if (-not (Test-Path $stamp) -or (Get-Content $stamp -Raw).Trim() -ne $hash) {
            Say "Updating the Python packages (requirements.txt changed)..."
            & $py -m pip install -r $req -q
            if (-not $LASTEXITCODE) { Set-Content $stamp $hash }
        }
        return
    }
    $sys = Get-Command python -ErrorAction SilentlyContinue
    if (-not $sys) { Fail "Python was not found. Install Python 3.12 from python.org and tick 'Add python.exe to PATH'." }
    Say "First run: making a Python environment in pc\.venv (takes a minute)..."
    & python -m venv $venv
    & $py -m pip install --upgrade pip -q
    & $py -m pip install -r (Join-Path $root "pc\requirements.txt") -q
    & $py -m pip install -r (Join-Path $root "pc\requirements-dev.txt") -q
    if ($LASTEXITCODE) { Fail "Installing the Python packages failed. See the messages above." }
    Set-Content (Join-Path $venv ".requirements-hash") (Get-FileHash (Join-Path $root "pc\requirements.txt")).Hash
}

function Start-PC {
    Get-Python
    Say "Starting DeskMat on this PC. Close this window to stop it."
    Push-Location (Join-Path $root "pc")
    try { & $py -m deskmat } finally { Pop-Location }
}

function Install-Phone {
    Get-Android
    Say "Plug in the phone with USB debugging on. Building and installing (the first build takes several minutes)..."
    Push-Location (Join-Path $root "android")
    try { & .\gradlew.bat installDebug } finally { Pop-Location }
    if ($LASTEXITCODE) { Fail "The Android build failed. Copy the red lines above and send them to Claude." }
    Say "Installed. Open DeskMat on the phone." "Green"
}

function Get-Android {
    $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { "$env:LOCALAPPDATA\Android\Sdk" }
    if (-not (Test-Path $sdk)) { Fail "The Android SDK was not found. Install Android Studio once, open the android folder in it, and let it finish setting up." }
    if (-not $env:JAVA_HOME) {
        $jbr = "$env:ProgramFiles\Android\Android Studio\jbr"
        if (Test-Path $jbr) { $env:JAVA_HOME = $jbr } else { Fail "Java was not found. Install Android Studio (it includes Java)." }
    }
    $local = Join-Path $root "android\local.properties"
    if (-not (Test-Path $local)) { "sdk.dir=$($sdk -replace '\\', '\\')" | Set-Content $local -Encoding ascii }
}

# Makes both apps for installing: the phone app (.apk) and the Windows app (Setup.exe and a portable .zip).
function Make-Apps {
    $version = [regex]::Match((Get-Content (Join-Path $root "pc\deskmat\__init__.py") -Raw), '\d+\.\d+\.\d+').Value
    $dist = Join-Path $root "dist"
    New-Item -ItemType Directory -Force $dist | Out-Null

    Say "1/2  The phone app (takes a few minutes the first time)..."
    Get-Android
    Push-Location (Join-Path $root "android")
    try { & .\gradlew.bat assembleRelease } finally { Pop-Location }
    if ($LASTEXITCODE) { Fail "The phone app didn't build. Copy the red lines above and send them to Claude." }
    $apk = Join-Path $root "android\app\build\outputs\apk\release\app-release.apk"
    if (-not (Test-Path $apk)) { Fail "The phone app built, but $apk is missing." }
    Get-ChildItem $dist -Filter "DeskMat-*.apk" | ForEach-Object { Remove-Item $_.FullName -Force -ErrorAction SilentlyContinue }
    Copy-Item $apk (Join-Path $dist "DeskMat-$version.apk") -Force
    Say "     dist\DeskMat-$version.apk" "Green"

    Say "2/2  The Windows app..."
    Get-Python
    & $py -m pip install -r (Join-Path $root "pc\requirements-build.txt") -q
    if ($LASTEXITCODE) { Fail "Installing PyInstaller failed. See the messages above." }
    Push-Location (Join-Path $root "pc")
    try { & $py packaging\build.py } finally { Pop-Location }
    if ($LASTEXITCODE) { Fail "The Windows app didn't build. Copy the red lines above and send them to Claude." }
    $setup = Join-Path $dist "DeskMat-$version-Setup.exe"
    if (Test-Path $setup) { Say "     dist\DeskMat-$version-Setup.exe" "Green" }
    else { Say "     Only the portable zip was made. For DeskMat-$version-Setup.exe, install Inno Setup 6 (free) from https://jrsoftware.org/isdl.php and run this again." "Yellow" }
    Say "     dist\DeskMat-$version-portable.zip" "Green"
    Say "`nDone. The Windows app also carries the phone app, so it can install it on a phone for you." "Green"
    if (-not $env:DESKMAT_NO_OPEN) { Start-Process $dist }
}

function Run-Tests {
    Get-Python
    Say "PC tests..."
    Push-Location (Join-Path $root "pc")
    try { & $py -m pytest -q } finally { Pop-Location }
    Say "Android unit tests..."
    Push-Location (Join-Path $root "android")
    try { & .\gradlew.bat testDebugUnitTest } finally { Pop-Location }
}

if (-not $Task) {
    Say "`nDeskMat"
    Write-Host "  1  Open the new design (Springboard prototype)"
    Write-Host "  2  Run DeskMat on this PC"
    Write-Host "  3  Build the Android app and install it on the plugged-in phone"
    Write-Host "  4  Run all tests"
    Write-Host "  5  Make both apps for installing (phone .apk + Windows Setup.exe)"
    $Task = Read-Host "`nType a number"
}
switch ($Task) {
    { $_ -in "1", "design" } { Open-Design }
    { $_ -in "2", "pc" } { Start-PC }
    { $_ -in "3", "phone" } { Install-Phone }
    { $_ -in "4", "test" } { Run-Tests }
    { $_ -in "5", "apps" } { Make-Apps }
    default { Fail "Unknown choice: $Task" }
}
