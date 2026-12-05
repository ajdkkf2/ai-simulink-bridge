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


class LibrarySearchTest(unittest.TestCase):
    """lib.search is offline on purpose: the agent can look up blocks first."""

    def setUp(self):
        self.bridge = object()          # no MATLAB needed for the catalog

    def test_finds_a_bridge_block(self):
        result = ops.dispatch(self.bridge, "lib.search", {"query": "bridge"}, source="test")
        self.assertTrue(result["ok"])
        names = [b["name"] for b in result["blocks"]]
        self.assertIn("Universal Bridge", names)
        hit = result["blocks"][0]
        for key in ("path", "ports", "params", "domain"):
            self.assertIn(key, hit)

    def test_query_matches_notes_in_chinese(self):
        result = ops.dispatch(self.bridge, "lib.search", {"query": "脉冲"}, source="test")
        self.assertGreaterEqual(result["count"], 1)
        self.assertIn("Pulse Generator", result["blocks"][0]["name"])

    def test_domain_filter(self):
        result = ops.dispatch(self.bridge, "lib.search",
                              {"query": "", "domain": "sink", "limit": 20}, source="test")
        self.assertTrue(result["blocks"])
        self.assertTrue(all(b["domain"] == "sink" for b in result["blocks"]))

    def test_limit(self):
        result = ops.dispatch(self.bridge, "lib.search", {"limit": 3}, source="test")
        self.assertEqual(result["count"], 3)

    def test_empty_result_is_not_an_error(self):
        result = ops.dispatch(self.bridge, "lib.search", {"query": "zzzz"}, source="test")
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 0)

    def test_catalog_entries_are_complete(self):
        from aibridge import config
        data = json.loads((config.ROOT / "matlab" / "aib_blocks.json").read_text(encoding="utf-8"))
        for blk in data["blocks"]:
            for key in ("name", "path", "domain", "ports", "params", "notes"):
                self.assertIn(key, blk, blk.get("name"))
            self.assertIn("/", blk["path"], blk["name"])


if __name__ == "__main__":
    unittest.main()
