# DeskMat: start the assistant (Ctrl+Space, and "Hey DeskMat" / "Hey buddy").
#   Right-click > "Run with PowerShell", or in a terminal in the DeskMat folder:
#   powershell -ExecutionPolicy Bypass -File scripts\start-assistant.ps1            Ollama ready on the GPU, DeskMat restarted
#   powershell -ExecutionPolicy Bypass -File scripts\start-assistant.ps1 -Source    run DeskMat from this folder's code even if it is installed
#   powershell -ExecutionPolicy Bypass -File scripts\start-assistant.ps1 -Check     ...then also test the assistant with your model
#                                                                           (nothing is clicked or opened)
# 1. Ollama: set up for the 4 GB GPU, started, the model downloaded once (about 2 GB) and loaded on the GPU.
# 2. DeskMat: the installed app (from Setup.exe) when there is one, else this folder's code; restarted.
# Run it again any time the assistant says the AI isn't running. The Ollama settings stay, so after this
# Ollama starts ready with Windows.
param([switch]$Source, [switch]$Check, [switch]$NoPause)
$root = Split-Path -Parent $PSScriptRoot          # the DeskMat folder (this script is in scripts\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"
$pyw = Join-Path $root "pc\.venv\Scripts\pythonw.exe"
$installed = Join-Path $env:LOCALAPPDATA "Programs\DeskMat\DeskMat.exe"
$model = "qwen3-vl:2b-instruct"
function Say($text, $color = "Cyan") { Write-Host $text -ForegroundColor $color }
function Fail($text) { Write-Host "`n$text" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

$fromSource = $Source -or -not (Test-Path $installed)
if ($fromSource -and -not (Test-Path $py)) {
    Fail "DeskMat isn't installed and this folder's Python isn't set up yet. Install DeskMat (Setup.exe), or run scripts\run.ps1 pc once."
}

# ---- 1. Ollama, set up for a 4 GB GPU ---------------------------------------------------------------------
Say "[1/3] Getting Ollama ready for the 4 GB GPU (one model at a time, half-size context memory)..."
$vars = [ordered]@{
    "OLLAMA_FLASH_ATTENTION"   = "1"
    "OLLAMA_KV_CACHE_TYPE"     = "q8_0"
    "OLLAMA_MAX_LOADED_MODELS" = "1"
    "OLLAMA_NUM_PARALLEL"      = "1"
    "OLLAMA_KEEP_ALIVE"        = "60m"
}
foreach ($k in $vars.Keys) {
    [Environment]::SetEnvironmentVariable($k, $vars[$k], "User")
    Set-Item -Path "Env:$k" -Value $vars[$k]
}
Get-Process -Name "ollama app", "ollama" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
$app = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
if (Test-Path $app) { Start-Process $app }
elseif (Get-Command ollama -ErrorAction SilentlyContinue) { Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden }
else { Fail "Ollama isn't installed. Get it free from ollama.com, install it, then run this again." }
$up = $false
foreach ($i in 1..20) {
    Start-Sleep -Seconds 1
    try { Invoke-RestMethod "http://127.0.0.1:11434/api/version" -TimeoutSec 2 | Out-Null; $up = $true; break } catch {}
}
if (-not $up) { Fail "Ollama didn't start. Open the Ollama app from the Start menu, then run this again." }

if (-not ((& ollama list 2>$null) -match [regex]::Escape($model))) {
    Say "     Downloading $model (about 2 GB, only this once)..." "Yellow"
    & ollama pull $model
    if ($LASTEXITCODE -ne 0) { Fail "The download didn't finish. Check the internet connection and run this again." }
}
Say "     Loading $model..."
$body = '{"model":"' + $model + '","messages":[],"keep_alive":"60m","options":{"temperature":0,"num_ctx":4096}}'
try { Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/chat" -Method Post -Body $body -ContentType "application/json" -TimeoutSec 240 | Out-Null }
catch { Say "     Couldn't load it: $($_.Exception.Message)" "Yellow" }
$ps = & ollama ps 2>$null
$ps | ForEach-Object { Write-Host "     $_" }
if ($ps -match "100% GPU") { Say "     The model is entirely on the GPU." "Green" }
elseif ($ps -match "CPU") { Say "     Part of the model is on the CPU: close games, video editors or other GPU programs and run this again." "Yellow" }

# ---- 2. DeskMat, restarted ----------------------------------------------------------------------------------
Say "`n[2/3] Restarting DeskMat$(if ($fromSource) { ' from this folder' } else { ' (the installed app)' })..."
Get-Process -Name DeskMat -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match '-m deskmat' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 1500
if ($fromSource) {
    Push-Location (Join-Path $root "pc")
    try {
        $env:DESKMAT_NO_OPEN = "1"
        Start-Process -FilePath $(if (Test-Path $pyw) { $pyw } else { $py }) -ArgumentList "-m", "deskmat" -WorkingDirectory (Get-Location)
    } finally { Pop-Location; Remove-Item Env:DESKMAT_NO_OPEN -ErrorAction SilentlyContinue }
} else {
    Start-Process -FilePath $installed -ArgumentList "--no-browser"
}
Say "     DeskMat is running." "Green"

# ---- 3. optional: the assistant test ------------------------------------------------------------------------
if ($Check) {
    if (-not (Test-Path $py)) {
        Say "`n[3/3] The test needs this folder's Python (run scripts\run.ps1 pc once); skipped." "Yellow"
    } else {
        Say "`n[3/3] Testing the assistant with your model (a few minutes; nothing is clicked or opened)..."
        [Console]::OutputEncoding = [Text.UTF8Encoding]::new()
        $env:PYTHONIOENCODING = "utf-8"
        $report = Join-Path $env:APPDATA "DeskMat\logs\eval-assistant.jsonl"
        if (Test-Path $report) { Remove-Item $report -Force }
        Push-Location (Join-Path $root "pc")
        try { & $py tools\eval_assistant.py --report $report } finally { Pop-Location }
        Say "`nResults saved in %APPDATA%\DeskMat\logs\eval-assistant.jsonl. Tell Claude it's there if anything FAILed." "Green"
    }
} else {
    Say "`n[3/3] Skipped the assistant test (run with -Check to do it)."
}

Say "`nReady. Press Ctrl+Space: tap it to type, hold it to talk." "Green"
Say "For ""Hey DeskMat"" / ""Hey buddy"", switch it on in the DeskMat window > Assistant. On the phone, hold the Search pill to talk."
if (-not $NoPause) { Read-Host "`nPress Enter to close this window (DeskMat keeps running)" }
