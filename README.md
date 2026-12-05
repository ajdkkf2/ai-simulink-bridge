# ai-simulink-bridge

用 AI（任何支持 MCP 的客户端）直接驱动本机 MATLAB/Simulink：**改参数 → 跑仿真 → 读电压电流 → 出表出图**，
全过程由 AI 自己发起，仿真本身仍在本机真实求解。

面向“让 LLM 真的操作仿真软件”这类需求，不是代码补全，也不是把结果复制回聊天窗口。

![architecture](docs/architecture.png)

## 为什么需要它

直接让 AI 写 `sim()` 脚本有三个麻烦：MATLAB 冷启动慢（每次 15–25 s）、模型参数藏在块路径里、
结果是一堆 MATLAB 对象没法直接回给模型。这个项目把这三件事收进一个可复用的连接层：

| 层 | 做什么 | 在哪运行 |
|---|---|---|
| AI 模型 | 决定参数、判读结果、下结论 | 云端 |
| Agent 宿主 | 提供 MCP 工具通道（DSH / Codex / Claude Desktop…） | 本机 |
| `aibridge` | 持久 MATLAB 会话、语义化操作、结果序列化、审计日志 | 本机 |
| MATLAB/Simulink | 电路求解 | 本机 |

- **持久会话**：引擎启动 11 s、模型加载 9 s 只付一次，之后每个工况 3–5 s。
- **只覆盖参数**：用 `Simulink.SimulationInput` 改参数，`.slx` 不会被写脏。
- **语义接口**：AI 说“α = 30°”，不关心 `FeedforwardControl/Config` 在第几个块里。
- **可审计**：每次调用写进 `logs/trace.jsonl`（时间、来源、耗时、参数、结果摘要）。

## 一键启动

**已经有代码**（克隆或解压后）：双击 `start.cmd`。
它会检查环境，没装就先自动装（约 3 分钟），然后打开网页控制台 `http://127.0.0.1:8770`，浏览器自动弹出。

**全新机器，一行命令**（PowerShell，会自动下载到 `%USERPROFILE%\ai-simulink-bridge` 并装好、启动）：

```powershell
powershell -c "irm https://raw.githubusercontent.com/ajdkkf2/ai-simulink-bridge/main/install.ps1 | iex"
```

只装不启动加 `-NoStart`，装到指定目录用 `-Dir D:\tools\aibridge`：

```powershell
powershell -c "& ([scriptblock]::Create((irm https://raw.githubusercontent.com/ajdkkf2/ai-simulink-bridge/main/install.ps1))) -NoStart -Dir D:\tools\aibridge"
```

装完的效果：双击 `start.cmd` 能出控制台，`connect` 后点按钮就能跑仿真。

## 手动安装（想看清楚每一步）

前置：Windows + MATLAB（Simulink + Simscape Electrical）+ Python 3.9–3.12。

```powershell
git clone https://github.com/ajdkkf2/ai-simulink-bridge.git ai-simulink-bridge
cd ai-simulink-bridge
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_env.ps1

.venv\Scripts\python.exe -m aibridge up                 # 起守护进程（热 MATLAB）
.venv\Scripts\python.exe -m aibridge call ping          # 应打印 MATLAB 版本
.venv\Scripts\python.exe -m aibridge call run.case --json '{"alpha": 30}'
.venv\Scripts\python.exe -m aibridge down
```

`run.case` 返回 `meanUd ≈ 443.13 V`（三相全控桥、阻性负载、α=30°，理论值 445.83 V）。
完整的三工况对比写好了脚本：

```powershell
.venv\Scripts\python.exe examples\three_phase_bridge\exp2_alpha_sweep.py
```

离线环境：`setup_env.ps1 -Offline`，引擎从 `<MATLABROOT>\extern\engines\python` 直接复制，
不联网也能装（画图需要 numpy/matplotlib，离线时需自备）。

## 接 AI 客户端（MCP）

服务端命令统一是 `<repo>\.venv\Scripts\python.exe` + `<repo>\scripts\mcp_launch.py`。
客户端超时要给足（首次起 MATLAB 10–15 s，首次仿真含编译 30–45 s），建议 600–900 s。

DSH（`cordis.patch.yml`）：

```yaml
- insert:
    - id: mcp-aibridge-matlab
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: aibridge-matlab
        transport: stdio
        command: '<repo>\.venv\Scripts\python.exe'
        args: ['<repo>\scripts\mcp_launch.py']
        toolCallTimeoutMs: 900000
```

