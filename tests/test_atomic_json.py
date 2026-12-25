import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from omega.update import write_json


class AtomicJsonSnapshotTests(unittest.TestCase):
    def test_write_json_replaces_complete_unicode_json_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "snapshot.json"
            target.write_text('{"old":true}', encoding="utf-8")

            written = write_json(target, {"status": "ok", "label": "Équipe"}, compact=False)

            self.assertEqual(json.loads(target.read_text(encoding="utf-8")),
                             {"status": "ok", "label": "Équipe"})
            self.assertEqual(written, len(json.dumps(
                {"status": "ok", "label": "Équipe"}, ensure_ascii=False
            )))
            self.assertEqual(list(Path(directory).glob(".snapshot.json.*.tmp")), [])

    def test_replace_failure_preserves_previous_snapshot_and_cleans_temp_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "snapshot.json"
            target.write_text('{"previous":"coherent"}', encoding="utf-8")

            with patch("omega.update.os.replace", side_effect=OSError("simulated replace failure")):
                with self.assertRaises(OSError):
                    write_json(target, {"new": "incomplete"})

            self.assertEqual(json.loads(target.read_text(encoding="utf-8")),
                             {"previous": "coherent"})
            self.assertEqual(list(Path(directory).glob(".snapshot.json.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
