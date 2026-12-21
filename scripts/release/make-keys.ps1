# Makes the two keys that a publisher of DeskMat needs, once. You choose the passwords; they are not stored.
#   powershell -ExecutionPolicy Bypass -File scripts\release\make-keys.ps1 -Repo owner/name
param(
    [Parameter(Mandatory)][string]$Repo,
    [string]$Folder = "$HOME\DeskMat-keys",
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$release = Join-Path $PSScriptRoot "..\..\pc\tools\release.py"
$keytool = @(Get-Command keytool -ErrorAction SilentlyContinue | ForEach-Object Source) + @(
    Get-ChildItem "C:\Program Files\Java\jdk-*\bin\keytool.exe", "C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe",
        "C:\Program Files\Eclipse Adoptium\*\bin\keytool.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName
) | Select-Object -First 1
if (-not $keytool) { Write-Host "keytool was not found. Install Android Studio or a JDK first." -ForegroundColor Red; exit 1 }
New-Item -ItemType Directory -Force $Folder | Out-Null
$android = Join-Path $Folder "deskmat-android.jks"
$update = Join-Path $Folder "deskmat-update.key"

Write-Host "`nNothing shows on the screen while you type a password. That is normal." -ForegroundColor Cyan

if (Test-Path $android) { Write-Host "`n1 of 2: the Android key is already there." }
else {
    Write-Host "`n1 of 2: ANDROID KEY. Choose a password (at least 6 characters) and type it twice." -ForegroundColor Yellow
    $ErrorActionPreference = "Continue"     # keytool writes its questions to the error stream
    & $keytool -genkeypair -keystore $android -storetype PKCS12 -alias deskmat -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=DeskMat"
    $ErrorActionPreference = "Stop"
    if (-not (Test-Path $android)) { Write-Host "The Android key was not made. Run this again." -ForegroundColor Red; exit 1 }
}

if (Test-Path $update) { Write-Host "`n2 of 2: the update key is already there." }
else {
    Write-Host "`n2 of 2: UPDATE KEY. Choose a password and type it twice." -ForegroundColor Yellow
    & $Python $release init --repo $Repo --key $update
    if (-not (Test-Path $update)) { Write-Host "The update key was not made. Run this again." -ForegroundColor Red; exit 1 }
}

Write-Host "`nDone. Both keys are in $Folder" -ForegroundColor Green
Write-Host "Copy that folder to a USB stick or another safe, private place, and keep the passwords in a password manager."
