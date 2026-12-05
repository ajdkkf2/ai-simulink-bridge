"""The agent loop: task -> LLM -> tool calls -> results -> answer."""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..core import Bridge
from .mcp_client import McpServer
from .tools import build_tools, dispatch_tool

SYSTEM_PROMPT = """You are an engineer operating a real MATLAB/Simulink installation \
through tools. Rules:
1. Call aib_ping first and confirm the returned MATLAB version is real; never invent numbers.
2. Use aib_model_open to learn the model (solver, control block, signal names) before running cases.
3. aib_run_case changes one parameter, runs the simulation and returns metrics plus a CSV path.
   Check that the returned applied value matches what you asked for.
4. Compare against theory with aib_compare; if a deviation looks wrong, query aib_theory and
   explain the branch (continuous vs discontinuous conduction) instead of guessing.
5. Tools whose name starts with mcp_ belong to another MCP server (e.g. Simulink model editing).
   Use them for structural work, and keep aib_* for simulation runs.
6. If you build or edit a model, you MUST run it and check the numbers with aib_sim_verify
   (expected can be an expression such as "1.35*u_ll"). A model that opens is not a model
   that works; never claim success without ok=true.
7. To build a circuit, work in this order and do not skip step (a):
   (a) aib_lib_search with a keyword to get the real block paths, ports and parameter names;
       use aib_lib_info when you need the exact mask parameter list. Do not guess block names.
   (b) Write the topology as a spec: blocks (name, library, params), lines ([from, to] by port
       name, LConn/RConn for electrical), log (signals to record), solver, stopTime, measure.
   (c) Call aib_model_build with kind="spec" and that spec. Keep the returned block/line counts.
   (d) Call aib_sim_verify against theory. If ok=false, read the hint, fix the spec, rebuild.
       Iterate at most three times, then report what still fails instead of pretending.
8. Report concrete numbers (voltages, currents, deviations) and finish with a short conclusion.
Answer in the user's language."""


def run_agent(task: str, client, bridge: Bridge, max_steps: int = 12,
              verbose: bool = True,
              log: Optional[Callable[[str], None]] = None,
              system_prompt: Optional[str] = None,
              servers: Optional[Sequence[McpServer]] = None,
              require_verify: bool = False, max_nudges: int = 2,
              dispatch: Optional[Callable[..., Dict[str, Any]]] = None
              ) -> Dict[str, Any]:
    """Drive one task to completion; returns {'answer', 'messages', 'steps'}.

    require_verify: do not accept a final answer before a `sim.verify` call has
    returned ok=true; the model gets nudged (max_nudges times) to run one.
    dispatch: injectable tool router (tests use a fake one; defaults to the real).
    """
    specs, local, remote = build_tools(servers)
    router = dispatch or dispatch_tool
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    emit = log or (lambda text: print(text) if verbose else None)
    steps = 0
    nudges = 0
    verified = False

    for _ in range(max_steps):
        message = client.chat(messages, specs)
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            if require_verify and not verified:
                if nudges < max_nudges:
                    nudges += 1
                    emit("\n[gate] 还没通过验证，退回要求实测（第 %d 次）" % nudges)
                    messages.append({
                        "role": "user",
                        "content": ("你还没有完成验证。请实际运行模型并与期望值比对："
                                    "调用 aib_sim_verify（metric/expected/tol）。"
                                    "只有返回 ok=true 才能真正下结论；不要用口头推理代替实测。"),
                    })
                    continue
                emit("\n[gate] 仍未通过验证，按未验证结束")
            answer = message.get("content") or ""
            emit("\n[final] " + answer.strip()[:2000])
            return {"answer": answer, "messages": messages, "steps": steps,
                    "verified": verified, "nudges": nudges}

        for call in calls:
            steps += 1
            function = call.get("function") or {}
            name = function.get("name", "")
            raw_args = function.get("arguments", "{}")
            emit("\n[tool] %s %s" % (name, raw_args if len(str(raw_args)) < 200
                                     else str(raw_args)[:200] + "..."))
            result = router(bridge, local, name, raw_args, remote)
            if name.endswith("sim_verify") and isinstance(result, dict) and result.get("ok"):
                verified = True
            summary = json.dumps(result, ensure_ascii=False)
            emit("[result] " + (summary if len(summary) < 600 else summary[:600] + "..."))
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id", ""),
                "content": summary,
            })

    emit("\n[stopped] reached max_steps=%d" % max_steps)
    return {"answer": "", "messages": messages, "steps": steps,
            "verified": verified, "nudges": nudges}


class ScriptedClient:
    """Deterministic stand-in for an LLM. Used by --scripted and by the tests.

    It replays a fixed list of assistant messages, so the tool loop can be
    exercised (and demonstrated) without any API key or network.
    """

    def __init__(self, script: List[Dict[str, Any]]):
        self.script = list(script)
        self.seen: List[List[Dict[str, Any]]] = []

    def chat(self, messages, tools=None):
        self.seen.append(list(messages))
        if not self.script:
            return {"role": "assistant", "content": "(script finished)"}
        return self.script.pop(0)


