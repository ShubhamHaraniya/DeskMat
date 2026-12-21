# Shows the speech and AI models on this PC, which ones DeskMat uses, and asks before removing each unused one.
#   powershell -ExecutionPolicy Bypass -File scripts\tools\cleanup-models.ps1          # asks about each unused item
#   powershell -ExecutionPolicy Bypass -File scripts\tools\cleanup-models.ps1 -List    # only shows
param([switch]$List)
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # the DeskMat folder (this script is in scripts\tools\)
$py = Join-Path $root "pc\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$argsList = @((Join-Path $root "pc\tools\cleanup_models.py"))
if ($List) { $argsList += "--list" }
& $py @argsList
