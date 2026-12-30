"""Allocation tests use real guards, a virtual clock and synthetic processes."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from glimmerbench import first_run as live, phase03p01_allocation as allocation, queue
from glimmerbench.__main__ import main
from test_phase02p01_reuse import QueueFixture


class Preview(unittest.TestCase):
    def test_only_context_changes_and_preview_never_connects(self):
        out = io.StringIO()
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                patch.object(allocation, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
            self.assertEqual(main(["preview", allocation.ID, "--sleep"]), 0)
        plan = json.loads(out.getvalue())
        self.assertIn("120 seconds", plan["shutdown"])
        self.assertFalse(plan["live_enabled"])
        self.assertEqual([plan[k] for k in ("max_requests", "retries", "chat_seconds", "queue_seconds",
                                            "release_seconds")], [2, 0, 180, 720, 45])
        self.assertEqual(len(plan["cases"]), 2)
        for case, context in zip(plan["cases"], (8192, 16384)):
            expected = live.first.plan()["request"]
            expected["options"]["num_ctx"] = context
            self.assertEqual(case["request"], expected)
            self.assertEqual(case["expected_visible"], "12")


class AllocationQueue(QueueFixture):
    def setUp(self):
        super().setUp()
        root = self.runs / live.reuse.ID / allocation.PASS
        root.mkdir(parents=True)
        self.previous = root / "result.json"
        self.previous.write_bytes(b"fixture")
        self.enterContext(patch.object(allocation, "FINGERPRINTS",
                                       {"result.json": hashlib.sha256(b"fixture").hexdigest()}))

    def test_two_independent_cold_calls_and_one_countdown(self):
        countdowns = []

        def shutdown():
            self.assertTrue(self.summary()["passed"])
            countdowns.append(self.now)

        def wrapped(parts, **kwargs):
            return queue.run_queue(parts, shutdown=shutdown, **kwargs)

        with patch.object(live, "run_queue", side_effect=wrapped):
            self.assertEqual(main(["run", allocation.ID, "--sleep"]), 0)
        self.assertEqual(len(countdowns), 1)
        self.assertEqual(len(self.sent), 2)
        self.assertGreaterEqual(self.sent[1] - self.sent[0], 5 + 3 + 3)
        result = self.summary()
        self.assertTrue(result["passed"])
        self.assertEqual(result["result"]["last_passing_context"], 16384)
        for case, context in zip(result["cases"], (8192, 16384)):
            self.assertEqual(case["requested_context"], context)
            self.assertEqual(case["observed_context"], context)
            self.assertTrue(case["hardware"] and case["answer"] and case["headroom"])
            self.assertEqual(case["release"], "verified")
            self.assertEqual(json.loads((self.s.store.path / f"cold_{context}_result.json").read_text()), case)
            self.assertTrue((self.s.store.path / f"cold_{context}_response.json").is_file())
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=allocation.ID)

    def test_bad_predecessor_refuses_before_inventory_and_countdown(self):
        self.previous.write_bytes(b"changed")
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=lambda: self.fail("unexpected countdown"), **kw)):
            self.assertEqual(main(["run", allocation.ID, "--sleep"]), 2)
        self.assertFalse((self.runs / allocation.ID).exists())
        self.inventory.assert_not_called()
        self.assertEqual(self.sent, [])

    def test_exactly_four_free_gib_during_loading_blocks_step(self):
        def limit(obs):
            if self.sent and self.now == self.sent[0] + 1:
                gpu = obs["host"]["dedicated"]
                gpu["used"] = gpu["total"] - 4 * live.guard.desktop.GIB
        self.alter = limit
        with self.assertRaisesRegex(RuntimeError, "4 GiB"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        case, = self.summary()["cases"]
        self.assertFalse(case["headroom"])
        self.assertTrue(case["passed"])
        self.assertEqual(case["release"], "verified")
        self.assertFalse(self.summary()["passed"])

    def test_wrong_reported_context(self):
        def wrong(obs):
            if obs["resident"]:
                obs["resident"][0]["context_length"] = 4096
        self.alter = wrong
        with self.assertRaisesRegex(RuntimeError, "identity or context"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["cases"][0]["hardware"])
        self.assertEqual(self.summary()["release"], "unverified")

    def test_gpu_activity_and_context_must_be_observed_again(self):
        def idle(obs):
            if len(self.sent) == 2:
                obs["host"]["dedicated"]["busy_pct"] = 0
        self.alter = idle
        with self.assertRaisesRegex(RuntimeError, "GPU activity"):
            live.run(part=allocation.ID)
        result = self.summary()
        self.assertTrue(result["answer"])
        self.assertFalse(result["hardware"])
        self.assertEqual(result["result"]["last_passing_context"], 8192)

    def test_wrong_8k_answer_stops_after_clean_release(self):
        self.answers[0] = "20"
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=allocation.ID)
        case, = self.summary()["cases"]
        self.assertTrue(case["hardware"])
        self.assertFalse(case["answer"])
        self.assertEqual(case["release"], "verified")
        self.assertEqual(len(self.sent), 1)

    def test_8k_release_deadline_not_retried(self):
        def linger(obs):
            if self.sent:
                self.expiry = self.now + 5
        self.alter = linger
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=allocation.ID)
        self.assertEqual(self.now - self.sent[0], 46)
        case, = self.summary()["cases"]
        self.assertTrue(case["hardware"] and case["answer"])
        self.assertEqual(case["release"], "unverified")

    def test_interrupted_second_stream_retains_first_result(self):
        self.answers[1] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=allocation.ID)
        first, second = self.summary()["cases"]
        self.assertTrue(first["passed"])
        self.assertEqual(second["release"], "verified")
        self.assertFalse(second["hardware"])
        self.assertIsNone(second["answer"])
        self.assertEqual(len(self.sent), 2)

    def test_ctrl_c_during_first_release_pauses_without_retry(self):
        def pause(obs):
            if self.sent and self.now == self.sent[0] + 3:
                raise KeyboardInterrupt
        self.alter = pause
        with self.assertRaises(KeyboardInterrupt):
            live.run(part=allocation.ID)
        self.assertEqual(self.summary()["status"], "paused")
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertEqual(len(self.sent), 1)

    def test_watchdog_loss_between_cases(self):
        def stop_monitor(obs):
            if self.sent and self.now == self.sent[0] + 10:
                self.s.monitor.is_alive.return_value = False
        self.alter = stop_monitor
        with self.assertRaisesRegex(RuntimeError, "Watchdog exited"):
            live.run(part=allocation.ID)
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertEqual(len(self.sent), 1)

    def test_changed_power_cap_is_immediate_stop(self):
        def change(obs):
            if self.sent:
                obs["host"]["dedicated"]["power_cap_w"] = 300
        self.alter = change
        with self.assertRaisesRegex(RuntimeError, "power or cooling"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["passed"])

    def test_paging_during_cooling(self):
        def paging(obs):
            if self.sent and self.now >= self.sent[0] + 10:
                obs["ollama_cgroup"]["pswpin"] = 1
        self.alter = paging
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["paging_delta_at_stop"]["ollama_pages"]["pswpin"], 1)

    def test_single_high_power_sample_is_recorded(self):
        def power(obs):
            if self.sent and self.now == self.sent[0] + 1:
                obs["host"]["dedicated"]["power_w"] = 286
        self.alter = power
        self.assertEqual(live.run(part=allocation.ID), 0)
        first, second = self.summary()["cases"]
        self.assertEqual((first["peak_power_w"], first["over_cap_samples"]), (286, 1))
        self.assertEqual(second["over_cap_samples"], 0)

    def test_sustained_power_warning_stops_queue(self):
        def power(obs):
            if self.sent:
                obs["host"]["dedicated"]["power_w"] = 273
                if self.s.channel:
                    self.s.channel.poll.return_value = False
        self.alter = power
        with self.assertRaisesRegex(RuntimeError, "power above"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["release"], "unverified")

    def test_budget_does_not_allow_second_case(self):
        def shorten(obs):
            if self.sent and self.now == self.sent[0] + 8:
                self.s.deadline = self.now + 232  # After 3 s of cooling only 229 s remain.
        self.alter = shorten
        with self.assertRaisesRegex(TimeoutError, "Insufficient queue budget"):
            live.run(part=allocation.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["last_passing_context"], 8192)
