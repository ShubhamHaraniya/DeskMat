# Try the DeskMat assistant in this window: no installing, no phone.
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1          test mode (shows what it would do)
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1 -Real    really does it on this PC
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1 -Batch   runs 50 sample commands, saves a report
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1 -Demo    the 50 commands for REAL; after each one
#                                                                         you answer "Did it work?" y/n
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1 -Demo -Pause 3    no questions, 3 s apart
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-assistant.ps1 -Failed  re-run only what failed last time (for real)
param([switch]$Real, [switch]$Batch, [switch]$Demo, [switch]$Failed, [double]$Pause = -1)
if ($Demo -or $Failed) { $Real = $true; $Batch = $true }
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # the DeskMat folder (this script is in scripts\tools\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "The Python environment isn't there yet. Run 'scripts\run.ps1 pc' once, then try again." -ForegroundColor Red
    Read-Host "Press Enter to close"; exit 1
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama isn't installed, so only the built-in commands will work. (ollama.com, then run scripts\start-assistant.ps1)" -ForegroundColor Yellow
}

Push-Location (Join-Path $root "pc")
try {
    $opts = @()
    if ($Real) { $opts += "--real" }
    if ($Batch) { $opts += @("--batch", "--report", (Join-Path $root "assistant-test-report.txt")) }
    if ($Pause -ge 0) { $opts += @("--pause", "$Pause") }
    if ($Failed) { $opts += "--failed" }
    & $py -m deskmat.assistant @opts
    if ($Batch) { Read-Host "`nPress Enter to close" }
} finally { Pop-Location }
