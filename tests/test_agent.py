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


if __name__ == "__main__":
    unittest.main()