Codex（`~/.codex/config.toml`）：

```toml
[mcp_servers.aibridge]
command = '<repo>\.venv\Scripts\python.exe'
args = ["<repo>\\scripts\\mcp_launch.py"]
tool_timeout_sec = 900
startup_timeout_sec = 60
```

接好后会多出 20 个 `aib_*` 工具：`aib_ping`、`aib_model_open`、`aib_model_blocks`、`aib_run_case`、
`aib_compare`、`aib_plot_compare`、`aib_block_set`、`aib_block_highlight` …

## 图形界面：本机网页控制台

不想敲命令就用这个，浏览器里点按钮：

```powershell
.venv\Scripts\python.exe -m aibridge.webui          # 自动打开 http://127.0.0.1:8770
```

页面上四件事：

| 按钮 | 做什么 |
|---|---|
| 连接 MATLAB | 启动/复用会话，状态栏显示 MATLAB 版本 |
| 运行仿真 | 用你填的 α 跑一次，刷新结果表并提示偏差 |
| 汇总对比 | 重新拉取对比表（含理论值与偏差） |
| 生成对比图 | 三联图直接显示在页面上 |
| 导出 CSV | 结果表落盘到 `runs/` |
| **从零建全控桥** | 程序化搭三相全控桥（晶闸管 + 6 路脉冲 + 同步角），自动跑一次并与 `2.34·U₂·cosα` 比对 |
| **从零建整流模型** | 程序化 `add_block`/`add_line` 搭出三相不控整流，自动跑一次并与 `1.35·U_ll` 比对 |
| 复制示例模型 | 把当前示例 `.slx` 另存为新文件，作为自己改电路的起点 |

左下角是调用日志，和 `logs/trace.jsonl` 同源——**这份日志就是"AI/程序真的在操作软件"的证据**。
控制台只调用普通操作（`ping` / `run.case` / `compare` / `plot.compare` / `model.build`），
所以和 CLI、MCP 行为完全一致。

注意：它自己会占一个 MATLAB 会话，别和别的守护进程同时开。

## 任务三：让程序从零建电路模型

`model.build` 不是复制模板，而是真的用 Simulink API 逐块搭。两种电路：

| kind | 电路 | 理论判据 | 实测 |
|---|---|---|---|
| `bridge` | **三相全控桥**（晶闸管、可控） | `2.34·U₂·cosα` | α=30° → 443.24 V（理论 445.83，−0.58%）<br>α=45° → 361.56 V（理论 364.02，−0.68%） |
| `rectifier` | 三相不控整流（二极管） | `1.35·U_ll` | 512.67 V（理论 513，−0.065%） |

全控桥的难点是触发同步。这里没有用 PLL：电源是理想 50 Hz，同步角直接用
`Clock → 2π·50` 生成，喂给 6 脉冲发生器的 `wt` 输入，`alpha` 由常数块给，`Block` 输入给 0
（与示例模型一致）。所以整个模型是自洽的、可以独立打开的。

```powershell
# 全控桥（默认 α=30）
.venv\Scripts\python.exe -m aibridge call model.build --json '{"kind":"bridge","alpha":30}'
# 不控整流
.venv\Scripts\python.exe -m aibridge call model.build --json '{"kind":"rectifier"}'
```

建完留一个 `runs/ai_built_bridge.slx`（或 `ai_built_rectifier.slx`）和框图 PNG。

![built bridge](docs/ai_built_bridge.png)

### AI 自己建模：先查库，再写 spec，再验

要让模型（而不是人）决定用什么块，它得能"查"。接口提供两个查询操作：

| 操作 | 作用 | 需要 MATLAB |
|---|---|---|
| `lib.search` | 离线目录检索：关键词（中英文都行）→ 块路径、电气/信号端口、可设参数、用法备注 | 否 |
| `lib.info` | 现场读取某个库块的真实掩码参数与端口（临时加进 scratch 模型再删掉） | 是 |

拿到路径后，模型把拓扑写成 spec 交给 `model.build`，再用 `sim.verify` 对理论值。

四步调用的完整演示（不需要 API Key；回放的是模型会发出的那几次工具调用）：

```powershell
.venv\Scripts\python.exe -m aibridge.agent --scripted build
```

