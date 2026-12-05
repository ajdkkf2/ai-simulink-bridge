---
name: simulink-bridge
description: 用 MCP 工具或 CLI 驱动本机 MATLAB/Simulink 做参数化仿真与结果对比——改块参数或触发角、跑仿真、读电压电流、出结果表与对比图。当用户说“帮我跑 Simulink 仿真”“批量改参数对比波形”“扫一下某个参数”“把 MATLAB/Simulink 接到 AI 上”“AI 直接操作 Simulink”时使用。
license: MIT
---

# Simulink bridge

把 AI 的“改参数 → 跑仿真 → 读数据 → 出结果”变成一次工具调用。仿真本身仍由本机
MATLAB/Simulink 完成，AI 只负责决定参数、判读数据、组织结论。

## 0. 先判断怎么接

| 现象 | 说明 | 怎么做 |
|---|---|---|
| 有 `aib_*` 工具 | MCP 已接好（推荐路径） | 直接用工具，见第 1 节 |
| 没有工具，但有 `.venv` 和 `aibridge` | 只能走命令行 | 用第 2 节的 CLI |
| 两者都没有 | 还没装 | `setup_env.ps1`，见 `references/setup.md` |

先用一句话确认链路：调用 `aib_ping`（或 `aibridge call ping`）。**必须**看到真实的
MATLAB 版本号（例如 `24.2.0.2740171 (R2024b) Update 1`）才算连通；返回里没有版本号就
说明还停在模拟层，不要继续往下编结果。

## 1. MCP 标准流程

```
aib_ping                       # 连通性 + 会话模式（start / attach）
aib_model_open                 # 加载模型，返回求解器、步长、控制参数块、可用信号
aib_model_blocks {depth:1}     # 想看懂结构时再调，不要一开始就 dump 全模型
aib_run_case {alpha: 30}       # 改参数 + 跑仿真 + 取指标 + 落波形 CSV
aib_run_case {alpha: 60}
aib_run_case {alpha: 90}
aib_compare                    # 汇总表，含理论值与偏差百分比
aib_plot_compare               # 三合一对比图
aib_table_write                # 结果表 CSV
```

要点：

- **一次只改一个变量**，并把返回里的 `alphaApplied`（或等价回显）和请求值核对一遍，
  确认参数真的生效，而不是模型里的残留值。
- `run.case` 用 `Simulink.SimulationInput` 覆盖参数，**不会**改动 `.slx`；不要为了改参数
  去 `save_system`。
- 指标里的 `conductionRatio`、`conductionMode` 用来判断是否进了断续区；理论公式会换分支，
  详见 `references/model-contract.md`。
- 连续跑多个工况时，第一次会付模型编译时间（几十秒），之后每工况几秒，属正常。

## 2. 没有 MCP 时的 CLI

```powershell
aibridge up                                  # 起守护进程（保活一个热 MATLAB）
aibridge call ping
aibridge call run.case --json '{"alpha": 30}'
aibridge call compare
aibridge call plot.compare
aibridge down                                # 用完关掉，别和别的 MATLAB 抢许可
```

参数里带引号容易被 shell 吃掉，就用 `--file args.json` 传。

## 3. 用户正在看 Simulink 时（attach 模式）

如果用户已经打开了 MATLAB/Simulink，不要另起一个引擎——那样他看不到你在做什么，还会
抢许可。让他先在 MATLAB 里执行 `matlab.engine.shareEngine`（或从 `matlab -r
"matlab.engine.shareEngine"` 启动），然后：

```powershell
$env:AIBRIDGE_MODE = "attach"
aibridge up
```

模型会开在**他的** Simulink 窗口里，改参数时可以用 `block.highlight` 让对应块闪一下，
用户一眼就知道你在动哪里。用完 `api.quit` 只断开连接，不会关掉他的 MATLAB。

## 4. 块级交互（结构 / 参数）

```
aib_model_blocks {depth: 1}                      # 列表：路径 | 类型 | 掩码类型
aib_block_get  {block: "FeedforwardControl/Config", param: "Value"}
aib_block_set  {block: "Config", param: "Value", value: "[0 45 360 0 .2 .4]"}
aib_block_highlight {block: "Config"}            # 让用户看见
```

`block` 支持全路径、模型内相对路径、唯一块名、`模型:14` 这种 Simulink ID。`block.set`
默认只改内存不写盘；只有显式 `save: true` 才会动 `.slx`。

## 5. 结果怎么交回

- 数字写进回答（平均值、峰值、偏差百分比），不要只给文件路径。
- 图用 `plot.compare` 生成后直接展示；表格用 `table.write`，并说明列含义。
- 与理论值偏差超过 5% 时先别下结论，检查：触发角是否生效、统计窗口是否在稳态、
  负载是否已进入断续区。

## 6. 建模型（任务三）

顺序不能跳：**先查库，再写 spec，再搭，最后验证**。

```
aib_lib_search {query: "bridge"}     # 拿真实块路径、端口、参数名，别凭记忆猜
aib_lib_info   {path}                # 需要完整参数表时
aib_model_build {kind: "spec", spec: {...}}
aib_sim_verify {expected: "1.35*u_ll", tol: 1}
```

`expected` 可写数字或表达式（`u_ll`、`u2`、`alpha` 可用）。**没有 `ok=true` 不得下结论**——
模型能打开、能编译，都不代表算得对。没通过时按 `hint` 里“偏低/偏高”的方向改：
触发是否生效、器件是否理想、统计窗口是否在稳态、负载是否对，最多迭代三次。

## 7. 失败时的顺序

1. 引擎起不来 → `references/setup.md` 的版本矩阵（Python 3.9–3.12 是硬约束）。
2. 报“统计窗口内没有采样点” → `stopTime` 与 `window` 的关系见 `references/troubleshooting.md`。
3. 报“无法识别的字段名 xxx” → 模型没有记录该信号，用 `model.blocks` 或
   `simOut.who` 查实际日志信号。
4. 两个 MATLAB 抢许可 → 只留一个，`aibridge down` 或关掉另一个客户端。

## 参考

- `references/setup.md` — 环境矩阵、安装（含离线）、MCP 注册（DSH / Codex / Claude）
- `references/ops.md` — 全部操作与返回字段
- `references/model-contract.md` — 示例模型的参数块、日志信号、理论公式
- `references/troubleshooting.md` — 真实踩过的坑与修法
