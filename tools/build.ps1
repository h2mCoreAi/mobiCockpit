<#
 Builds the standalone Windows app: dist\mobiCockpit\mobiCockpit.exe (PyInstaller one-folder, no Python needed).
 Usage (from the project folder):  powershell -File tools\build.ps1
 Needs requirements-window.txt installed in the venv. The package contains no CIG-derived data: the app
 builds its own labels.json from the player's StarCitizen.exe on first start and after each game patch.
#>
param([string]$Python = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not $Python) { $Python = Join-Path $root ".venv\Scripts\python.exe" }
if (-not (Test-Path $Python)) { throw "Python not found: $Python (create the venv and pip install -r requirements-window.txt)" }

$dist = Join-Path $root "dist"
$work = Join-Path $root "build"
Remove-Item (Join-Path $dist "mobiCockpit") -Recurse -Force -ErrorAction SilentlyContinue

& $Python -m PyInstaller --noconfirm --onedir --windowed --name mobiCockpit `
    --distpath $dist --workpath $work --specpath $work --paths $root `
    --add-data "$root\cockpit\static\index.html;cockpit/static" `
    "$root\mobicockpit_window.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# Safety check: nothing derived from the game, no logs, no user data may ever be packaged.
$out = Join-Path $dist "mobiCockpit"
$bad = Get-ChildItem $out -Recurse -File | Where-Object {
    $_.Name -in @("labels.json", "labels.meta.json", "schema_dump.json", "settings.json", "window.json", "Game.log") -or $_.Extension -eq ".log"
}
if ($bad) { $bad | ForEach-Object { Write-Host "FORBIDDEN in package: $($_.FullName)" }; throw "package contains files that must not ship" }

$mb = [math]::Round((Get-ChildItem $out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "OK: $out  ($mb MB). No labels, logs or settings inside."
