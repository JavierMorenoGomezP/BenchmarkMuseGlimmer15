import contextlib
import io
import unittest
from unittest.mock import patch

from glimmerbench import profile
from glimmerbench.__main__ import main
from glimmerbench.phase01p01_first_load import answer_passes, plan, ID


class FirstLoad(unittest.TestCase):
    def setUp(self):
        self.final = dict(model=profile()["tag"], done=True, done_reason="stop",
                          eval_count=23, prompt_eval_count=40)

    def test_exact_answer_and_terminal_evidence(self):
        self.assertTrue(answer_passes("12\n", self.final))
        for visible, change in [("", {}), ("13", {}), ("12", {"done": False}),
                                ("12", {"done_reason": "length"}), ("12", {"eval_count": 512}),
                                ("12", {"prompt_eval_count": True}), ("12", {"model": "other"})]:
            self.assertFalse(answer_passes(visible, {**self.final, **change}))
        self.assertFalse(answer_passes("12", self.final, tool_calls=True))
        self.assertFalse(answer_passes("12", None))

    def test_preview_offline_and_bounded(self):
        p = plan(True)
        self.assertEqual(p["request"]["options"]["num_ctx"], 4096)
        self.assertEqual((p["max_requests"], p["retries"]), (1, 0))
        self.assertIn("120 seconds", p["shutdown"])
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(["preview", ID, "--sleep"]), 0)
                self.assertEqual(main(["profile"]), 0)
                for args in (["--help"], ["preview", "other", "--sleep"], ["run", "other", "--sleep"]):
                    with self.assertRaises(SystemExit):
                        main(args)
