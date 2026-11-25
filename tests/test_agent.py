"""Agent loop tests with a scripted (no-API) client."""
import json
import sys
import unittest
from pathlib import Path

from aibridge import agent
from aibridge.agent.mcp_client import McpServer

HERE = Path(__file__).resolve().parent


class _FakeBridge:
    """Enough of Bridge for dispatch_tool: no MATLAB needed for `theory`."""
    runs = []


class ToolSpecTest(unittest.TestCase):
    def test_specs_cover_all_ops(self):
        specs, local, remote = agent.build_tools()
        self.assertEqual(remote, {})
        self.assertEqual(len(specs), len(local))
        self.assertEqual(local["aib_run_case"], "run.case")
        run_case = next(s for s in specs if s["function"]["name"] == "aib_run_case")
        self.assertEqual(run_case["type"], "function")
        self.assertIn("alpha", run_case["function"]["parameters"]["properties"])

    def test_unknown_tool_is_reported_not_raised(self):
        _, local, _ = agent.build_tools()
        out = agent.dispatch_tool(_FakeBridge(), local, "aib_nope", "{}")
        self.assertIn("error", out)

    def test_bad_arguments_json(self):
        _, local, _ = agent.build_tools()
        out = agent.dispatch_tool(_FakeBridge(), local, "aib_theory", "{not json}")
        self.assertIn("error", out)


