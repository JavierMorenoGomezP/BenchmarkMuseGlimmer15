"""Offline checks for project repairs and their cold, paired comparisons."""
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
from itertools import permutations
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from glimmerbench import first_run as live, phase04p03_code_windows as phase, queue
from glimmerbench.__main__ import main
from test_phase02p01_reuse import stream
from test_phase03p02_occupancy import LookupFixture


# Independent expressions within the model's grammar and character bounds.
CHOICE = ("{v} if floor<={v}<ceiling and {v}!=block and (pinned==-1 or pinned=={v})"
          " and (not stable or {v}%2==0) else -1")
ROOM = "max(0,pool-used+own-(0 if priority else 3))"
SOLUTIONS = {
    "cancel": (
        "(3 if running else 4) if cancelled else 0 if running or now<due else 5 if attempt>=limit else 2 if retry else 1",
        "due if action==0 else now+min(30,3*(attempt+1)) if action==2 else -1",
        "attempt+1 if 1<=action<=2 else attempt", "action>=4"),
    "rollback": (
        "412 if revision!=expected else 409 if balance+delta<reserved-orphan else 503 if failed else 201",
        "balance+delta if code==201 else balance", "revision+1 if code==201 else revision",
        "reserved-orphan", "written and code!=201"),
    "resolve": (
        "max(" + CHOICE.format(v="old") + "," + CHOICE.format(v="new") + ")",
        "version>=0 and version!=old",
        "9 if version<0 else 0 if not change else 1 if version>old else 3"),
    "refresh": (
        "200 if generation==required and max(0,now-stamp)<ttl else 206 if generation==required and "
        "max(0,now-stamp)<ttl+7 else 503 if offline else 202 if busy else 102",
        "status==102 or (status==206 and not offline and not busy)",
        "stamp+ttl if status==200 else stamp+ttl+7 if status==206 else -1"),
    "events": (
        "4 if incoming<epoch else (1 if snapshot else 3) if incoming>epoch else "
        "0 if not 0<(seq-last)%32<16 else 1 if snapshot or (seq-last)%32==1 else 2",
        "seq if action==1 else last",
        "previous if action!=1 else clock if incoming>epoch else max(previous,clock)",
        "-1 if action==3 else (seq-last)%32-1 if action==2 else 0"),
    "capacity": (
        f"200 if demand*copies<={ROOM} else 206 if partial and copies<={ROOM} else 429",
        f"own if code==429 else min(demand,{ROOM}//copies)*copies",
        "used-own+granted", "max(0,own-granted)"),
}


def solution(task):
    project = phase.repairs.PROJECTS[task]
    return json.dumps(dict(edits=dict(zip(project.holes, SOLUTIONS[task])),
                           regression=[project.oracle(*args) for args in project.examples]))


