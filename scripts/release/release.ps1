# Builds and signs a release into dist. Asks for the passwords of both keys (see make-keys.ps1); they are not stored.
# First raise the version and build the Android app:  cd android; .\gradlew assembleRelease
#   powershell -ExecutionPolicy Bypass -File scripts\release\release.ps1 -Notes "What changed"
param(
    [string]$Notes = "",
    [string]$Keys = "$HOME\DeskMat-keys",
    [string]$Python = "python",
    [string]$Java = $env:JAVA_HOME,
    [string]$Sdk = "$env:LOCALAPPDATA\Android\Sdk",
    [string]$Iscc = "",
    # Optional: the SHA-1 thumbprint of a code-signing certificate in your Windows certificate store. With it,
    # the setup program is signed, so Windows SmartScreen shows your name instead of "unknown publisher".
    [string]$SignThumbprint = ""
)
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$dist = Join-Path $root "dist"
function Stop-Release($text) { Write-Host "`n$text" -ForegroundColor Red; exit 1 }

$version = [regex]::Match((Get-Content "$root\pc\deskmat\__init__.py" -Raw), '\d+\.\d+\.\d+').Value
$built = "$root\android\app\build\outputs\apk\release\app-release.apk"
if (-not (Test-Path $built)) { Stop-Release "Build the Android app first: cd android; .\gradlew assembleRelease" }
$signer = Get-ChildItem "$Sdk\build-tools\*\lib\apksigner.jar" -ErrorAction SilentlyContinue | Select-Object -Last 1
$javaExe = "$Java\bin\java.exe"
if (-not $signer -or -not (Test-Path $javaExe)) { Stop-Release "Java or the Android SDK was not found. Pass -Java and -Sdk." }
New-Item -ItemType Directory -Force $dist | Out-Null

Write-Host "DeskMat $version`nNothing shows on the screen while you type a password." -ForegroundColor Cyan
$apk = Join-Path $dist "DeskMat-$version.apk"
Remove-Item "$dist\*.apk" -ErrorAction SilentlyContinue
foreach ($try in 1..3) {
    Write-Host "`n1 of 3: password of the ANDROID key" -ForegroundColor Yellow
    & $javaExe -jar $signer.FullName sign --ks "$Keys\deskmat-android.jks" --ks-key-alias deskmat --v4-signing-enabled false --out $apk $built
    if ($LASTEXITCODE -eq 0) { break }
    Remove-Item $apk -ErrorAction SilentlyContinue
}
if (-not (Test-Path $apk)) { Stop-Release "The Android app was not signed." }

Write-Host "`n2 of 3: building the Windows app. This takes about a minute..." -ForegroundColor Yellow
$options = @(); if ($Iscc) { $options = "--iscc", $Iscc }
& $Python "$root\pc\packaging\build.py" @options
$setup = Join-Path $dist "DeskMat-$version-Setup.exe"
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $setup)) { Stop-Release "The Windows app was not built." }

if ($SignThumbprint) {
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName | Select-Object -Last 1
    if (-not $signtool) { Stop-Release "signtool.exe was not found. Install the Windows SDK, or leave out -SignThumbprint." }
    Write-Host "`nSigning the setup program" -ForegroundColor Yellow
    & $signtool.FullName sign /sha1 $SignThumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $setup
    if ($LASTEXITCODE -ne 0) { Stop-Release "The setup program was not signed." }
}

foreach ($try in 1..3) {
    Write-Host "`n3 of 3: password of the UPDATE key" -ForegroundColor Yellow
    & $Python "$root\pc\tools\release.py" sign --key "$Keys\deskmat-update.key" --setup $setup --notes $Notes
    if ($LASTEXITCODE -eq 0) {
        Write-Host "`nDone. Everything for the release is in $dist" -ForegroundColor Green
        exit 0
    }
}
Stop-Release "The update was not signed."
