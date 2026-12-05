# install.ps1 - one command to get a working console on a fresh Windows machine.
#
#   powershell -c "irm https://raw.githubusercontent.com/ajdkkf2/ai-simulink-bridge/main/install.ps1 | iex"
#
# Options (when run from a file, not via irm|iex):
#   -Dir <path>    where to install (default: %USERPROFILE%\ai-simulink-bridge)
#   -NoStart       install only, do not open the console
#   -Force         re-download even if the folder already exists
param(
    [string]$Dir = (Join-Path $env:USERPROFILE 'ai-simulink-bridge'),
    [switch]$NoStart,
    [switch]$Force
)

$ErrorActionPreference = 'Continue'
$repo = 'https://github.com/ajdkkf2/ai-simulink-bridge'
$zip  = "$repo/archive/refs/heads/main.zip"

function Say($msg, $color = 'Cyan') { Write-Host $msg -ForegroundColor $color }

Say "=== aibridge 一键安装 ==="
Say "目标目录: $Dir" 'DarkGray'

# ---------------------------------------------------------------- 0. prerequisites
if (-not (Get-Command powershell -ErrorAction SilentlyContinue)) {
    Say '[失败] 需要 PowerShell（Windows 自带，可能被策略禁用）' 'Red'
    exit 1
}
Say "PowerShell $($PSVersionTable.PSVersion)  OK" 'Green'

# ---------------------------------------------------------------- 1. get the code
if ($Force -and (Test-Path $Dir)) {
    Say "移除旧目录 $Dir"
    Remove-Item $Dir -Recurse -Force
}

if (Test-Path (Join-Path $Dir 'setup_env.ps1')) {
    Say "目录已存在，跳过下载（要重装请加 -Force）"
    if (Test-Path (Join-Path $Dir '.git')) {
        Say '尝试更新到最新...' 'DarkGray'
        git -C $Dir pull --ff-only 2>$null | Out-Null
    }
} elseif (Get-Command git -ErrorAction SilentlyContinue) {
    Say "git 克隆到 $Dir ..."
    git clone --depth 1 "$repo.git" $Dir
    if (-not (Test-Path (Join-Path $Dir 'setup_env.ps1'))) {
        Say '[失败] 克隆没成功，检查网络或代理' 'Red'
        exit 1
    }
} else {
    Say '没装 git，改用 ZIP 下载...'
    $tmp = Join-Path $env:TEMP ("aibridge-" + [guid]::NewGuid().ToString('N') + '.zip')
    try {
        Invoke-WebRequest -Uri $zip -OutFile $tmp -UseBasicParsing -TimeoutSec 120
    } catch {
        Say "[失败] 下载失败：$($_.Exception.Message)" 'Red'
        Say '可以手动下载然后解压：' 'Yellow'
        Say "  $zip" 'Yellow'
        exit 1
    }
    $extract = Join-Path $env:TEMP ("aibridge-" + [guid]::NewGuid().ToString('N'))
    Expand-Archive -Path $tmp -DestinationPath $extract -Force
    $inner = Get-ChildItem $extract -Directory | Select-Object -First 1
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    Copy-Item (Join-Path $inner.FullName '*') $Dir -Recurse -Force
    Remove-Item $tmp, $extract -Recurse -Force -ErrorAction SilentlyContinue
}
Say "代码就绪: $Dir" 'Green'

# ---------------------------------------------------------------- 2. environment
$py = Join-Path $Dir '.venv\Scripts\python.exe'
if (Test-Path $py) {
    Say '环境已存在，跳过安装' 'Green'
} else {
    Say '安装 Python 环境（约 3 分钟：venv + MATLAB 引擎 + 依赖 + 自检）...'
    Set-Location $Dir
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dir 'setup_env.ps1')
    if (-not (Test-Path $py)) {
        Say '[失败] 环境安装未完成，请看上面的错误' 'Red'
        exit 1
    }
    Say '环境安装完成' 'Green'
}

# ---------------------------------------------------------------- 3. start
if ($NoStart) {
    Say "`n安装完成。启动方式：双击 $Dir\start.cmd" 'Green'
    exit 0
}
Say "`n启动网页控制台..."
Set-Location $Dir
& (Join-Path $Dir 'start.cmd')
