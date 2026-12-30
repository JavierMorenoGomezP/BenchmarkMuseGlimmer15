import unittest
from glimmerbench.policy import cooling_decision, stop_reason, COOLING_CHECKS


class Policies(unittest.TestCase):
    def test_supervisor_decisions(self):
        def check(last=9, now=10, alive=True, cancelled=False):
            return stop_reason(now, 25, last, monitor_alive=alive, cancelled=cancelled)
        self.assertIsNone(check())
        for last in (6, None, 11, float("nan")):
            self.assertIsNotNone(check(last))
        self.assertEqual(check(now=25), "timeout")
        self.assertEqual(check(cancelled=True), "cancelled")
        self.assertIsNotNone(check(alive=False))

    def test_cooling_endpoints(self):
        for second in COOLING_CHECKS[:-1]:
            self.assertEqual(cooling_decision(second, [59.99]*5), "continue")
            self.assertEqual(cooling_decision(second, [55]*4 + [65.99]), "continue")
            self.assertEqual(cooling_decision(second, [55]*4 + [66]), "wait")
        self.assertEqual(cooling_decision(120, [65.99]*5), "continue")
        self.assertEqual(cooling_decision(120, [66]*5), "stop")
        self.assertEqual(cooling_decision(120, [None]*5), "stop")
