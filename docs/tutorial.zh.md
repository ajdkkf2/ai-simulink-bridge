# 中文教程：把 AI 接到 Simulink 上

本文是最短可用路径。完整安装细节见 [`skill/references/setup.md`](../skill/references/setup.md)，
操作与返回字段见 [`skill/references/ops.md`](../skill/references/ops.md)，
踩坑记录见 [`skill/references/troubleshooting.md`](../skill/references/troubleshooting.md)。

## 1. 环境

- Windows 10/11
- MATLAB R2024b（Simulink + Simscape Electrical）
- Python 3.9–3.12（MATLAB 引擎的硬窗口，3.13 不行）

```powershell
git clone <repo> ai-simulink-bridge
cd ai-simulink-bridge
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup_env.ps1
```

脚本会建 `.venv`、从 MATLAB 目录装 `matlabengine`、装本包与绘图依赖、跑一次引擎自检。
无网络时加 `-Offline`。

## 2. 第一次跑通

```powershell
.venv\Scripts\python.exe -m aibridge up            # 守护进程 + 热 MATLAB
.venv\Scripts\python.exe -m aibridge call ping     # 看到真实 MATLAB 版本才算通
.venv\Scripts\python.exe -m aibridge call model.open
.venv\Scripts\python.exe -m aibridge call run.case --json '{"alpha": 30}'
```

期望：`meanUd ≈ 443.13 V`、`alphaApplied = 30`、`errorPct ≈ −0.61`。
第一次仿真会编译模型（30–45 s），之后每个工况 3–5 s。

跑完记得 `aibridge down`。

## 3. 三种用法

| 场景 | 用法 |
|---|---|
| AI 客户端里自然语言驱动 | 配 MCP（见 README），AI 自己调 `aib_*` 工具 |
| 自己写脚本复现 | `client.call("run.case", {"alpha": 30})`，参考 `examples/` |
| 手工排查 | `aibridge call <op> --json ...` 逐条试 |

## 4. 接到已经打开的 MATLAB / Simulink

```matlab
matlab.engine.shareEngine
```

```powershell
$env:AIBRIDGE_MODE = "attach"
.venv\Scripts\python.exe -m aibridge up
.venv\Scripts\python.exe -m aibridge call block.highlight --json '{"block":"UniversalBridge"}'
```

此时模型开在你自己的 Simulink 窗口里，改参数时块会高亮；`down` 只断开，不关你的 MATLAB。

## 5. 看结果

```powershell
.venv\Scripts\python.exe -m aibridge call compare        # 对比表（含理论值与偏差）
.venv\Scripts\python.exe -m aibridge call plot.compare   # 三合一对比图
.venv\Scripts\python.exe -m aibridge call table.write    # CSV
```

产物在 `runs/`（可用 `AIBRIDGE_RESULTS` 改）。每次调用都记在 `logs/trace.jsonl`。

## 6. 换成自己的模型

1. 把 `.slx` 放进 `examples/<你的模型>/`，设 `AIBRIDGE_MODEL` 指向它；
2. 如果控制参数块不叫 `FeedforwardControl/Config`，改 `matlab/aib_control_block.m` 的定位逻辑；
3. 要换指标，改 `matlab/aib_run_case.m` 里统计那一段（信号用 `simOut.who` 探测，新增日志信号不用改连接层）；
4. 理论值与公式在 `src/aibridge/analysis.py`。

## 7. 排错顺序

1. `import matlab.engine` 失败 → Python 版本不在 3.9–3.12。
2. `ping` 超时 → 客户端超时太短，调到 600–900 s。
3. “统计窗口内没有采样点” → `stopTime` 与 `window` 关系不对。
4. “无法识别的字段名 xxx” → 模型没记录该信号。
5. 两个 MATLAB 抢许可 → 只留一个（`down` 或 attach）。
