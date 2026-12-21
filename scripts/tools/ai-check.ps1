# DeskMat's AI check: runs Whisper, the vision model, screen reading and the planner on this PC, the way the app
# runs them, and writes the results to %APPDATA%\DeskMat\logs\ai-check.txt. Nothing is clicked or typed.
#   powershell -ExecutionPolicy Bypass -File scripts\tools\ai-check.ps1          (about 3-6 minutes)
#   powershell -ExecutionPolicy Bypass -File scripts\tools\ai-check.ps1 -Mic     (also: you say three sentences into the mic)
param([switch]$Mic)
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # the DeskMat folder (this script is in scripts\tools\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "The Python environment isn't there yet. Run scripts\run.ps1 pc once first." -ForegroundColor Red; exit 1 }
& $py -m pip install -q -r (Join-Path $root "pc\requirements.txt")
Write-Host "`nLeave a normal window (a web page, say) in front: part 6 summarises your real screen." -ForegroundColor Cyan
Start-Sleep -Seconds 3
Push-Location (Join-Path $root "pc")
try {
    $args2 = @("-m", "deskmat.selftest")
    if ($Mic) { $args2 += "--mic" }
    & $py @args2
} finally { Pop-Location }
Write-Host "`nDone. The report is in %APPDATA%\DeskMat\logs\ai-check.txt - tell Claude it's there." -ForegroundColor Green
Read-Host "Press Enter to close"
