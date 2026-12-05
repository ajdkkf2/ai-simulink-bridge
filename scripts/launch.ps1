# launch.ps1 - installed? start the console. Otherwise install, then start.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Pause-IfInteractive {
    if ($Host.Name -eq 'ConsoleHost') {
        Write-Host "`n按任意键关闭窗口..." -ForegroundColor DarkGray
        $null = $Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown')
    }
}

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Host "=== 首次运行：正在安装环境（约 3 分钟，只需一次） ===" -ForegroundColor Cyan
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'setup_env.ps1')
    if (-not (Test-Path $py)) {
        Write-Host "`n[失败] 环境没装好，请看上面的错误信息。" -ForegroundColor Red
        Pause-IfInteractive
        exit 1
    }
}

Write-Host "`n=== 启动网页控制台（浏览器会自动打开 http://127.0.0.1:8770） ===" -ForegroundColor Green
Write-Host "关闭这个窗口或按 Ctrl+C 就停止。`n" -ForegroundColor DarkGray
& $py -m aibridge.webui --port 8770
if ($LASTEXITCODE -ne 0) {
    Write-Host "`n[提示] 控制台异常退出（可能端口被占用，可用 .\start.cmd --port 8780）。" -ForegroundColor Yellow
    Pause-IfInteractive
}
exit $LASTEXITCODE
