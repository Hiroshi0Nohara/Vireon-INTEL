#Requires -Version 5.1
<#
.SYNOPSIS
  Vireon-INTEL Gold Master Nuitka build (Pass 3a) — Windows x64.

.DESCRIPTION
  1. Verifies the required local artifacts exist:
       .venv\Scripts\python.exe, bin\tor\tor.exe, data\seeds.json,
       models\blink-8M
  2. Runs .venv\Scripts\python.exe verify_gold_master.py and ABORTS
     immediately if its exit code != 0 (no build on a red gold master).
  3. Stage 1 compile: --mode=standalone (default) bundling ONLY
       --include-data-files=data/seeds.json=data/seeds.json
     from data/ — NEVER data\config.json and NEVER data\vireon.db*
     (operator state must never ship inside the binary).
     Plus ui/, models/, bin/ data dirs and package data for
     sqlite_vec, scrapling, curl_cffi, certifi, browserforge and
     apify_fingerprint_datapoints.
  4. With -OneFile: after standalone succeeds, also runs --mode=onefile.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\build_nuitka.ps1
  powershell -ExecutionPolicy Bypass -File .\build_nuitka.ps1 -OneFile
#>
param(
    [switch]$OneFile
)

$ErrorActionPreference = "Stop"

function Assert-Exists($Path, $What) {
    if (-not (Test-Path $Path)) {
        throw "Required artifact missing: $What ($Path)"
    }
}

$Python = ".venv\Scripts\python.exe"
Assert-Exists $Python "Python venv interpreter"
Assert-Exists "bin\tor\tor.exe" "Bundled Tor executable"
Assert-Exists "data\seeds.json" "Seed directory"
Assert-Exists "models\blink-8M" "Model2Vec blink-8M model"

Write-Host "[1/3] Running gold-master verification..."
& $Python verify_gold_master.py
if ($LASTEXITCODE -ne 0) {
    throw "verify_gold_master.py failed with exit code $LASTEXITCODE — aborting build."
}
Write-Host "[1/3] Gold master green."

$CommonArgs = @(
    "--include-data-files=data/seeds.json=data/seeds.json",
    "--include-data-dir=ui=ui",
    "--include-data-dir=models=models",
    "--include-data-dir=bin=bin",
    "--include-package-data=sqlite_vec",
    "--include-package-data=scrapling",
    "--include-package-data=curl_cffi",
    "--include-package-data=certifi",
    "--include-package-data=browserforge",
    "--include-package-data=apify_fingerprint_datapoints",
    "--assume-yes-for-downloads",
    "--output-dir=dist",
    "--output-filename=Vireon-INTEL.exe",
    "main.py"
)

Write-Host "[2/3] Nuitka standalone compile..."
& $Python -m nuitka --mode=standalone @CommonArgs
if ($LASTEXITCODE -ne 0) {
    throw "Nuitka standalone failed with exit code $LASTEXITCODE."
}

if ($OneFile) {
    Write-Host "[3/3] Nuitka onefile compile..."
    & $Python -m nuitka --mode=onefile @CommonArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Nuitka onefile failed with exit code $LASTEXITCODE."
    }
    Write-Host "[3/3] Onefile build complete: dist\Vireon-INTEL.exe"
} else {
    Write-Host "[3/3] Standalone build complete: dist\main.dist\Vireon-INTEL.exe"
    Write-Host "      Re-run with -OneFile to also produce the single-file build."
}
