# The skill test on this PC: each skill is asked for in words and the result is checked on the screen.
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-skills.ps1                 # every skill once
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-skills.ps1 -Repeat 10      # the pass bar: 10 out of 10
#   powershell -ExecutionPolicy Bypass -File scripts\tools\test-skills.ps1 -Contact "Mom" -SendTo "Your Name (You)"
# Don't use the PC while it runs. Results: %APPDATA%\DeskMat\logs\skill-test.txt
param([int]$Repeat = 1, [string]$Only = "", [string]$Contact = "", [string]$SendTo = "")
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # the DeskMat folder (this script is in scripts\tools\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$argsList = @((Join-Path $root "pc\tools\skill_runner.py"), "--repeat", $Repeat)
if ($Only) { $argsList += @("--only", $Only) }
if ($Contact) { $argsList += @("--contact", $Contact) }
if ($SendTo) { $argsList += @("--send-to", $SendTo) }
Write-Host "Starting in 5 seconds. Leave the mouse and keyboard alone until it finishes." -ForegroundColor Yellow
Start-Sleep 5
& $py @argsList