```
[tool] aib_lib_search {"query": "bridge"}
[result] Universal Bridge | powerlib/Power Electronics/Universal Bridge | ac 3 / dc 2 / gate 1(signal)
[tool] aib_lib_search {"query": "pulse"}
[result] Pulse Generator (Thyristor, 6-Pulse) | in 3 / out 1 | GenType, Delta, pwidth, Double_Pulse, Ts
[tool] aib_model_build {"kind": "spec", "spec": {...}}
[result] {"ok": true, "blocks": 11, "lines": 13, "metrics": {"ud": {"mean": 443.199}}}
[tool] aib_sim_verify {"expected": "2.34*u2*cos(radians(30))", "tol": 2}
[result] {"ok": true, "actual": 443.159, "expected": 445.83, "errorPct": -0.599}
```

配上 Key 之后，这四步由模型自己决定，`--verify` 保证它不能跳过验证：

```powershell
$env:AIBRIDGE_LLM_API_KEY = "sk-..."
.venv\Scripts\python.exe -m aibridge.agent "用 spec 建一个三相全控桥，跑 α=30 并验证" --verify
```

### 任意拓扑：用 spec 描述

`bridge` / `rectifier` 只是两种预置。真正"任意"的是 `kind="spec"`：你用 JSON 说明
**放哪些块、怎么连、参数是什么**，程序照着搭、跑、量，不预设任何拓扑。

```json
{
  "name": "my_model",
  "stopTime": "0.1",
  "solver": {"Solver": "FixedStepDiscrete", "FixedStep": "1e-5"},
  "blocks": [
    {"name": "Vsrc", "library": "powerlib/Electrical Sources/AC Voltage Source",
     "position": [30, 110, 80, 170],
     "params": {"Amplitude": "311.13", "Frequency": "50"}},
    {"name": "Bridge", "library": "powerlib/Power Electronics/Universal Bridge",
     "params": {"Arms": "2", "Device": "Diodes"}}
  ],
  "lines": [["Vsrc/LConn1", "Bridge/LConn1"], ["Vsrc/RConn1", "Bridge/LConn2"]],
  "log": [{"name": "ud", "from": "Vmeas/1"}],
  "measure": {"window": [0.06, 0.1]}
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `name` | ✓ | 模型名 / 文件名 |
| `blocks` | ✓ | `name`、`library`（任意块路径）、`position`、`params` |
| `lines` | | `[from, to]`；电气端子写 `LConn1` / `RConn1`，信号端口写 `1`、`2` |
| `log` | | 自动加 To Workspace，`name` 就是变量名 |
| `solver` / `stopTime` | | 模型参数 |
| `measure` | | 给了就真跑一次，返回每个 log 变量的 `mean` / `peak` / `min` |

仓库里带了两个现成 spec，可直接改：

| spec | 电路 | 实测 |
|---|---|---|
| `examples/specs/three_phase_bridge.json` | 三相全控桥 | Ud 443.20 V（理论 445.83） |
| `examples/specs/single_phase_rectifier.json` | 单相二极管整流 | Ud 197.82 V（理论 198，−0.09%） |

```powershell
.venv\Scripts\python.exe -m aibridge call model.build --json '{"kind":"spec","specFile":"examples/specs/single_phase_rectifier.json"}'
```

控制台里也有一栏：填 spec 路径 → **按 spec 建模型**。

说到底，"任意"分两半：**执行**是通用的（任何块、任何连线），**设计知识**仍在你或 AI 那边——
spec 写错了模型照样会搭出来，但 `sim.verify` 会在数字上把它拦下来。

### 验证闸门：建完必须跑数，跑不出来不许交差

"能打开"不等于"能算对"。`sim.verify` 把这个要求变成硬约束：

```powershell
.venv\Scripts\python.exe -m aibridge call sim.verify --json '{"expected":"1.35*u_ll","tol":1}'
```

```json
{"ok": true, "actual": 512.67, "expected": 513.0, "errorPct": -0.064, "hint": ""}
```

期望值可以是数字，也可以是表达式（`1.35*u_ll`、`2.34*u2*cos(radians(alpha))`），
`u_ll` / `u2` / `alpha` 直接可用。没通过时会返回"输出偏低/偏高"的排查方向：

```json
{"ok": false, "actual": 512.67, "expected": 600.0, "errorPct": -14.6,
 "hint": "输出偏低：检查触发角是否真的生效、器件是否用理想开关、统计窗口是否落在稳态…"}