class LoopTest(unittest.TestCase):
    def test_scripted_run_calls_the_tool_and_returns_answer(self):
        client = agent.ScriptedClient(agent.loop.demo_script(90.0))
        result = agent.run_agent("alpha=90 的理论值", client, _FakeBridge(), verbose=False)
        self.assertEqual(result["steps"], 1)
        self.assertIn("理论", result["answer"])

        last_messages = client.seen[-1]
        tool_messages = [m for m in last_messages if m.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        payload = json.loads(tool_messages[0]["content"])
        self.assertAlmostEqual(payload["theoryUd"], 68.97, places=1)
        self.assertEqual(payload["mode"], "discontinuous")

    def test_max_steps_is_respected(self):
        script = [{"role": "assistant", "content": None,
                   "tool_calls": [{"id": "c%d" % i, "type": "function",
                                   "function": {"name": "aib_theory",
                                                "arguments": '{"alpha": 30}'}}]}
                  for i in range(50)]
        client = agent.ScriptedClient(script)
        result = agent.run_agent("loop forever", client, _FakeBridge(),
                                 max_steps=3, verbose=False)
        self.assertEqual(result["steps"], 3)
        self.assertEqual(result["answer"], "")


class McpBridgeTest(unittest.TestCase):
    """The agent must be able to borrow tools from another MCP server."""

    def setUp(self):
        self.server = McpServer(name="fake", command=sys.executable,
                                args=[str(HERE / "fake_mcp_server.py")], timeout=60)
        self.server.start()

    def tearDown(self):
        self.server.close()

    def test_tools_are_merged_and_namespaced(self):
        specs, local, remote = agent.build_tools([self.server])
        names = [s["function"]["name"] for s in specs]
        self.assertIn("mcp_fake_echo", names)
        self.assertIn("aib_run_case", names)          # local ops still there
        self.assertIn("mcp_fake_echo", remote)

    def test_remote_call_is_routed_to_the_server(self):
        _, local, remote = agent.build_tools([self.server])
        out = agent.dispatch_tool(_FakeBridge(), local, "mcp_fake_echo",
                                  json.dumps({"text": "hi"}), remote)
        self.assertFalse(out["isError"])
        self.assertEqual(out["text"], "echo:hi")

    def test_full_loop_can_use_a_remote_tool(self):
        script = [
            {"role": "assistant", "content": None,
             "tool_calls": [{"id": "c1", "type": "function",
                             "function": {"name": "mcp_fake_echo",
                                          "arguments": '{"text":"ping"}'}}]},
            {"role": "assistant", "content": "远程工具已回显 ping"},
        ]
        client = agent.ScriptedClient(script)
        result = agent.run_agent("用远程工具", client, _FakeBridge(),
                                 verbose=False, servers=[self.server])
        self.assertEqual(result["steps"], 1)
        tool_msg = [m for m in client.seen[-1] if m["role"] == "tool"][0]
        self.assertIn("echo:ping", tool_msg["content"])


class SatkConfigTest(unittest.TestCase):
    """--satk must point at the MathWorks toolkit without hard-coding paths."""

    def test_satk_server_args(self):
        from aibridge.agent.mcp_client import McpError, satk_server
        try:
            server = satk_server()
        except McpError as exc:
            self.skipTest("Simulink Agentic Toolkit not installed: %s" % exc)
        self.assertIn("--matlab-session-mode=existing", server.args)
        self.assertTrue(any(a.startswith("--extension-file=") for a in server.args))
        self.assertTrue(server.command.lower().endswith("matlab-mcp-server.exe"))


class VerifyGateTest(unittest.TestCase):
    """With require_verify, the model may not conclude before a passing check."""

    def _call(self, name, args, cid="c1"):
        return {"role": "assistant", "content": None,
                "tool_calls": [{"id": cid, "type": "function",
                                "function": {"name": name,
                                             "arguments": json.dumps(args)}}]}

    def test_gate_forces_a_verification_call(self):
        script = [
            {"role": "assistant", "content": "模型建好了，没问题。"},      # 没有验证就想收工
            self._call("aib_sim_verify", {"expected": "1.35*u_ll"}),
            {"role": "assistant", "content": "实测 Ud=512.7 V，偏差 -0.06%，通过。"},
        ]
        client = agent.ScriptedClient(script)
        seen = []

        def fake_dispatch(bridge, local, name, args, remote=None):
            seen.append(name)
            if name == "aib_sim_verify":
                return {"ok": True, "actual": 512.67, "expected": 513.0, "errorPct": -0.06}
            return {"ok": True}

        result = agent.run_agent("建个模型", client, _FakeBridge(), verbose=False,
                                 require_verify=True, dispatch=fake_dispatch)
        self.assertTrue(result["verified"])
        self.assertEqual(result["nudges"], 1)
        self.assertEqual(seen, ["aib_sim_verify"])
        self.assertIn("通过", result["answer"])

    def test_gate_gives_up_after_max_nudges(self):
        script = [{"role": "assistant", "content": "随便吧，就这样。"}] * 5
        client = agent.ScriptedClient(script)
        result = agent.run_agent("建个模型", client, _FakeBridge(), verbose=False,
                                 require_verify=True, max_nudges=2,
                                 dispatch=lambda *a, **k: {"ok": True})
        self.assertFalse(result["verified"])
        self.assertEqual(result["nudges"], 2)
        self.assertIn("就这样", result["answer"])

    def test_without_gate_no_verification_required(self):
        client = agent.ScriptedClient([{"role": "assistant", "content": "完成"}])
        result = agent.run_agent("随便", client, _FakeBridge(), verbose=False)
        self.assertFalse(result["verified"])
        self.assertEqual(result["nudges"], 0)


class VerifyMathTest(unittest.TestCase):
    def test_expression_targets(self):
        from aibridge import analysis
        self.assertAlmostEqual(analysis.eval_expected("1.35*u_ll"), 513.0, places=3)
        self.assertAlmostEqual(analysis.eval_expected("2.34*u2*cos(radians(alpha))",
                                                      {"alpha": 60}), 257.4, places=1)

    def test_pass_and_fail(self):
        from aibridge import analysis
        good = analysis.verify_metric(512.67, "1.35*u_ll", 1.0)
        self.assertTrue(good["ok"])
        bad = analysis.verify_metric(100, "1.35*u_ll", 5.0)
        self.assertFalse(bad["ok"])
        self.assertIn("偏低", bad["hint"])

    def test_rejects_code_injection(self):
        from aibridge import analysis
        for expr in ("__import__('os').system('echo hi')", "open('x')",
                     "(lambda: 1)()"):
            with self.assertRaises((ValueError, SyntaxError)):
                analysis.eval_expected(expr)


if __name__ == "__main__":
    unittest.main()
