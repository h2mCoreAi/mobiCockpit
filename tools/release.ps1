<#
 Builds the release files: the zip that updates itself and the in-app updater's packages (docs/UPDATER_PLAN.md, phase 1). Nothing is published or pushed here.
 Usage (project folder):  powershell -File tools\release.ps1
 Steps: (1) run every test file, (2) tools\build.ps1, (3) vpk pack, (4) check the result, (5) start the exe
 inside the finished package with --check (no window, cockpit/selfcheck.py), (6) make the zip that updates itself.
 Output (default <project>\releases, git-ignored): mobiCockpit-<ver>-full.nupkg, a delta nupkg when an older
 full package is already in the folder, releases.win.json (the update feed), mobiCockpit-<ver>-win64.zip (one folder
 mobiCockpit with Velopack's Update.exe beside the app, so an unzipped copy updates itself). No installer since 2026-12-26 (docs/DECISIONS.md);
 -Installer keeps the mobiCockpit-win-Setup.exe that vpk makes.
 Needs: requirements-window.txt in the venv (it includes velopack) and the vpk tool (dotnet tool install -g vpk --version 1.2.161,
 or -Vpk <path to vpk.exe>). The version comes from cockpit/__init__.py. Never run this over the owner's running copy: it builds into
 -BuildDir (default dist, like build.ps1; close the exe or pass another folder).
 Test options: -BuildDir/-OutDir (scratch folders), -PackVersion (a fake version for pack tests only, must be higher than any
 version already in -OutDir), -SkipTests, -SkipBuild (pack an existing build).
#>
param([string]$Vpk = "", [string]$BuildDir = "", [string]$OutDir = "", [string]$PackVersion = "", [switch]$SkipTests, [switch]$SkipBuild, [switch]$Installer)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Python not found: $py" }

# ---- version
$m = [regex]::Match((Get-Content (Join-Path $root "cockpit\__init__.py") -Raw), '__version__\s*=\s*"([^"]+)"')
if (-not $m.Success) { throw "cannot read __version__ from cockpit/__init__.py" }
$version = if ($PackVersion) { $PackVersion } else { $m.Groups[1].Value }
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw "version '$version' is not major.minor.patch" }
Write-Host "[release] version $version"

# ---- vpk
if (-not $Vpk) {
    $cmd = Get-Command vpk -ErrorAction SilentlyContinue
    if ($cmd) { $Vpk = $cmd.Source } elseif (Test-Path "$env:USERPROFILE\.dotnet\tools\vpk.exe") { $Vpk = "$env:USERPROFILE\.dotnet\tools\vpk.exe" }
}
if (-not $Vpk -or -not (Test-Path $Vpk)) { throw "vpk not found. Install it: dotnet tool install -g vpk --version 1.2.161 (or pass -Vpk <path>)" }

# ---- 1 tests
if (-not $SkipTests) {
    & $py (Join-Path $PSScriptRoot "dev.py") test                       # prints the last lines of every failing file
    if ($LASTEXITCODE -ne 0) { throw "[release] stage 1 tests: failed (see the output above)" }
    Write-Host "[release] stage 1 tests: all passed"
}

# ---- 2 build
$dist = if ($BuildDir) { $BuildDir } else { Join-Path $root "dist" }
$pack = Join-Path $dist "mobiCockpit"
if (-not $SkipBuild) {
    & (Join-Path $PSScriptRoot "build.ps1") -OutDir $dist
    if (-not (Test-Path (Join-Path $pack "mobiCockpit.exe"))) { throw "[release] stage 2 build: no mobiCockpit.exe in $pack" }
}
if (-not (Test-Path (Join-Path $pack "_internal\velopack"))) { throw "[release] stage 2 build: velopack is not in the package (pip install -r requirements-window.txt, rebuild)" }

# the exe must carry the Windows version resource (SignPath Foundation requires product name and version on signed files)
$vi = (Get-Item (Join-Path $pack "mobiCockpit.exe")).VersionInfo
$appVer = [regex]::Match((Get-Content (Join-Path $root "cockpit\__init__.py") -Raw), '__version__\s*=\s*"([^"]+)"').Groups[1].Value
if ($vi.ProductName -ne "mobiCockpit" -or $vi.ProductVersion -ne $appVer) { throw "[release] stage 2 build: mobiCockpit.exe has no or a wrong version resource (ProductName=$($vi.ProductName), ProductVersion=$($vi.ProductVersion), expected $appVer)" }

