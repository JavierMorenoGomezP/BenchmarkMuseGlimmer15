"""Offline qualification using the real queue and a simulated watchdog and Ollama."""
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from glimmerbench import first_run as live, phase06p01a_retrieval as phase, queue
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture


class RetrievalPlan(unittest.TestCase):
    def test_matrix_prompts_and_balanced_controls(self):
        for flag in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(phase, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", phase.ID, *flag]), 0)
            plan = json.loads(out.getvalue())
            self.assertFalse(plan["live_enabled"])
            self.assertEqual("120 seconds" in plan["shutdown"], bool(flag))
            self.assertEqual(plan["cooling_checks_seconds"], list(range(3,121,3)))
            self.assertEqual([plan[k] for k in ("max_requests","queue_seconds","retries","release_seconds")],
                             [43, 43200, 0, 45])
        cases = plan["cases"]
        self.assertEqual(len({s["label"] for s in cases}), 43)
        counts = Counter((s["target_input"]//1024,s["effort"]) for s in cases if s["budget"]=="dynamic")
        matrix = {16:["xhigh"], 32:["high","xhigh"], 64:["medium","high","xhigh"],
                  80:["low","medium","high"], 96:["low","medium","high"], 102:["low"]}
        self.assertEqual(counts, {(k,e):3 for k,levels in matrix.items() for e in levels})
        matched = {}
        order = []
        for i,spec in enumerate(cases):
            body = phase.request(spec)
            t = spec["target_input"]
            cap = 131072-t-t//1000-512
            if spec["budget"] == "fixed":
                cap = 24576
                other = next(j for j,c in enumerate(cases) if c["budget"] == "dynamic"
                             and c["prompt_sha256"] == spec["prompt_sha256"] and c["effort"] == spec["effort"])
                order.append(other-i)
                self.assertEqual(body["options"] | {"num_predict":0},
                                 cases[other]["request"]["options"] | {"num_predict":0})
            self.assertEqual(body["options"], dict(num_ctx=131072,num_batch=512,temperature=0,seed=7900,num_predict=cap))
            self.assertFalse(body["truncate"])
            self.assertEqual(body["think"],spec["effort"])
            self.assertEqual(body["keep_alive"],"5s")
            prompt = body["messages"][0]["content"]
            self.assertEqual(hashlib.sha256(prompt.encode()).hexdigest(),spec["prompt_sha256"])
            self.assertEqual(matched.setdefault((t,spec["variant"]),prompt),prompt)
            rows = prompt.splitlines()[2:-2]
            self.assertLessEqual(abs(len(rows)*7 + 182 - t),4)
            self.assertEqual(len({line[:6] for line in rows}),len(rows))
            key,value = rows[len(rows)//2].rstrip(",").split(": ")
            self.assertTrue(prompt.endswith(f"print(values[{key}])"))
            self.assertEqual(value,spec["expected_visible"])
        self.assertEqual(len(set(matched.values())),18)
        self.assertEqual(order,[1,-1,1,-1])
        with self.assertRaises(RuntimeError):
            phase.request(dict(spec,prompt_sha256="changed"))

    def test_prerequisite_history(self):
        with tempfile.TemporaryDirectory() as d, patch.object(phase.previous,"prerequisite"):
            root = Path(d)
            with self.assertRaisesRegex(RuntimeError,phase.PREVIOUS):
                phase.prerequisite(root)
            (root/phase.previous.ID/phase.PREVIOUS).mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError,"changed"):
                phase.prerequisite(root)


class RetrievalQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576,serving_context=32768),
                                           service=dict(unit_settings={"CONTEXT_LENGTH":"32768"}))
        self.cases = phase.plan()["cases"]
        self.replies = {i:dict(answer=c["expected_visible"],prompt_eval_count=c["target_input"]+1)
                        for i,c in enumerate(self.cases,1)}
        self.prior = self.enterContext(patch.object(phase,"prerequisite",return_value=phase.PREVIOUS))
        self.enterContext(patch.object(phase.matched,"runtime_settings",side_effect=lambda *a:
            dict(n_ctx=[131072]*2,n_batch=[512]*2,n_ubatch=[512]*2,
                 prompt_tokens=self.replies[len(self.sent)]["prompt_eval_count"])))

    def test_complete_replay_and_one_opt_in_countdown(self):
        out = io.StringIO()
        shutdown = Mock()
        with patch.object(live,"run_queue",side_effect=lambda parts,**kw:queue.run_queue(
                parts,shutdown=shutdown,**kw)), redirect_stdout(out):
            self.assertEqual(main(["run",phase.ID,"--sleep"]),0)
        shutdown.assert_called_once_with()
        self.assertEqual(self.bodies,[phase.request(c) for c in self.cases])
        self.assertEqual(out.getvalue().count("| ETA "),43)
        self.assertIn("[1/43] in016k_v1_xhigh_dynamic | ETA ",out.getvalue())
        self.assertIn("[43/43] in102k_v3_low_dynamic | ETA ",out.getvalue())
        self.assertIn("43/43 verified",out.getvalue())
        result = self.summary()["result"]
        self.assertEqual(len(result["pairs"]),4)
        self.assertEqual(sum(r["verified"] for r in result["groups"]),39)
        self.assertEqual(main(["review",phase.ID]),0)
        path = self.s.store.path/(self.cases[0]["label"]+"_result.json")
        path.write_text("{}")
        self.assertEqual(main(["review",phase.ID]),2)
        with self.assertRaisesRegex(RuntimeError,"already exists"):
            live.run(part=phase.ID)

    def test_hot_finish_survives_cold_release(self):
        def hot(obs):
            if len(self.sent) == 1 and self.now == self.sent[0]+1:
                obs["host"]["dedicated"]["junction"] = 88
        self.alter = hot
        self.replies[2]["prompt_eval_count"] = 1
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(self.sent[1]-self.sent[0],5+3+20+3+1)

    def test_quality_misses_are_separate_from_hardware(self):
        self.replies[1]["answer"] = "0"
        n = next(i for i,c in enumerate(self.cases,1) if c["budget"]=="fixed")
        self.replies[n].update(done_reason="length",eval_count=24576,answer="")
        self.assertEqual(main(["run",phase.ID]),2)
        data = self.summary()
        self.assertTrue(data["hardware"] and data["comparison_verified"])
        self.assertEqual(data["result"]["correct"],41)
        pair = data["result"]["pairs"][0]["results"]
        self.assertEqual(pair["fixed"]["outcome"],"length")
        self.assertEqual(pair["dynamic"]["outcome"],"pass")
        self.assertEqual(main(["review",phase.ID]),0)

    def test_early_length_stop(self):
        self.replies[1].update(done_reason="length",eval_count=16384)
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),1)
        self.assertIn("Early runtime length stop",self.summary()["error"])
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(main(["review",phase.ID]),2)

    def test_changed_input_stops(self):
        self.replies[2]["prompt_eval_count"] += 1
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),2)
        self.assertIn("Unverified retrieval input",self.summary()["error"])

    def test_missing_evidence_refuses_without_shutdown(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        shutdown = Mock()
        with patch.object(live,"run_queue",side_effect=lambda parts,**kw:queue.run_queue(
                parts,shutdown=shutdown,**kw)):
            self.assertEqual(main(["run",phase.ID,"--sleep"]),2)
        self.assertFalse(self.sent)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()

    def test_resource_stop_preserves_partial_measurement(self):
        self.minimum_at(2, 3*live.guard.desktop.GIB)
        self.assertEqual(main(["run",phase.ID]),2)
        self.assertEqual(len(self.sent),2)
        self.assertEqual(self.summary()["result"]["verified"],1)
        self.assertEqual(main(["review",phase.ID]),2)
