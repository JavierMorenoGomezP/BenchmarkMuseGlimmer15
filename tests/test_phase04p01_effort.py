"""Offline behavior checks for programming quality, repeatability and stop handling."""
from contextlib import redirect_stdout
import io
import json
import unittest
from unittest.mock import Mock, patch

from glimmerbench import first_run as live, programming, queue, desktop
from glimmerbench import phase04p01_effort as effort
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture


# Independent valid submissions. No answer key appears in an inference request.
SOLUTIONS = {
    "cursor": ({"after": "score < last_score or score == last_score and uid > last_uid",
                "more": "limit < fetched"}, [True, True, False, False]),
    "tiles": ({"first": "start // size", "count": "0 if end <= start else (end-1)//size-start//size+1"},
              [-1, 2, 0, 3]),
    "patch": ({"value": "old if current != expected or not present else 10 if new == -1 else new",
               "version": "current + (current == expected and present and (10 if new == -1 else new) != old)"},
              [0, 7, 4, 8]),
    "stripe": ({"lane": "i%(n-1)+(i%(n-1)>=i//(n-1)%n) if i//(n-1)%2==0 else "
                        "n-1-i%(n-1)-(n-1-i%(n-1)<=i//(n-1)%n)",
                "index": "row*(n-1)+(n-1-lane_id-(lane_id<row%n) if row%2 else lane_id-(lane_id>row%n))"},
               [2, 1, 10, 8]),
    "sequence": ({"advance": "0 < (new-old)%mod < mod//2",
                  "missing": "0 if old==new else (new-old)%mod-1 if (new-old)%mod < mod//2 else -1"},
                 [True, 1, -1, 0]),
    "bucket": ({"balance": "min(cap,tokens+elapsed//period) - (cost if min(cap,tokens+elapsed//period)>=cost else 0)",
                "wait": "-1 if cost>cap else max(0,(cost-tokens)*period-elapsed)"}, [3, 1, 2, -1]),
}


def answer(task, **changes):
    edits, regression = SOLUTIONS[task]
    return json.dumps(dict(edits={**edits, **changes}, regression=regression))


