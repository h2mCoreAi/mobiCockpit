<#
 Builds the standalone Windows app: dist\mobiCockpit\mobiCockpit.exe (PyInstaller one-folder, no Python needed).
 Usage (from the project folder):  powershell -File tools\build.ps1
 Needs requirements-window.txt installed in the venv. The package contains no CIG-derived data: the app
 builds its own labels.json from the player's StarCitizen.exe on first start and after each game patch.
#>
param([string]$Python = "", [string]$OutDir = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not $Python) { $Python = Join-Path $root ".venv\Scripts\python.exe" }
if (-not (Test-Path $Python)) { throw "Python not found: $Python (create the venv and pip install -r requirements-window.txt)" }

$dist = if ($OutDir) { $OutDir } else { Join-Path $root "dist" }
$work = Join-Path $root "build"
$old = Join-Path $dist "mobiCockpit"
if (Test-Path $old) {
    # Nothing is deleted while any file is in use: deleting in place took what was not locked and left a running copy damaged (2026-12-27).
    # Checked, moved aside (from then on nobody can start it), checked again, and only then deleted. The move alone is no check:
    # Windows allows it while the exe runs.
    function Assert-NotInUse($dir) {
        foreach ($f in Get-ChildItem $dir -Recurse -File -Force) {
            if ($f.IsReadOnly) { $f.IsReadOnly = $false }
            [IO.File]::Open($f.FullName, "Open", "ReadWrite", "None").Dispose()
        }
    }
    $full = (Resolve-Path $old).ProviderPath.TrimEnd("\")
    $aside = "$full.old-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
    try {
        Assert-NotInUse $full
        [IO.Directory]::Move($full, $aside)
        try { Assert-NotInUse $aside } catch { [IO.Directory]::Move($aside, $full); throw }
    }
    catch { throw "Cannot replace $old - close mobiCockpit.exe first (or build elsewhere with -OutDir). Nothing was changed. $($_.Exception.Message)" }
    Remove-Item $aside -Recurse -Force
}

# A source file with a syntax error would build an exe that crashes at start ("No module named cockpit.app"): stop here instead.
& $Python -m compileall -q (Join-Path $root "cockpit") | Out-Null
if ($LASTEXITCODE -ne 0) { throw "cockpit/ does not compile: fix the syntax error first (python -m compileall cockpit)" }

# The exe's file icon, the window icon and the taskbar icon all come from the same drawing (cockpit/brand.py).
$ico = Join-Path $work "mobiCockpit.ico"
& $Python -c "import sys; sys.path.insert(0, sys.argv[1]); from cockpit import brand; brand.write_ico(sys.argv[2])" $root $ico
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $ico)) { throw "could not write the app icon" }

# The exe's Windows version resource (product name, version): file properties, SmartScreen and SignPath Foundation read it.
$verfile = Join-Path $work "version_info.txt"
& $Python (Join-Path $PSScriptRoot "make_version_file.py") $verfile
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $verfile)) { throw "could not write the version resource" }

& $Python -m PyInstaller --noconfirm --clean --onedir --windowed --name mobiCockpit --icon $ico --version-file $verfile `
    --distpath $dist --workpath $work --specpath $work --paths $root `
    --add-data "$root\cockpit\static\index.html;cockpit/static" `
    --add-data "$root\cockpit\static\pair.html;cockpit/static" `
    --add-data "$root\cockpit\static\deck.css;cockpit/static" `
    --add-data "$root\cockpit\static\deck.js;cockpit/static" `
    --add-data "$root\cockpit\assets\fonts;cockpit/assets/fonts" `
    "$root\mobicockpit_window.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# PyInstaller only warns when it cannot import one of our modules; make that fatal, and require the entry module in the archive.
$warn = Join-Path $work "mobiCockpit\warn-mobiCockpit.txt"
if ((Test-Path $warn) -and (Select-String -Path $warn -Pattern "invalid module named cockpit" -Quiet)) { throw "PyInstaller could not import a cockpit module (see $warn)" }
$toc = Join-Path $work "mobiCockpit\PYZ-00.toc"
if (-not (Select-String -Path $toc -Pattern "'cockpit\.app'" -Quiet)) { throw "cockpit.app is missing from the packaged archive ($toc)" }
# PyInstaller leaves an intermediate copy of the exe in its work folder. It is not a usable app (no data folder), and an old or
# failed one is easy to double-click by mistake: remove it. The only exe to run is <dist>\mobiCockpit\mobiCockpit.exe.
Remove-Item (Join-Path $work "mobiCockpit\mobiCockpit.exe") -Force -ErrorAction SilentlyContinue

$out = Join-Path $dist "mobiCockpit"
Copy-Item (Join-Path $PSScriptRoot "START-HERE.txt") (Join-Path $out "START-HERE.txt") -Force
Copy-Item (Join-Path $PSScriptRoot "mobiCockpit.exe.config") (Join-Path $out "mobiCockpit.exe.config") -Force    # without it a downloaded zip opens in the browser
& $Python (Join-Path $PSScriptRoot "licenses.py") $out          # LICENSE.txt, the notices and every bundled part's license text
if ($LASTEXITCODE -ne 0) { throw "could not collect the license texts" }

# Safety check: nothing derived from the game, no logs, no user data may ever be packaged.
$bad = Get-ChildItem $out -Recurse -File | Where-Object {
    $_.Name -in @("labels.json", "labels.meta.json", "schema_dump.json", "settings.json", "window.json", "paired.json", "Game.log") -or $_.Extension -eq ".log" `
        -or $_.Name -like "p4kx-*" -or $_.Name -like "*catalog*.json*" -or $_.Name -like "*.markers.json" -or $_.Extension -in @(".p4k", ".dcb", ".zst") `
        -or $_.Length -gt 150MB   # game-data exports (P4KX catalogs are about 11 GB) and anything oversized (the whole package is about 51 MB)
}
if ($bad) { $bad | ForEach-Object { Write-Host "FORBIDDEN in package: $($_.FullName)" }; throw "package contains files that must not ship" }

# pywebview insists on all three WebView2 runtime folders; a missing one crashes the window at start.
$need = @("mobiCockpit.exe", "mobiCockpit.exe.config", "START-HERE.txt", "LICENSE.txt", "THIRD_PARTY_NOTICES.md", "licenses\pystray.txt", "licenses\Python.txt", "_internal\cockpit\static\index.html", "_internal\cockpit\static\pair.html", "_internal\cockpit\static\deck.css", "_internal\cockpit\static\deck.js", "_internal\cockpit\assets\fonts\Orbitron-Bold.ttf", "_internal\webview\lib\Microsoft.Web.WebView2.Core.dll", "_internal\velopack")
foreach ($a in "win-x64", "win-x86", "win-arm64") { $need += "_internal\webview\lib\runtimes\$a\native" }
$missing = $need | Where-Object { -not (Test-Path (Join-Path $out $_)) }
if ($missing) { $missing | ForEach-Object { Write-Host "MISSING in package: $_" }; throw "package is incomplete" }

$mb = [math]::Round((Get-ChildItem $out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "OK: $out  ($mb MB). No labels, logs or settings inside."
