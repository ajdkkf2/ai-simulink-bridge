# setup_env.ps1 - one-time environment setup for the AI<->MATLAB bridge
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_env.ps1            # online
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_env.ps1 -Offline   # no network
param(
    [string]$MatlabRoot = "",
    [string]$Python     = "",
    [switch]$Offline
)
$ErrorActionPreference = 'Continue'   # native stderr must not abort the script (PS 5.1)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path $root '.venv'

function Step($msg) { Write-Host "`n=== $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  [!] $msg" -ForegroundColor Yellow }
function Fail($msg) { Write-Host "  [FAIL] $msg" -ForegroundColor Red; exit 1 }

# ---------- 1. locate MATLAB ----------
Step '1/5 locate MATLAB'
if (-not $MatlabRoot) {
    $cand = @()
    try {
        Get-ChildItem 'HKLM:\SOFTWARE\MathWorks\MATLAB' -ErrorAction SilentlyContinue | ForEach-Object {
            $cand += (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).MATLABROOT
        }
    } catch {}
    $cand += @('D:\matlab\1', 'C:\Program Files\MATLAB\R2024b')
    $cand += (Get-ChildItem 'C:\Program Files\MATLAB' -Directory -ErrorAction SilentlyContinue | ForEach-Object FullName)
    $MatlabRoot = ($cand | Where-Object { $_ -and (Test-Path (Join-Path $_ 'bin\matlab.exe')) } | Select-Object -First 1)
}
if (-not $MatlabRoot) { Fail 'MATLAB not found. Re-run with -MatlabRoot "D:\matlab\1"' }
$MatlabRoot = (Resolve-Path $MatlabRoot).Path
Ok "MATLAB: $MatlabRoot"
$engineSrc = Join-Path $MatlabRoot 'extern\engines\python'
if (-not (Test-Path $engineSrc)) { Fail "MATLAB Python engine not found at $engineSrc" }

# ---------- 2. locate Python 3.9-3.12 ----------
Step '2/5 locate Python (3.9-3.12; required by the MATLAB R2024b engine)'
if (-not $Python) {
    $try = @()
    foreach ($v in '3.12','3.11','3.10','3.9') { $try += (& py "-$v" -c "import sys;print(sys.executable)" 2>$null) }
    $try += @("$env:LOCALAPPDATA\Programs\Python\Python39\python.exe",
              "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe",
              "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
              "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe")
    $Python = ($try | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1)
}
if (-not $Python) { Fail 'Python 3.9-3.12 not found. Install it, or re-run with -Python "C:\path\python.exe"' }
$ver = & $Python -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null
if ([version]$ver -lt [version]'3.9' -or [version]$ver -gt [version]'3.12') {
    Fail "Python $ver is not supported by the MATLAB R2024b engine (need 3.9-3.12)."
}
Ok "Python $ver : $Python"

# ---------- 3. venv ----------
Step '3/5 create virtual environment (.venv)'
$vpy = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $vpy)) {
    & $Python -m venv $venv
    if (-not (Test-Path $vpy)) { Fail 'venv creation failed' }
    Ok 'venv created'
} else { Ok 'venv already exists' }

# ---------- 4. matlabengine ----------
Step '4/5 install matlabengine'
$null = & $vpy -c "import matlab.engine" 2>$null
if ($LASTEXITCODE -eq 0) {
    Ok 'matlabengine already importable'
} elseif (-not $Offline) {
    & $vpy -m pip install --disable-pip-version-check -q $engineSrc
    if ($LASTEXITCODE -eq 0) {
        Ok 'matlabengine installed from the local MATLAB folder'
    } else {
        Warn 'pip install failed, falling back to the offline copy method'
        $Offline = $true
    }
}
if ($Offline) {
    # offline install: copy the prebuilt package and let Python write _arch.txt
    # (ASCII Copy-Item/Set-Content mangles non-ASCII install paths)
    $site = & $vpy -c "import sysconfig;print(sysconfig.get_paths()['purelib'])"
    $pkg  = Join-Path $site 'matlab'
    if (Test-Path $pkg) { Remove-Item $pkg -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $pkg | Out-Null
    Copy-Item (Join-Path $engineSrc 'dist\matlab\*') $pkg -Recurse -Force
    & $vpy (Join-Path $root 'scripts\write_arch.py') --pkg $pkg --matlabroot $MatlabRoot
    if ($LASTEXITCODE -ne 0) { Fail 'failed to write matlab/engine/_arch.txt' }
    Ok "matlabengine copied offline -> $pkg"
}
$null = & $vpy -c "import matlab.engine" 2>$null
if ($LASTEXITCODE -ne 0) { Fail 'matlabengine still not importable' }
Ok 'matlab.engine imports'

# ---------- 5. install the bridge itself + self test ----------
Step '5/5 install aibridge and self-test'
if (-not $Offline) {
    & $vpy -m pip install --disable-pip-version-check -q -e $root
    if ($LASTEXITCODE -eq 0) { Ok "aibridge installed (editable) with numpy / matplotlib / pandas" }
    else { Warn 'editable install failed; run pip install -e . manually' }
} else {
    & $vpy -m pip install --disable-pip-version-check -q --no-build-isolation --no-deps -e $root
    Warn 'offline mode: numpy / matplotlib / pandas were not installed (plotting unavailable)'
}
& $vpy (Join-Path $root 'scripts\selftest.py')
if ($LASTEXITCODE -ne 0) { Fail 'engine self-test failed' }

Write-Host "`nDONE." -ForegroundColor Green
Write-Host "Next: .\scripts\start_daemon.ps1" -ForegroundColor Green
Write-Host '      .\.venv\Scripts\python.exe -m aibridge call ping' -ForegroundColor Green
Write-Host '      (or attach to a MATLAB you already have open: matlab.engine.shareEngine)' -ForegroundColor Green