class Repairs(unittest.TestCase):
    def test_solutions_and_single_hole_mutations(self):
        for task, (holes, _) in SOLUTIONS.items():
            with self.subTest(task=task):
                good = programming.score(task, answer(task), False, False)
                self.assertEqual(good["outcome"], "pass")
                for name in holes:
                    bad = programming.score(task, answer(task, **{name: "0"}), False, False)
                    self.assertEqual(bad["outcome"], "wrong_edit")
                    self.assertLess(bad["checks"][name][0], bad["checks"][name][1])
                    self.assertIn("inputs", bad["counterexamples"][name])

    def test_not_just_string_matching_and_mandatory_regression(self):
        alternate = answer("cursor", more="fetched != min(fetched, limit)")
        self.assertEqual(programming.score("cursor", alternate, False, False)["outcome"], "pass")
        bad = alternate.replace("true", "1")
        self.assertEqual(programming.score("cursor", bad, False, False)["outcome"], "wrong_regression")
        self.assertEqual(programming.score("cursor", answer("cursor", more="fetched>=limit"),
                                           False, False)["outcome"], "wrong_edit")
        self.assertEqual(programming.score("cursor", alternate, True, False)["outcome"], "tool_call")
        self.assertEqual(programming.score("cursor", alternate, False, True)["outcome"], "length")

    def test_untrusted_or_malformed_edits(self):
        for source in ("open('file')", "1 if True else f()", "x.attr", "2**8", "lambda: 7",
                       "bad_name", "1"*257, "[1]*2", "1; pass", "max(1)", "1+"*80+"1"):
            with self.subTest(source=source):
                self.assertEqual(programming.score("cursor", answer("cursor", more=source), False, False)["outcome"],
                                 "invalid_format")
        for text in (None, "[]", '{"edits":{},"edits":{}}', "extra" + answer("cursor"), "["*1500):
            self.assertEqual(programming.score("cursor", text, False, False)["outcome"], "invalid_format")
        for source in ("1//0", "99999999*99999999"):
            self.assertEqual(programming.score("cursor", answer("cursor", more=source), False, False)["outcome"],
                             "wrong_edit")

    def test_offline_order_budget_and_preview(self):
        for flags in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(effort, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", effort.ID, *flags]), 0)
            p = json.loads(out.getvalue())
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(flags))
            self.assertEqual([p[k] for k in ("max_requests", "queue_seconds", "chat_seconds", "retries",
                                             "release_seconds", "reserve_tokens")], [48, 7200, 180, 0, 45, 512])
            self.assertEqual(p["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
            self.assertEqual(len({c["label"] for c in p["cases"]}), 48)
            self.assertEqual([c["request"] for c in p["cases"][:24]],
                             [c["request"] for c in p["cases"][24:][::-1]])
            for task in SOLUTIONS:
                cases = [c for c in p["cases"] if c["task"] == task]
                self.assertEqual(len(cases), 8)
                self.assertEqual({c["request"]["think"] for c in cases}, set(effort.EFFORTS))
                for c in cases:
                    body = c["request"]
                    self.assertEqual(body["messages"], [dict(role="user", content=programming.prompt(task))])
                    self.assertEqual(body["options"], dict(num_ctx=16384, num_predict=8192, num_batch=512,
                                                           seed=7900, temperature=0))
                    self.assertEqual(body, {**cases[0]["request"], "think": c["effort"]})
                    self.assertEqual(body["keep_alive"], "5s")
                    self.assertFalse(body["truncate"])

    def test_correct_repairs_with_wrong_regression_answers_are_not_edit_gains(self):
        rows = [dict(task="cursor", round=r, effort=e, comparison_verified=True, request_seconds=1,
                     quality=dict(outcome="pass" if e == "high" else "wrong_regression"))
                for e in ("medium", "high") for r in (1, 2)]
        result = effort.summary(rows)
        pair = result["adjacent"]["medium_to_high"]
        self.assertEqual(pair["regression_answer_difference"], ["cursor"])
        self.assertEqual(pair["gains"], [])
        self.assertFalse(result["perfect_efforts"])
        self.assertEqual(len(pair["missing"]), 5)


class EffortQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.cases = effort.plan()["cases"]
        self.replies = {i: dict(answer=answer(c["task"])) for i, c in enumerate(self.cases, 1)}
        self.prior = self.enterContext(patch.object(effort, "prerequisite", return_value=effort.PASS))
        self.settings = self.enterContext(patch.object(effort.matched, "runtime_settings",
            side_effect=lambda *args: dict(n_ctx=[16384]*2, n_batch=[512]*2, n_ubatch=[512]*2, prompt_tokens=320)))

    def test_complete_comparison_and_rescore(self):
        self.assertEqual(main(["run", effort.ID]), 0)
        self.assertEqual(self.bodies, [c["request"] for c in self.cases])
        data = self.summary()
        self.assertEqual(data["result"]["perfect_efforts"], list(effort.EFFORTS))
        self.assertEqual(data["result"]["verified"], 48)
        self.assertEqual(main(["review", effort.ID]), 0)
        path = self.s.store.path
        row = data["cases"][0]
        row["submission"] = answer(row["task"], more="False")
        label = row["label"]
        (path / "result.json").write_text(json.dumps(data))
        (path / (label+"_result.json")).write_text(json.dumps(row))
        response = path / (label+"_response.json")
        response.write_text(json.dumps({**json.loads(response.read_text()), "submission": row["submission"]}))
        self.assertEqual(main(["review", effort.ID]), 2)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=effort.ID)

    def test_gains_regressions_unstable_and_exhaustion_continue_once(self):
        for i, case in enumerate(self.cases, 1):
            task, level = case["task"], case["effort"]
            if (task, level) in (("cursor", "low"), ("bucket", "high"), ("sequence", "medium")):
                self.replies[i]["answer"] = answer(task, **{next(iter(SOLUTIONS[task][0])): "0"})
            if task == "patch" and level == "xhigh":
                self.replies[i].update(answer="", done_reason="length", eval_count=8192)
            if task == "tiles" and level == "medium" and case["round"] == 2:
                self.replies[i]["answer"] = answer(task, count="0")
            if task == "stripe" and level == "high":
                self.replies[i]["answer"] = "bad json"
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", effort.ID, "--sleep"]), 2)
        shutdown.assert_called_once_with()
        data = self.summary()
        self.assertTrue(data["hardware"] and data["comparison_verified"])
        self.assertEqual(data["release"], "verified")
        self.assertEqual(data["status"], "completed")
        self.assertFalse(data["answer"])
        self.assertEqual(len(self.sent), 48)
        self.assertEqual(self.settings.call_count, 48)
        levels = data["result"]["by_effort"]
        self.assertEqual(levels["xhigh"]["outcomes"]["length"], 2)
        pairs = data["result"]["adjacent"]
        self.assertEqual(pairs["low_to_medium"]["gains"], ["cursor"])
        self.assertEqual(pairs["low_to_medium"]["mixed"], ["tiles"])
        self.assertEqual(pairs["medium_to_high"]["gains"], ["sequence"])
        self.assertEqual(pairs["medium_to_high"]["regressions"], ["bucket"])
        self.assertEqual(pairs["high_to_xhigh"]["gains"], ["bucket"])
        self.assertEqual(pairs["high_to_xhigh"]["limited"], ["patch", "stripe"])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["review", effort.ID]), 0)
        self.assertIn("counterexamples", out.getvalue())

    def test_unmatched_input_stops_with_release(self):
        self.replies[2]["prompt_eval_count"] = 321
        with self.assertRaisesRegex(RuntimeError, "unmatched evaluated input"):
            live.run(part=effort.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(self.summary()["result"]["verified"], 1)
        self.assertEqual(main(["review", effort.ID]), 2)

    def test_bad_batch_on_wrong_answer_stops(self):
        self.replies[1]["answer"] = "bad"
        self.settings.side_effect = lambda *a: dict(n_ctx=[16384]*2, n_batch=[1024]*2, n_ubatch=[512]*2, prompt_tokens=320)
        with self.assertRaisesRegex(RuntimeError, "Unmatched context"):
            live.run(part=effort.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_unexplained_short_length_stops(self):
        self.replies[1].update(done_reason="length", eval_count=200)
        with self.assertRaisesRegex(RuntimeError, "Unexpected programming completion"):
            live.run(part=effort.ID)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(len(self.sent), 1)

    def test_early_failure_and_paging(self):
        def page(obs):
            if self.sent:
                obs["ollama_cgroup"]["pswpin"] = 1
        self.alter = page
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=effort.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(main(["review", effort.ID]), 2)

    def test_deadline_does_not_count(self):
        self.replies[1] = TimeoutError("Request deadline")
        with self.assertRaisesRegex(TimeoutError, "Request deadline"):
            live.run(part=effort.ID)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(len(self.sent), 1)

    def test_interrupted_stream_never_becomes_a_quality_miss(self):
        self.replies[1] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=effort.ID)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(len(self.sent), 1)

    def test_length_does_not_mask_failed_release(self):
        def persist(obs):
            if self.sent and self.now >= self.expiry:
                obs.update(worker_count=1, worker_identity=("73", "1000"))
        self.alter = persist
        self.replies[1].update(answer="", done_reason="length", eval_count=8192)
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=effort.ID)
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.settings.assert_not_called()
        self.assertEqual(len(self.sent), 1)

    def test_vram_failure_stops_even_with_invalid_submission(self):
        self.minimum_at(1, 3 * desktop.GIB)
        self.replies[1]["answer"] = "{}"
        with self.assertRaisesRegex(RuntimeError, "Minimum free VRAM"):
            live.run(part=effort.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_prerequisite_failure_has_no_side_effects(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", effort.ID, "--sleep"]), 2)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()
        self.assertFalse(self.sent)


class Evidence(LookupFixture):
    def test_missing_and_modified_predecessor_refused(self):
        with patch.object(effort.matched, "prerequisite"):
            with self.assertRaisesRegex(RuntimeError, effort.PASS):
                effort.prerequisite(self.runs)
            path = self.runs / effort.matched.ID / effort.PASS
            path.mkdir(parents=True)
            for run in effort.matched.RESUME_IDS:
                (path.parent / run).mkdir()
            (path / "result.json").write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "changed matched-window"):
                effort.prerequisite(self.runs)
