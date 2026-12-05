# 操作清单

MCP 里工具名是 `aib_` + 操作名（`.` 换成 `_`），例如 `run.case` → `aib_run_case`。
CLI 里用原名：`aibridge call run.case --json '{"alpha":30}'`。

## 会话与模型

| 操作 | 参数 | 返回要点 |
|---|---|---|
| `ping` | — | `matlabVersion`、`sessionMode`（start/attach）、`sessionName`、`matlabPid`、`runsThisSession` |
| `ops.list` | — | 全部操作与说明（自查能力边界） |
| `model.open` | `path?` | `model`、`solver`、`stopTime`、`fixedStep`、`controlBlock`、`controlConfig`、`blocks`、`loadSeconds` |
| `model.info` | — | 同上（未加载则自动加载） |
| `model.blocks` | `depth?`（默认 1） | `count`、`blocks`（`路径 \| 类型 \| 掩码类型`） |
| `model.snapshot` | `outPng?` | `png`、`bytes` |
| `model.close` | — | `closed`（不保存） |
| `lib.search` | `query`（中英文均可）、`domain?`、`limit?` | 离线检索块目录：返回块路径、端口、可设参数、备注；建模前先查 |
| `lib.info` | `path` | 现场读取某库块的掩码类型、信号/电气端口与全部参数当前值 |
| `model.build` | `kind`（`bridge` / `rectifier` / `spec` / `copy`）、`name?`、`alpha?`、`spec?`、`specFile?` | 从零搭电路并仿真验证：`bridge` 三相全控桥（用 `alpha`，判据 `2.34*u2*cos(radians(alpha))`）、`rectifier` 二极管整流（判据 `1.35*u_ll`）、`spec` 按 JSON 描述搭任意拓扑（返回 `blocks`、`lines`、`metrics`）；`copy` 复制示例模型 |
| `model.measure` | `model?`、`window?` | 跑任意模型并取出它记录的 `ud` / `id`，返回 `meanUd`、`meanId`、`peakId`、`rippleUd`、`signals` |
| `sim.verify` | `expected`（数字或表达式）、`metric?`、`tol?`、`alpha?`、`window?` | 验证闸门：实跑 → 取指标 → 比对，返回 `ok`、`errorPct`、`hint` |

## 仿真

| 操作 | 参数 | 返回要点 |
|---|---|---|
| `run.case` | `alpha`（必填，0–120）、`ref?`、`stopTime?`、`window?`、`runId?` | `meanUd`、`meanId`、`peakId`、`rippleUd`、`conductionRatio`、`alphaApplied`、`theoryUd`、`errorPct`、`wallSeconds`、`csv` |
| `runs.list` | — | 本会话已跑工况摘要 |
| `waveform.read` | `runId?`、`maxPoints?` | 降采样后的 `t` / `ud` / `id` |
| `compare` | `u2?`（默认 220） | 对比表行：`alphaDeg`、`meanUdV`、`meanIdA`、`peakIdA`、`rippleV`、`conduction`、`theoryUdV`、`errorPct`、`mode` |
| `theory` | `alpha`、`u2?` | `theoryUd`、`branch`、`mode`（continuous / discontinuous / blocked） |
| `table.write` | `outCsv?` | `csv`、`rows` |
| `plot.compare` | `outPng?`、`title?` | `png`（三联图：电压波形、电流波形、平均值-触发角曲线） |
| `plot.single` | `runId?`、`outPng?` | `png`（单工况：电压、电流、触发角） |

## 块级

| 操作 | 参数 | 返回要点 |
|---|---|---|
| `block.get` | `block`、`param` | `block`（解析后的全路径）、`value`、`display` |
| `block.set` | `block`、`param`、`value`、`save?` | `before`、`after`、`persisted` |
| `block.highlight` | `block`、`on?` | `highlighted` |

块引用支持四种写法：全路径、模型内相对路径（`FeedforwardControl/Config`）、唯一块名
（`Config`）、Simulink ID（`three_phase_bridge:14`）。重名会报错并提示用全路径。

## 审计

| 操作 | 参数 | 说明 |
|---|---|---|
| `trace.tail` | `n?`（默认 10） | 最近 n 条调用记录（时间、来源、耗时、参数、结果摘要） |
| `quit` | — | 关会话；attach 模式只断开，不关用户的 MATLAB |

## 返回约定

- 所有操作返回 JSON 对象；失败时客户端收到 `isError: true` 与异常文本。
- 波形不塞进 JSON：`run.case` 把 6000 点写进 CSV，JSON 只带指标和路径。
- `alphaApplied` 是“参数真的生效”的证据，务必和请求值核对。
