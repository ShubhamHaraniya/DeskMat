# Switches your DeskMat deck to the iPhone layout (like design\prototype-iphone.html):
#   Home:  Clock and PC widgets, the music card, then Spotify, YouTube, GitHub, Gmail, Snip, Task Manager, Mic, Sound
#   More:  Focus timer and Volume widgets, Media and Power folders, Notepad, Calculator, Downloads, Desktop, Google ...
#   Dock:  Trackpad, This PC, Keyboard, Settings
#   powershell -ExecutionPolicy Bypass -File scripts\tools\use-iphone-layout.ps1
# Your current deck is copied first to %APPDATA%\DeskMat\config.before-iphone-<date>.json (nothing is deleted).
# Pairing, phones and PC settings stay as they are. DeskMat may keep running: it picks the change up by itself.
$ErrorActionPreference = "Stop"
$cfgPath = Join-Path $env:APPDATA "DeskMat\config.json"
$layoutPath = Join-Path $PSScriptRoot "..\..\design\iphone-layout.json"
foreach ($p in @($cfgPath, $layoutPath)) {
    if (-not (Test-Path $p)) { Write-Host "Not found: $p" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
}

$backup = Join-Path (Split-Path $cfgPath) ("config.before-iphone-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".json")
Copy-Item $cfgPath $backup
Write-Host "Saved your current deck: $backup" -ForegroundColor Yellow

$cfg = Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
$pages = Get-Content $layoutPath -Raw -Encoding UTF8 | ConvertFrom-Json

$prof = $cfg.profiles | Where-Object { $_.id -eq $cfg.activeProfile } | Select-Object -First 1
if (-not $prof) { $prof = $cfg.profiles[0] }
$prof.pages = @($pages)
$cfg.deck.look = "springboard"
if (-not $cfg.deck.wallpaper -or $cfg.deck.wallpaper -eq "none") { $cfg.deck.wallpaper = "bloom" }
$cfg.revision = [int]$cfg.revision + 1

$json = $cfg | ConvertTo-Json -Depth 64
[System.IO.File]::WriteAllText($cfgPath, $json, (New-Object System.Text.UTF8Encoding $false))
Write-Host "Done: profile '$($prof.name)' now has the iPhone layout." -ForegroundColor Green
Write-Host "If DeskMat is running, your phone gets it in a few seconds. To go back, copy the saved file over config.json."
Read-Host "Press Enter to close"
