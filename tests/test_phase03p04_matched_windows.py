"""Offline qualification for the counterbalanced effort and context comparison."""
from contextlib import redirect_stdout
import io
import json
import subprocess
import unittest
from unittest.mock import Mock, patch

from glimmerbench import first_run as live, queue, desktop
from glimmerbench import phase03p04_matched_windows as matched
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture


def messages(ctx=16384):
    def row(msg, timestamp=1500000):
        return json.dumps({"MESSAGE": msg, "__MONOTONIC_TIMESTAMP": str(timestamp), "_PID": "42"})

    return [row("llama_context: n_ctx = 4096", 900000),
            *[row(f"llama_context: {k}    = {n}") for _ in range(2)
              for k, n in (("n_ctx", ctx), ("n_batch", 512), ("n_ubatch", 512))],
            row("slot print_timing: prompt eval time = 10123.45 ms / 10241 tokens (1012 tokens per second)"),
            row("slot print_timing: draft acceptance = 0.66176 (   45 accepted /    68 generated), mean len = 3.65"),
            row('[GIN] date | 200 | 14s | 127.0.0.1 | POST     "/api/chat"'),
            row("llama_context: n_batch = 1024", 2100000)]


class Plan(unittest.TestCase):
    def test_exact_reverse_sweeps_and_single_control(self):
        plan = matched.plan()
        self.assertEqual(len(plan["cases"]), 40)
        self.assertEqual(len({s["label"] for s in plan["cases"]}), 40)
        self.assertEqual(len({s["prompt_sha256"] for s in plan["cases"]}), 1)
        self.assertEqual({s["expected_visible"] for s in plan["cases"]}, {"524479"})
        order = [(ctx, effort) for ctx in (16384, 32768, 65536, 98304, 131072)
                 for effort in ("low", "medium", "high", "xhigh")]
        control = matched.occupancy.make_case(16384, 10240, "middle", "low")["request"]
        for i, (spec, (ctx, effort)) in enumerate(zip(plan["cases"], order + order[::-1])):
            self.assertEqual(spec["sweep"], "up" if i < 20 else "down")
            self.assertEqual(spec["request"], {**control, "think": effort,
                             "options": {**control["options"], "num_ctx": ctx, "num_batch": 512}})

    def test_preview_offline(self):
        for args in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(matched, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", matched.ID, *args]), 0)
            p = json.loads(out.getvalue())
            self.assertEqual([p[k] for k in ("max_requests", "queue_seconds", "chat_seconds", "release_seconds",
                                             "retries", "expected_evaluated_input")], [40, 7200, 180, 45, 0, 10241])
            self.assertEqual(p["limits"]["warning_critical_c"]["junction"], [95, 100])
            self.assertEqual(p["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(args))
            self.assertNotIn("input_tolerance_percent", p)
            self.assertIn("abbreviated", out.getvalue())

    def test_journal_scope_two_contexts_and_optional_draft(self):
        lines = messages()
        result = matched.parse_journal(reversed(lines), 1, 2)
        self.assertEqual(result, dict(n_ctx=[16384]*2, n_batch=[512]*2, n_ubatch=[512]*2,
                                      prompt_tokens=10241, draft_accepted=45, draft_generated=68))
        del lines[-3]
        self.assertIsNone(matched.parse_journal(lines, 1, 2)["draft_accepted"])

    def test_missing_ambiguous_or_unrelated_log_rejected(self):
        lines = messages()
        for bad in (lines[2:], lines + [lines[-2]], lines + [lines[2]],
                    [row.replace("200 |", "500 |") for row in lines],
                    [lines[1].replace('"42"', '"77"')] + lines[2:]):
            with self.assertRaises(ValueError):
                matched.parse_journal(bad, 1, 2)


class MatchedQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.replies = {n: dict(prompt_eval_count=10241) for n in range(1, 41)}
        self.prior = self.enterContext(patch.object(matched, "prerequisite", return_value=matched.PASS))
        self.settings = self.enterContext(patch.object(matched, "runtime_settings", side_effect=self.observed))

    def observed(self, dispatch, released, deadline):
        self.assertEqual(dispatch, self.sent[-1])
        self.assertGreaterEqual(released, self.expiry + 3)
        self.assertLess(released, deadline)
        return matched.parse_journal(messages(self.s.expected_context), 1, 2)

    def test_full_queue_review_and_countdown(self):
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", matched.ID, "--sleep"]), 0)
        shutdown.assert_called_once_with()
        self.prior.assert_called_once_with(self.runs)
        self.assertEqual(self.bodies, [s["request"] for s in matched.plan()["cases"]])
        self.assertEqual(self.settings.call_count, 40)
        data = self.summary()
        self.assertEqual(data["result"], dict(planned=40, attempted=40, passed=40, exact_answers=40, verified_pairs=20))
        self.assertTrue(data["comparison_verified"])
        self.assertTrue(all(c["release"] == "verified" for c in data["cases"]))
        self.assertTrue(all(b - a >= 18 for a, b in zip(self.sent, self.sent[1:])))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["review", matched.ID]), 0)
        self.assertIn("xhigh 131072", output.getvalue())
        record = data["cases"][3]
        record["runtime_settings"]["n_ubatch"][0] = 1024
        (self.s.store.path / (record["label"] + "_result.json")).write_text(json.dumps(record))
        (self.s.store.path / "result.json").write_text(json.dumps(data))
        self.assertEqual(main(["review", matched.ID]), 2)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=matched.ID)

    def test_effective_batch_drift_preserves_correct_answer_and_release(self):
        def drift(*args):
            info = self.observed(*args)
            if len(self.sent) == 2:
                info["n_batch"][1] = 1024
            return info
        self.settings.side_effect = drift
        with self.assertRaisesRegex(RuntimeError, "Unmatched context"):
            live.run(part=matched.ID)
        self.assertEqual(len(self.sent), 2)
        case = self.summary()["cases"][-1]
        self.assertTrue(case["hardware"] and case["answer"])
        self.assertEqual(case["release"], "verified")
        self.assertFalse(case["passed"] or case["comparison_verified"])
        self.assertEqual(main(["review", matched.ID]), 2)

    def test_journal_timeout_does_not_repeat_or_lose_result(self):
        self.settings.side_effect = subprocess.TimeoutExpired("journalctl", 1.5)
        with self.assertRaisesRegex(RuntimeError, "Cannot verify"):
            live.run(part=matched.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["passed"])
        self.assertEqual(self.summary()["release"], "verified")

    def test_missing_rate_excludes_call(self):
        self.replies[1]["eval_duration"] = 0
        with self.assertRaisesRegex(RuntimeError, "Unmatched context"):
            live.run(part=matched.ID)
        self.assertEqual(self.summary()["result"]["passed"], 0)

    def test_one_token_difference_invalidates_comparison(self):
        self.replies[1]["prompt_eval_count"] = 10240
        with self.assertRaisesRegex(RuntimeError, "Unverified prompt"):
            live.run(part=matched.ID)
        self.assertFalse(self.summary()["cases"][0]["input_verified"])
        self.settings.assert_not_called()

    def test_wrong_high_effort_answer_stops_without_a_pair(self):
        self.replies[3]["answer"] = "0"
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=matched.ID)
        self.assertEqual(self.summary()["result"]["verified_pairs"], 0)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(self.summary()["release"], "verified")

    def test_budget_exhaustion_stops_after_release(self):
        self.replies[4]["eval_count"] = 2048
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=matched.ID)
        self.assertEqual(len(self.sent), 4)
        self.assertFalse(self.summary()["cases"][-1]["answer"])
        self.assertEqual(self.summary()["release"], "verified")

    def test_paging_while_running_stops_before_verification(self):
        def page(obs):
            if self.sent:
                obs["ollama_cgroup"]["pswpout"] = 1
        self.alter = page
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=matched.ID)
        self.settings.assert_not_called()
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["passed"])

    def test_vram_boundary_prevents_next_call(self):
        self.minimum_at(2, 3 * desktop.GIB)
        with self.assertRaisesRegex(RuntimeError, "Minimum free VRAM"):
            live.run(part=matched.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.settings.call_count, 1)

    def test_prerequisite_failure_has_no_side_effects(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", matched.ID, "--sleep"]), 2)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()
        self.assertFalse(self.sent)
        with self.assertRaisesRegex(ValueError, "Only occupancy"):
            live.run(part=matched.ID, resume=matched.PASS)


class PriorEvidence(LookupFixture):
    def test_missing_or_changed_windows(self):
        with patch.object(matched.windows, "prerequisite"):
            with self.assertRaisesRegex(RuntimeError, matched.PASS):
                matched.prerequisite(self.runs)
            path = self.runs / matched.windows.ID / matched.PASS
            path.mkdir(parents=True)
            (path / "result.json").write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "Changed or unexpected"):
                matched.prerequisite(self.runs)