# ---- 3 pack
$out = if ($OutDir) { $OutDir } else { Join-Path $root "releases" }
New-Item -ItemType Directory -Force $out | Out-Null
$ico = Join-Path $root "build\mobiCockpit.ico"
$icoArgs = if (Test-Path $ico) { @("--icon", $ico) } else { @() }
& $Vpk pack --packId mobiCockpit --packVersion $version --packDir $pack --mainExe mobiCockpit.exe --packTitle mobiCockpit --runtime win-x64 `
    --packAuthors TheRealKestryl --outputDir $out @icoArgs
if ($LASTEXITCODE -ne 0) { throw "[release] stage 3 pack: vpk failed (exit $LASTEXITCODE)" }
if (-not $Installer) { Remove-Item (Join-Path $out "mobiCockpit-win-Setup.exe") -Force -ErrorAction SilentlyContinue }

# ---- 4 check the result: expected files, and nothing private inside the package (same list as build.ps1)
$full = Join-Path $out "mobiCockpit-$version-full.nupkg"
foreach ($f in @("mobiCockpit-win-Portable.zip", "mobiCockpit-$version-full.nupkg", "releases.win.json")) {
    if (-not (Test-Path (Join-Path $out $f))) { throw "[release] stage 4 check: $f was not produced" }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$z = [IO.Compression.ZipFile]::OpenRead($full)
try {
    $bad = $z.Entries | Where-Object { $_.Name -in @("labels.json", "labels.meta.json", "schema_dump.json", "settings.json", "window.json", "paired.json", "Game.log") -or $_.Name -like "*.log" -or $_.Name -like "p4kx-*" -or $_.Name -like "*catalog*.json*" -or $_.Name -like "*.markers.json" -or $_.Name -like "*.p4k" -or $_.Name -like "*.dcb" -or $_.Name -like "*.zst" -or $_.Length -gt 150MB }
    $has = ($z.Entries | Where-Object { $_.FullName -like "lib/app/mobiCockpit.exe" }).Count
} finally { $z.Dispose() }
if ($bad) { $bad | ForEach-Object { Write-Host "FORBIDDEN in package: $($_.FullName)" }; throw "[release] stage 4 check: the package contains files that must not ship" }
if (-not $has) { throw "[release] stage 4 check: mobiCockpit.exe is missing from $full" }
$delta = Get-ChildItem $out -Filter "mobiCockpit-$version-delta.nupkg" -ErrorAction SilentlyContinue

# ---- 5 start the finished package: unpack what an update installs and let its exe check itself (no window; cockpit/selfcheck.py)
$try = Join-Path ([IO.Path]::GetTempPath()) ("mobicockpit-check-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $try | Out-Null
try {
    [IO.Compression.ZipFile]::ExtractToDirectory($full, $try)
    $report = Join-Path $try "report.json"
    $p = Start-Process (Join-Path $try "lib\app\mobiCockpit.exe") -ArgumentList "--check", "--report", "`"$report`"" -WorkingDirectory $try -PassThru
    $null = $p.Handle                                                      # without this Windows PowerShell loses the exit code
    if (-not $p.WaitForExit(180000)) { $p.Kill(); $p.WaitForExit(); throw "[release] stage 5 check: the packaged app did not finish in 3 minutes (an error message box at start does that)" }
    if (Test-Path $report) { $said = Get-Content $report -Raw -Encoding UTF8 } else { $said = "" }
    if ($p.ExitCode -ne 0 -or -not $said) { Write-Host "$said".Replace("\n", "`n"); throw "[release] stage 5 check: the packaged app fails its own check (exit $($p.ExitCode))" }
    $got = $said | ConvertFrom-Json
    if ($got.version -ne $appVer) { throw "[release] stage 5 check: the packaged app says version $($got.version), expected $appVer" }
    $lost = Get-ChildItem (Join-Path $root "cockpit") -Filter "*.py" | Where-Object { $_.BaseName -notlike "__*" -and $got.modules -notcontains $_.BaseName }
    if ($lost) { throw "[release] stage 5 check: modules missing from the package: $($lost.BaseName -join ', ')" }
    Write-Host "[release] stage 5 check: the packaged app starts, loads $(@($got.modules).Count) modules and serves the page"
} finally { Remove-Item $try -Recurse -Force -ErrorAction SilentlyContinue }

# ---- 6 the download: vpk's portable copy (Update.exe beside `current`, so it updates itself), in one folder, with the start notes on top
$zip = Join-Path $out "mobiCockpit-$version-win64.zip"
Remove-Item $zip -Force -ErrorAction SilentlyContinue
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("mobicockpit-zip-" + [guid]::NewGuid().ToString("N"))
$top = Join-Path $tmp "mobiCockpit"
New-Item -ItemType Directory $top | Out-Null
try {
    $portable = Join-Path $out "mobiCockpit-win-Portable.zip"
    [IO.Compression.ZipFile]::ExtractToDirectory($portable, $top)
    Copy-Item (Join-Path $top "current\START-HERE.txt") $top
    foreach ($f in @("mobiCockpit.exe", "Update.exe", ".portable", "START-HERE.txt", "current\mobiCockpit.exe", "current\sq.version")) {
        if (-not (Test-Path (Join-Path $top $f))) { throw "[release] stage 6 zip: $f is missing, so the copy could not update itself" }
    }
    [IO.Compression.ZipFile]::CreateFromDirectory($top, $zip, [IO.Compression.CompressionLevel]::Optimal, $true)
    Remove-Item $portable -Force                                       # the same thing under another name
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host "[release] done: $out"
Get-ChildItem $out -File | Where-Object { $_.Name -like "*$version*" -or $_.Name -in @("mobiCockpit-win-Setup.exe", "releases.win.json") } |
    ForEach-Object { Write-Host ("  {0}  {1} MB" -f $_.Name, [math]::Round($_.Length / 1MB, 1)) }
if (-not $delta) { Write-Host "  (no delta package: none is made for the first version in the folder)" }
# ---- per release checklist: SHA-256 for the release notes, and the VirusTotal scan (a lookup aid; the scan itself is planned as a GitHub Actions workflow, docs/UPDATER_PLAN.md item 7)
foreach ($n in @("mobiCockpit-win-Setup.exe", "mobiCockpit-$version-win64.zip")) {
    $f = Join-Path $out $n
    if (Test-Path $f) { $h = (Get-FileHash $f -Algorithm SHA256).Hash.ToLower(); Write-Host ("[release] {0}`n    sha256 {1}`n    VirusTotal: https://www.virustotal.com/gui/file/{1}" -f $n, $h) }
}
