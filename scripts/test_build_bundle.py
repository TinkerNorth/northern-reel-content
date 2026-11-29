import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from build_bundle import MANIFEST, check_output, file_manifest, write_json


class OutputSafetyTest(unittest.TestCase):
    def test_build_keeps_an_unrelated_api_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            catalog = root / "v1/catalog.json"
            write_json(catalog, {"schemaVersion": 1, "packs": []})
            sentinel = root / "manual-notes.txt"
            sentinel.write_text("Keep this file.", encoding="utf-8")
            command = [sys.executable, str(Path(__file__).parent / "build_bundle.py"), "--out", str(root)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unmodified previous bundle", result.stderr)
            self.assertTrue(catalog.is_file())
            self.assertEqual(sentinel.read_text(), "Keep this file.")

    def test_owned_output_must_still_match_the_previous_build(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "index.html"
            output.write_text("First version.", encoding="utf-8")
            write_json(root / MANIFEST, file_manifest(root))
            check_output(root)
            output.write_text("Hand-edited version.", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unmodified previous bundle"):
                check_output(root)
            self.assertEqual(output.read_text(), "Hand-edited version.")