```

agent 里用 `--verify` 打开闸门：模型没有拿到 `ok=true` 就**不允许给结论**，会被退回要求实测（最多退两次）：

```powershell
.venv\Scripts\python.exe -m aibridge.agent "建一个三相不控整流并验证" --satk --verify
```

这条链路把"任意拓扑"的可行性问题变成了一个工程问题：**建得出 + 跑得动 + 对得上**，三者都过才算成。

想建带触发的全控桥（需要 PLL 同步）建议走 MathWorks 的 Simulink Agentic Toolkit，
用 `--satk` 把它的 `model_edit` 接进来；本仓库的从零建模型定位是"不依赖外部工具也能跑通的闭环"。

## 自带 agent：一把 API Key 直接跑（不需要任何桌面客户端）

不想装 MCP 客户端？仓库里带了一个 200 行的 agent 循环，直接调 OpenAI 兼容的
`/chat/completions`（DeepSeek、OpenAI、通义千问、Moonshot、本地 vLLM/Ollama 都行），
把 20 个操作当作 function-calling 工具发给模型：

### 用 DeepSeek 的 Key，三步

**1. 拿 Key**：<https://platform.deepseek.com> → API keys → 创建，形如 `sk-xxxxxxxx`。

**2. 设到当前窗口**（只对这个 PowerShell 会话生效，不写进任何文件）：

```powershell
$env:AIBRIDGE_LLM_API_KEY = "sk-你的key"
```

想长期生效（新开窗口也有）：

```powershell
[Environment]::SetEnvironmentVariable("AIBRIDGE_LLM_API_KEY", "sk-你的key", "User")
```

**3. 先验证 Key，再跑任务**：

```powershell
cd 'D:\自动化24级\大三\大三上\电机\ai-simulink-bridge'
.venv\Scripts\python.exe -m aibridge.agent --check-llm
```

成功的输出：

```
endpoint : https://api.deepseek.com/chat/completions
model    : deepseek-chat
api key  : 已设置（35 字符）