def demo_script(alpha: float = 90.0, kind: str = "sweep") -> List[Dict[str, Any]]:
    """Scripted conversations for `python -m aibridge.agent --scripted [sweep|build]`.

    These replay the exact tool calls a model makes; they prove the tool chain
    works end to end without an API key. They are NOT a model's own reasoning.
    """
    def call(name: str, args: Dict[str, Any], call_id: str) -> Dict[str, Any]:
        return {"role": "assistant", "content": None,
                "tool_calls": [{"id": call_id, "type": "function",
                                "function": {"name": name,
                                             "arguments": json.dumps(args)}}]}

    if kind == "build":
        spec = {
            "name": "ai_spec_demo",
            "stopTime": "0.1",
            "solver": {"Solver": "FixedStepDiscrete", "FixedStep": "1e-5"},
            "blocks": [
                {"name": "Vsrc",
                 "library": "powerlib/Electrical Sources/Three-Phase Programmable Voltage Source",
                 "position": [30, 110, 80, 190],
                 "params": {"PositiveSequence": "[380 0 50]"}},
                {"name": "Bridge", "library": "powerlib/Power Electronics/Universal Bridge",
                 "position": [150, 105, 220, 195],
                 "params": {"Arms": "3", "Device": "Thyristors", "Ron": "0.01"}},
                {"name": "alpha", "library": "simulink/Sources/Constant",
                 "position": [30, 20, 70, 40], "params": {"Value": "30"}},
                {"name": "clock", "library": "simulink/Sources/Clock",
                 "position": [30, 55, 60, 75]},
                {"name": "wtGain", "library": "simulink/Math Operations/Gain",
                 "position": [85, 55, 125, 75], "params": {"Gain": "2*pi*50"}},
                {"name": "enable", "library": "simulink/Sources/Constant",
                 "position": [30, 90, 70, 110], "params": {"Value": "0"}},
                {"name": "pulse",
                 "library": "spsPulseGeneratorThyristor6PulseLib/Pulse Generator (Thyristor, 6-Pulse)",
                 "position": [160, 20, 215, 110],
                 "params": {"GenType": "6-pulse", "pwidth": "120", "Ts": "1e-5"}},
                {"name": "Vmeas", "library": "powerlib/Measurements/Voltage Measurement",
                 "position": [270, 100, 310, 150]},
                {"name": "Imeas", "library": "powerlib/Measurements/Current Measurement",
                 "position": [270, 170, 310, 220]},
                {"name": "Load", "library": "powerlib/Elements/Series RLC Branch",
                 "position": [370, 140, 410, 200],
                 "params": {"BranchType": "R", "Resistance": "20"}},
                {"name": "powergui", "library": "powerlib/powergui",
                 "position": [30, 250, 80, 290],
                 "params": {"SimulationMode": "Discrete", "SampleTime": "1e-5"}},
            ],
            "lines": [
                ["alpha/1", "pulse/1"], ["clock/1", "wtGain/1"], ["wtGain/1", "pulse/2"],
                ["enable/1", "pulse/3"], ["pulse/1", "Bridge/1"],
                ["Vsrc/RConn1", "Bridge/LConn1"], ["Vsrc/RConn2", "Bridge/LConn2"],
                ["Vsrc/RConn3", "Bridge/LConn3"],
                ["Bridge/RConn1", "Imeas/LConn1"], ["Imeas/RConn1", "Load/LConn1"],
                ["Load/RConn1", "Bridge/RConn2"],
                ["Vmeas/LConn1", "Bridge/RConn1"], ["Vmeas/LConn2", "Bridge/RConn2"],
            ],
            "log": [{"name": "ud", "from": "Vmeas/1"}, {"name": "id", "from": "Imeas/1"}],
            "measure": {"window": [0.06, 0.1]},
        }
        return [
            call("aib_lib_search", {"query": "bridge"}, "b1"),
            call("aib_lib_search", {"query": "pulse"}, "b2"),
            call("aib_model_build", {"kind": "spec", "spec": spec}, "b3"),
            call("aib_sim_verify", {"metric": "meanUd",
                                    "expected": "2.34*u2*cos(radians(30))",
                                    "tol": 2}, "b4"),
            {"role": "assistant",
             "content": "脚本演示（不是模型自己的推理）：先查库拿到块路径，按 spec 搭出三相全控桥，"
                        "实测与 2.34U₂cos30° 对比通过。配置 AIBRIDGE_LLM_API_KEY 后，"
                        "同样的调用由模型自己决定。"},
        ]

    return [
        call("aib_theory", {"alpha": alpha}, "c1"),
        {"role": "assistant",
         "content": "脚本演示：α=%.0f° 的理论平均值已由 aibridge 的 theory 操作给出，"
                    "真实实验请配置 AIBRIDGE_LLM_API_KEY 后用自然语言驱动。" % alpha},
    ]
