"""Analysis helpers: textbook comparison, summary table, comparison figure.

These live on the AI side of the bridge on purpose: MATLAB only simulates and
reports raw metrics, the comparison against theory and the figures are done in
Python where the agent can also inspect the numbers.
"""
from __future__ import annotations

import ast
import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

# The base model feeds a 380 V line-to-line source: 220 V phase (line-to-neutral) RMS.
U2_PHASE_RMS = 220.0
GRID_HZ = 50.0


def theory_ud(alpha_deg: float, u2: float = U2_PHASE_RMS) -> Dict[str, Any]:
    """Ideal mean DC voltage of a 3-phase fully controlled bridge (R load).

    Two branches are needed because a resistive load leaves continuous
    conduction once the firing angle passes 60 degrees:

        0  <= a <= 60 : Ud = 2.34 * U2 * cos(a)
        60 <  a <= 120: Ud = 2.34 * U2 * (1 + cos(a + 60))     (discontinuous)
        a > 120       : Ud = 0
    """
    a = math.radians(float(alpha_deg))
    k = 2.34 * float(u2)
    if alpha_deg <= 60.0:
        value = k * math.cos(a)
        branch = "continuous: 2.34*U2*cos(a)"
        mode = "continuous"
    elif alpha_deg <= 120.0:
        value = k * (1.0 + math.cos(a + math.radians(60.0)))
        branch = "discontinuous: 2.34*U2*(1+cos(a+60))"
        mode = "discontinuous"
    else:
        value, branch, mode = 0.0, "no conduction: a > 120 deg", "blocked"
    return {
        "alphaDeg": float(alpha_deg),
        "u2PhaseRms": float(u2),
        "theoryUd": value,
        "branch": branch,
        "mode": mode,
    }


def compare_rows(runs: Sequence[Dict[str, Any]], u2: float = U2_PHASE_RMS) -> List[Dict[str, Any]]:
    """Build the result table, including the deviation from the textbook value."""
    rows = []
    for run in runs:
        th = theory_ud(run["alpha"], u2)
        mean_ud = float(run["meanUd"])
        err = (mean_ud - th["theoryUd"]) / th["theoryUd"] * 100.0 if th["theoryUd"] else float("nan")
        rows.append({
            "alphaDeg": run["alpha"],
            "meanUdV": round(mean_ud, 2),
            "meanIdA": round(float(run["meanId"]), 3),
            "peakIdA": round(float(run["peakId"]), 3),
            "rippleV": round(float(run.get("rippleUd", float("nan"))), 2),
            "conduction": round(float(run.get("conductionRatio", float("nan"))), 4),
            "theoryUdV": round(th["theoryUd"], 2),
            "errorPct": None if math.isnan(err) else round(err, 2),
            "mode": th["mode"],
            "runId": run.get("runId"),
            "csv": run.get("csv"),
        })
    return rows


def write_table(rows: Sequence[Dict[str, Any]], out_csv: Path) -> Path:
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = ["alphaDeg", "meanUdV", "meanIdA", "peakIdA", "rippleV",
              "conduction", "theoryUdV", "errorPct", "mode", "runId"]
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return out_csv


def _style():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "figure.dpi": 130,
        "savefig.dpi": 200,
        "axes.grid": True,
        "grid.alpha": 0.35,
        "axes.edgecolor": "#333333",
        "axes.linewidth": 0.8,
        "font.size": 10.5,
    })
    return plt


def _load_waveform(path: str):
    import numpy as np
    data = np.loadtxt(path, delimiter=",", skiprows=1)
    return data[:, 0], data[:, 1], data[:, 2]


