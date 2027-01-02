"""Offline cross-language repairs, actual hidden domains and study comparisons."""
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import asdict
import io
import json
import unittest
from unittest.mock import patch

from glimmerbench import phase09p01_engineering as study, phase08p01_campaigns as plans
from glimmerbench import campaign_runner as runner, campaign_evidence as evidence
from glimmerbench.__main__ import main


def solution(key):
    service,k,modules = study.ticket(key)
    edits = {m.name:m.correct for m in modules if m.original!=m.correct}
    predictions = [list(service.oracle(k,*a)) for a in study.examples(key)[1]]
    return dict(edits=edits,waves=study.rebuild(modules,edits),predictions=predictions)


class Engineering(unittest.TestCase):
    def test_all_reference_repairs_and_each_fault_is_observable(self):
        for key,n in study.matrix():
            with self.subTest(key=key):
                service,k,modules = study.ticket(key)
                answer = solution(key)
                self.assertEqual(len(answer["edits"]),k)
                self.assertEqual(study.score(key,json.dumps(answer))["outcome"],"pass")
                self.assertEqual(len(study.examples(key)[0]),2)
                for m in modules:
                    if m.name not in answer["edits"]:
                        continue
                    # A mutant must fail even when given perfect upstream values.
                    fn = study.tasks.expression(m.original,m.lang,m.imports)
                    for args in study.DOMAIN:
                        env = dict(zip(service.inputs.split()+[v.name for v in modules],args+service.oracle(k,*args)))
                        if fn(env)!=env[m.name]:
                            break
                    else:
                        self.fail((key,m.name,"inert fault"))

    def test_contract_violations_and_regression_diagnostics(self):
        key = "reserve_extreme"
        modules = study.ticket(key)[2]
        obj = solution(key)
        def outcome(**changes):
            return study.score(key,json.dumps(dict(obj,**changes)))["outcome"]
        self.assertEqual(outcome(waves=[]),"wrong_rebuild")
        self.assertEqual(outcome(edits=dict(obj["edits"],extra="42")),"interface_change")
        clean = next(m for m in modules if m.original==m.correct)
        self.assertEqual(outcome(edits={**obj["edits"],clean.name:clean.correct}),"unnecessary_edit")
        changed = next(iter(obj["edits"]))
        for expr in ("__import__('os')","non_imported_value","0; exit","9"*700):
            self.assertEqual(outcome(edits={**obj["edits"],changed:expr}),"invalid_format")
        self.assertEqual(outcome(edits={**obj["edits"],changed:"77"}),"wrong_edit")
        obj["predictions"][0][0] = 900
        self.assertEqual(outcome(),"wrong_prediction")
        obj["predictions"][0][0] = True
        self.assertEqual(outcome(),"invalid_format")
        self.assertEqual(study.score(key,None)["outcome"],"oversize")
        self.assertEqual(study.score(key,'{"x":0,"x":1}')["outcome"],"invalid_format")

    def test_rebuild_uses_declared_dependencies(self):
        mods = study.ticket("reserve_complex")[2]
        self.assertEqual(study.rebuild(mods,{"left","back"}),[["back","left"],["alarm"]])
        self.assertEqual(study.rebuild(mods,{"status","left"}),[["status"],["back","left"],["alarm"]])

    def test_matrix_controls_and_calibrated_packets(self):
        count = Counter()
        prompts = {}
        for name in study.IDS:
            cases = plans.schedule(name)
            self.assertEqual(len(cases),52 if name in study.REFERENCES else 40)
            self.assertEqual(Counter(c.target for c in cases[:40]),dict.fromkeys(study.SIZES,10))
            self.assertEqual(sum(c.effort=="high" for c in cases[:40:2]),10)
            for c in cases:
                req = c.request([])
                prompt = req["messages"]
                self.assertEqual(prompt,prompts.setdefault(c.task,prompt))
                self.assertEqual(req["keep_alive"],"5s")
                self.assertEqual(req["options"]["num_predict"],c.cap)
                self.assertLessEqual(c.cap+c.target*101//100+512,65536)
                self.assertEqual(c.cap,plans.available(c.target) if c.group=="dynamic" else 16384)
                count[c.group]+=1
        self.assertEqual(len(prompts),40)
        self.assertEqual(count,dict(high=80,xhigh=80,dynamic=12,medium=12))

    def test_refusal_and_matching(self):
        for selection,temp in ((["G","I4A"],False),(["I8A"],False),(["I4A"],True),(["I8B","I4A"],True)):
            with self.assertRaises(ValueError):
                runner.validate_selection(selection,temp)
        with patch.object(runner,"history",return_value=([],{"status":"completed"},"wrong",1)):
            with self.assertRaisesRegex(RuntimeError,"G8"):
                runner.check_engineering(list(study.IDS))
        with patch.object(runner,"history",return_value=([],None,None,0)):
            with self.assertRaisesRegex(RuntimeError,"I4A"):
                runner.engineering_control("I8A")
        def row(c):
            return dict(case=asdict(c),prompt_sha256=c.task,metrics=dict(prompt_eval_count=c.target))
        refs = [row(c) for c in plans.schedule("I4A")]
        for case in plans.schedule("I8A"):
            current = row(case)
            study.verify_pair(current,refs)
            for edit in (dict(prompt_sha256="changed"),dict(metrics=dict(prompt_eval_count=case.target+1))):
                bad = dict(current,**edit)
                with self.assertRaises(ValueError):
                    study.verify_pair(bad,refs)
                with self.assertRaises(ValueError), patch.object(evidence,"verify"):
                    evidence.verify_row("I8A",case,bad,[current])

    def test_preview_offline(self):
        stream = io.StringIO()
        with patch("socket.socket",side_effect=AssertionError), patch("subprocess.run",side_effect=AssertionError),redirect_stdout(stream):
            self.assertEqual(main(["campaign","preview","I","--temporary-profiles","--sleep"]),0)
        data = json.loads(stream.getvalue())
        self.assertEqual([p["campaign"] for p in data],list(study.IDS))
        self.assertTrue(all(not p["live_enabled"] and p["queue_seconds"]==14400 for p in data))
        self.assertEqual(sum(p["max_requests"] for p in data),184)
