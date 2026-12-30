"""Offline large-window qualification. The sampler, service and requests are fixtures."""
from contextlib import redirect_stdout
import io
import json
import re
import unittest
from unittest.mock import Mock, patch

from glimmerbench import desktop, first_run as live, phase03p02_occupancy as occupancy
from glimmerbench import phase03p03_windows as windows, queue
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture


class WindowPlan(unittest.TestCase):
    def test_exact_control_and_midpoint_keys(self):
        plan = windows.plan()
        self.assertEqual([(c["request"]["options"]["num_ctx"], c["target_input"]) for c in plan["cases"]],
                         [(65536, 20480), (65536, 32768), (98304, 20480),
                          (98304, 49152), (131072, 20480), (131072, 65536)])
        previous = occupancy.make_case(32768, 20480, "middle", "low")
        for spec in plan["cases"]:
            body = spec["request"]
            self.assertEqual(spec["part"], windows.ID)
            self.assertEqual(body["think"], "low")
            self.assertFalse(body["truncate"])
            self.assertEqual(body["keep_alive"], "5s")
            opts = body["options"]
            self.assertEqual(opts, dict(num_ctx=opts["num_ctx"], num_predict=2048, temperature=0, seed=7900))
            prompt = body["messages"][0]["content"]
            pairs = re.findall(r"^(\d{6}): (\d{6}),$", prompt, re.M)
            self.assertEqual(len(pairs), len(dict(pairs)))
            key, value = pairs[len(pairs)//2]
            self.assertTrue(prompt.endswith(f"print(values[{key}])"))
            self.assertEqual(spec["expected_visible"], value)
            if spec["target_input"] == 20480:
                self.assertEqual(spec["prompt_sha256"], previous["prompt_sha256"])
                self.assertEqual({**body, "options": {**opts, "num_ctx": 32768}}, previous["request"])
            else:
                self.assertEqual(spec["target_input"] * 2, opts["num_ctx"])

    def test_bounded_offline_preview(self):
        for args in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(windows, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", windows.ID, *args]), 0)
            p = json.loads(out.getvalue())
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(args))
            self.assertEqual([p[k] for k in ("max_requests", "retries", "chat_seconds", "queue_seconds",
                                            "release_seconds", "max_evaluated_input")], [6, 0, 180, 2400, 45, 66846])
            self.assertEqual(p["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
            self.assertEqual(p["limits"]["warning_critical_c"]["junction"], [95, 100])
            self.assertNotIn("repeat_rule", p)
            self.assertEqual(len(p["cases"]), 6)
            self.assertIn("abbreviated", out.getvalue())


class WindowQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.verified = self.enterContext(patch.object(windows, "prerequisite", return_value=windows.PASS))

    def test_six_releases_one_countdown_and_review(self):
        self.minimum_at(6, 3 * desktop.GIB + 1)
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", windows.ID, "--sleep"]), 0)
            completed = self.s.store.path
            self.assertEqual(main(["run", windows.ID, "--sleep"]), 2)
        shutdown.assert_called_once_with()
        self.verified.assert_called_once_with(self.runs)
        self.assertEqual(self.bodies, [c["request"] for c in windows.plan()["cases"]])
        self.assertTrue(all(b - a >= 12 for a, b in zip(self.sent, self.sent[1:])))
        result = json.loads((completed / "result.json").read_text())
        self.assertTrue(result["passed"] and result["input_verified"] and result["headroom"])
        self.assertEqual(result["result"], dict(planned=6, attempted=6, passed=6, exact_answers=6,
                                                verified_contexts=[65536, 98304, 131072], last_passing_context=131072))
        self.assertTrue(all(c["release"] == "verified" for c in result["cases"]))
        for kind in ("dispatch", "response", "result"):
            self.assertEqual(len(list(completed.glob(f"*_{kind}.json"))), 6)
        self.assertEqual(main(["review", windows.ID]), 0)
        next(completed.glob("*_dispatch.json")).unlink()
        self.assertEqual(main(["review", windows.ID]), 2)

    def test_clamped_context_stops_at_first_case(self):
        def clamp(obs):
            if obs["resident"]:
                obs["resident"][0]["context_length"] = 32768
        self.alter = clamp
        with self.assertRaisesRegex(RuntimeError, "identity or context"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["hardware"])
        self.assertEqual(self.summary()["cases"][0]["observed_context"], 32768)

    def test_short_half_window_input_cannot_qualify_tier(self):
        self.replies[4] = dict(prompt_eval_count=20482)
        with self.assertRaisesRegex(RuntimeError, "Unverified prompt size"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 4)
        self.assertEqual(self.summary()["result"]["verified_contexts"], [65536])
        self.assertTrue(self.summary()["cases"][-1]["answer"])
        self.assertEqual(main(["review", windows.ID]), 2)

    def test_stale_answer_on_larger_prompt(self):
        self.replies[2] = dict(answer=windows.plan()["cases"][0]["expected_visible"])
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertIsNone(self.summary()["result"]["last_passing_context"])
        self.assertEqual(self.summary()["release"], "verified")

    def test_exact_vram_boundary_blocks_96k(self):
        self.minimum_at(2, 3 * desktop.GIB)
        with self.assertRaisesRegex(RuntimeError, "Minimum free VRAM"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertFalse(self.summary()["cases"][-1]["headroom"])

    def test_paging_interrupts_long_input(self):
        def swap(obs):
            if len(self.sent) == 2:
                obs["ollama_cgroup"]["pswpout"] = 1
        self.alter = swap
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertFalse(self.summary()["passed"])

    def test_worker_still_present_prevents_next_window(self):
        def linger(obs):
            if len(self.sent) == 2 and self.now >= self.expiry:
                obs.update(worker_count=1, worker_identity=("73", "100"))
        self.alter = linger
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertTrue(self.summary()["cases"][-1]["answer"])
        self.assertEqual(self.summary()["release"], "unverified")

    def test_power_excursion_logged_but_hotspot_stops_immediately(self):
        def heat(obs):
            if self.sent:
                gpu = obs["host"]["dedicated"]
                gpu["power_w"] = 310
                if len(self.sent) == 2 and self.now == self.sent[-1] + 1:
                    gpu["junction"] = 100
        self.alter = heat
        with self.assertRaisesRegex(RuntimeError, "thermal"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        first = self.summary()["cases"][0]
        self.assertTrue(first["passed"])
        self.assertGreater(first["over_cap_samples"], 3)

    def test_interrupted_stream_skips_larger_calls(self):
        self.replies[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertIsNone(self.summary()["cases"][-1]["answer"])
        self.assertEqual(main(["review", windows.ID]), 2)

    def test_deadline_before_next_dispatch(self):
        def shorten(obs):
            if self.sent:
                self.s.deadline = self.now + 229
        self.alter = shorten
        with self.assertRaisesRegex(TimeoutError, "Insufficient queue budget"):
            live.run(part=windows.ID)
        self.assertEqual(len(self.sent), 1)

    def test_unexpected_service_default_refused_before_start(self):
        self.inventory.return_value["model"]["serving_context"] = 16384
        with self.assertRaisesRegex(RuntimeError, "serving default"):
            live.run(part=windows.ID)
        self.assertFalse(self.sent)
        self.assertFalse(self.s.store.root.exists())

    def test_prerequisite_refusal_no_shutdown(self):
        self.verified.side_effect = RuntimeError("Changed evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", windows.ID, "--sleep"]), 2)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()
        self.assertFalse(self.sent)
        with self.assertRaisesRegex(ValueError, "Only occupancy"):
            live.run(part=windows.ID, resume=occupancy.REVIEWED_STOP)


class WindowHistory(LookupFixture):
    def test_missing_extra_or_corrupt_occupancy_evidence(self):
        root = self.runs / occupancy.ID
        for name in occupancy.REVIEWED:
            (root / name).mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, windows.PASS):
            windows.prerequisite(self.runs)
        (root / windows.PASS).mkdir()
        (root / "extra").mkdir()
        with self.assertRaisesRegex(RuntimeError, "Unexpected occupancy history"):
            windows.prerequisite(self.runs)
        (root / "extra").rmdir()
        with self.assertRaisesRegex(RuntimeError, "changed reviewed occupancy"):
            windows.prerequisite(self.runs)
        with patch.object(occupancy, "reviewed_prefix", return_value=[]):
            with self.assertRaisesRegex(RuntimeError, "Changed occupancy completion"):
                windows.prerequisite(self.runs)
