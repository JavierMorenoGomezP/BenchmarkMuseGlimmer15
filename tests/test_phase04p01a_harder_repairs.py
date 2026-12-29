"""Offline solutions, counterexamples and end-to-end cold queue simulation for 07a."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from glimmerbench import desktop, first_run as live, harder_repairs as repairs, queue
from glimmerbench import phase04p01a_harder_repairs as phase
from glimmerbench.__main__ import main
from glimmerbench.reporting import programming_report
from test_phase03p02_occupancy import LookupFixture


WAYS = "k+j if x==y and n==m else k if take else j"
SOLUTIONS = {
    "timeout": (dict(seconds_ms="-2 if sec==-2 else 2500 if sec==-1 else sec*1000",
                     millis="2500 if ms==-1 else ms",
                     status="409 if expected!=-1 and expected!=rev else 422 if max(seconds_ms,millis)>60000 "
                            "or min(seconds_ms,millis)>=0 and seconds_ms!=millis else 204 if "
                            "max(seconds_ms,millis)==-2 or max(seconds_ms,millis)==old else 200",
                     stored="old if status!=200 else max(seconds_ms,millis)",
                     revision="rev+(status==200)", legacy="(stored+999)//1000"),
                [[2500, 2500, 200, 2500, 9, 3], [3000, 3001, 409, 2701, 8, 3]]),
    "paging": (dict(first="max(0,min(total,(page-1)*size if offset==-999 else offset if offset>=0 else total+offset))",
                    last="-1 if first==total else min(total,first+min(50,size if limit==-1 else limit))-1",
                    token="last+1 if 0<=last<total-1 else -1",
                    legacy_page="token//size+1 if token>=0 and token%size==0 else 0"),
               [[60, 102, -1, 0], [55, 62, 63, 10]]),
    "replica": (dict(accept="incoming>epoch or incoming==epoch and (0<(seq-tick)%16<8 or seq==tick and "
                            "(deleted>dead or deleted==dead and source<writer))",
                     stamp="incoming*16+seq if accept else epoch*16+tick",
                     tombstone="deleted if accept else dead", owner="source if accept else writer"),
                [[True, 80, False, 6], [True, 83, True, 9]]),
    "watermark": (dict(mark="pending if seq+1==pending and (snapshot or seq==base+1) else "
                            "seq if seq>base and (snapshot or seq==base+1) else base",
                       buffered="min(pending,seq) if pending>mark and seq>mark else "
                                "max(pending,seq) if max(pending,seq)>mark else -1",
                       overflow="pending>mark and seq>mark and pending!=seq",
                       request="mark+1 if buffered!=-1 else -1"),
                  [[14, -1, False, -1], [9, 12, True, 10]]),
    "lease": (dict(status="409 if expected!=version else 422 if want and ttl==0 else 429 if want+other>cap else 200",
                   amount="want if status==200 else held if expiry>now else 0",
                   until="0 if amount==0 else now+ttl if status==200 else expiry",
                   revision="version+(amount!=(held if expiry>now else 0) or until!=(expiry if expiry>now and held else 0))",
                   free="cap-other-amount"), [[200, 5, 12, 5, 0], [409, 0, 0, 4, 5]]),
    "transfer": (dict(status="208 if key==last and units==prev else 409 if key==last else 412 if key<last or "
                             "expected!=rev else 429 if units>a or b+units>limit else 200",
                      source="a-units if status==200 else a", destination="b+units if status==200 else b",
                      revision="rev+(status==200)", saved="key if status==200 else last"),
                 [[208, 1, 5, 6, 9], [200, 3, 5, 7, 10]]),
    "itinerary": (dict(change="prev>=0 and prev!=kind", spend="units+change",
                       allow="end+change<=start and spend<=left", value="tail+reward-2*change",
                       take="x>y or x==y and n<m", ways=WAYS), [[10, 2, 2], [6, 2, 2]]),
    "packing": (dict(allow="total<=cap and (not use or unused and size>=2)", remaining="unused and not use",
                     penalty="0 if final else (cap-total)*(cap-total)", value="tail+peak+penalty+(0 if use else 4)",
                     take="x<y or x==y and n<m", ways=WAYS), [[8, 2, 2], [17, 3, 2]]),
}


def answer(task, **changes):
    edits, regression = SOLUTIONS[task]
    return json.dumps(dict(edits={**edits, **changes}, regression=regression))


class HarderRepairs(unittest.TestCase):
    def test_solutions_and_mutations(self):
        for task, (holes, _) in SOLUTIONS.items():
            with self.subTest(task=task):
                good = repairs.score(task, answer(task), False, False)
                self.assertEqual(good["outcome"], "pass", good)
                for hole in holes:
                    expression = "False" if repairs.REPAIRS[task].holes[hole] is bool else "0"
                    bad = repairs.score(task, answer(task, **{hole: expression}), False, False)
                    self.assertEqual(bad["outcome"], "wrong_edit", hole)
                    self.assertIn("inputs", bad["counterexamples"]["edit"])

    def test_tie_breaks_and_counting(self):
        for task, op in (("packing", "<"), ("itinerary", ">")):
            for mutation in (dict(take="x"+op+"y"), dict(take="x"+op+"=y"), dict(ways="k if take else j")):
                with self.subTest(task=task, mutation=mutation):
                    bad = repairs.score(task, answer(task, **mutation), False, False)
                    self.assertEqual(bad["outcome"], "wrong_edit")

    def test_hidden_checks_and_restricted_syntax(self):
        bad = repairs.score("replica", answer("replica", stamp="80 if seq==0 else 83"), False, False)
        self.assertEqual(bad["outcome"], "wrong_edit")
        self.assertNotIn(bad["counterexamples"]["edit"]["inputs"], list(map(list, repairs.REPAIRS["replica"].examples)))
        wrong = answer("replica").replace("true", "1")
        self.assertEqual(repairs.score("replica", wrong, False, False)["outcome"], "wrong_regression")
        for expression in ("True if True else open('x')", "stamp>0", "source.__class__", "accept", "1"*257):
            self.assertEqual(repairs.score("replica", answer("replica", accept=expression),
                                           False, False)["outcome"], "invalid_format")
        for submission in (None, "[]", "NaN", '{"edits":{},"edits":{}}', "["*1500, answer("lease")+" "*2048):
            self.assertEqual(repairs.score("lease", submission, False, False)["outcome"], "invalid_format")
        self.assertEqual(repairs.score("packing", answer("packing", value="1//0"), False, False)["outcome"], "wrong_edit")
        self.assertEqual(repairs.score("packing", answer("packing"), True, False)["outcome"], "tool_call")

    def test_balanced_offline_preview(self):
        for flags in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(phase, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", phase.ID, *flags]), 0)
            p = json.loads(out.getvalue())
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(flags))
            self.assertEqual([p[k] for k in ("max_requests", "queue_seconds", "chat_seconds", "retries",
                                             "release_seconds", "reserve_tokens", "max_evaluated_input")],
                             [32, 9000, 300, 0, 45, 512, 15872])
            self.assertEqual(p["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
            self.assertEqual(len({c["label"] for c in p["cases"]}), 32)
            self.assertEqual(len({c["prompt_sha256"] for c in p["cases"]}), 8)
            self.assertEqual(len(p["families"]), 4)
            for family, (a, b) in p["families"].items():
                orders = [[c["effort"] for c in p["cases"] if c["task"] == task] for task in (a, b)]
                self.assertEqual(orders[0], orders[1][::-1])
                self.assertCountEqual(orders[0], phase.EFFORTS)
                for c in (c for c in p["cases"] if c["family"] == family):
                    self.assertEqual(c["request"]["messages"], [dict(role="user", content=repairs.prompt(c["task"]))])
                    self.assertEqual(c["request"]["options"], dict(num_ctx=32768, num_predict=16384, num_batch=512,
                                                                  seed=7900, temperature=0))
                    self.assertEqual(c["request"]["think"], c["effort"])
                    self.assertEqual(c["request"]["keep_alive"], "5s")

    def test_prerequisite_rejects_missing_or_changed_history(self):
        with TemporaryDirectory() as d, patch.object(phase.effort, "prerequisite"):
            path = Path(d) / phase.effort.ID / phase.PREVIOUS
            with self.assertRaisesRegex(RuntimeError, phase.PREVIOUS):
                phase.prerequisite(Path(d))
            path.mkdir(parents=True)
            (path / "result.json").write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "changed"):
                phase.prerequisite(Path(d))


class HarderQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.cases = phase.plan()["cases"]
        self.replies = {i: dict(answer=answer(c["task"])) for i, c in enumerate(self.cases, 1)}
        self.prior = self.enterContext(patch.object(phase, "prerequisite", return_value=phase.PREVIOUS))
        self.settings = self.enterContext(patch.object(phase.matched, "runtime_settings",
            side_effect=lambda *args: dict(n_ctx=[32768]*2, n_batch=[512]*2, n_ubatch=[512]*2, prompt_tokens=320)))

    def test_complete_comparison_and_rescore(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID]), 0)
        self.assertIn("32/32 calls verified  |  32/32 correct", out.getvalue())
        self.assertIn("Passed every task  low, medium, high, xhigh", out.getvalue())
        self.assertIn(str(self.s.store.path / "result.json"), out.getvalue())
        self.assertNotIn('"by_effort"', out.getvalue())
        self.assertEqual(self.bodies, [c["request"] for c in self.cases])
        self.assertEqual(self.s.ctx.Process.call_args.kwargs["kwargs"], {"socket_timeout": 300})
        data = self.summary()
        self.assertEqual(data["result"]["perfect_efforts"], list(phase.EFFORTS))
        self.assertEqual(data["result"]["verified"], 32)
        self.assertEqual(main(["review", phase.ID]), 0)
        path = self.s.store.path
        row = data["cases"][0]
        row["submission"] = answer(row["task"], stored="0")
        label = row["label"]
        (path / "result.json").write_text(json.dumps(data))
        (path / (label+"_result.json")).write_text(json.dumps(row))
        response = path / (label+"_response.json")
        response.write_text(json.dumps({**json.loads(response.read_text()), "submission": row["submission"]}))
        self.assertEqual(main(["review", phase.ID]), 2)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=phase.ID)

    def test_adjacent_gains_misses_and_limits(self):
        for i, case in enumerate(self.cases, 1):
            task, level = case["task"], case["effort"]
            if case["family"] == "optimization" and level == "high":
                self.replies[i]["answer"] = answer(task, ways="1")
            if task == "lease" and level == "xhigh":
                self.replies[i].update(answer="", done_reason="length", eval_count=16384)
            if task == "paging" and level == "low":
                self.replies[i]["answer"] = answer(task, token="-1")
            if task == "replica" and level == "medium":
                self.replies[i]["answer"] = answer(task).replace("true", "false")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 2)
        shutdown.assert_called_once_with()
        data = self.summary()
        self.assertTrue(data["hardware"] and data["comparison_verified"])
        self.assertEqual(data["release"], "verified")
        self.assertEqual(data["status"], "completed")
        self.assertFalse(data["answer"])
        self.assertEqual(len(self.sent), 32)
        self.assertEqual(data["result"]["by_effort"]["xhigh"]["outcomes"]["length"], 1)
        pairs = data["result"]["adjacent"]
        self.assertEqual(pairs["low_to_medium"]["mixed"], ["api_migration"])
        self.assertEqual(pairs["low_to_medium"]["prediction_miss"], ["event_order"])
        self.assertEqual(pairs["medium_to_high"]["regressions"], ["optimization"])
        self.assertEqual(pairs["high_to_xhigh"]["gains"], ["optimization"])
        self.assertEqual(pairs["high_to_xhigh"]["limited"], ["reservations"])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["review", phase.ID]), 0)
        report = out.getvalue().split("phase04p01a_harder_repairs  |  COMPLETED")[-1]
        self.assertIn("32/32 calls verified  |  27/32 correct", report)
        self.assertIn("Hardware OK  |  Release verified", report)
        self.assertIn("output limit 1", report)
        self.assertIn("prediction 1", report)
        self.assertIn("edit 2", report)
        self.assertNotIn('"by_task"', report)

    def test_output_budget_report(self):
        plan = phase.plan()
        plan["cases"] = plan["cases"][:2]
        rows = []
        for spec, cap in zip(plan["cases"], (8192, 4096)):
            spec["effort"] = "high"
            spec["request"]["options"]["num_predict"] = cap
            rows.append(dict(comparison_verified=True, answer=True, requested_context=32768, output_allowance=cap,
                             quality=dict(outcome="pass"), request_seconds=12.34,
                             metrics=dict(generation_reported_tps=91.23), min_free_vram_bytes=5*desktop.GIB))
        data = dict(status="completed", cases=rows, comparison_verified=True, result={},
                    hardware=True, release="verified")
        report = programming_report(plan, data, self.runs)
        self.assertIn("Output", report)
        self.assertLess(report.index("4,096"), report.index("8,192"))
        self.assertEqual(report.count("1/1"), 2)

    def test_input_drift_stops(self):
        self.replies[2].update(prompt_eval_count=321)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID]), 2)
        self.assertIn("1/32 calls verified  |  1/1 correct", out.getvalue())
        self.assertIn("unmatched evaluated input", out.getvalue())
        self.assertNotIn("Passed every task", out.getvalue())
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["result"]["verified"], 1)

    def test_premature_length_stops(self):
        self.replies[1].update(done_reason="length", eval_count=8192)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_headroom_stop(self):
        self.minimum_at(1, 3 * desktop.GIB)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(self.summary()["release"], "verified")

    def test_deadline_is_a_stop(self):
        self.replies[1] = TimeoutError("Request deadline")
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)

    def test_release_required_even_after_exhaustion(self):
        def persist(obs):
            if self.sent and self.now >= self.expiry:
                obs.update(worker_count=1, worker_identity=("73", "1000"))
        self.alter = persist
        self.replies[1].update(answer="", done_reason="length", eval_count=16384)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID]), 2)
        self.assertIn("Release unverified", out.getvalue())
        self.assertIn("0/32 calls verified  |  No scored answers", out.getvalue())
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertEqual(len(self.sent), 1)

    def test_refusal_precedes_shutdown_and_dispatch(self):
        self.prior.side_effect = RuntimeError("Missing programming evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 2)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()
        self.assertFalse(self.sent)
