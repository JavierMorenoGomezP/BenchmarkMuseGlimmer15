"""Offline qualification for the 16K/32K cold input and effort series."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import re
import unittest
from unittest.mock import Mock, patch

from glimmerbench import desktop, first_run as live, phase03p01_allocation as allocation, queue
from glimmerbench import phase03p02_occupancy as occupancy
from glimmerbench.__main__ import main
from test_phase02p01_reuse import QueueFixture, stream


class Plan(unittest.TestCase):
    def test_preview_offline_and_bounded(self):
        out = io.StringIO()
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                patch.object(occupancy, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
            self.assertEqual(main(["preview", occupancy.ID, "--sleep"]), 0)
        plan = json.loads(out.getvalue())
        self.assertIn("120 seconds", plan["shutdown"])
        self.assertFalse(plan["live_enabled"])
        self.assertEqual([plan[k] for k in ("max_requests", "retries", "chat_seconds", "queue_seconds",
                                            "release_seconds")], [36, 0, 180, 5400, 45])
        self.assertEqual(plan["limits"]["step_minimum_free_vram_bytes_exclusive"], 3 * desktop.GIB)
        self.assertEqual(plan["limits"]["warning_critical_free_gib"]["vram"], [3, 2])
        self.assertEqual(len({c["label"] for c in plan["cases"]}), 36)
        self.assertIn("abbreviated", out.getvalue())

    def test_lookup_answers_positions_and_matched_prompts(self):
        cases = occupancy.plan()["cases"]
        self.assertEqual([c["part"] for c in cases],
                         [occupancy.ID]*15 + [occupancy.REPEAT]*3 + [occupancy.EXTENSION]*18)
        groups = {}
        for case in cases:
            if case["part"] == occupancy.REPEAT:
                self.assertEqual(len(case["repeat_candidates"]), 3)
                continue
            body = case["request"]
            context = body["options"]["num_ctx"]
            target = case["target_input"]
            prompt = body["messages"][0]["content"]
            self.assertEqual(hashlib.sha256(prompt.encode()).hexdigest(), case["prompt_sha256"])
            pairs = re.findall(r"^(\d{6}): (\d{6}),$", prompt, re.M)
            self.assertEqual(len(dict(pairs)), len(pairs))
            index = {"start": 0, "middle": len(pairs)//2, "end": -1}[case["position"]]
            key, answer = pairs[index]
            self.assertTrue(prompt.endswith(f"print(values[{key}])"))
            self.assertEqual(answer, case["expected_visible"])
            base = live.first.plan()["request"]
            base["messages"][0]["content"] = prompt
            base["options"].update(num_ctx=context, num_predict=2048)
            base["think"] = case["effort"]
            self.assertEqual(body, base)
            groups.setdefault((target, case["position"]), []).append((context, body["think"], prompt))
        self.assertEqual(len(groups), 12)
        for (target, position), group in groups.items():
            contexts = [16384, 32768] if target < 20480 else [32768]
            efforts = ["low"]
            if position == "middle" and target in (2048, 10240):
                efforts = ["low", "medium", "high", "xhigh"]
                if target == 10240:
                    efforts.reverse()
            self.assertEqual([(c,e) for c,e,_ in group], [(c,e) for c in contexts for e in efforts])
            self.assertEqual(len({text for _,_,text in group}), 1)

    def test_token_count_bounds_and_reserve(self):
        for count in (None, True, 2048.0, 2007, 2089, 0):
            self.assertFalse(occupancy.input_verified(count, 2048, 16384))
        for count in (2008, 2048, 2088):
            self.assertTrue(occupancy.input_verified(count, 2048, 16384))
        self.assertFalse(occupancy.input_verified(14000, 14000, 16384))
        with self.assertRaises(ValueError):
            occupancy.make_case(16384, 14000, "middle", "low")

    def test_scoring_does_not_expand_prior_budgets(self):
        def read(**kwargs):
            return live.read_answer(stream("51", **kwargs), 0, "51", max_input=20889, max_output=2048)
        self.assertTrue(read(prompt_eval_count=20889, eval_count=2047)["answer"])
        self.assertFalse(read(prompt_eval_count=20890)["answer"])
        self.assertFalse(read(eval_count=2048)["answer"])
        self.assertFalse(read(done_reason="length")["answer"])
        self.assertFalse(live.read_answer(stream("12", prompt_eval_count=2048), 0)["answer"])
        with self.assertRaisesRegex(ValueError, "Invalid stream"):
            read(truncated=True)


class OccupancyQueue(QueueFixture):
    def setUp(self):
        super().setUp()
        for phase, predecessor in ((allocation, live.reuse), (occupancy, allocation)):
            root = self.runs / predecessor.ID / phase.PASS
            root.mkdir(parents=True)
            self.previous = root / "result.json"
            self.previous.write_bytes(b"fixture")
            self.enterContext(patch.object(phase, "FINGERPRINTS",
                                           {"result.json": hashlib.sha256(b"fixture").hexdigest()}))
        self.replies = {}
        self.bodies = []

    def pipe(self, duplex=True):
        if not duplex:
            return super().pipe(False)
        channel = Mock()

        def dispatch(command):
            self.assertEqual(command, "start")
            record = self.s.active_case
            path = self.s.store.path / (record["label"] + "_dispatch.json")
            dispatch = json.loads(path.read_text())
            self.assertEqual(dispatch["repeat_of"], record["repeat_of"])
            body = self.s.ctx.Process.call_args.kwargs["args"][2]
            self.assertEqual(body["keep_alive"], "5s")
            self.bodies.append(body)
            self.sent.append(self.now)
            self.expiry = self.now + 5

        def receive():
            if not channel.send.called:
                return "port", 12345
            _, _, body, expected, limit = self.s.ctx.Process.call_args.kwargs["args"]
            reply = self.replies.get(len(self.sent), {})
            if isinstance(reply, BaseException):
                raise reply
            metrics = {"prompt_eval_count": self.s.active_case["target_input"], "eval_count": 700, **reply}
            response = stream(metrics.pop("answer", expected), **metrics)
            return "result", live.read_answer(response, self.sent[-1], expected, max_input=limit,
                                              max_output=body["options"]["num_predict"])
        channel.send.side_effect = dispatch
        channel.recv.side_effect = receive
        return channel, Mock()

    def minimum_at(self, number, free):
        def alter(obs):
            if len(self.sent) == number and self.now == self.sent[-1] + 1:
                gpu = obs["host"]["dedicated"]
                gpu["used"] = gpu["total"] - free
        self.alter = alter

    def test_full_queue_repeat_selection_and_one_countdown(self):
        self.minimum_at(15, 3 * desktop.GIB + 1)
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", occupancy.ID, "--sleep"]), 0)
        shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent), 36)
        self.assertTrue(all(b-a >= 18 for a,b in zip(self.sent, self.sent[1:])))
        result = self.summary()
        self.assertTrue(result["passed"] and result["input_verified"] and result["headroom"])
        self.assertEqual(result["result"]["verified_low_input_targets"],
                         {"16384": [2048, 6144, 10240], "32768": [2048, 6144, 10240, 20480]})
        self.assertEqual(len(result["matched_efforts"]), 16)
        self.assertIsNotNone(result["result"]["repeat_free_gib_range"])
        self.assertEqual(self.bodies[15:18], [self.bodies[14]]*3)
        for case in result["cases"][15:18]:
            self.assertEqual(case["repeat_of"], result["cases"][14]["label"])
        for case in result["cases"]:
            self.assertEqual(case["observed_context"], case["requested_context"])
            self.assertEqual(case["release"], "verified")
            self.assertEqual(json.loads((self.s.store.path / (case["label"] + "_result.json")).read_text()), case)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["review", occupancy.ID]), 0)
        self.assertIn("xhigh  4/4 pairs", out.getvalue())
        self.assertIn("ctx32768_in20480_end_low", out.getvalue())
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=occupancy.ID)

    def test_review_refuses_missing_or_inconsistent_evidence(self):
        self.assertEqual(main(["review", occupancy.ID]), 2)
        self.replies[1] = dict(answer="0")
        self.assertEqual(main(["run", occupancy.ID]), 2)
        self.assertEqual(main(["review", occupancy.ID]), 2)
        file = next(self.s.store.path.glob("*_result.json"))
        file.write_text("{}")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["review", occupancy.ID]), 2)
        self.assertIn("disagrees", out.getvalue())
        (self.s.store.path / "result.json").unlink()
        self.assertEqual(main(["review", occupancy.ID]), 2)

    def test_exact_three_gib_stops_after_release(self):
        self.minimum_at(1, 3 * desktop.GIB)
        with self.assertRaisesRegex(RuntimeError, "3 GiB"):
            live.run(part=occupancy.ID)
        case, = self.summary()["cases"]
        self.assertTrue(case["hardware"] and case["answer"])
        self.assertFalse(case["headroom"] or case["passed"])
        self.assertEqual(case["release"], "verified")

    def test_two_gib_aborts_before_answer(self):
        self.minimum_at(1, 2 * desktop.GIB)
        with self.assertRaisesRegex(RuntimeError, "Critical memory"):
            live.run(part=occupancy.ID)
        case, = self.summary()["cases"]
        self.assertIsNone(case["answer"])
        self.assertFalse(case["hardware"] or case["headroom"])

    def test_timed_out_stream_cancels_and_checks_release(self):
        def stall(obs):
            if self.sent and self.s.channel:
                self.expiry = self.now + 5
                self.s.channel.poll.return_value = False
        self.alter = stall
        with self.assertRaisesRegex(TimeoutError, "Deadline"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertIsNone(self.s.worker)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertFalse(self.summary()["passed"])

    def test_false_size_stops_despite_exact_integer(self):
        self.replies[1] = dict(prompt_eval_count=185)
        with self.assertRaisesRegex(RuntimeError, "prompt size"):
            live.run(part=occupancy.ID)
        case, = self.summary()["cases"]
        self.assertTrue(case["answer"] and case["hardware"])
        self.assertFalse(case["input_verified"] or case["passed"])
        self.assertEqual(case["release"], "verified")

    def test_bad_effort_answer_excludes_group(self):
        self.replies[4] = dict(answer="0")
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=occupancy.ID)
        result = self.summary()
        self.assertEqual(result["matched_efforts"], [])
        self.assertEqual(result["result"]["exact_answers"], 3)
        self.assertEqual(len(self.sent), 4)
        self.assertTrue(result["cases"][-1]["hardware"])
        self.assertFalse(result["cases"][-1]["answer"])

    def test_interrupted_repeat_blocks_32k(self):
        self.replies[17] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID)
        result = self.summary()
        self.assertEqual(len(self.sent), 17)
        self.assertEqual(result["release"], "verified")
        self.assertIsNone(result["result"]["repeat_free_gib_range"])
        self.assertTrue(all(c["requested_context"] == 16384 for c in result["cases"]))

    def test_32k_must_be_observed(self):
        def wrong(obs):
            if len(self.sent) == 19 and obs["resident"]:
                obs["resident"][0]["context_length"] = 16384
        self.alter = wrong
        with self.assertRaisesRegex(RuntimeError, "identity or context"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 19)
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertFalse(self.summary()["cases"][-1]["hardware"])

    def test_paging_during_cooling_stops_before_next_call(self):
        def paging(obs):
            if self.sent and self.now >= self.sent[0] + 10:
                obs["ollama_cgroup"]["pswpin"] = 1
        self.alter = paging
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["paging_delta_at_stop"]["ollama_pages"]["pswpin"], 1)

    def test_no_dispatch_without_full_call_and_recovery_budget(self):
        def shorten(obs):
            if self.sent:
                self.s.deadline = self.now + 229
        self.alter = shorten
        with self.assertRaisesRegex(TimeoutError, "Insufficient queue budget"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["passed"])

    def test_tampered_allocation_refused_before_admission(self):
        self.previous.write_bytes(b"changed")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", occupancy.ID, "--sleep"]), 2)
        shutdown.assert_not_called()
        self.inventory.assert_not_called()
        self.assertFalse((self.runs / occupancy.ID).exists())
        self.assertEqual(self.sent, [])
