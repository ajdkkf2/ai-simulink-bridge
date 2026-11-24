"""Registry / dispatch tests (no MATLAB required)."""
import unittest

from aibridge import ops
from aibridge.core import Bridge


class RegistryTest(unittest.TestCase):
    def test_expected_ops_exist(self):
        for name in ("ping", "model.open", "model.blocks", "block.get", "block.set",
                     "block.highlight", "run.case", "compare", "plot.compare",
                     "table.write", "quit"):
            self.assertIn(name, ops.OPS, "missing op %s" % name)

    def test_mcp_tool_names(self):
        tool = ops.OPS["run.case"].tool()
        self.assertEqual(tool["name"], "aib_run_case")
        self.assertEqual(tool["inputSchema"]["properties"]["alpha"]["type"], "number")

    def test_unknown_op_raises(self):
        bridge = Bridge.__new__(Bridge)          # no engine needed for this path
        with self.assertRaises(ops.OpError):
            ops.dispatch(bridge, "does.not.exist", {})

    def test_arg_validation(self):
        bridge = Bridge.__new__(Bridge)
        with self.assertRaises(ops.OpError):
            ops._float({"alpha": "abc"}, "alpha", 30.0)

    def test_bad_window_rejected_before_touching_matlab(self):
        bridge = Bridge.__new__(Bridge)
        with self.assertRaises(Exception):
            ops.dispatch(bridge, "run.case", {"alpha": 30, "window": [0.2, 0.1]})


if __name__ == "__main__":
    unittest.main()
