# 安装与环境

## 版本矩阵（硬约束）

| 组件 | 支持范围 | 本次验证 |
|---|---|---|
| MATLAB | R2021a+（需要 `matlab.engine`） | R2024b Update 1 |
| 必需工具箱 | Simulink + Simscape Electrical | 有 |
| Python | 由 MATLAB 引擎决定：R2024b 为 3.9–3.12 | 3.9.13 |
| 操作系统 | Windows（脚本为 PowerShell） | Windows 10/11 |

引擎的 Python 版本是**硬窗口**：MATLAB R2024b 只提供 cp39～cp312 的预编译扩展，
系统里即使装了 3.13 也用不了；反过来只有 3.13 就得换 Python 或换 MATLAB 版本。

## 一次性安装

```powershell
cd <repo>
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_env.ps1
```

脚本做五件事：定位 MATLAB → 定位 3.9–3.12 的 Python → 建 `.venv` → 从
`<MATLABROOT>\extern\engines\python` 装 `matlabengine` → `pip install -e .` 并跑引擎自检。

参数：

| 参数 | 用途 |
|---|---|
| `-MatlabRoot D:\matlab\1` | 自动定位失败时手动指定 |
| `-Python C:\Python39\python.exe` | 多个 Python 时手动指定 |
| `-Offline` | 无网络：只从 MATLAB 目录装引擎 + 本包，不装 numpy/matplotlib/pandas |

离线安装的原理是：MATLAB 自带的 `extern\engines\python\dist\matlab` 已经是编译好的包，
把它复制进虚拟环境的 site-packages 并补写 `engine\_arch.txt`（四行：`win64`、
`<MATLABROOT>\bin\win64`、`<site-packages>\matlab\engine\win64`、
`<MATLABROOT>\extern\bin\win64`），效果等价于 `pip install`。

## 接 AI 客户端（MCP）

服务端命令统一是：

```
<repo>\.venv\Scripts\python.exe   <repo>\scripts\mcp_launch.py
```

`mcp_launch.py` 会把 `src/` 塞进 `sys.path` 并设好 `AIBRIDGE_HOME`，所以客户端在任意
工作目录下启动都能用。

### DSH（DeepSeek Harness）

在 `~/.dsh/profiles/<profile>/cordis.patch.yml` 末尾追加：

```yaml
- insert:
    - id: mcp-aibridge-matlab
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: aibridge-matlab
        transport: stdio
        command: '<repo>\.venv\Scripts\python.exe'
        args:
          - '<repo>\scripts\mcp_launch.py'
        toolCallTimeoutMs: 900000
```

### Codex CLI / Codex 桌面端

在 `~/.codex/config.toml` 追加：

```toml
[mcp_servers.aibridge]
command = '<repo>\.venv\Scripts\python.exe'
args = ["<repo>\\scripts\\mcp_launch.py"]
tool_timeout_sec = 900
startup_timeout_sec = 60
env_vars = []
```

### Claude Desktop

`claude_desktop_config.json` 的 `mcpServers` 里加同名条目，`command` / `args` 同上。

### 超时

首次调用要起 MATLAB（10–15 s），首次仿真含模型编译（30–45 s）。客户端默认 60 s 会掐断，
所以上面都给了 600–900 s。

## attach 模式：接到用户已经开着的 MATLAB

默认 `AIBRIDGE_MODE=auto`：发现有共享会话就连上去，没有就自己起一个。

让 MATLAB 变成可共享：

```matlab
matlab.engine.shareEngine          % 在当前 MATLAB 里执行
```

或从命令行启动：

```powershell
matlab -r "matlab.engine.shareEngine"
```

再让桥接层只连不建：

```powershell
$env:AIBRIDGE_MODE = "attach"      # 只连；没有共享会话就报错
$env:AIBRIDGE_MATLAB_SESSION = "MATLAB_12345"   # 多个共享会话时指定
```

attach 模式下的差异（重要）：

- 模型开在用户自己的 Simulink 窗口里，看得见；
- 不会改用户的 `Simulink.fileGenControl` 缓存目录；
- `quit` 只断开连接，**不会**关掉用户的 MATLAB；
- `block.highlight` 才有意义（用户看得到高亮）。

## 环境变量总表

| 变量 | 默认 | 作用 |
|---|---|---|
| `AIBRIDGE_HOME` | 自动探测仓库根 | 仓库位置 |
| `AIBRIDGE_MODEL` | `examples/three_phase_bridge/three_phase_bridge.slx` | 默认模型 |
| `AIBRIDGE_RESULTS` | `<repo>/runs` | 结果目录（CSV/PNG） |
| `AIBRIDGE_LOGS` | `<repo>/logs` | 日志与审计 |
| `AIBRIDGE_MODE` | `auto` | `auto` / `start` / `attach` |
| `AIBRIDGE_MATLAB_SESSION` | 空 | 指定共享会话名 |
| `AIBRIDGE_MATLAB_ROOT` | `D:\matlab\1` | 安装引擎时定位 MATLAB |
| `AIBRIDGE_PORT` | `8765` | 守护进程端口 |
