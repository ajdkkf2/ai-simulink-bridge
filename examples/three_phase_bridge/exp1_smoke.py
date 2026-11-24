"""example: one command that proves the AI can drive the simulator.

Run from anywhere:
    python examples/three_phase_bridge/exp1_smoke.py

Starts the daemon if needed, checks the link, runs one alpha = 30 deg case.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from aibridge import client  # noqa: E402


def main() -> int:
    print("[1] 启动/连接守护进程 ...")
    info = client.start()
    print("    daemon pid=%s port=%s" % (info["pid"], info["port"]))

    print("[2] 连通性检查（首次会启动 MATLAB，约 10-15 s）...")
    ping = client.call("ping", timeout=300)
    print("    MATLAB %s" % ping["matlabVersion"])
    print("    引擎启动 %.1f s" % (ping["startupSeconds"] or 0))

    print("[3] 加载基础模型 ...")
    model = client.call("model.open", timeout=600)
    print("    模型 %s  求解器 %s  步长 %g s  停止时间 %g s"
          % (model["model"], model["solver"], model["fixedStep"], model["stopTime"]))
    print("    控制参数块 %s" % model["controlBlock"])

    print("[4] 设置 α=30° 并运行仿真 ...")
    run = client.call("run.case", {"alpha": 30}, timeout=900)
    print("    实际生效的触发角 : %.1f°" % run["alphaApplied"])
    print("    平均输出电压 Ud  : %.2f V（理论 %.2f V，偏差 %.2f%%）"
          % (run["meanUd"], run["theoryUd"], run["errorPct"]))
    print("    平均/峰值电流    : %.2f A / %.2f A" % (run["meanId"], run["peakId"]))
    print("    波形数据         : %s（%d 行）" % (run["csv"], run["csvRows"]))

    print("\n[OK] 任务1 通过：AI 通过自研桥接层完成了“调用仿真软件并取回数据”。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