[成功] 1.2 s，回复：就绪
```

然后直接下任务（默认就用 DeepSeek，不用再传参数）：

```powershell
.venv\Scripts\python.exe -m aibridge.agent "用三相全控桥跑 α=30/45/60，和理论值对比，出图"
# 带验证闸门
.venv\Scripts\python.exe -m aibridge.agent "跑 α=30/45/60 并和理论对比" --verify
```

两个坑先说清楚：

- **模型**：工具调用要用 `deepseek-chat`；`deepseek-reasoner` 不支持 function calling，选它会直接报错。
- **余额**：DeepSeek 是预付费，余额不足会返回 402；`--check-llm` 会把这类错误直接翻译成人话。

跑起来长这样（真实的调用与返回，不是演示文案）：

```
[tool] aib_ping {}
[result] {"matlabVersion": "24.2.0.2740171 (R2024b) Update 1", "sessionMode": "start", ...}
[tool] aib_run_case {"alpha": 45}
[result] {"alphaApplied": 45, "meanUd": 361.31, "theoryUd": 364.02, "errorPct": -0.75, ...}
...
[final] 三个工况的平均输出为 443.13 / 361.31 / 254.94 V ……
```

换别的厂商只改两个环境变量：

```powershell
# OpenAI
$env:AIBRIDGE_LLM_BASE_URL = "https://api.openai.com"; $env:AIBRIDGE_LLM_MODEL = "gpt-4.1"
# 本地 Ollama（OpenAI 兼容模式）
$env:AIBRIDGE_LLM_BASE_URL = "http://127.0.0.1:11434/v1"; $env:AIBRIDGE_LLM_MODEL = "qwen2.5"
```

没有 Key 也能先验证工具链路（回放固定脚本，不联网）：

```powershell
.venv\Scripts\python.exe -m aibridge.agent --scripted
```

实现只有四个文件：`agent/llm.py`（HTTP + tool calling）、`agent/tools.py`（把 ops 转成工具 schema）、
`agent/loop.py`（循环与脚本化替身）、`agent/__main__.py`（CLI）。要接自己的模型，
实现一个带 `chat(messages, tools)` 方法的类即可，参考 `ScriptedClient`。

### 顺手接上 Simulink Agentic Toolkit

同一个 agent 还能借用别的 MCP 服务器。装了 MathWorks 的 Simulink Agentic Toolkit 后，
加 `--satk` 就会把它的 14 个工具（`model_edit`、`model_read`、`model_check`…）并进来：

```powershell
.venv\Scripts\python.exe -m aibridge.agent --list-tools --satk     # 看一眼合并后的工具表
.venv\Scripts\python.exe -m aibridge.agent "新建单相全控桥模型并自检" --satk
```

合并后一共 34 个工具：`aib_*` 跑仿真、`mcp_satk_*` 建/改模型。

前提是 MATLAB 会话已按 SATK 的要求初始化（`addpath('<toolkit>\simulink'); satk_initialize`），
否则 `mcp_satk_*` 调用会返回 "函数或变量 'model_edit' 无法识别"。

也可以接任意别的 MCP 服务器，写个 JSON 就行：

```json
{"servers": [{"name": "mine", "command": "python", "args": ["my_server.py"], "timeout": 120}]}
```

```powershell
.venv\Scripts\python.exe -m aibridge.agent "..." --mcp-config .\servers.json
```

## 作为 skill 使用

`skill/SKILL.md` 是给 AI 代理看的操作手册（带 `references/` 渐进披露：安装、操作清单、
模型约定、踩坑记录）。把 `skill/` 放进你的 skills 目录，或直接让代理读它，代理就知道
先 `ping` 验证、再逐点 `run.case`、最后 `compare` 出结论，而不是自己编数字。

## 在已经打开的 Simulink 里工作（attach）

不想让 AI 另起一个看不见的 MATLAB？让现有会话可共享，然后让它连上来：

```matlab
matlab.engine.shareEngine
```

```powershell
$env:AIBRIDGE_MODE = "attach"
.venv\Scripts\python.exe -m aibridge up
.venv\Scripts\python.exe -m aibridge call block.highlight --json '{"block":"UniversalBridge"}'
```

模型开在**你的** Simulink 窗口里，改参数时对应块会高亮；`aibridge down` 只断开连接，
不会关掉你的 MATLAB（实测：主进程仍在，pid 不变）。

## 主要操作

| 操作 | 用途 |
|---|---|
| `ping` | 连通性 + 会话模式（start/attach）+ MATLAB pid |
| `model.open` / `model.info` | 加载模型，返回求解器、步长、控制参数块、日志信号 |
| `model.blocks` | 按深度列块（结构浏览） |
| `run.case` | 改参数 + 跑仿真 + 取指标 + 落波形 CSV |
| `compare` / `table.write` / `plot.compare` | 对比表、CSV、三合一对比图 |
| `block.get` / `block.set` / `block.highlight` | 块级参数读写与高亮（默认不写盘） |
| `trace.tail` | 最近的调用审计 |
| `quit` | 关会话（attach 模式只断开） |

完整参数与返回字段见 [`skill/references/ops.md`](skill/references/ops.md)。

## 示例结果

三相全控桥、阻性负载 20 Ω、相电压 220 V、统计窗口 0.14–0.20 s：

| α/(°) | Ud/V | Id/A | 理论值/V | 偏差 |
|---|---|---|---|---|
| 30 | 443.13 | 22.157 | 445.83 | −0.61% |
| 60 | 254.94 | 12.747 | 257.40 | −0.96% |
| 90 | 67.86 | 3.393 | 68.97 | −1.61% |

α = 90° 时阻性负载已进入**断续导通**，若继续用连续段公式 `2.34U₂cosα` 会算出 0 V——
这也是 skill 里专门强调“先看 `conductionRatio` 再套公式”的原因。

## 仓库结构

```
src/aibridge/        连接层（会话、语义操作、MCP/CLI 前端、分析、审计）
matlab/              MATLAB 侧被调函数（加载、块定位、单工况仿真、框图导出、块读写）
skill/               SKILL.md + references/（给 AI 代理的操作手册）
examples/three_phase_bridge/   示例模型与两个示例脚本
scripts/             守护进程启停、MCP 启动器、引擎自检、离线 .pth 与 _arch.txt 工具
tests/               不依赖 MATLAB 的单元测试（CI 跑这些）
docs/                架构图、中文教程
```

## 已知限制

- 只在 Windows + R2024b 上验证过；Linux/macOS 需改写 PowerShell 脚本（Python 部分与平台无关）。
- 依赖 MATLAB 的 Python 引擎版本窗口（R2024b 为 3.9–3.12）。
- 同一时间只应有一个引擎占用许可：CLI 守护进程与 MCP 服务器二选一，或全用 attach。
- MATLAB 在 `pause` / 模态对话框中无法接受连接（有 180 s 握手超时保护）。
- 示例模型只覆盖阻性负载；带反电动势或滤波电感需要改 `matlab/aib_run_case.m` 的判据。

## 开发

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v    # 22 个用例，不需要 MATLAB
```

CI 见 `.github/workflows/ci.yml`（3.9–3.12 矩阵，只跑不依赖 MATLAB 的测试）。

## License

MIT，见 [LICENSE](LICENSE)。
