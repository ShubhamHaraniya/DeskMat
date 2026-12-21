# Checks that the vision model on this PC really sees pictures (not only text).
# 1) a test picture (a house, a tree, a sun, a stick figure; no text in the scene)
# 2) your screen right now
# Run:  powershell -ExecutionPolicy Bypass -File scripts\tools\check-vision.ps1
$ErrorActionPreference = "Stop"
$model = "qwen3-vl:2b-instruct"
$url = "http://127.0.0.1:11434/api/chat"

function Ask($b64, $question) {
    $body = @{ model = $model; stream = $false; think = $false; keep_alive = "60m"
               options = @{ temperature = 0; num_ctx = 4096; num_predict = 160 }
               messages = @(@{ role = "user"; content = $question; images = @($b64) }) } | ConvertTo-Json -Depth 6
    $t = Get-Date
    $r = Invoke-RestMethod -Uri $url -Method Post -Body $body -ContentType "application/json" -TimeoutSec 120
    "  Answer: " + $r.message.content.Trim()
    "  Tokens read: $($r.prompt_eval_count)   Time: $([math]::Round(((Get-Date) - $t).TotalSeconds, 1)) s"
}

Write-Host "1) Test picture" -ForegroundColor Cyan
$test = [Convert]::ToBase64String([IO.File]::ReadAllBytes("$PSScriptRoot\..\..\pc\tools\vision-test.jpg"))
Ask $test "Look at the big picture on the left. What objects and colours are in it? Do not read any text. One sentence."

Write-Host "2) Your screen now (switch to the window you want in 3 seconds)" -ForegroundColor Cyan
Start-Sleep 3
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$shot = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($shot); $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$w = 1280; $h = [int]($b.Height * $w / $b.Width)
$small = New-Object System.Drawing.Bitmap $shot, $w, $h
$ms = New-Object IO.MemoryStream; $small.Save($ms, [System.Drawing.Imaging.ImageFormat]::Jpeg)
Ask ([Convert]::ToBase64String($ms.ToArray())) "Describe what you SEE on this screen, not the words: the pictures, video frame, people, objects and layout. Three short sentences."
Write-Host "`nIf (1) names a house, a tree and a sun, the vision model sees pictures." -ForegroundColor Green
Write-Host "Tokens read near 30-60 would mean the picture was NOT sent; several hundred means it was." -ForegroundColor Green
