# stop_daemon.ps1 - stop the bridge daemon
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
& $py -m aibridge down
exit $LASTEXITCODE
