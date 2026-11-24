# 真实踩过的坑

按“症状 → 原因 → 处理”组织，都是本项目开发过程中真实发生并已解决的。

## 环境

**1. `import matlab.engine` 失败**
Python 版本不在 MATLAB 引擎窗口内（R2024b 是 3.9–3.12）。用 `py -3.12/-3.11/-3.10/-3.9`
找一个，重建 venv。

**2. 装完引擎 `import` 报 `unable to read ... _arch.txt`**
手动复制 `dist\matlab` 时漏了架构文件。要么走 `pip install <MATLABROOT>\extern\engines\python`，
要么补写四行 `_arch.txt`（见 `setup.md`）。

**3. PowerShell 5.1 下安装脚本中途退出**
`ErrorActionPreference='Stop'` 会把原生命令写到 stderr 的内容当成致命错误。
处理：脚本改成 `Continue` 并显式判断 `$LASTEXITCODE`。

**4. `pip install -e .` 报找不到包**
本项目是 src 布局，`pyproject.toml` 里必须写 `package-dir = {"" = "src"}` 与
`[tool.setuptools.packages.find] where = ["src"]`。

## 运行

**5. 报“统计窗口内没有采样点”**
`stopTime` 传了 0 本意是“沿用模型设置”，但 MATLAB 里 `~isempty(0)` 为真，仿真时长被设成
0 秒。处理：改成 `stopTime > 0` 才覆盖。

**6. 改了 `.m` 但行为没变**
MATLAB 缓存了已编译的函数文件。处理：每次调用前 `clear functions`（桥接层已在
`call_json` 里做了）。

**7. 报“无法识别的字段名 `us`”**
三相模型没有记录电源电压信号，代码却按固定字段名取。处理：用 `simOut.who` 运行时探测
实际日志信号，缺的补 NaN。

**8. 两个 MATLAB 抢许可**
CLI 守护进程与 MCP 服务器各起了一个引擎。处理：同时只留一个；不用时 `aibridge down`，
或把另一个客户端退出。

**9. CSV 读回来形状不一致**
文件末尾空行让 `csv.reader` 多出一行空列表。处理：改用 `numpy.loadtxt(skiprows=1)`。

**10. `--json '{"alpha":30}'` 的引号被 shell 吃掉**
多层引号转义问题。处理：把参数写进 JSON 文件，用 `--file args.json`。

## MCP / attach

**11. 客户端里没有 `aib_*` 工具**
配置没生效或路径写错。检查：`command` 指向真实存在的 `python.exe`；重启客户端；
先手工跑一次 `<python> <repo>\scripts\mcp_launch.py`，看 stderr 有没有报错。

**12. 工具一调就超时**
客户端默认 60 s 太短（首次要起 MATLAB）。把 `toolCallTimeoutMs` / `tool_timeout_sec`
调到 600–900 s。

**13. `AIBRIDGE_MODE=attach` 报找不到共享会话**
MATLAB 那边没执行 `matlab.engine.shareEngine`（或执行后被关掉了）。
`matlab.engine.find_matlab()` 可以列出当前可用会话名。

**14. attach 之后 `quit` 把 MATLAB 关了**
不该发生：`quit` 只对自己启动的会话执行 `exit`，attach 模式只断开连接。若确实遇到，
检查是不是用了 `start` 模式却以为是 attach。

## 结果判读

**15. α = 90° 时理论和仿真差 68 V**
不是模型错，是公式用错分支：阻性负载 α > 60° 已断续。看 `conductionRatio` 与
`conductionMode`，换断续段公式。

**16. 第一次仿真特别慢（30–45 s）**
模型编译。同一个 MATLAB 会话里后续工况只要 3–5 s；换模型或改模型结构会重新编译。
