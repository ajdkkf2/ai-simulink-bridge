"""example: sweep the firing angle (30/60/90 deg) and compare with theory.

Run from anywhere:
    python examples/three_phase_bridge/exp2_alpha_sweep.py

The bridge daemon is started automatically if it is not running yet.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from aibridge import client, config  # noqa: E402

ALPHAS = (30.0, 60.0, 90.0)


def main() -> int:
    client.start()
    client.call("model.open", timeout=600)

    print("逐点运行仿真：")
    for alpha in ALPHAS:
        run = client.call("run.case", {"alpha": alpha}, timeout=900)
        print("  α=%5.1f°  Ud=%7.2f V  理论=%7.2f V  偏差=%5.2f%%  Id=%6.2f A  用时%.1fs"
              % (run["alpha"], run["meanUd"], run["theoryUd"], run["errorPct"],
                 run["meanId"], run["wallSeconds"]))

    print("\n对比表：")
    table = client.call("compare")
    header = "  %-6s %10s %10s %10s %8s %10s %12s" % (
        "α/°", "Ud/V", "Id/A", "峰值Id/A", "纹波/V", "理论Ud/V", "偏差/%")
    print(header)
    for row in table["rows"]:
        print("  %-6g %10.2f %10.3f %10.3f %8.1f %10.2f %12.2f"
              % (row["alphaDeg"], row["meanUdV"], row["meanIdA"], row["peakIdA"],
                 row["rippleV"], row["theoryUdV"], row["errorPct"]))

    csv_path = client.call("table.write")["csv"]
    png_path = client.call("plot.compare", {"title": "三相全控桥 α=30°/60°/90° 对比（阻性负载）"})["png"]
    single = client.call("plot.single", {"runId": "a030_r01"})["png"]

    print("\n产物：")
    print("  结果表  %s" % csv_path)
    print("  对比图  %s" % png_path)
    print("  单工况图 %s" % single)
    print("  审计日志 %s" % config.TRACE_FILE)
    print("\n[OK] 任务2 通过：三组参数全部由程序改参-仿真-取数-出图表。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