def plot_compare(runs: Sequence[Dict[str, Any]], out_png: Path,
                 u2: float = U2_PHASE_RMS, title: Optional[str] = None) -> Path:
    """Three-panel comparison: Ud waveforms, Id waveforms, mean Ud vs firing angle."""
    plt = _style()
    import numpy as np

    runs = sorted(runs, key=lambda r: r["alpha"])
    colors = ["#0B3954", "#B03A2E", "#1E6B3A", "#6C3483"]
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(9.2, 8.4))
    gs = fig.add_gridspec(3, 1, height_ratios=[1.15, 1.0, 1.05], hspace=0.42)

    ax1 = fig.add_subplot(gs[0])
    ax2 = fig.add_subplot(gs[1])
    ax3 = fig.add_subplot(gs[2])

    for i, run in enumerate(runs):
        t, ud, idc = _load_waveform(run["csv"])
        t_ms = (t - t[0]) * 1000.0
        c = colors[i % len(colors)]
        ax1.plot(t_ms, ud, color=c, lw=1.15, label="α = %g°" % run["alpha"])
        ax2.plot(t_ms, idc, color=c, lw=1.15, label="α = %g°" % run["alpha"])

    ax1.set_ylabel("负载电压 $u_d$ / V")
    ax1.set_xlabel("时间 / ms")
    ax1.set_title("(a) 整流输出电压波形（稳态，%g ms 窗）" % round((runs[0]["window"][1] - runs[0]["window"][0]) * 1000)
                  if runs and "window" in runs[0] else "(a) 整流输出电压波形")
    ax1.set_ylim(top=ax1.get_ylim()[1] * 1.22)
    ax1.legend(loc="upper right", ncol=3, fontsize=9, framealpha=0.92)

    ax2.set_ylabel("负载电流 $i_d$ / A")
    ax2.set_xlabel("时间 / ms")
    ax2.set_title("(b) 负载电流波形")
    ax2.set_ylim(top=ax2.get_ylim()[1] * 1.22)
    ax2.legend(loc="upper right", ncol=3, fontsize=9, framealpha=0.92)

    alphas = [r["alpha"] for r in runs]
    sim = [r["meanUd"] for r in runs]
    ax3.plot(alphas, sim, "o-", color="#0B3954", lw=1.6, ms=7, label="仿真平均值")
    grid = np.linspace(0, 120, 241)
    theo = [theory_ud(a, u2)["theoryUd"] for a in grid]
    ax3.plot(grid, theo, "--", color="#B03A2E", lw=1.3, label="理论值")
    for run, a, s in zip(runs, alphas, sim):
        err = run.get("errorPct")
        label = "%.1f V" % s if err is None else "%.1f V (%.1f%%)" % (s, err)
        ax3.annotate(label, (a, s), textcoords="offset points", xytext=(7, 9),
                     fontsize=8.5, color="#0B3954")
    ax3.set_xlabel("触发角 α / (°)")
    ax3.set_ylabel("平均输出电压 $U_d$ / V")
    ax3.set_title("(c) 平均输出电压随触发角的变化（含理论曲线）")
    ax3.set_xlim(0, 125)
    ax3.set_ylim(bottom=-20)
    ax3.legend(loc="upper right", fontsize=9)

    if title:
        fig.suptitle(title, fontsize=12, y=0.995)
    fig.savefig(out_png, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_png


def plot_single(run: Dict[str, Any], out_png: Path) -> Path:
    """Single-case detail: DC voltage, load current and the applied firing angle."""
    plt = _style()
    import numpy as np

    data = np.loadtxt(run["csv"], delimiter=",", skiprows=1, ndmin=2)
    t, ud, idc, alpha = data[:, 0], data[:, 1], data[:, 2], data[:, 4]
    t_ms = (t - t[0]) * 1000.0

    fig, axes = plt.subplots(3, 1, figsize=(9.2, 6.6), sharex=True)
    axes[0].plot(t_ms, ud, color="#0B3954", lw=1.2)
    axes[0].set_ylabel("$u_d$ / V")
    axes[0].set_title("α = %g° 单工况放大（稳态 %d ms）" % (run["alpha"], round(t_ms[-1])))
    axes[1].plot(t_ms, idc, color="#B03A2E", lw=1.2)
    axes[1].set_ylabel("$i_d$ / A")
    axes[2].plot(t_ms, alpha, color="#1E6B3A", lw=1.4, drawstyle="steps-post")
    axes[2].set_ylabel("α / (°)")
    axes[2].set_xlabel("时间 / ms")
    fig.tight_layout()
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_png


# --------------------------------------------------------------- verification
_ALLOWED_NAMES = {"u_ll", "u2", "alpha", "pi", "radians", "degrees",
                  "cos", "sin", "sqrt", "abs", "min", "max"}
_ALLOWED_FUNCS = {"radians", "degrees", "cos", "sin", "sqrt", "abs", "min", "max"}


def eval_expected(expression: str, values: Optional[Dict[str, float]] = None) -> float:
    """Evaluate a small arithmetic expression safely (no builtins, whitelist).

    Examples: ``"1.35*u_ll"``, ``"2.34*u2*cos(radians(alpha))"``, ``"513"``.
    """
    namespace = {"pi": math.pi, "u_ll": 380.0, "u2": 220.0, "alpha": 30.0,
                 "radians": math.radians, "degrees": math.degrees,
                 "cos": math.cos, "sin": math.sin, "sqrt": math.sqrt,
                 "abs": abs, "min": min, "max": max}
    namespace.update(values or {})
    tree = ast.parse(str(expression), mode="eval")

    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if node.id not in _ALLOWED_NAMES:
                raise ValueError("name %r is not allowed" % node.id)
        elif isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
                raise ValueError("only %s may be called" % ", ".join(sorted(_ALLOWED_FUNCS)))
        elif isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
                              ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow,
                              ast.USub, ast.UAdd, ast.Load, ast.Store)):
            continue
        else:
            raise ValueError("unsupported syntax: %s" % type(node).__name__)

    return float(eval(compile(tree, "<expected>", "eval"),  # noqa: S307 - validated
                      {"__builtins__": {}}, namespace))


def verify_metric(actual: float, expected: Any, tol_pct: float = 5.0,
                  values: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """Compare a measured metric with a target (number or expression)."""
    if isinstance(expected, str):
        target = eval_expected(expected, values)
        shown = expected
    else:
        target = float(expected)
        shown = target
    if target == 0:
        raise ValueError("expected value must be non-zero")
    error = (float(actual) - target) / target * 100.0
    ok = abs(error) <= abs(tol_pct)
    return {
        "ok": ok,
        "actual": round(float(actual), 3),
        "expected": round(target, 3),
        "expectedExpr": shown,
        "errorPct": round(error, 3),
        "tolPct": tol_pct,
        "hint": "" if ok else _verify_hint(error),
    }


def _verify_hint(error: float) -> str:
    if error < 0:
        return ("输出偏低：检查触发角是否真的生效、器件是否用理想开关、"
                "统计窗口是否落在稳态、负载是否比预期大")
    return ("输出偏高：检查电源幅值/相数、脉冲是否重复触发、负载是否偏小、"
            "统计窗口是否包含启动暂态")
