"""Offline reuse queue with a virtual second per watchdog sample."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import test_phase00p01_inventory as fixtures
from glimmerbench import first_run as live, paging, phase02p01_reuse as reuse, profile
from glimmerbench.__main__ import main


def stream(answer, **metrics):
    row = dict(model=profile()["tag"], done=True, done_reason="stop",
               prompt_eval_count=40, eval_count=8, load_duration=100_000_000,
               prompt_eval_duration=200_000_000, eval_duration=400_000_000,
               message=dict(role="assistant", content=answer))
    return io.BytesIO(json.dumps({**row, **metrics}).encode() + b"\n")


class ReusePlan(unittest.TestCase):
    def test_exact_fresh_requests_and_offline_sleep_preview(self):
        output = io.StringIO()
        with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                patch.object(reuse, "prerequisite", side_effect=AssertionError), redirect_stdout(output):
            self.assertEqual(main(["preview", reuse.ID, "--sleep"]), 0)
        plan = json.loads(output.getvalue())
        self.assertIn("120 seconds", plan["shutdown"])
        self.assertFalse(plan["live_enabled"])
        self.assertEqual((plan["max_requests"], plan["retries"], plan["chat_seconds"], plan["queue_seconds"]),
                         (3, 0, 180, 900))
        self.assertEqual(plan["model_digest"], profile()["digest"])
        self.assertEqual(plan["placement"], "automatic")
        self.assertEqual([c["expected_visible"] for c in plan["cases"]], ["12", "12", "20"])
        cold, same, changed = [c["request"] for c in plan["cases"]]
        self.assertEqual(cold, {**live.first.plan()["request"], "keep_alive": "3m"})
        self.assertEqual(json.dumps(cold), json.dumps(same))
        self.assertEqual(json.dumps(changed), json.dumps(cold).replace("range(7)", "range(9)").replace("3m", "5s"))
        self.assertEqual(len(changed["messages"]), 1)

    def test_runtime_metrics_and_interrupted_stream(self):
        baseline = live.read_answer(stream("12"), live.time.monotonic())
        self.assertIsNone(baseline["cached_prompt_tokens"])
        self.assertIsNone(baseline["visible_tokens"])
        self.assertEqual(baseline["load_seconds"], .1)
        self.assertEqual(baseline["metrics"]["prompt_reported_tps"], 200)
        self.assertEqual(baseline["metrics"]["generation_reported_tps"], 20)
        result = live.read_answer(stream("20", prompt_cached_count=0, visible_token_count=1,
                                         load_duration=None, eval_duration=0), live.time.monotonic(), "20")
        self.assertEqual(result["cached_prompt_tokens"], 0)
        self.assertEqual(result["visible_tokens"], 1)
        self.assertIsNone(result["load_seconds"])
        self.assertIsNone(result["metrics"]["generation_reported_tps"])
        self.assertTrue(result["answer"])
        with self.assertRaisesRegex(ValueError, "Missing terminal"):
            live.read_answer(stream("20", done=False), live.time.monotonic(), "20")


class QueueFixture(unittest.TestCase):
    def setUp(self):
        self.runs = Path(self.enterContext(tempfile.TemporaryDirectory())) / "runs"
        for part, run, key in ((paging.IGPU_IDLE, reuse.CONTROL, "CONTROL_FINGERPRINTS"),
                               (paging.IGPU_LOAD, reuse.PASS, "FINGERPRINTS")):
            path = self.runs / part / run
            path.mkdir(parents=True)
            data = run.encode()
            (path / "result.json").write_bytes(data)
            self.enterContext(patch.object(reuse, key, {"result.json": hashlib.sha256(data).hexdigest()}))
        self.enterContext(patch.object(live.guard, "ROOT", self.runs / live.first.ID))
        lock = self.runs / "client.lock"
        lock.touch()
        shared = live.guard.shared_locks
        self.enterContext(patch.object(live.guard, "shared_locks", side_effect=lambda: shared(lock, self.runs/"old")))
        self.enterContext(patch.object(paging, "display_outputs", return_value={"0x744c": 0, "0x164e": 1}))
        self.enterContext(patch("socket.socket", side_effect=AssertionError))
        self.enterContext(patch("subprocess.run", side_effect=AssertionError))
        self.enterContext(redirect_stdout(io.StringIO()))
        fixture = fixtures.Desktop()
        fixture.setUp()
        self.host = fixture.sample
        self.kernel = {k: 0 for k in live.guard.desktop.FAULTS}
        report = dict(blockers=[], previous_kernel=self.kernel, current_kernel=self.kernel)
        self.inventory = self.enterContext(patch.object(live.inventory, "inventory", return_value=report))
        self.now = 100
        self.sent = []
        self.answers = ["12", "12", "20"]
        self.expiry = 0
        self.alter = lambda obs: None
        self.s = live.Supervisor()
        self.s.ctx = Mock()
        self.s.ctx.Pipe.side_effect = self.pipe
        self.s.ctx.Process.side_effect = self.process
        self.enterContext(patch.object(live, "Supervisor", return_value=self.s))
        self.enterContext(patch.object(live.time, "monotonic", side_effect=lambda: self.now))

    def process(self, **kwargs):
        child = Mock()
        child.is_alive.return_value = True
        child.terminate.side_effect = lambda: setattr(child.is_alive, "return_value", False)
        return child

    def pipe(self, duplex=True):
        channel = Mock()
        if not duplex:
            channel.recv.side_effect = self.sample
        else:
            def dispatch(command):
                self.assertEqual(command, "start")
                label = self.s.plan["cases"][len(self.sent)]["label"]
                self.assertTrue((self.s.store.path / f"{label}_dispatch.json").exists())
                self.sent.append(self.now)
                keep = self.s.plan["cases"][len(self.sent)-1]["request"]["keep_alive"]
                self.expiry = self.now + {"5s": 5, "3m": 180}[keep]

            def receive():
                if not channel.send.called:
                    return "port", 12345
                index = len(self.sent) - 1
                expected = self.s.plan["cases"][index]["expected_visible"]
                reply = self.answers[index]
                if isinstance(reply, BaseException):
                    raise reply
                return "result", live.read_answer(stream(reply, prompt_cached_count=32 if index == 1 else None),
                                                  self.sent[-1], expected)
            channel.send.side_effect = dispatch
            channel.recv.side_effect = receive
        return channel, Mock()

    def sample(self):
        self.now += 1
        active = self.now < self.expiry
        host = deepcopy(self.host)
        host["dedicated"]["busy_pct"] = 20 if active and self.s.peer else 0
        model = dict(name=profile()["tag"], digest=profile()["digest"], context_length=self.s.expected_context)
        obs = dict(host=host, kernel=self.kernel, service=self.kernel, independent=False, peers=[],
                   resident=[model] if active else [], worker_count=int(active),
                   worker_identity=("42", "100") if active else None,
                   ollama_cgroup=dict(inode=1, pswpin=0, pswpout=0, swap_bytes=0, pgmajfault=0))
        self.alter(obs)
        return self.now, obs

    def summary(self):
        return json.loads((self.s.store.path / "result.json").read_text())


class ReuseQueue(QueueFixture):
    def test_success_and_one_shot(self):
        self.assertEqual(live.run(part=reuse.ID), 0)
        self.assertEqual(len(self.sent), 3)
        self.assertTrue(all(b - a >= 5 for a, b in zip(self.sent, self.sent[1:])))
        result = self.summary()
        self.assertTrue(result["hardware"] and result["answer"] and result["passed"])
        self.assertEqual(result["release"], "verified")
        self.assertEqual(result["release_budget_seconds"], 45)
        self.assertEqual([c["cached_prompt_tokens"] for c in result["cases"]], [None, 32, None])
        for case in result["cases"]:
            file = self.s.store.path / (case["label"] + "_result.json")
            self.assertEqual(json.loads(file.read_text()), case)
            self.assertLessEqual(case["first_visible_seconds"], case["request_seconds"])
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 3)

    def test_stale_changed_answer_is_quality_failure_only(self):
        self.answers[-1] = "12"
        with self.assertRaisesRegex(RuntimeError, "warm_changed"):
            live.run(part=reuse.ID)
        result = self.summary()
        self.assertTrue(result["hardware"])
        self.assertFalse(result["answer"] or result["passed"])
        self.assertEqual(result["release"], "verified")
        self.assertFalse(result["cases"][-1]["answer"])
        self.assertEqual(result["cases"][-1]["visible_integer"], "12")

    def test_hot_resident_checks_all_cooling_points(self):
        def warm(obs):
            if self.sent:
                obs["host"]["dedicated"]["mem"] = 65 if self.now - self.sent[-1] >= 121 else 66
        self.alter = warm
        with patch.object(live.policy, "cooling_decision", wraps=live.policy.cooling_decision) as checks:
            self.assertEqual(live.run(part=reuse.ID), 0)
        self.assertEqual([c.args[0] for c in checks.call_args_list],
                         [10] + list(range(3, 121, 3)) * 2)

    def test_hot_resident_stops_above_final_limit(self):
        def hot(obs):
            if self.sent:
                obs["host"]["cpu_c"] = 70.1
        self.alter = hot
        with self.assertRaisesRegex(RuntimeError, "cooling gate"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["release"], "verified")

    def test_loss_during_cooling_blocks_warm_dispatch(self):
        def lose(obs):
            if self.sent and self.now > self.sent[0] + 1:
                obs.update(resident=[], worker_count=0, worker_identity=None)
        self.alter = lose
        with self.assertRaisesRegex(RuntimeError, "lost or changed"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["hardware"])

    def test_replacement_during_warm_request_stops_and_cannot_verify_release(self):
        def replace(obs):
            if len(self.sent) == 2:
                obs["worker_identity"] = ("42", "101")
        self.alter = replace
        with self.assertRaisesRegex(RuntimeError, "lost or changed"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["release"], "unverified")

    def test_bad_digest_before_warm_dispatch(self):
        def replace(obs):
            if len(self.sent) == 1 and self.now == self.sent[0] + 5:
                obs["resident"][0]["digest"] = "other"
        self.alter = replace
        with self.assertRaisesRegex(RuntimeError, "resident identity"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 1)

    def test_interrupted_worker_waits_for_long_expiry(self):
        self.answers[1] = EOFError("stream interrupted")
        with self.assertRaises(EOFError):
            live.run(part=reuse.ID)
        result = self.summary()
        self.assertEqual(len(self.sent), 2)
        self.assertIn("EOFError", result["cases"][-1]["error"])
        self.assertIsNone(result["cases"][-1]["answer"])
        self.assertEqual(result["release"], "verified")
        self.assertGreaterEqual(self.now, self.sent[-1] + 183)
        self.assertIsNone(self.s.worker)

    def test_last_call_interrupted_before_short_expiry_confirmed(self):
        def retain(obs):
            if len(self.sent) == 3:
                self.expiry = self.sent[-1] + 180
        self.alter = retain
        self.answers[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=reuse.ID)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(self.summary()["release_budget_seconds"], 225)
        self.assertEqual(self.now - self.sent[-1], 183)

    def test_host_paging_during_cooling_blocks_next_call(self):
        def page(obs):
            if self.sent and self.now > self.sent[0] + 1:
                obs["host"]["swap_pages"]["pswpin"] = 1
        self.alter = page
        with self.assertRaisesRegex(RuntimeError, "Paging changed"):
            live.run(part=reuse.ID)
        self.assertEqual(self.summary()["paging_delta_at_stop"]["host_pages"]["pswpin"], 1)
        self.assertEqual(len(self.sent), 1)

    def test_pause_during_first_call(self):
        self.answers[0] = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            live.run(part=reuse.ID)
        self.assertEqual(self.summary()["status"], "paused")
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(len(self.sent), 1)

    def test_service_paging(self):
        def page(obs):
            if self.sent:
                obs["ollama_cgroup"]["pswpout"] = 1
        self.alter = page
        with self.assertRaisesRegex(RuntimeError, "cgroup paging"):
            live.run(part=reuse.ID)
        result = self.summary()
        self.assertEqual(result["paging_delta_at_stop"]["ollama_pages"]["pswpout"], 1)
        self.assertEqual(result["release"], "unverified")
        self.assertEqual(len(self.sent), 1)

    def test_lost_watchdog(self):
        def crash(obs):
            if self.sent:
                self.s.monitor.is_alive.return_value = False
        self.alter = crash
        with self.assertRaisesRegex(RuntimeError, "Watchdog exited"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["release"], "unverified")

    def test_request_deadline_despite_healthy_samples(self):
        def stall(obs):
            if self.sent and self.s.channel:
                self.s.channel.poll.return_value = False
                self.expiry = self.now + 180
        self.alter = stall
        with self.assertRaises(TimeoutError):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertFalse(self.summary()["cases"][0]["hardware"])
        self.assertEqual(self.summary()["release"], "verified")

    def test_short_remaining_queue_budget_refuses_dispatch(self):
        self.s.plan = reuse.plan()
        self.s.deadline = self.now + 230
        with self.assertRaises(TimeoutError):
            self.s.chat(self.s.plan["cases"][0]["request"])
        self.s.ctx.Process.assert_not_called()

    def test_whole_queue_deadline_caps_long_recovery(self):
        self.answers[0] = EOFError()
        def linger(obs):
            if self.sent:
                self.expiry = self.now + 180
                self.s.deadline = self.sent[0] + 12
        self.alter = linger
        with self.assertRaises(EOFError):
            live.run(part=reuse.ID)
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertEqual(self.now, self.s.deadline)

    def test_release_timeout_keeps_completed_scores(self):
        def linger(obs):
            if len(self.sent) == 3:
                self.expiry = self.now + 5
        self.alter = linger
        self.assertEqual(live.run(part=reuse.ID), 2)
        result = self.summary()
        self.assertTrue(result["hardware"] and result["answer"])
        self.assertEqual(result["release"], "unverified")
        self.assertFalse(result["passed"])
        self.assertEqual(self.now - self.sent[-1], 46)

    def test_missing_changed_or_extra_evidence_refuses_before_start(self):
        for part, run in ((paging.IGPU_IDLE, reuse.CONTROL), (paging.IGPU_LOAD, reuse.PASS)):
            path = self.runs / part / run
            file = path / "result.json"
            file.write_bytes(b"changed")
            with self.assertRaisesRegex(RuntimeError, "changed reviewed"):
                live.run(part=reuse.ID)
            file.write_bytes(run.encode())
            path.rename(path.with_name("unexpected"))
            with self.assertRaisesRegex(RuntimeError, run):
                live.run(part=reuse.ID)
            path.with_name("unexpected").rename(path)
        (self.runs / paging.IGPU_LOAD / "extra").mkdir()
        with self.assertRaisesRegex(RuntimeError, "unexpected run history"):
            live.run(part=reuse.ID)
        self.inventory.assert_not_called()
        self.assertFalse((self.runs / reuse.ID).exists())
        self.assertEqual(self.sent, [])
