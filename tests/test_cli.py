"""CLI argument handling (no MATLAB, no daemon)."""
import json
import tempfile
import unittest
from pathlib import Path

from aibridge import cli


class ParseArgsTest(unittest.TestCase):
    def test_inline_json(self):
        self.assertEqual(cli._parse_args('{"alpha": 30}', ""), {"alpha": 30})

    def test_empty(self):
        self.assertEqual(cli._parse_args("", ""), {})

    def test_file_with_bom(self):
        # PowerShell's `Set-Content -Encoding utf8` writes a BOM; must still parse
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "args.json"
            path.write_bytes(b"\xef\xbb\xbf" + json.dumps({"alpha": 60}).encode())
            self.assertEqual(cli._parse_args("", str(path)), {"alpha": 60})

    def test_bad_inline_json(self):
        with self.assertRaises(SystemExit):
            cli._parse_args("{alpha: 30}", "")

    def test_missing_file(self):
        with self.assertRaises(SystemExit):
            cli._parse_args("", "does-not-exist.json")

    def test_non_object_rejected(self):
        with self.assertRaises(SystemExit):
            cli._parse_args("[1, 2, 3]", "")


if __name__ == "__main__":
    unittest.main()
