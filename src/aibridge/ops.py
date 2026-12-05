"""Semantic operations shared by the daemon, the CLI and the MCP server.

Each operation is one *thing the AI may want to do* ("run this firing angle"),
not one raw MATLAB call. That indirection is what keeps the agent from having to
know block paths, MATLAB types or Simulink APIs.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__, analysis, config, trace
from .core import Bridge, MatlabCallTimeout, MatlabNotAvailable


class OpError(RuntimeError):
    """A user-facing operation error (bad argument, missing model, ...)."""


class Op:
    def __init__(self, name: str, summary: str, schema: Dict[str, Any],
                 handler, timeout: float = 900.0, mcp: bool = True):
        self.name = name
        self.summary = summary
        self.schema = schema
        self.handler = handler
        self.timeout = timeout
        self.mcp = mcp

    def tool(self) -> Dict[str, Any]:
        return {"name": "aib_" + self.name.replace(".", "_"),
                "description": self.summary,
                "inputSchema": self.schema}


OPS: Dict[str, Op] = {}


def op(name: str, summary: str, schema: Optional[Dict[str, Any]] = None,
       timeout: float = 900.0, mcp: bool = True):
    def register(fn):
        OPS[name] = Op(name, summary, schema or {"type": "object", "properties": {}},
                       fn, timeout, mcp)
        return fn
    return register


def dispatch(bridge: Bridge, name: str, args: Optional[Dict[str, Any]] = None,
             source: str = "cli") -> Dict[str, Any]:
    """Execute one operation, timing it and appending to logs/trace.jsonl."""
    args = dict(args or {})
    entry = OPS.get(name)
    if entry is None:
        raise OpError("unknown operation %r; available: %s" % (name, ", ".join(sorted(OPS))))
    t0 = time.perf_counter()
    try:
        result = entry.handler(bridge, args)
    except Exception as exc:  # noqa: BLE001 - every failure is reported the same way
        trace.log(name, args, False, (time.perf_counter() - t0) * 1000.0,
                  error="%s: %s" % (type(exc).__name__, exc), source=source)
        raise
    trace.log(name, args, True, (time.perf_counter() - t0) * 1000.0, result=result, source=source)
    return result


# ---------------------------------------------------------------- arg helpers
def _float(args: Dict[str, Any], key: str, default: float) -> float:
    value = args.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        raise OpError("argument %r must be a number, got %r" % (key, value))


def _str(args: Dict[str, Any], key: str, default: Optional[str] = None) -> Optional[str]:
    value = args.get(key, default)
    return None if value is None else str(value)


def _path(args: Dict[str, Any], key: str, default: Path) -> Path:
    value = args.get(key)
    return Path(default) if not value else Path(str(value))


# ----------------------------------------------------------------- operations
@op("ping", "检查 AI 与 MATLAB/Simulink 的链路是否连通：启动（或复用）MATLAB 引擎，"
            "返回 MATLAB 版本、当前模型、本次会话已完成的仿真次数。",
    {"type": "object", "properties": {}}, timeout=300.0)
def _ping(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    first = not bridge.session.started
    if first:
        bridge.session.start()
    info = bridge.session.info()
    try:
        info["matlabVersion"] = str(bridge.session.eval_str("version")).strip()
    except Exception:
        info["matlabVersion"] = None
    info.update({
        "aibridgeVersion": __version__,
        "model": bridge.model,
        "runsThisSession": len(bridge.runs),
        "firstStart": first,
    })
    return info


@op("model.open", "加载基础 Simulink 模型并返回结构信息（求解器、步长、控制参数块、顶层模块）。"
                  "不指定 path 时使用项目自带的 model/three_phase_bridge.slx。",
    {"type": "object", "properties": {"path": {"type": "string",
     "description": "模型路径（可选，默认 model/three_phase_bridge.slx）"}}}, timeout=600.0)
def _model_open(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    path = Path(args["path"]) if args.get("path") else None
    return bridge.open_model(path)


@op("model.info", "返回已加载模型的描述信息（若尚未加载则自动加载）。",
    {"type": "object", "properties": {}}, timeout=600.0)
def _model_info(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    bridge.ensure_model()
    return bridge.model_info or {}


@op("model.snapshot", "把 Simulink 模型框图导出为 PNG（用于报告插图）。",
    {"type": "object", "properties": {"outPng": {"type": "string",
     "description": "输出 PNG 路径（可选）"}}}, timeout=300.0)
def _model_snapshot(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = bridge.ensure_model()
    out = _path(args, "outPng", config.RESULTS_DIR / "model.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    return bridge.session.call_json("aib_model_snapshot", model, str(out), timeout=240.0)


@op("model.blocks", "列出模型里的块（结构浏览）。depth=1 只看顶层，depth=2 展开一层子系统。",
    {"type": "object", "properties": {
        "depth": {"type": "number", "description": "搜索深度，默认 1"}}}, timeout=120.0)
def _model_blocks(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = bridge.ensure_model()
    depth = int(_float(args, "depth", 1.0))
    return bridge.session.call_json("aib_model_blocks", model, depth, timeout=120.0)


@op("model.close", "关闭模型（不保存），把 MATLAB 桌面还回干净状态。",
    {"type": "object", "properties": {}}, timeout=120.0)
def _model_close(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.model:
        return {"closed": False, "reason": "no model loaded by this session"}
    result = bridge.session.call_json("aib_model_close", bridge.model, timeout=60.0)
    bridge.model = None
    bridge.model_info = None
    return result


@op("block.get", "读取某个块的一个对话框参数（例如 'Value'、'Gain'）。"
                 "block 可以写全路径、模型内相对路径、块名或 Simulink ID。",
    {"type": "object", "properties": {
        "block": {"type": "string", "description": "块引用"},
        "param": {"type": "string", "description": "参数名，如 Value"}},
     "required": ["block", "param"]}, timeout=120.0)
def _block_get(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = bridge.ensure_model()
    block = _str(args, "block")
    param = _str(args, "param")
    if not block or not param:
        raise OpError("block and param are required")
    return bridge.session.call_json("aib_block_get", model, block, param, timeout=120.0)


@op("block.set", "在已加载的模型上改一个块参数（默认只改内存，不动 .slx；save=true 才写盘）。"
                 "配合 block.highlight 可以让用户看见改了哪一块。",
    {"type": "object", "properties": {
        "block": {"type": "string", "description": "块引用"},
        "param": {"type": "string", "description": "参数名"},
        "value": {"type": "string", "description": "新值（字符串形式传给 MATLAB）"},
        "save": {"type": "boolean", "description": "是否保存模型文件，默认 false"}},
     "required": ["block", "param", "value"]}, timeout=300.0)
def _block_set(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = bridge.ensure_model()
    block = _str(args, "block")
    param = _str(args, "param")
    value = args.get("value")
    if not block or not param or value is None:
        raise OpError("block, param and value are required")
    return bridge.session.call_json("aib_block_set", model, block, param,
                                    str(value), bool(args.get("save", False)),
                                    timeout=240.0)


@op("block.highlight", "高亮（或取消高亮）某个块。attach 到用户已打开的 Simulink 时，"
                       "这是让用户一眼看到 AI 在操作哪一块的办法。",
    {"type": "object", "properties": {
        "block": {"type": "string", "description": "块引用"},
        "on": {"type": "boolean", "description": "true 高亮 / false 取消，默认 true"}},
     "required": ["block"]}, timeout=60.0)
def _block_highlight(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = bridge.ensure_model()
    block = _str(args, "block")
    if not block:
        raise OpError("block is required")
    return bridge.session.call_json("aib_block_highlight", model, block,
                                    bool(args.get("on", True)), timeout=60.0)


@op("lib.search",
    "查询可用的 Simulink / Simscape 模块（离线目录，不需要 MATLAB）：返回块路径、"
    "电气/信号端口、可设参数与用法备注。建模前先查，不要凭记忆猜块名。",
    {"type": "object",
     "properties": {
         "query": {"type": "string", "description": "关键词，如 bridge / pulse / 三相 / thyristor"},
         "domain": {"type": "string", "enum": ["electrical", "control", "signal", "sink"],
                    "description": "只看某一类"},
         "limit": {"type": "number", "description": "最多返回几条，默认 10"}}},
    timeout=30.0)
def _lib_search(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    catalog_path = config.ROOT / "matlab" / "aib_blocks.json"
    if not catalog_path.is_file():
        raise OpError("block catalog missing: %s" % catalog_path)
    blocks = json.loads(catalog_path.read_text(encoding="utf-8-sig")).get("blocks", [])
    query = (_str(args, "query") or "").strip().lower()
    domain = (_str(args, "domain") or "").strip().lower()
    limit = int(_float(args, "limit", 10.0))

    scored = []
    for blk in blocks:
        if domain and str(blk.get("domain", "")).lower() != domain:
            continue
        haystacks = {
            "name": str(blk.get("name", "")).lower(),
            "path": str(blk.get("path", "")).lower(),
            "params": str(blk.get("params", "")).lower(),
            "notes": str(blk.get("notes", "")).lower(),
            "kw": str(blk.get("kw", "")).lower(),
        }
        if not query:
            scored.append((1, blk))
            continue
        if haystacks["name"] == query:
            scored.append((100, blk))
        elif query in haystacks["name"]:
            scored.append((70, blk))
        elif query in haystacks["kw"]:
            scored.append((65, blk))
        elif query in haystacks["path"]:
            scored.append((50, blk))
        elif query in haystacks["params"]:
            scored.append((40, blk))
        elif query in haystacks["notes"]:
            scored.append((35, blk))

    scored.sort(key=lambda pair: -pair[0])
    picked = [blk for _, blk in scored[:limit]]
    return {"ok": True, "query": query, "count": len(picked),
            "catalogSize": len(blocks), "blocks": picked}


@op("lib.info",
    "查看某个库块的真实接口：掩码类型、信号端口、电气端口（LConn/RConn）与全部掩码参数"
    "及其当前值。目录里查不到、或者需要确认参数名时用它。",
    {"type": "object",
     "properties": {"path": {"type": "string", "description": "库块路径，如 powerlib/Power Electronics/Universal Bridge"}},
     "required": ["path"]},
    timeout=180.0)
def _lib_info(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    path = _str(args, "path")
    if not path:
        raise OpError("path is required")
    return bridge.session.call_json("aib_lib_info", path, timeout=170.0)


@op("model.build",
    "从零创建电路模型（不是复制模板）：MATLAB 侧用 add_block/add_line 逐块搭电路，"
    "配好求解器、跑一次仿真，返回输出指标与理论值的偏差，并导出模型框图 PNG。"
    "kind=\"bridge\" 搭三相全控桥（带触发角 α，用 Clock 产生同步角替代 PLL）；"
    "kind=\"rectifier\" 搭三相不控整流（二极管桥）；kind=\"copy\" 复制当前示例模型。",
    {"type": "object",
     "properties": {
         "kind": {"type": "string", "enum": ["bridge", "rectifier", "spec", "copy"],
                  "description": "bridge=三相全控桥；rectifier=二极管整流；spec=按 spec 描述搭任意模型；copy=复制示例模型"},
         "name": {"type": "string", "description": "新模型名（不含扩展名）"},
         "alpha": {"type": "number", "description": "触发角，仅 kind=bridge 使用，默认 30"},
         "spec": {"type": "object", "description": "kind=spec 时的模型描述（blocks/lines/log/solver/measure）"},
         "specFile": {"type": "string", "description": "kind=spec 时从 JSON 文件读描述"}}},
    timeout=900.0)
def _model_build(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    kind = (_str(args, "kind") or "rectifier").lower()
    default_name = {"bridge": "ai_built_bridge", "rectifier": "ai_built_rectifier",
                    "spec": "ai_built_model"}.get(kind, "copied_model")
    name = _str(args, "name") or default_name
    if kind == "spec":
        spec = args.get("spec")
        if not spec and args.get("specFile"):
            path = Path(str(args["specFile"]))
            if not path.is_file():
                raise OpError("spec file not found: %s" % path)
            spec = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(spec, dict):
            raise OpError("kind=spec needs a `spec` object or a `specFile`")
        blocks = spec.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            raise OpError("spec.blocks must be a non-empty list of {name, library, params}")
        for i, blk in enumerate(blocks):
            if not isinstance(blk, dict) or not blk.get("library"):
                raise OpError("spec.blocks[%d] needs a `library` (block path)" % i)
        lines = spec.get("lines") or []
        if not isinstance(lines, list):
            raise OpError("spec.lines must be a list of [from, to] pairs")
        for i, pair in enumerate(lines):
            if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                raise OpError("spec.lines[%d] must be a [from, to] pair" % i)
        spec.setdefault("name", name)
        bridge.session.start()
        result = bridge.session.call_json("aib_build_from_spec", json.dumps(spec),
                                          str(bridge.results_dir), timeout=880.0)
        if result.get("ok") and result.get("model"):
            bridge.model = result["model"]        # 后续 measure/verify 直接跟上
        try:
            png = bridge.results_dir / (str(spec["name"]) + ".png")
            bridge.session.call_json("aib_model_snapshot", str(spec["name"]),
                                     str(png), timeout=180.0)
            result["png"] = str(png)
        except Exception:
            pass
        return result
    if kind == "copy":
        source = bridge.model_path
        if not source or not Path(source).is_file():
            raise OpError("no model to copy: call model.open first")
        target = bridge.results_dir / (name + ".slx")
        shutil.copy2(source, target)
        return {"kind": "copy", "model": name, "file": str(target), "source": str(source)}
    if kind not in ("bridge", "rectifier"):
        raise OpError("kind must be 'bridge', 'rectifier', 'spec' or 'copy', got %r" % kind)

    bridge.session.start()
    if kind == "bridge":
        alpha = _float(args, "alpha", 30.0)
        if not 0.0 <= alpha <= 120.0:
            raise OpError("alpha must be between 0 and 120 degrees, got %g" % alpha)
        result = bridge.session.call_json("aib_build_bridge", name, alpha,
                                          str(bridge.results_dir), timeout=880.0)
    else:
        result = bridge.session.call_json("aib_build_rectifier", name,
                                          str(bridge.results_dir), timeout=880.0)
    try:                                   # a picture of what was just built
        png = bridge.results_dir / (name + ".png")
        bridge.session.call_json("aib_model_snapshot", name, str(png), timeout=180.0)
        result["png"] = str(png)
    except Exception:
        pass
    if result.get("ok") and result.get("model"):
        bridge.model = result["model"]        # 后续 measure/verify 直接跟上
    return result


@op("model.measure",
    "跑任意模型并取出它记录的直流侧信号（约定日志变量 ud / id）。"
    "用于验证程序/AI 自己搭出来的模型：不跑就不知道数对不对。",
    {"type": "object",
     "properties": {
         "model": {"type": "string", "description": "模型名或 .slx 路径（默认当前模型）"},
         "window": {"type": "array", "items": {"type": "number"},
                    "description": "统计窗口 [t0,t1] 秒；省略则取最后 0.1 s"}}},
    timeout=900.0)
def _model_measure(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    model = _str(args, "model") or bridge.model
    if not model:
        raise OpError("no model: pass model or call model.open first")
    window = args.get("window") or [float("nan"), float("nan")]
    return bridge.session.call_json("aib_measure_model", model,
                                    float(window[0]), float(window[1]), timeout=880.0)


@op("sim.verify",
    "验证闸门：实际运行模型 → 取指标 → 与期望值/表达式比对（默认容差 5%），"
    "返回 ok、实际值、期望值、偏差和“偏低/偏高”的排查提示。"
    "expected 可以写数字，也可以写表达式，如 \"1.35*u_ll\"、\"2.34*u2*cos(radians(alpha))\"。",
    {"type": "object",
     "properties": {
         "model": {"type": "string", "description": "模型名或路径（默认当前模型）"},
         "metric": {"type": "string", "enum": ["meanUd", "meanId", "peakId", "rippleUd"],
                    "description": "要校验的指标，默认 meanUd"},
         "expected": {"description": "期望值：数字或表达式（u_ll / u2 / alpha 可用）"},
         "tol": {"type": "number", "description": "允许的相对偏差百分比，默认 5"},
         "alpha": {"type": "number", "description": "表达式里用得到的触发角，默认 30"},
         "window": {"type": "array", "items": {"type": "number"},
                    "description": "统计窗口 [t0,t1] 秒"}},
     "required": ["expected"]}, timeout=900.0)
def _sim_verify(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if "expected" not in args:
        raise OpError("expected is required (a number or an expression like 1.35*u_ll)")
    model = _str(args, "model") or bridge.model
    if not model:
        raise OpError("no model: pass model or call model.open first")
    metric = _str(args, "metric") or "meanUd"
    if metric not in ("meanUd", "meanId", "peakId", "rippleUd"):
        raise OpError("unsupported metric %r" % metric)
    tol = _float(args, "tol", 5.0)
    window = args.get("window") or [float("nan"), float("nan")]

    measured = bridge.session.call_json("aib_measure_model", model,
                                        float(window[0]), float(window[1]),
                                        timeout=880.0)
    if not measured.get("ok"):
        return {"ok": False, "metric": metric, "model": measured.get("model", model),
                "error": measured.get("error", "measurement failed"),
                "signals": measured.get("signals", []),
                "hint": "模型要先把直流侧信号记成 ud / id（To Workspace 或信号日志）"}

    actual = measured.get(metric)
    if actual is None or actual != actual:      # None or NaN
        return {"ok": False, "metric": metric, "model": model,
                "error": "%s is not available in this model" % metric,
                "signals": measured.get("signals", [])}

    verdict = analysis.verify_metric(actual, args["expected"], tol,
                                     values={"alpha": _float(args, "alpha", 30.0)})
    verdict.update({"metric": metric, "model": measured.get("model", model),
                    "signals": measured.get("signals", []),
                    "window": measured.get("window")})
    return verdict


@op("run.case",
    "核心操作：设置触发角、运行一次 Simulink 仿真、返回输出电压/电流指标并导出波形 CSV。"
    "等价于“改参数 + 跑仿真 + 读结果”一条龙，模型文件不会被修改（用 SimulationInput 覆盖参数）。",
    {"type": "object",
     "properties": {
         "alpha": {"type": "number", "description": "触发角 α（度），0~120，默认 30"},
         "ref": {"type": "number", "description": "控制目标电压（固定角模式下不使用），默认 360"},
         "stopTime": {"type": "number", "description": "仿真时长 s，0 表示沿用模型设置"},
         "window": {"type": "array", "items": {"type": "number"},
                    "description": "统计窗口 [t0,t1] 秒，默认 [0.14,0.20]"},
         "runId": {"type": "string", "description": "本次运行标识（默认自动生成）"}},
     "required": ["alpha"]}, timeout=900.0)
def _run_case(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    alpha = _float(args, "alpha", 30.0)
    if not 0.0 <= alpha <= 120.0:
        raise OpError("alpha must be between 0 and 120 degrees, got %g" % alpha)
    ref = _float(args, "ref", 360.0)
    stop_time = _float(args, "stopTime", config.DEFAULT_STOP_TIME)
    window = args.get("window") or list(config.DEFAULT_WINDOW)
    if len(window) != 2 or float(window[1]) <= float(window[0]):
        raise OpError("window must be [t0, t1] with t1 > t0")

    model = bridge.ensure_model()
    run_id = _str(args, "runId") or bridge.next_run_id(alpha)
    t0 = time.perf_counter()
    metrics = bridge.session.call_json(
        "aib_run_case", model, alpha, ref, stop_time,
        float(window[0]), float(window[1]), run_id, str(bridge.results_dir),
        timeout=880.0)
    metrics["bridgeSeconds"] = round(time.perf_counter() - t0, 1)

    theory = analysis.theory_ud(alpha)
    metrics["theoryUd"] = round(theory["theoryUd"], 2)
    metrics["conductionMode"] = theory["mode"]
    if theory["theoryUd"]:
        metrics["errorPct"] = round((metrics["meanUd"] - theory["theoryUd"])
                                    / theory["theoryUd"] * 100.0, 2)
    bridge.runs.append(metrics)
    return metrics


@op("runs.list", "列出本次会话已经完成的仿真及其关键指标。",
    {"type": "object", "properties": {}}, timeout=60.0)
def _runs_list(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    rows = [{
        "runId": r.get("runId"),
        "alpha": r.get("alpha"),
        "meanUd": round(float(r["meanUd"]), 2),
        "meanId": round(float(r["meanId"]), 3),
        "peakId": round(float(r["peakId"]), 3),
        "conductionRatio": round(float(r.get("conductionRatio", 0.0)), 3),
        "wallSeconds": r.get("wallSeconds"),
        "csv": r.get("csv"),
    } for r in bridge.runs]
    return {"count": len(rows), "runs": rows}


@op("theory", "给出三相全控桥（阻性负载）平均输出电压的理论值及所用公式分支。",
    {"type": "object",
     "properties": {"alpha": {"type": "number", "description": "触发角（度）"},
                    "u2": {"type": "number", "description": "相电压有效值 V，默认 220"}}},
    timeout=10.0)
def _theory(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    return analysis.theory_ud(_float(args, "alpha", 30.0), _float(args, "u2", analysis.U2_PHASE_RMS))


@op("compare", "把本会话所有仿真结果整理成对比表（含理论值、误差百分比、导通模式）。",
    {"type": "object", "properties": {"u2": {"type": "number",
     "description": "相电压有效值 V，默认 220"}}}, timeout=60.0)
def _compare(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.runs:
        raise OpError("no runs yet: call run.case at least once first")
    rows = analysis.compare_rows(bridge.runs, _float(args, "u2", analysis.U2_PHASE_RMS))
    return {"count": len(rows), "rows": rows}


@op("table.write", "把对比表写成 CSV 文件（UTF-8 BOM，Excel 可直接打开）。",
    {"type": "object", "properties": {"outCsv": {"type": "string",
     "description": "输出 CSV 路径（可选）"}}}, timeout=60.0)
def _table_write(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.runs:
        raise OpError("no runs yet: call run.case at least once first")
    rows = analysis.compare_rows(bridge.runs)
    out = _path(args, "outCsv", config.RESULTS_DIR / "alpha_sweep.csv")
    path = analysis.write_table(rows, out)
    return {"csv": str(path), "rows": len(rows)}


@op("plot.compare", "生成三合一对比图：输出电压波形、负载电流波形、平均电压随触发角变化（含理论曲线）。",
    {"type": "object", "properties": {
        "outPng": {"type": "string", "description": "输出 PNG 路径（可选）"},
        "title": {"type": "string", "description": "图标题（可选）"}}}, timeout=180.0)
def _plot_compare(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.runs:
        raise OpError("no runs yet: call run.case at least once first")
    out = _path(args, "outPng", config.RESULTS_DIR / "alpha_comparison.png")
    path = analysis.plot_compare(bridge.runs, out, title=_str(args, "title"))
    return {"png": str(path), "cases": len(bridge.runs)}


@op("plot.single", "生成单工况详图：输出电压、负载电流与触发角随时间变化。",
    {"type": "object", "properties": {
        "runId": {"type": "string", "description": "要绘制的运行标识（默认最近一次）"},
        "outPng": {"type": "string", "description": "输出 PNG 路径（可选）"}}}, timeout=180.0)
def _plot_single(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.runs:
        raise OpError("no runs yet: call run.case at least once first")
    run_id = _str(args, "runId")
    run = next((r for r in bridge.runs if r.get("runId") == run_id), bridge.runs[-1])
    out = _path(args, "outPng", config.RESULTS_DIR / ("single_%s.png" % run.get("runId")))
    return {"png": str(analysis.plot_single(run, out)), "runId": run.get("runId")}


@op("waveform.read", "读取某次运行的波形数据（自动降采样，便于回传给 AI 查看）。",
    {"type": "object", "properties": {
        "runId": {"type": "string", "description": "运行标识（默认最近一次）"},
        "maxPoints": {"type": "number", "description": "最多返回多少个采样点，默认 240"}}},
    timeout=120.0)
def _waveform_read(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    if not bridge.runs:
        raise OpError("no runs yet: call run.case at least once first")
    run_id = _str(args, "runId")
    run = next((r for r in bridge.runs if r.get("runId") == run_id), bridge.runs[-1])
    max_points = int(_float(args, "maxPoints", 240))
    rows = _read_csv(Path(run["csv"]))
    step = max(1, len(rows) // max(1, max_points))
    sampled = rows[::step]
    return {
        "runId": run.get("runId"),
        "alpha": run.get("alpha"),
        "samples": len(rows),
        "step": step,
        "columns": ["t", "ud", "id", "us", "alpha"],
        "t": [round(r[0], 6) for r in sampled],
        "ud": [round(r[1], 2) for r in sampled],
        "id": [round(r[2], 3) for r in sampled],
    }


@op("trace.tail", "查看最近的工具调用审计日志（AI 到底让 MATLAB 做了什么、耗时多少）。",
    {"type": "object", "properties": {"n": {"type": "number", "description": "条数，默认 10"}}},
    timeout=30.0)
def _trace_tail(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    n = int(_float(args, "n", 10))
    if not config.TRACE_FILE.exists():
        return {"count": 0, "records": []}
    lines = config.TRACE_FILE.read_text(encoding="utf-8").strip().splitlines()[-n:]
    return {"count": len(lines), "records": [json.loads(x) for x in lines]}


@op("ops.list", "列出所有可用操作及其说明（供 AI 自查能力边界）。",
    {"type": "object", "properties": {}}, timeout=10.0)
def _ops_list(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    return {"ops": [{"name": o.name, "summary": o.summary} for o in OPS.values()]}


@op("quit", "关闭 MATLAB 引擎并结束本次桥接会话。",
    {"type": "object", "properties": {}}, timeout=120.0)
def _quit(bridge: Bridge, args: Dict[str, Any]) -> Dict[str, Any]:
    bridge.close()
    return {"closed": True}


def _read_csv(path: Path) -> List[List[float]]:
    rows: List[List[float]] = []
    with open(path, encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append([float(x) for x in line.split(",")])
            except ValueError:
                continue
    return rows
