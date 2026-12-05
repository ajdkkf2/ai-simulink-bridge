"""Spec-driven model building: validation and schema (no MATLAB needed)."""
import json
import unittest

from aibridge import ops

SPEC = {
    "name": "t",
    "blocks": [{"name": "a", "library": "simulink/Sources/Constant",
                "params": {"Value": "1"}}],
    "lines": [],
}


class _NoEngine:
    """A Bridge stand-in that fails if anything tries to start MATLAB."""
    class session:  # noqa: D401 - simple stub
        @staticmethod
        def start():
            raise AssertionError("MATLAB must not be started for invalid specs")


class SpecValidationTest(unittest.TestCase):
    def test_schema_advertises_spec(self):
        schema = ops.OPS["model.build"].schema
        self.assertIn("spec", schema["properties"]["kind"]["enum"])
        self.assertIn("spec", schema["properties"])
        self.assertIn("specFile", schema["properties"])

    def test_missing_blocks_rejected(self):
        with self.assertRaises(ops.OpError) as ctx:
            ops.dispatch(_NoEngine(), "model.build", {"kind": "spec", "spec": {"name": "x"}})
        self.assertIn("blocks", str(ctx.exception))

    def test_block_without_library_rejected(self):
        bad = {"name": "x", "blocks": [{"name": "b1"}], "lines": []}
        with self.assertRaises(ops.OpError) as ctx:
            ops.dispatch(_NoEngine(), "model.build", {"kind": "spec", "spec": bad})
        self.assertIn("library", str(ctx.exception))

    def test_bad_line_pair_rejected(self):
        bad = {"name": "x", "blocks": SPEC["blocks"], "lines": [["a/1"]]}
        with self.assertRaises(ops.OpError) as ctx:
            ops.dispatch(_NoEngine(), "model.build", {"kind": "spec", "spec": bad})
        self.assertIn("pair", str(ctx.exception))

    def test_missing_spec_file(self):
        with self.assertRaises(ops.OpError) as ctx:
            ops.dispatch(_NoEngine(), "model.build",
                         {"kind": "spec", "specFile": "nope.json"})
        self.assertIn("not found", str(ctx.exception))

    def test_shipped_examples_are_valid(self):
        from aibridge import config
        specs = sorted((config.ROOT / "examples" / "specs").glob("*.json"))
        self.assertGreaterEqual(len(specs), 2)
        for path in specs:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(data["blocks"], path.name)
            for blk in data["blocks"]:
                self.assertIn("library", blk, path.name)
            for pair in data.get("lines", []):
                self.assertEqual(len(pair), 2, path.name)


if __name__ == "__main__":
    unittest.main()
