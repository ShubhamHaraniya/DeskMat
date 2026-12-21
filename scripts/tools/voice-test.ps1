# DeskMat voice test: you read 14 sentences (English, Hinglish, Hindi, Gujarati); the sound is checked and several speech models are scored on your
# voice. Writes %APPDATA%\DeskMat\logs\voice-test.txt (recordings in logs\voice-test\). About 5 minutes.
#   powershell -ExecutionPolicy Bypass -File scripts\tools\voice-test.ps1            small models (no big downloads)
#   powershell -ExecutionPolicy Bypass -File scripts\tools\voice-test.ps1 -Big -Gpu  also medium.en and large-v3-turbo, on the GPU
#   powershell -ExecutionPolicy Bypass -File scripts\tools\voice-test.ps1 -Again     score the last recordings again
param([switch]$Big, [switch]$Gpu, [switch]$Again)
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # the DeskMat folder (this script is in scripts\tools\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "Run scripts\run.ps1 pc once first." -ForegroundColor Red; exit 1 }
Write-Host "Close DeskMat's island first if it's listening (or just don't say 'Hey DeskMat')." -ForegroundColor Cyan
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
$env:PYTHONIOENCODING = "utf-8"
$a = @("-m", "deskmat.voicetest")
if ($Big) { $a += "--big" }
if ($Gpu) { $a += "--gpu" }
if ($Again) { $a += "--again" }
Push-Location (Join-Path $root "pc")
try { & $py @a } finally { Pop-Location }
Write-Host "`nDone. Tell Claude: the report is in %APPDATA%\DeskMat\logs\voice-test.txt" -ForegroundColor Green
Read-Host "Press Enter to close"