class Projects(unittest.TestCase):
    def test_scoring_and_bad_predictions(self):
        for task in SOLUTIONS:
            with self.subTest(task=task):
                def score(text):
                    return phase.repairs.score(task, text, False, False)
                result = score(solution(task))
                self.assertEqual(result["outcome"], "pass", result)
                self.assertGreater(result["checks"][0], 500)
                data = json.loads(solution(task))
                data["regression"][0][0] += 1
                self.assertEqual(score(json.dumps(data))["outcome"], "wrong_regression")
                name = next(iter(data["edits"]))
                data["edits"][name] = "0"
                self.assertEqual(score(json.dumps(data))["outcome"], "wrong_edit")
                for bad in ("__import__('os')", "0 if True else open('x')", name, "9"*257):
                    data["edits"][name] = bad
                    self.assertEqual(score(json.dumps(data))["outcome"], "invalid_format")

    def test_offline_preview_and_matched_inputs(self):
        for flag in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(phase, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", phase.ID, *flag]), 0)
            plan = json.loads(out.getvalue())
            self.assertFalse(plan["live_enabled"])
            self.assertEqual("120 seconds" in plan["shutdown"], bool(flag))
            self.assertEqual([plan[k] for k in ("max_requests","queue_seconds","retries","release_seconds")],
                             [36,12600,0,45])
            self.assertEqual(plan["cooling_checks_seconds"], list(range(3,121,3)))
        cases = plan["cases"]
        self.assertEqual(len({c["label"] for c in cases}), 36)
        groups, prompts = {}, {}
        for case in cases:
            body = phase.request(case)
            ctx = body["options"]["num_ctx"]
            k = case["target_input"]//1024
            task = case["task"]
            groups.setdefault((k,task), []).append(ctx//1024)
            self.assertEqual(body["options"], dict(temperature=0, seed=7900, num_ctx=ctx,
                                                   num_predict=16384, num_batch=512, draft_num_predict=4))
            self.assertEqual((body["think"], body["keep_alive"], body["truncate"], body["shift"]),
                             ("high","5s",False,False))
            self.assertLessEqual(k*1024*1.02+16384+512, ctx)
            self.assertEqual(case["chat_seconds"], {12:420,40:480,88:600}[k])
            prompt = body["messages"][0]["content"]
            self.assertEqual(hashlib.sha256(prompt.encode()).hexdigest(), case["prompt_sha256"])
            self.assertEqual(prompts.setdefault((k,task),prompt), prompt)
            for name in ("decide.py", "apply.py", "policy.py", "contract.md"):
                self.assertEqual(prompt.count(f"# file: {task}/{name}"), 1)
        self.assertEqual(len(set(prompts.values())), 18)
        for k, windows in ((12,[32,64,128]),(40,[64,128]),(88,[128])):
            self.assertEqual(Counter(tuple(groups[k,t]) for t in SOLUTIONS),
                             {order:6//len(list(permutations(windows))) for order in permutations(windows)})
        with self.assertRaises(RuntimeError):
            phase.request(dict(case,prompt_sha256="changed"))
        with self.assertRaises(ValueError):
            phase.make_case("cancel",40960,32768)

    def test_prerequisite_history(self):
        with tempfile.TemporaryDirectory() as d, patch.object(phase.previous,"prerequisite"):
            root = Path(d)
            with self.assertRaisesRegex(RuntimeError, phase.PREVIOUS):
                phase.prerequisite(root)
            (root/phase.previous.ID/phase.PREVIOUS).mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError,"changed"):
                phase.prerequisite(root)

    def test_reported_cache_count(self):
        for count in (0, 340, None):
            data = live.read_answer(stream("12",prompt_eval_cached_count=count,prompt_cached_count=22),0)
            self.assertEqual(data["cached_prompt_tokens"], count)


class CodeQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576,serving_context=32768),
                                           service=dict(unit_settings={"CONTEXT_LENGTH":"32768"}))
        self.cases = phase.plan()["cases"]
        self.replies = {i:dict(answer=solution(c["task"]),prompt_eval_count=c["target_input"]-91)
                        for i,c in enumerate(self.cases,1)}
        self.prior = self.enterContext(patch.object(phase,"prerequisite",return_value=phase.PREVIOUS))
        self.enterContext(patch.object(phase.matched,"runtime_settings",side_effect=lambda *a:
            dict(n_ctx=[self.s.expected_context]*2,n_batch=[512]*2,n_ubatch=[512]*2,
                 prompt_tokens=self.replies[len(self.sent)]["prompt_eval_count"])))

    def test_full_queue_report_review_and_shutdown(self):
        out = io.StringIO()
        shutdown = Mock()
        with patch.object(live,"run_queue",side_effect=lambda parts,**kw:queue.run_queue(
                parts,shutdown=shutdown,**kw)), redirect_stdout(out):
            self.assertEqual(main(["run",phase.ID,"--sleep"]),0)
        shutdown.assert_called_once_with()
        self.assertEqual(self.bodies,[phase.request(c) for c in self.cases])
        self.assertEqual(out.getvalue().count("| ETA "),36)
        self.assertIn("36/36 verified | 36 correct",out.getvalue())
        result = self.summary()["result"]
        self.assertEqual([r["correct"] for r in result["groups"]],[6]*6)
        self.assertEqual([p["both_correct"] for p in result["pairs"]],[6]*4)
        self.assertEqual(main(["review",phase.ID]),0)
        path = self.s.store.path/(self.cases[0]["label"]+"_result.json")
        path.write_text("{}")
        self.assertEqual(main(["review",phase.ID]),2)
        with self.assertRaisesRegex(RuntimeError,"already exists"):
            live.run(part=phase.ID)

    def test_misses_are_scored_without_stopping_or_counting_in_paired_timing(self):
        self.replies[1]["answer"] = "bad"
        self.replies[5].update(done_reason="length",eval_count=16384,answer="")
        self.assertEqual(main(["run",phase.ID]),2)
        data = self.summary()
        self.assertTrue(data["hardware"] and data["comparison_verified"])
        self.assertEqual(data["result"]["correct"],34)
        pair = data["result"]["pairs"][1]
        self.assertEqual((pair["gains"],pair["losses"],pair["both_correct"]),(["cancel"],["rollback"],4))
        self.assertEqual(data["cases"][4]["quality"]["outcome"],"length")
        self.assertEqual(main(["review",phase.ID]),0)

    def test_unmatched_count_stops(self):
        self.replies[2]["prompt_eval_count"] += 1
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),2)
        self.assertIn("Unverified project input",self.summary()["error"])
        self.assertEqual(self.summary()["result"]["verified"],1)

    def test_wrong_input_even_without_a_pair(self):
        self.replies[1]["prompt_eval_count"] = 12042  # 246 below 12,288 exceeds 2%.
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertIn("Unverified project input",self.summary()["error"])
        self.assertEqual(len(self.sent),1)

    def test_incomplete_generation_stops(self):
        self.replies[1].update(done_reason="length",eval_count=123)
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),1)
        self.assertIn("Invalid project completion",self.summary()["error"])
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(main(["review",phase.ID]),2)

    def test_insufficient_dispatch_budget(self):
        def shorten(obs):
            if self.sent:
                self.s.deadline = self.sent[0]+470
        self.alter = shorten
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),1)
        self.assertIn("Insufficient queue budget",self.summary()["error"])
        self.assertEqual(self.summary()["release"],"verified")

    def test_vram_stop(self):
        self.minimum_at(2, 3*live.guard.desktop.GIB)
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),2)
        self.assertEqual(self.summary()["result"]["verified"],1)
        self.assertEqual(main(["review",phase.ID]),2)

    def test_missing_evidence(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertFalse(self.sent)
        self.inventory.assert_not_called()
