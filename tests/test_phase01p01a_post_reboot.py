import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from glimmerbench import phase01p01a_post_reboot as repeat


class PostReboot(unittest.TestCase):
    def test_exact_comparison(self):
        plan = repeat.plan(True)
        self.assertEqual(plan["request"], repeat.first.plan()["request"])
        self.assertEqual(plan["quiet_baseline_seconds"], 30)
        self.assertEqual((plan["max_requests"], plan["retries"]), (1, 0))
        self.assertIn("120 seconds", plan["shutdown"])

    def test_only_reviewed_evidence_after_reboot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            previous = root / repeat.PREDECESSOR
            previous.mkdir()
            start = previous / "start.json"
            start.write_text('{"boot":"old"}')
            hashes = {"start.json":hashlib.sha256(start.read_bytes()).hexdigest()}
            with patch.object(repeat, "REVIEWED", hashes):
                repeat.check_predecessor(root, "new")
                with self.assertRaises(RuntimeError):
                    repeat.check_predecessor(root, "old")
                start.write_text("{}")
                with self.assertRaises(RuntimeError):
                    repeat.check_predecessor(root, "new")
                (root/"unreviewed").mkdir()
                with self.assertRaises(RuntimeError):
                    repeat.check_predecessor(root, "new")
