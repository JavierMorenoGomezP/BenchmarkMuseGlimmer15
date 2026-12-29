"""Offline checks for the 32K/64K/128K output allowance comparison."""
from collections import Counter
from contextlib import redirect_stdout
import io
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from glimmerbench import desktop, first_run as live, queue
from glimmerbench import phase04p02_output as phase
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture
from test_phase04p01a_harder_repairs import answer


class OutputPlan(unittest.TestCase):
    def test_preview_balanced_and_matches_reviewed_prompts(self):
        templates = {c["task"]: c for c in phase.previous.plan()["cases"] if c["effort"] == "high"}
        for flags in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(phase, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", phase.ID, *flags]), 0)
            p = json.loads(out.getvalue())
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(flags))
            self.assertEqual([p[k] for k in ("max_requests", "queue_seconds", "chat_seconds", "retries",
                                             "release_seconds", "reserve_tokens")], [96, 27000, 300, 0, 45, 512])
            self.assertEqual(p["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
            self.assertEqual(p["contexts"], [32768, 65536, 131072])
            self.assertEqual(p["output_allowances"], [4096, 8192, 12288, 16384])
            self.assertEqual(len({c["label"] for c in p["cases"]}), 96)
            observed, rounds = [], Counter()
            for c in p["cases"]:
                task = c["task"]
                reference = templates[task]
                self.assertEqual(c["prompt_sha256"], reference["prompt_sha256"])
                body = c["request"]
                ctx, cap = body["options"]["num_ctx"], body["options"]["num_predict"]
                self.assertEqual(body, {**reference["request"], "options": dict(num_ctx=ctx, num_predict=cap,
                                              num_batch=512, temperature=0, seed=7900)})
                self.assertLessEqual(p["expected_input_by_task"][task]+cap+512, ctx)
                observed.append((task, ctx, cap))
                rounds[c["round"], ctx, cap] += 1
            self.assertCountEqual(observed, product(templates, p["contexts"], p["output_allowances"]))
            self.assertEqual(set(rounds.values()), {2})

    def test_evidence_gate(self):
        with TemporaryDirectory() as d, patch.object(phase.previous, "prerequisite"):
            root = Path(d)
            path = root / phase.previous.ID / phase.PREVIOUS
            with self.assertRaisesRegex(RuntimeError, phase.PREVIOUS):
                phase.prerequisite(root)
            path.mkdir(parents=True)
            (path/"result.json").write_text('{"cases":[],"result":{"perfect_efforts":[]}}')
            with self.assertRaisesRegex(RuntimeError, "changed"):
                phase.prerequisite(root)
            with patch.object(phase.occupancy, "evidence_digest", return_value=phase.PREVIOUS_DIGEST), \
                    patch.object(phase.effort, "review_programming", return_value=0):
                with self.assertRaisesRegex(RuntimeError, "did not qualify"):
                    phase.prerequisite(root)

    def test_output_limits_per_case(self):
        for cap in phase.OUTPUTS:
            row = dict(task="lease", requested_context=131072, output_allowance=cap, submission=answer("lease"),
                       tool_calls=False, normal_stop=False, metrics=dict(prompt_eval_count=637,
                       eval_count=cap, done_reason="length"))
            phase.assess(row, [])
            self.assertEqual(row["quality"]["outcome"], "length")
            row["normal_stop"] = True
            row["metrics"]["done_reason"] = "stop"
            phase.assess(row, [])
            self.assertFalse(row["answer"])
            row["metrics"]["eval_count"] = cap-1
            phase.assess(row, [])
            self.assertTrue(row["answer"])
            for reason, count in (("length", cap-1), ("stop", cap+1), ("stop", 0), ("error", 300)):
                row["normal_stop"] = reason == "stop"
                row["metrics"].update(done_reason=reason, eval_count=count)
                with self.assertRaisesRegex(RuntimeError, "completion"):
                    phase.assess(row, [])

    def test_nonmonotonic_intersection_and_control_failure(self):
        rows = [dict(requested_context=ctx, output_allowance=cap, task=t, request_seconds=1,
                     quality={"outcome": "pass"}, comparison_verified=True, answer=True)
                for ctx, cap, t in product(phase.CONTEXTS, phase.OUTPUTS, phase.INPUTS)]
        def miss(ctx, cap):
            r = next(r for r in rows if (r["requested_context"], r["output_allowance"]) == (ctx, cap))
            r.update(answer=False, quality=dict(outcome="wrong_edit"))
        miss(32768, 8192)
        miss(65536, 4096)
        result = phase.summary(rows)
        self.assertEqual(result["by_context"]["32768"]["smallest_passing_output"], 4096)
        self.assertEqual(result["by_context"]["65536"]["smallest_passing_output"], 8192)
        self.assertEqual(result["smallest_common_output"], 12288)
        for incomplete in (rows[:-1], rows[:-1]+[rows[0]]):
            result = phase.summary(incomplete)
            self.assertIsNone(result["smallest_common_output"])
            self.assertTrue(all(w["smallest_passing_output"] is None for w in result["by_context"].values()))
        miss(131072, 16384)
        result = phase.summary(rows)
        self.assertFalse(result["by_context"]["131072"]["control_passed"])
        self.assertIsNone(result["by_context"]["131072"]["smallest_passing_output"])
        self.assertIsNone(result["smallest_common_output"])


class OutputQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.cases = phase.plan()["cases"]
        self.replies = {i: dict(answer=answer(c["task"]), prompt_eval_count=phase.INPUTS[c["task"]])
                        for i, c in enumerate(self.cases, 1)}
        self.prior = self.enterContext(patch.object(phase, "prerequisite", return_value=phase.PREVIOUS))
        self.settings = self.enterContext(patch.object(phase.matched, "runtime_settings",
            side_effect=lambda *args: dict(n_ctx=[self.s.expected_context]*2, n_batch=[512]*2, n_ubatch=[512]*2,
                                           prompt_tokens=self.replies[len(self.sent)]["prompt_eval_count"])))

    def test_96_calls_exhaustion_review_and_one_countdown(self):
        for i, c in enumerate(self.cases, 1):
            opts = c["request"]["options"]
            cap, ctx = opts["num_predict"], opts["num_ctx"]
            if c["task"] == "timeout" and cap < {32768: 4096, 65536: 8192, 131072: 12288}[ctx]:
                self.replies[i].update(answer="", done_reason="length", eval_count=cap)
        shutdown = Mock()
        out = io.StringIO()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)), redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 2)
        shutdown.assert_called_once_with()
        self.assertEqual(self.bodies, [c["request"] for c in self.cases])
        data = self.summary()
        self.assertEqual(data["status"], "completed")
        self.assertTrue(data["hardware"] and data["comparison_verified"])
        self.assertEqual(data["release"], "verified")
        self.assertFalse(data["passed"])
        self.assertEqual(data["result"]["verified"], 96)
        self.assertEqual(data["result"]["smallest_common_output"], 12288)
        windows = data["result"]["by_context"]
        self.assertEqual([windows[str(ctx)]["smallest_passing_output"] for ctx in phase.CONTEXTS],
                         [4096, 8192, 12288])
        self.assertEqual(windows["131072"]["by_output"]["8192"]["delta_vs_control_seconds"]["n"], 7)
        self.assertIn("96/96 calls verified  |  93/96 correct", out.getvalue())
        self.assertIn("Across all windows  12,288 tokens", out.getvalue())
        self.assertIn("128K   8,192", out.getvalue())
        self.assertEqual(main(["review", phase.ID]), 0)
        # Replacing a valid allowance in every result file must still fail against the plan.
        path = self.s.store.path
        row = data["cases"][0]
        row["output_allowance"] = 8192
        (path/"result.json").write_text(json.dumps(data))
        for suffix in ("_result.json", "_response.json"):
            file = path / (row["label"] + suffix)
            file.write_text(json.dumps(dict(json.loads(file.read_text()), output_allowance=8192)))
        self.assertEqual(main(["review", phase.ID]), 2)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=phase.ID)

    def test_prompt_drift_across_contexts(self):
        self.replies[2]["prompt_eval_count"] += 1
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["result"]["verified"], 1)
        self.assertIsNone(self.summary()["result"]["smallest_common_output"])
        self.assertEqual(main(["review", phase.ID]), 2)

    def test_batch_drift_on_output_limit(self):
        self.replies[1].update(answer="", done_reason="length", eval_count=4096)
        self.settings.side_effect = lambda *a: dict(n_ctx=[32768]*2, n_batch=[512]*2, n_ubatch=[1024]*2, prompt_tokens=635)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_loss_of_headroom(self):
        self.minimum_at(3, 3 * desktop.GIB)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(self.summary()["result"]["verified"], 2)
        self.assertEqual(self.summary()["release"], "verified")

    def test_paging_stop(self):
        def page(obs):
            if self.sent:
                obs["ollama_cgroup"]["pswpin"] = 1
        self.alter = page
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_refusal_precedes_shutdown(self):
        self.prior.side_effect = RuntimeError("Missing harder repair evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 2)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()
        self.assertFalse(self.sent)
