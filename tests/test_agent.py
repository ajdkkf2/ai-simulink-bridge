"""Agent loop tests with a scripted (no-API) client."""
import json
import unittest

from aibridge import agent
from aibridge.core import Bridge


class _FakeBridge:
    """Enough of Bridge for dispatch_tool: no MATLAB needed for `theory`."""
    runs = []


class ToolSpecTest(unittest.TestCase):
    def test_specs_cover_all_ops(self):
        specs, mapping = agent.build_tools()
        self.assertEqual(len(specs), len(mapping))
        self.assertIn("aib_run_case", mapping)
        self.assertEqual(mapping["aib_run_case"], "run.case")
        run_case = next(s for s in specs if s["function"]["name"] == "aib_run_case")
        self.assertEqual(run_case["type"], "function")
        self.assertIn("alpha", run_case["function"]["parameters"]["properties"])

    def test_unknown_tool_is_reported_not_raised(self):
        _, mapping = agent.build_tools()
        out = agent.dispatch_tool(_FakeBridge(), mapping, "aib_nope", "{}")
        self.assertIn("error", out)

    def test_bad_arguments_json(self):
        _, mapping = agent.build_tools()
        out = agent.dispatch_tool(_FakeBridge(), mapping, "aib_theory", "{not json}")
        self.assertIn("error", out)


class LoopTest(unittest.TestCase):
    def test_scripted_run_calls_the_tool_and_returns_answer(self):
        client = agent.ScriptedClient(agent.loop.demo_script(90.0))
        result = agent.run_agent("alpha=90 的理论值", client, _FakeBridge(), verbose=False)
        self.assertEqual(result["steps"], 1)
        self.assertIn("理论", result["answer"])

        # the tool result must be fed back to the model as a role=tool message
        last_messages = client.seen[-1]
        tool_messages = [m for m in last_messages if m.get("role") == "tool"]
        self.assertEqual(len(tool_messages), 1)
        payload = json.loads(tool_messages[0]["content"])
        self.assertAlmostEqual(payload["theoryUd"], 68.97, places=1)
        self.assertEqual(payload["mode"], "discontinuous")

    def test_max_steps_is_respected(self):
        def endless():
            return [{"role": "assistant", "content": None,
                     "tool_calls": [{"id": "c%d" % i, "type": "function",
                                     "function": {"name": "aib_theory",
                                                  "arguments": '{"alpha": 30}'}}]}
                    for i in range(50)]
        client = agent.ScriptedClient(endless())
        result = agent.run_agent("loop forever", client, _FakeBridge(),
                                 max_steps=3, verbose=False)
        self.assertEqual(result["steps"], 3)
        self.assertEqual(result["answer"], "")


if __name__ == "__main__":
    unittest.main()
