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
    def test_preview_offline(self):
        for names,count in [(["A","E","O"],[280,72,12]),(["B"],[24]),(["C"],[24]),(["D"],[24])]:
            out = io.StringIO()
            with patch("socket.socket",side_effect=AssertionError),patch("subprocess.run",side_effect=AssertionError), \
                    patch.object(plans,"prerequisite",side_effect=AssertionError),redirect_stdout(out):
                self.assertEqual(main(["campaign","preview",*names,"--sleep"]),0)
            data = json.loads(out.getvalue())
            self.assertEqual([len(d["cases"]) for d in data],count)
            for name,d in zip(names,data):
                self.assertEqual(d["queue_seconds"],64800 if name=="A" else 14400)
                self.assertFalse(d["live_enabled"])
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
            self.expiry = self.now+(180 if c.keep else 5)
            self.bodies.append(self.s.ctx.Process.call_args.kwargs["args"][2])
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

    def short(self):
        cases = [plans.Case("primary","logic_simple_1",2048),plans.Case("primary","documents_complex_1",8192)]
        self.enterContext(patch.object(plans,"schedule",return_value=cases))
        return cases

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
        self.assertEqual(main(["campaign","run","A","--resume"]),0)
        self.assertEqual(self.sent_cases,cases+[cases[1]])
        self.assertEqual(main(["campaign","review","A"]),0)
        self.assertEqual(main(["campaign","run","A","--resume","--sleep"]),2)
        self.shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent),3)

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
        self.assertEqual(len(self.sent),73)
        self.assertEqual(self.bodies[3],self.bodies[4])
        rows,data,_,_ = runner.history("E")
        self.assertFalse(rows[3]["warm"])
        self.assertTrue(rows[4]["warm"])
        self.assertEqual(data["status"],"completed")

    def test_combined_shutdown(self):
        self.enterContext(patch.object(runner,"check_parent"))
        self.assertEqual(main(["campaign","run","E","O","--sleep"]),2)
        self.assertEqual(len(self.sent),84)
        self.assertEqual(main(["campaign","review","E","O"]),0)
        self.shutdown.assert_called_once_with()

    def test_paging_stop_blocks_resume_and_next(self):
        self.short()
        def page(obs):
            if self.sent:
                obs["host"]["swap_pages"]["pswpout"] += 1
        self.alter = page
        self.assertEqual(main(["campaign","run","A","E","--sleep"]),2)
        self.shutdown.assert_called_once_with()
        self.assertEqual(len(self.sent),1)
        self.assertEqual(main(["campaign","run","A","E","--resume"]),2)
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
        self.short()
        self.correct = True
        self.assertEqual(main(["campaign","run","A"]),0)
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
