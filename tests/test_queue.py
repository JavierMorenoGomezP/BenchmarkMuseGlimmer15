import subprocess
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch

from glimmerbench.queue import countdown, run_queue, power_off


class TerminalQueue(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.delay = Mock()
        self.off = Mock()
        self.say = Mock()

    @contextmanager
    def lock(self):
        self.events.append("locked")
        try:
            yield
        finally:
            self.events.append("unlocked")

    def shutdown(self):
        self.events.append("countdown")
        return countdown(self.delay, self.off, self.say)

    def call(self, parts=("a",), sleep=True, **replace):
        args = dict(lock=self.lock(), admit=lambda ps: self.events.append("admitted"),
                    start=lambda ps: self.events.append("start"), execute=self.events.append,
                    cleanup=lambda: self.events.append("cleanup") or "verified",
                    finalize=lambda status, release: self.events.append((status, release)),
                    shutdown=self.shutdown)
        run_queue(parts, sleep=sleep, **{**args, **replace})

    def test_success_and_multi_part(self):
        self.call(("a", "b"))
        self.assertEqual(self.events, ["locked", "admitted", "start", "a", "b", "cleanup",
                                      ("completed", "verified"), "countdown", "unlocked"])
        self.assertEqual(self.delay.call_count, 120)
        self.assertTrue(all(c.args == (1,) for c in self.delay.call_args_list))
        self.off.assert_called_once_with()

    def test_failure_and_pause(self):
        for error, status in [(ValueError, "failed"), (KeyboardInterrupt, "paused")]:
            with self.subTest(status=status), self.assertRaises(error):
                self.call(execute=Mock(side_effect=error))
            self.assertEqual(self.events[-4:], ["cleanup", (status, "verified"), "countdown", "unlocked"])
        self.assertEqual(self.off.call_count, 2)

    def test_countdown_cancel(self):
        self.delay.side_effect = KeyboardInterrupt
        self.call()
        self.off.assert_not_called()
        self.assertEqual(self.events[-1], "unlocked")

    def test_refusals_and_absent_flag(self):
        for key in ("admit", "start"):
            with self.assertRaises(ValueError):
                self.call(**{key: Mock(side_effect=ValueError)})
        with self.assertRaises(ValueError):
            self.call(())
        self.call(sleep=False)
        self.delay.assert_not_called()
        self.off.assert_not_called()

    def test_cleanup_error_reported(self):
        with self.assertRaises(RuntimeError):
            self.call(cleanup=Mock(side_effect=RuntimeError))
        self.assertIn(("completed", "unverified"), self.events)
        self.off.assert_called_once_with()

    def test_authorization_failure_surfaces(self):
        with patch("subprocess.run", side_effect=subprocess.CalledProcessError(1, ["systemctl"])) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                power_off()
            run.assert_called_once_with(["systemctl", "--no-ask-password", "poweroff"], check=True, timeout=10)
