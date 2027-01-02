"""Simulate campaign dispatch, stream, watchdog, checkpoint replay and power-off."""
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import asdict,replace
import io
import json
import signal
import unittest
from unittest.mock import patch,Mock

from glimmerbench import campaign_runner as runner, campaign_evidence as evidence
from glimmerbench import phase08p01_campaigns as plans, campaign_tasks as tasks
from glimmerbench import first_run as live, queue
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture
from test_phase02p01_reuse import stream

Supervisor = live.Supervisor


def result(case,outcome="pass"):
    return dict(case=asdict(case),quality=dict(outcome=outcome),label=case.label(0),
                answer=outcome=="pass",request_seconds=3)


class Plan(unittest.TestCase):
    def test_attention_retry_is_a_separate_batch_only_change(self):
        plan = plans.plan("D128")
        self.assertEqual((plan["max_requests"],plan["queue_seconds"],plan["profile"]),
                         (56,14400,["f16",False]))
        self.assertEqual(plan["stopped_seal"],plans.SEAL_D)
        self.assertNotEqual(plan["id"],plans.IDS["D"])
        self.assertEqual(plan["limits"]["step_minimum_free_vram_bytes_exclusive"],3*1024**3)
        self.assertEqual(plans.schedule("D128"),[replace(c,batch=128) for c in plans.schedule("D")])
        for case in plans.schedule("D128"):
            self.assertEqual(case.request([])["options"]["num_batch"],128)
        for temporary in (False,True):
            with self.assertRaises(ValueError):
                runner.validate_selection(["D","D128"],temporary)

    def test_attention_retry_binds_both_results_and_cannot_resume_D(self):
        failed = dict(status="failed",release="unverified",verified=[],error="RuntimeError: Critical memory limit")
        self.assertFalse(runner.resumable("D",failed,plans.SEAL_D))
        for c,d,n in (("other",plans.SEAL_D,1),(plans.SEAL_C,"other",1),(plans.SEAL_C,plans.SEAL_D,2)):
            with patch.object(runner,"history",side_effect=[
                    ([],dict(status="completed"),c,1),([],failed,d,n)]):
                with self.assertRaisesRegex(RuntimeError,"original D stop"):
                    runner.check_parent("D128")

    def test_only_reviewed_failed_attempt_can_continue(self):
        data = dict(status="failed",release="unverified",verified=["case"]*128,
                    error="RuntimeError: Temperature rebounded before dispatch",
                    cleanup_error="TimeoutError: Deadline reached while sampling")
        self.assertTrue(runner.resumable("A",data,runner.REVIEWED_SEAL))
        self.assertFalse(runner.resumable("A",data,"unreviewed"))
        self.assertFalse(runner.resumable("E",data,runner.REVIEWED_SEAL))
        self.assertFalse(runner.resumable("A",dict(data,error="Paging changed"),runner.REVIEWED_SEAL))

    def test_preview_offline(self):
        for names,count in [(["A"],[280]),(["F","E","O"],[32,96,15]),(["B"],[56]),(["C"],[56]),(["D"],[56])]:
            out = io.StringIO()
            with patch("socket.socket",side_effect=AssertionError),patch("subprocess.run",side_effect=AssertionError), \
                    patch.object(plans,"prerequisite",side_effect=AssertionError),redirect_stdout(out):
                self.assertEqual(main(["campaign","preview",*names,"--sleep"]),0)
            data = json.loads(out.getvalue())
            self.assertEqual([len(d["cases"]) for d in data],count)
            for name,d in zip(names,data):
                self.assertEqual(d["queue_seconds"],64800 if name=="A" else 14400)
                self.assertFalse(d["live_enabled"])
                if name!="A":
                    self.assertEqual(d["configuration"],"profile-comparison-v3" if name in "BCD" else "campaign-v2")
                    self.assertEqual(d["baseline_seal"],plans.SEAL_A)
                self.assertIn("120 seconds",d["shutdown"])
                self.assertEqual(d["limits"]["step_minimum_free_vram_bytes_exclusive"],3*1024**3)
        for names in (["A","B"],["E","A"],["B","C"],["A","A"],[]):
            with self.assertRaises(ValueError):
                runner.validate_selection(names)

    def test_balanced_pairs_and_tuning(self):
        cases = plans.schedule("A")
        self.assertEqual(Counter(c.group for c in cases),
            dict(primary=72,paired=36,order=12,size=12,sampling=48,runner=32,budget=24,dynamic=8,
                 holdout=12,selected=12,selected_x=12))
        base = {c.task:c for c in plans.primary()}
        self.assertEqual(len(base),72)
        self.assertEqual({c.target//1024 for c in cases if c.group=="size"},set(plans.SIZES))
        self.assertEqual({c.seed for c in cases if c.group=="sampling"},{7900,7901,7902})
        for case in cases:
            self.assertLessEqual(case.cap,plans.available(case.target,case.ctx))
            body = case.request([])
            self.assertEqual(body["options"]["num_predict"],case.cap)
            if case.group in ("paired","runner","sampling","budget","dynamic"):
                self.assertEqual(body["messages"],base[case.task].request([])["messages"])
            if case.group.startswith("selected"):
                self.assertNotIn(case.task,base)
        self.assertEqual(plans.schedule("B"),plans.schedule("D"))
        rows = [result(c,"pass" if c.batch==256 else "wrong_edit") for c in plans.main_cases()]
        self.assertEqual(plans.candidate(rows),(0,256,4,16384))
        self.assertEqual([c.batch for c in plans.schedule("A",rows) if c.group=="selected"],[256]*12)

    def test_rescues(self):
        c = plans.schedule("A")[1]
        c = replace(c,group="primary",effort="high")
        wrong = result(c,"wrong_edit")
        length = result(c,"length")
        again = plans.rescues([wrong,wrong,length,length])
        self.assertEqual(len(again),2)
        self.assertEqual((again[0].effort,again[0].ctx),("xhigh",65536))
        self.assertEqual((again[1].effort,again[1].ctx),("high",98304))
        self.assertGreater(again[1].cap,c.cap)
        paired = result(replace(c,group="paired",effort="xhigh"))
        self.assertFalse(plans.rescues([wrong,paired,result(c,"invalid_format")]))
        self.assertEqual(len(plans.rescues([result(x,"length") for x in plans.primary()])),36)

    def test_followups_match_A_without_duplicate_prompts(self):
        baseline = plans.schedule("A")+plans.schedule("F")
        controls = plans.schedule("B")
        seen = set()
        prior,rows = [],[]
        for case in controls:
            ref = next(c for c in baseline if c.group==("primary" if case.group=="profile" else case.group)
                       and replace(c,group=case.group)==case)
            prompt = plans.fingerprint(plans.messages(case,[]))
            self.assertNotIn((case.group,prompt),seen)
            seen.add((case.group,prompt))
            for dest,c in ((prior,ref),(rows,case)):
                dest.append(dict(result(c),prompt_sha256=prompt,metrics=dict(prompt_eval_count=c.target)))
        self.assertEqual(len(seen),56)
        self.assertEqual(len({h for g,h in seen}),32)
        out = io.StringIO()
        with redirect_stdout(out):
            evidence.compare_profile(prior,rows)
        self.assertIn("24 pairs",out.getvalue())
        self.assertEqual(out.getvalue().count("| 8 pairs"),4)
        rows[-1]["metrics"]["prompt_eval_count"]+=1
        with self.assertRaisesRegex(ValueError,"Unmatched profile"):
            evidence.compare_profile(prior,rows)
        matrix = plans.schedule("F")
        self.assertEqual(matrix,controls[24:])
        for i,control in enumerate(plans.challenges()):
            four = matrix[i*4:i*4+4]
            self.assertEqual({(c.effort,c.draft) for c in four},
                             {("high",4),("xhigh",4),("high",8),("xhigh",8)})
            for c in four:
                self.assertEqual(replace(c,group="challenge",draft=4,effort="high"),control)
                self.assertEqual(c.request([])["messages"],control.request([])["messages"])

    def test_typescript_history_and_language_specific_scoring(self):
        cases = [c for c in plans.schedule("E") if c.task=="typescript_0"]
        self.assertEqual([(c.turn,c.effort) for c in cases],[(i,e) for e in ("high","xhigh") for i in range(1,7)])
        first = cases[0]
        t = plans.task_for_turn(first)
        answer = json.dumps(dict(edit="sent>ack ? sent-ack : 0",predictions=t.expected))
        record = dict(case=asdict(first),metrics=dict(done_reason="stop",eval_count=50),
                      submission=answer,tool_calls=False)
        self.assertEqual(runner.score("E",first,record)["outcome"],"pass")
        self.assertEqual(runner.score("E",first,dict(record,tool_calls=True))["outcome"],"tool_call")
        self.assertEqual(runner.score("E",first,dict(record,metrics=dict(done_reason="length")))["outcome"],"length")
        self.assertIn("typescript",plans.turn_message(first))
        self.assertEqual(cases[1].request([record])["messages"][1]["content"],answer)
        self.assertEqual(first.request([])["messages"],cases[6].request([record])["messages"])
        self.assertIn("queueMicrotask",plans.turn_message(cases[2]))

    def test_overflow_controls_and_marker_positions(self):
        for position in ("first","middle","last"):
            cases = [c for c in plans.schedule("O") if c.task.endswith(position)]
            self.assertEqual([c.target for c in cases],[40960,61440,73728,65200,65200])
            self.assertTrue(all(c.target+c.cap+512<=c.ctx for c in cases[:2]))
            self.assertTrue(cases[2].truncate)
            self.assertEqual(cases[3].request([])["messages"],cases[4].request([])["messages"])
            self.assertFalse(cases[3].shift)
            self.assertTrue(cases[4].shift)
            for c in cases:
                notes = [m["content"] for m in plans.messages(c,[]) if m["role"]=="user"]
                self.assertEqual([i for i,n in enumerate(notes) if "317" in n.split("\n")[0]],
                                 [("first","middle","last").index(position)])

    def test_language_semantics(self):
        expressions = dict(python="due-now if due>now else 0",
                           java="requested<held ? -1 : requested",sql="sold-refunded",
                           typescript="sent > ack ? sent - ack : 0")
        for family,expr in expressions.items():
            key = family+"_simple_0"
            t = tasks.task(key)
            self.assertEqual(tasks.score(key,json.dumps(dict(edit=expr,predictions=t.expected)))["outcome"],"pass")
            for bad in ("__import__('os')", "0; exit", "0()","1/0","unknown","9"*800):
                self.assertEqual(tasks.score(key,json.dumps(dict(edit=bad,predictions=t.expected)))["outcome"],"invalid_format")
        for family in ("logic","documents"):
            for tier in tasks.LEVELS:
                key = f"{family}_{tier}_2"
                self.assertEqual(tasks.score(key,json.dumps(tasks.task(key).expected))["outcome"],"pass")
                self.assertEqual(tasks.score(key,"[true]")["outcome"],"invalid_format")
        key = "sql_demanding_0"
        t = tasks.task(key)
        expr = ("CASE WHEN (seq=1 OR seq=3 OR seq=5) AND force=0 THEN saved WHEN tick>=expiry "
                "THEN -7 ELSE sold-refunded END")
        self.assertEqual(tasks.score(key,json.dumps(dict(edit=expr,predictions=t.expected)))["outcome"],"pass")

    def test_history_loss_is_an_explicit_probe_only(self):
        with self.assertRaises(ValueError):
            live.read_answer(stream("[]", truncated=True),0,None)
        self.assertTrue(live.read_answer(stream("[]",truncated=True),0,None,history_probe=True)["reported_truncation"])

    def test_second_stage_escalation_has_a_terminal_cap(self):
        case = plans.Case("primary","logic_complex_1",8192)
        with patch.object(plans,"schedule",return_value=[case]):
            first = result(case,"wrong_answer")
            rescue = plans.cases_for("A",[first])[-1]
            self.assertEqual((rescue.effort,rescue.ctx),("xhigh",65536))
            exhausted = result(rescue,"length")
            final = plans.cases_for("A",[first,exhausted])[-1]
            self.assertEqual((final.effort,final.ctx),("xhigh",98304))
            self.assertEqual(len(plans.cases_for("A",[first,exhausted,result(final,"length")])),3)

    def test_journal_and_service_modes(self):
        messages = ["starting llama-server -b 512", "llama_context: n_ctx = 65536",
                    "llama_context: n_batch = 512","llama_context: n_ubatch = 512",
                    "llama_context: flash_attn = enabled",
                    "llama_kv_cache: size = 234 MiB (65536 cells, 13 layers, 1/1 seqs), K (q4_0): 117 MiB, V (q4_0): 117 MiB",
                    "prompt eval time = 360 ms / 2048 tokens", '[GIN] | 200 | POST "/api/chat"']
        lines = [json.dumps(dict(_PID="42",__MONOTONIC_TIMESTAMP=str(i*1000000),MESSAGE=m))
                 for i,m in enumerate(messages)]
        info = evidence.parse(lines[::-1],0,8,False)
        self.assertEqual((info["kv"],info["draft"],info["flash"]),("q4_0",0,True))
        self.assertEqual(evidence.parse(lines,6,8,True)["prompt_tokens"],2048)
        with self.assertRaises(ValueError):
            evidence.parse(lines[:-1],0,8,False)
        for name,(kv,attention) in plans.PROFILES.items():
            unit = dict(CONTEXT_LENGTH="32768",KV_CACHE_TYPE=kv,FLASH_ATTENTION=str(int(attention)))
            inventory = dict(model=dict(model_context=1048576,serving_context=32768),service=dict(unit_settings=unit))
            evidence.service(inventory,name)
            unit["KV_CACHE_TYPE"]="wrong"
            with self.assertRaises(RuntimeError):
                evidence.service(inventory,name)


class Campaign(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=1048576,serving_context=32768),
            service=dict(unit_settings=dict(CONTEXT_LENGTH="32768",KV_CACHE_TYPE="q4_0")))
        self.prior = self.enterContext(patch.object(plans,"prerequisite"))
        self.shutdown = Mock()
        original = queue.run_queue
        self.enterContext(patch.object(queue,"run_queue",side_effect=lambda parts,**kw: original(
            parts,shutdown=self.shutdown,**kw)))
        self.enterContext(patch.object(evidence,"settings",side_effect=self.settings))
        self.interrupt_at = None
        self.bad = None
        self.sent_cases = []
        self.correct = False
        def factory():
            s = Supervisor()
            s.ctx = Mock()
            s.ctx.Pipe.side_effect = self.pipe
            s.ctx.Process.side_effect = self.process
            self.s = s
            return s
        live.Supervisor.side_effect = factory

    def pipe(self,duplex=True):
        if not duplex:
            return super().pipe(False)
        channel = Mock()
        def send(command):
            self.sent.append(self.now)
            c = plans.Case(**self.s.active_case["case"])
            self.sent_cases.append(c)
            self.bodies.append(self.s.ctx.Process.call_args.kwargs["args"][2])
            self.expiry = self.now+{"3m":180,"5s":5}[self.bodies[-1]["keep_alive"]]
        def receive():
            if not channel.send.called:
                return "port", 12345
            if len(self.sent)==self.interrupt_at:
                raise KeyboardInterrupt
            c = self.sent_cases[-1]
            answer = "[]"
            if c.group=="session" and c.task.startswith("ledger"):
                answer = json.dumps(plans.ledger(c))
            if self.correct:
                answer = json.dumps(tasks.task(c.task).expected)
            reason = dict(eval_count=99)
            if len(self.sent)==self.bad:
                reason = dict(eval_count=c.cap,done_reason="length")
            data = stream(answer,prompt_eval_count=48000 if c.truncate else c.target,**reason)
            return "result",live.read_answer(data,self.sent[-1],None,max_output=c.cap)
        channel.send.side_effect = send
        channel.recv.side_effect = receive
        return channel,Mock()

    def settings(self,start,end,deadline,warm):
        c = self.sent_cases[-1]
        n = 0 if warm else (2 if c.draft else 1)
        return dict(n_ctx=[c.ctx]*n,n_batch=[c.batch]*n,n_ubatch=[c.batch]*n,
                    prompt_tokens=48000 if c.truncate else c.target,
                    shift_seen=False,draft=c.draft,kv="q4_0",kv_mib=234,flash=True)

    def short(self,group="primary"):
        cases = [plans.Case(group,"logic_simple_1",2048),plans.Case(group,"documents_complex_1",8192)]
        self.enterContext(patch.object(plans,"schedule",return_value=cases))
        return cases

    def test_review_requires_proof_of_idle_after_initial_gpu_activity(self):
        self.short()
        self.correct = True
        issue = runner.desktop.GPU_IDLE_ISSUE
        host = dict(self.host,dedicated=dict(self.host["dedicated"],busy_pct=1))
        self.inventory.return_value.update(host=host,blockers=[issue])
        self.assertEqual(main(["campaign","run","A"]),0)
        self.assertEqual(main(["campaign","review","A","--brief"]),0)
        start = runner.read(self.s.store.path/"start.json")
        plan = plans.plan("A")
        samples = start["admission_samples"]
        self.assertEqual(start["inventory"]["blockers"],[issue])
        self.assertTrue(runner.admission_verified(start,plan))
        for altered in ([],samples[:-1],samples[:5]+samples[9:],
                        samples[:-1]+[dict(samples[-1],gpu_busy_pct=1)],
                        samples[:-1]+[dict(samples[-1],available_ram=0)],
                        samples[:-1]+[dict(samples[-1],swap_pages={"pswpin":1,"pswpout":0})]):
            self.assertFalse(runner.admission_verified(dict(start,admission_samples=altered),plan))
        start["inventory"]["blockers"].append("another fault")
        self.assertFalse(runner.admission_verified(start,plan))

    def test_full_simulated_campaign(self):
        self.bad = 1
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["campaign","run","A"]),2)
        self.assertIn("A | COMPLETED",out.getvalue(),out.getvalue()[-500:])
        self.assertGreater(len(self.sent),280)
        self.assertEqual(len(self.sent),out.getvalue().count("| ETA "))
        self.assertEqual(self.sent_cases[280].ctx,98304)
        self.assertEqual(main(["campaign","review","A"]),0)
        self.shutdown.assert_not_called()

    def test_interrupt_and_resume_repeats_only_incomplete(self):
        cases = self.short()
        self.correct = True
        self.interrupt_at = 2
        self.assertEqual(main(["campaign","run","A","--sleep"]),130)
        self.shutdown.assert_called_once_with()
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(self.summary()["status"],"paused")
        self.assertEqual(main(["campaign","review","A"]),2)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["campaign","preview","A","--resume","--sleep"]),0)
        plan = json.loads(out.getvalue())[0]
        self.assertEqual(plan["next_case"],cases[1].label(1))
        self.assertEqual((plan["carried"],plan["correct"],len(plan["cases"])),(1,1,1))
        self.assertEqual(plan["queue_seconds"],64800-self.summary()["elapsed"])
        self.assertFalse(plan["live_enabled"])
        self.assertEqual(len(self.sent),2)
        self.assertEqual(main(["campaign","run","A","--resume"]),0)
        self.assertEqual(self.sent_cases,cases+[cases[1]])
        self.assertEqual(main(["campaign","review","A"]),0)
        self.assertEqual(main(["campaign","run","A","--resume","--sleep"]),2)
        self.shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent),3)

    def test_rebound_reuses_cooling_ticks_before_one_dispatch(self):
        cases = self.short()
        self.correct = True
        def rebound(obs):
            if len(self.sent)==1:
                delta = self.now-self.sent[0]
                obs["host"]["dedicated"]["mem"] = 66 if delta in (12,14) else 64
        self.alter = rebound
        self.assertEqual(main(["campaign","run","A"]),0)
        self.assertEqual(self.sent_cases,cases)
        self.assertEqual(self.sent[1]-self.sent[0],17)
        self.assertEqual(self.s.case_results[1]["rebound_monotonic"],self.sent[0]+12)
        self.assertEqual(main(["campaign","review","A"]),0)

    def test_persistent_rebound_preserves_deadline_and_checks_idle_without_load(self):
        self.short()
        def hot(obs):
            if self.sent and self.now>=self.sent[0]+12:
                obs["host"]["dedicated"]["mem"] = 66
        self.alter = hot
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["campaign","run","A"]),2)
        self.assertEqual(out.getvalue().count("Cooling "),1)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.now-self.sent[0],8+120+4)
        data = self.summary()
        self.assertIn("cooling gate failed",data["error"])
        self.assertEqual((data["status"],data["release"],data["cleanup_error"]),("failed","verified",None))
        self.assertEqual(len(list(self.s.store.path.glob("*_dispatch.json"))),1)
        self.assertEqual(main(["campaign","preview","A","--resume"]),2)
        self.assertEqual(main(["campaign","run","A","--resume"]),2)

    def test_rebound_still_monitors_paging_and_unexpected_worker_during_cleanup(self):
        self.short()
        def changed(obs):
            if self.sent:
                delta = self.now-self.sent[0]
                if delta==12:
                    obs["host"]["dedicated"]["mem"] = 66
                if delta==13:
                    obs["host"]["swap_pages"]["pswpout"] += 1
                if delta==14:
                    obs["worker_count"] = 1
        self.alter = changed
        self.assertEqual(main(["campaign","run","A"]),2)
        self.assertEqual(len(self.sent),1)
        self.assertIn("Paging changed",self.summary()["error"])
        self.assertEqual(self.summary()["release"],"unverified")
        self.assertIn("Unexpected activity",self.summary()["cleanup_error"])

    def test_ctrl_c_during_stream_and_changed_evidence(self):
        self.short()
        def cancel(obs):
            if len(self.sent)==2 and self.now==self.sent[-1]+1:
                signal.raise_signal(signal.SIGINT)
        self.alter = cancel
        self.assertEqual(main(["campaign","run","A"]),130)
        self.assertEqual(len(self.summary()["verified"]),1)
        label = self.summary()["verified"][0]
        (self.s.store.path/(label+"_result.json")).write_text("{}")
        self.assertEqual(main(["campaign","run","A","--resume"]),2)
        self.assertEqual(len(self.sent),2)

    def test_warm_resume(self):
        self.enterContext(patch.object(runner,"check_parent"))
        self.interrupt_at = 4
        self.assertEqual(main(["campaign","run","E"]),130)
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(main(["campaign","run","E","--resume"]),2)
        self.assertEqual(len(self.sent),97)
        self.assertEqual(self.bodies[3],self.bodies[4])
        rows,data,_,_ = runner.history("E")
        self.assertFalse(rows[3]["warm"])
        self.assertTrue(rows[4]["warm"])
        self.assertEqual(data["status"],"completed")

    def test_workbench_runs_every_case_and_resumes_mid_revision(self):
        self.enterContext(patch.object(runner,"check_parent"))
        self.enterContext(patch.object(runner,"check_running_cache"))
        self.interrupt_at = 104
        args = ["campaign","run","G","H"]
        self.assertEqual(main(args),130)
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(main(args+["--resume","--sleep"]),2)
        self.assertEqual(len(self.sent),289)
        self.assertEqual(self.bodies[103],self.bodies[104])
        self.assertEqual(main(["campaign","review","G","H","--brief"]),0)
        self.shutdown.assert_called_once_with()

    def test_workbench_combined_budget_and_prestart_refusal(self):
        self.enterContext(patch.object(runner,"check_parent"))
        with patch.object(runner,"check_running_cache",side_effect=RuntimeError("f16")):
            self.assertEqual(main(["campaign","run","G","H","--sleep"]),2)
        self.shutdown.assert_not_called()
        self.assertFalse(self.sent)
        with patch.object(runner,"check_running_cache"),patch.object(plans,"WORK_SECONDS",2020):
            self.assertEqual(main(["campaign","run","G","H"]),2)
            self.assertEqual(self.summary()["status"],"budget")
            self.assertLess(self.now-100,2020)
            self.assertEqual(runner.history("G")[1]["status"],"completed")
            self.assertLess(len(self.sent),288)

    def test_combined_shutdown(self):
        self.enterContext(patch.object(runner,"check_parent"))
        self.assertEqual(main(["campaign","run","E","O","--sleep"]),2)
        self.assertEqual(len(self.sent),111)
        self.assertEqual(main(["campaign","review","E","O"]),0)
        self.shutdown.assert_called_once_with()

    def test_pause_between_followups_and_resume_with_one_countdown(self):
        self.enterContext(patch.object(runner,"check_parent"))
        self.interrupt_at = 34
        self.assertEqual(main(["campaign","run","F","E","O"]),130)
        self.shutdown.assert_not_called()
        self.assertEqual(runner.history("F")[1]["status"],"completed")
        self.assertEqual(runner.history("E")[1]["status"],"paused")
        self.assertIsNone(runner.history("O")[1])
        self.assertEqual([p["campaign"] for p in runner.resume_preview(["F","E","O"],False)],["E","O"])
        self.assertEqual(main(["campaign","run","F","E","O","--resume","--sleep"]),2)
        self.shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent),144)
        self.assertEqual(self.bodies[33],self.bodies[34])
        self.assertEqual(main(["campaign","review","F","E","O","--brief"]),0)

    def test_wrong_A_seal_blocks_all_followups(self):
        with patch.object(runner,"history",return_value=([],dict(status="completed"),"changed",2)):
            for name in "FEOB":
                with self.assertRaisesRegex(RuntimeError,"reviewed campaign A"):
                    runner.check_parent(name)

    def test_paging_stop_blocks_resume_and_next(self):
        self.enterContext(patch.object(runner,"check_parent"))
        def page(obs):
            if self.sent:
                obs["host"]["swap_pages"]["pswpout"] += 1
        self.alter = page
        self.assertEqual(main(["campaign","run","F","E","--sleep"]),2)
        self.shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent),1)
        self.assertEqual(main(["campaign","run","F","E","--resume"]),2)
        self.assertEqual(len(self.sent),1)

    def test_refusal(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        for names in (["A"],["A","B"],["B","D"]):
            self.assertEqual(main(["campaign","run",*names,"--sleep"]),2)
        self.shutdown.assert_not_called()
        self.assertFalse(self.sent)

    def test_explicit_four_hour_continuation(self):
        cases = self.short()
        self.correct = True
        def shorten(obs):
            if len(self.sent)==1:
                self.s.deadline = self.sent[0]+300
        self.alter = shorten
        self.assertEqual(main(["campaign","run","A"]),2)
        data = self.summary()
        self.assertEqual(data["status"],"budget")
        self.assertEqual(len(self.sent),1)
        self.alter = lambda obs: None
        self.assertEqual(main(["campaign","run","A","--resume"]),0)
        self.assertEqual(self.sent_cases,cases)
        self.assertEqual(self.summary()["deadline_seconds"],data["elapsed"]+14400)
        self.assertEqual(main(["campaign","review","A"]),0)

    def test_pause_between_cases(self):
        cases = self.short()
        self.correct = True
        def cool(obs):
            if len(self.sent)==1 and self.now==self.sent[0]+9:
                signal.raise_signal(signal.SIGINT)
        self.alter = cool
        self.assertEqual(main(["campaign","run","A"]),130)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(main(["campaign","run","A","--resume"]),0)
        self.assertEqual(self.sent_cases,cases)
        self.assertEqual(self.summary()["deadline_seconds"],64800)

    def test_wrong_profile_never_starts(self):
        with patch.object(runner,"check_parent"):
            self.assertEqual(main(["campaign","run","B","--sleep"]),2)
        self.assertFalse(self.sent)
        self.shutdown.assert_not_called()

    def test_service_comparisons_and_headroom(self):
        self.short("profile")
        self.correct = True
        self.assertEqual(main(["campaign","run","A"]),0)
        self.mock_references()
        self.correct = False
        for n in ("B","C","D"):
            kv,attention = plans.PROFILES[n]
            self.inventory.return_value["service"]["unit_settings"].update(
                KV_CACHE_TYPE=kv,FLASH_ATTENTION="1" if attention else "0")
            def runtime(*args):
                return dict(self.settings(*args),kv=kv,flash=attention)
            with patch.object(evidence,"settings",side_effect=runtime):
                self.assertEqual(main(["campaign","run",n]),2)
                self.assertEqual(self.summary()["status"],"completed")
                self.assertEqual(main(["campaign","review",n]),0)
        with patch.object(runner,"history",return_value=(
                [dict(min_free_vram_bytes=4*1024**3)],dict(status="completed"),None,1)):
            with self.assertRaisesRegex(RuntimeError,"headroom"):
                runner.check_parent("C")


    def mock_references(self):
        original = runner.history
        def history(name):
            if name in ("A","F"):
                cases = [replace(c,group="primary") if c.group=="profile" else c
                         for c in plans.schedule("B") if (c.group=="profile")==(name=="A")]
                ref = [dict(result(c),prompt_sha256=plans.fingerprint(plans.messages(c,[])),
                            metrics=dict(prompt_eval_count=c.target)) for c in cases]
                return (ref,dict(status="completed"),
                        plans.SEAL_A if name=="A" else plans.SEAL_F,1)
            return original(name)
        self.enterContext(patch.object(runner,"history",side_effect=history))

    def mock_profiles(self):
        self.mock_references()
        self.events = []
        client = self.enterContext(patch.object(runner,"ProfileClient")).return_value
        def change(name):
            self.events.append(name)
            kv,attention = plans.PROFILES[name]
            self.inventory.return_value["service"]["unit_settings"].update(
                KV_CACHE_TYPE=kv,FLASH_ATTENTION=str(int(attention)))
        client.switch.side_effect = change
        client.restore.side_effect = lambda: self.events.append("restore")
        self.shutdown.side_effect = lambda: self.events.append("poweroff")
        def settings(*args):
            kv,attention = plans.PROFILES[self.s.plan["campaign"]]
            return dict(self.settings(*args),kv=kv,flash=attention)
        self.enterContext(patch.object(evidence,"settings",side_effect=settings))
        return client

    def test_q8_repeat_queue_restores_once_and_resumes_mid_history(self):
        self.mock_profiles()
        cache = self.enterContext(patch.object(runner,"check_running_cache"))
        def reference(name):
            rows = []
            for i,c in enumerate(plans.schedule(plans.REPEATS[name])):
                rows.append(dict(result(c),label=c.label(i),warm=c.warm,
                                 prompt_sha256=plans.fingerprint(plans.case_messages(c,[])) if c.turn<=1 else "other",
                                 metrics=dict(prompt_eval_count=c.target)))
            return rows
        self.enterContext(patch.object(runner,"check_parent",side_effect=reference))
        args = ["G8","H8","--temporary-profiles"]
        self.interrupt_at = 104
        self.assertEqual(main(["campaign","run",*args]),130)
        self.assertEqual(self.events,["B","restore"])
        self.assertEqual(self.summary()["release"],"verified")
        self.assertEqual(main(["campaign","preview",*args,"--resume","--brief"]),0)
        self.assertEqual(main(["campaign","run",*args,"--resume"]),2)
        self.assertEqual(self.events,["B","restore","B","restore"])
        self.assertEqual(len(self.sent),289)
        self.assertEqual(self.bodies[103],self.bodies[104])
        cache.assert_any_call("q8_0")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["campaign","review","G8","H8","--brief"]),0)
        self.assertIn("Q4 G to Q8 G8",out.getvalue())
        self.assertIn("16 complete session pairs",out.getvalue())
        self.assertIn("15 uninterrupted pairs",out.getvalue())
        self.assertIn("Ambiguous Java turn 12",out.getvalue())

    def test_q8_both_parents_required_before_connecting(self):
        with patch.object(runner,"ProfileClient") as client, patch.object(
                runner,"check_parent",side_effect=[[],RuntimeError("missing H")]):
            self.assertEqual(main(["campaign","run","G8","H8","--temporary-profiles","--sleep"]),2)
            client.assert_not_called()
        self.assertFalse(self.sent)
        self.shutdown.assert_not_called()

    def test_engineering_full_queue_pause_resume_and_review(self):
        client = self.mock_profiles()
        self.enterContext(patch.object(runner,"check_engineering"))
        self.enterContext(patch.object(runner,"check_running_cache"))
        self.interrupt_at = 89
        args = ["campaign","run","I","--temporary-profiles"]
        self.assertEqual(main(args),130)
        self.assertEqual(self.events,["B","restore"])
        self.assertEqual(self.summary()["release"],"verified")
        self.inventory.return_value["service"]["unit_settings"]["KV_CACHE_TYPE"]="q4_0"
        self.assertEqual(main(args+["--resume","--sleep"]),2)  # Simulated answers are empty.
        self.assertEqual(client.engineering_session.call_count,2)
        self.assertEqual(self.events,["B","restore","B","restore","poweroff"])
        self.assertEqual(len(self.sent),185)
        self.assertEqual(self.bodies[88],self.bodies[89])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["campaign","review","I","--brief"]),0)
        self.assertIn("Q4 I4A to Q8 I8A",out.getvalue())
        self.assertIn("Q4 high to Q8 high | 40 pairs",out.getvalue())
        self.assertIn("Q8 xhigh to Q8 dynamic | 12 pairs",out.getvalue())
        self.assertIn("xhigh to dynamic | 6 pairs",out.getvalue())
        self.assertIn("medium to high | 6 pairs",out.getvalue())

    def test_engineering_helper_refusal_is_prestart(self):
        client = self.mock_profiles()
        client.engineering_session.side_effect = RuntimeError("session refused")
        with patch.object(runner,"check_engineering"),patch.object(runner,"check_running_cache"):
            self.assertEqual(main(["campaign","run","I","--temporary-profiles","--sleep"]),2)
        self.assertEqual(self.events,["restore"])
        self.assertFalse(self.sent)
        self.shutdown.assert_not_called()

    def test_engineering_refuses_before_helper_or_poweroff(self):
        with patch.object(runner,"ProfileClient") as client, patch.object(runner,"check_running_cache"):
            self.assertEqual(main(["campaign","run","I","--temporary-profiles","--sleep"]),2)
            client.assert_not_called()
        self.shutdown.assert_not_called()
        self.assertFalse(self.sent)

    def test_combined_profiles(self):
        self.mock_profiles()
        args = ["B","C","D","--temporary-profiles"]
        self.assertEqual(main(["campaign","preview",*args,"--brief","--sleep"]),0)
        self.assertEqual(self.events,[])
        self.assertEqual(main(["campaign","run",*args,"--sleep"]),2)
        self.assertEqual(self.events,["B","C","D","restore","poweroff"])
        self.assertEqual(len(self.sent),168)
        self.assertEqual(main(["campaign","review","B","C","D","--brief"]),0)

    def test_attention_retry_uses_D_helper_and_preserves_resume(self):
        self.mock_profiles()
        args = ["campaign","run","D128","--temporary-profiles"]
        refs = [dict(result(c),prompt_sha256=plans.fingerprint(plans.messages(c,[])),
                     metrics=dict(prompt_eval_count=c.target)) for c in plans.schedule("C")]
        with patch.object(runner,"check_parent",return_value=refs):
            self.interrupt_at = 2
            self.assertEqual(main(args),130)
            # The simulated empty answers count as verified quality misses.
            self.assertEqual(main(args+["--resume"]),2)
            self.assertEqual(self.summary()["status"],"completed")
            self.assertEqual(self.events,["D","restore","D","restore"])
            self.assertEqual(self.bodies[1],self.bodies[2])
            self.assertEqual(len(self.sent),57)
            self.assertEqual(main(["campaign","review","D128","--brief"]),0)
        rows = runner.history("D128")[0]
        self.assertEqual(len(rows),56)
        with self.assertRaisesRegex(ValueError,"Unmatched profile"):
            evidence.profile_pairs(refs,rows)
        refs[0]["metrics"]["prompt_eval_count"]+=1
        with self.assertRaisesRegex(ValueError,"Unmatched profile"):
            evidence.profile_pairs(refs,rows,reduced_batch=True)
        self.shutdown.assert_not_called()

    def test_attention_retry_keeps_critical_stop_and_blocks_repeat(self):
        self.mock_profiles()
        self.minimum_at(1,1370460160)
        args = ["campaign","run","D128","--temporary-profiles"]
        with patch.object(runner,"check_parent"):
            self.assertEqual(main(args),2)
            self.assertIn("Free VRAM 1.28 GiB",self.summary()["error"])
            self.assertEqual(main(args+["--resume"]),2)
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.events,["D","restore"])
        self.shutdown.assert_not_called()

    def test_profile_pause_resume_skips_completed(self):
        self.short("profile")
        self.mock_profiles()
        args = ["campaign","run","B","C","D","--temporary-profiles"]
        self.interrupt_at = 4
        self.assertEqual(main(args+["--sleep"]),130)
        self.assertEqual(self.events,["B","C","restore","poweroff"])
        self.assertEqual(main(args+["--resume"]),2)
        self.assertEqual(self.events[4:],["C","D","restore"])
        self.assertEqual(len(self.sent),7)
        self.assertEqual(self.bodies[3],self.bodies[4])

    def test_headroom_stop_before_switch(self):
        self.short("profile")
        self.mock_profiles()
        self.minimum_at(1,4*1024**3)
        self.assertEqual(main(["campaign","run","B","C","D","--temporary-profiles","--sleep"]),2)
        self.assertEqual(self.events,["B","restore","poweroff"])
        self.assertEqual(len(self.sent),2)
        self.assertIsNone(runner.history("C")[1])

    def test_no_shutdown_on_first_switch_refusal(self):
        self.short("profile")
        client = self.mock_profiles()
        client.switch.side_effect = RuntimeError("Busy")
        self.assertEqual(main(["campaign","run","B","C","D","--temporary-profiles","--sleep"]),2)
        self.assertEqual(self.events,["restore"])
        self.assertFalse(self.sent)

    def test_refuse_unordered_profiles(self):
        for names in (["D","C"],["B","D"],["F"],["A","B"]):
            with self.assertRaises(ValueError):
                runner.validate_selection(names,True)
