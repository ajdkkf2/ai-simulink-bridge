# start_daemon.ps1 - start the bridge daemon (keeps one MATLAB session warm)
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Host "venv missing - run setup_env.ps1 first" -ForegroundColor Red; exit 1 }
& $py -m aibridge up
exit $LASTEXITCODE
