"""Offline cross-language scoring, case pairing and bounded workbench queue."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from glimmerbench import campaign_runner as runner, campaign_evidence as evidence, phase08p01_campaigns as plans
from glimmerbench import phase08p06_projects as projects
from glimmerbench.__main__ import main


class Projects(unittest.TestCase):
    def test_schedule_and_safe_preview(self):
        out = io.StringIO()
        with patch("socket.socket",side_effect=AssertionError), patch("subprocess.run",side_effect=AssertionError), redirect_stdout(out):
            self.assertEqual(main(["campaign","preview","G","H","--brief"]),0)
        self.assertIn("295 min",out.getvalue())
        self.assertIn("No power-off",out.getvalue())
        cases = plans.schedule("G")
        self.assertEqual(len(cases),96)
        self.assertEqual(len({(c.task,c.target,c.effort) for c in cases}),96)
        for a,b in zip(cases[::2],cases[1::2]):
            first,second = a.request([]),b.request([])
            self.assertEqual({first.pop("think"),second.pop("think")},{"high","xhigh"})
            self.assertEqual(first,second)
            self.assertEqual(first["options"]["num_ctx"],65536)
            self.assertEqual(first["keep_alive"],"5s")
        self.assertEqual(sum(c.effort=="high" for c in cases[::2]),24)
        with self.assertRaises(ValueError):
            runner.validate_selection(["G","H"],True)

    def test_q8_only_changes_profile_and_preserves_reference(self):
        for name,parent in plans.REPEATS.items():
            self.assertEqual(plans.schedule(name),plans.schedule(parent))
            self.assertNotEqual(plans.IDS[name],plans.IDS[parent])
            self.assertEqual(plans.plan(name)["profile"],["q8_0",True])
            runner.validate_selection([name],True)
            with patch.object(runner,"history",return_value=([],{"status":"completed"},"wrong",1)):
                with self.assertRaisesRegex(RuntimeError,"Restore"):
                    runner.check_parent(name)
        for names,temp in ((["G8","H8"],False),(["G8","H"],True),(["B","H8"],True)):
            with self.assertRaises(ValueError):
                runner.validate_selection(names,temp)

    def test_compare_matches_packet_and_allows_diverging_assistant_history(self):
        for turn in (0,1,2):
            ref = dict(case=dict(turn=turn),label="case",prompt_sha256="q4",metrics=dict(prompt_eval_count=100))
            for change in (dict(prompt_sha256="q8"),dict(metrics=dict(prompt_eval_count=101))):
                if turn>1:
                    evidence.match_reference(ref,dict(ref,**change))
                else:
                    with self.assertRaises(ValueError):
                        evidence.match_reference(ref,dict(ref,**change))
            with self.assertRaises(ValueError):
                evidence.match_reference(ref,dict(ref,case=dict(turn=turn+1)))

    def test_cold_restart_validates_real_q8_history_and_profile(self):
        case = plans.schedule("H8")[3]
        count = case.target+1500
        row = dict(label="case",warm=False,hardware=True,observed_context=case.ctx,requested_context=case.ctx,
                   min_free_vram_bytes=5*1024**3,min_available_ram_bytes=10*1024**3,normal_stop=True,
                   release="resident",runtime=dict(n_ctx=[case.ctx]*2,n_batch=[512]*2,n_ubatch=[512]*2,
                   kv="q8_0",flash=True,draft=4,kv_mib=1,prompt_tokens=count,shift_seen=False),
                   metrics=dict(prompt_eval_count=count,eval_count=1,done_reason="stop",
                   prompt_eval_duration=10**9,eval_duration=10**9,prompt_reported_tps=count,generation_reported_tps=1))
        evidence.verify_case("H8",case,row,[])
        with self.assertRaisesRegex(ValueError,"runtime settings"):
            evidence.verify_case("H8",case,dict(row,runtime=dict(row["runtime"],kv="q4_0")),[])
        with self.assertRaisesRegex(ValueError,"session history"):
            evidence.verify_case("H8",case,dict(row,metrics=dict(row["metrics"],prompt_eval_count=count+9000)),[])

    def test_two_edits_and_predictions(self):
        programs = {
            "python_stock": ("-3 if locked==1 and owner==0 else (1 if x>=y+2-2*priority else 0)",
                             "x-y if decision==1 else x"),
            "java_window": ("locked==1 && owner==0 ? -3 : y>x && (priority==1 || y==x+1) ? 1 : 0",
                            "decision==1 ? y : x"),
            "sql_credit": ("CASE WHEN locked=1 AND owner=0 THEN -3 WHEN y>0 AND (priority=1 OR y<=x) THEN 1 ELSE 0 END",
                           "CASE WHEN decision<>1 THEN x WHEN y>x THEN 0 ELSE x-y END"),
            "typescript_scroll": ("locked===1 && owner===0 ? -3 : x+y<9+priority ? 1 : 0",
                                  "decision===1 ? x+y : x"),
        }
        for key,(a,b) in programs.items():
            obj = dict(decision=a,stored=b,predictions=[projects.update(key,*v) for v in projects.EXAMPLES])
            self.assertEqual(projects.score(key,json.dumps(obj))["outcome"],"pass")
            obj["predictions"][0] = [1,1]
            self.assertEqual(projects.score(key,json.dumps(obj))["outcome"],"wrong_prediction")
            obj["stored"] = "x"
            self.assertEqual(projects.score(key,json.dumps(obj))["outcome"],"wrong_edit")
            obj["stored"] = "__import__('os')"
            self.assertEqual(projects.score(key,json.dumps(obj))["outcome"],"invalid_format")

    def test_decisions_strict(self):
        for key in projects.DECISIONS:
            answer = projects.decision(key)[2]
            self.assertEqual(projects.score(key,json.dumps(answer))["outcome"],"pass")
            self.assertEqual(projects.score(key,"[true]")["outcome"],"invalid_format")
            self.assertEqual(projects.score(key,"[]")["outcome"],"wrong_answer")

    def test_running_cache_is_distinct_from_unit_configuration(self):
        with patch.object(runner.desktop,"command",side_effect=["77","env OLLAMA_KV_CACHE_TYPE:q4_0 ok","77"]):
            runner.check_running_cache()
        for line,pid in ((None,"77"),("OLLAMA_KV_CACHE_TYPE:f16","77"),("OLLAMA_KV_CACHE_TYPE:q4_0","78")):
            with patch.object(runner.desktop,"command",side_effect=["77",line,pid]), self.assertRaises(RuntimeError):
                runner.check_running_cache()
