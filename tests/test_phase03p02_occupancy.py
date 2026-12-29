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


class LookupFixture(QueueFixture):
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
            metrics = {"prompt_eval_count": self.s.active_case.get("target_input", 320), "eval_count": 700, **reply}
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


class OccupancyQueue(LookupFixture):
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

    def blank_after_first(self):
        if self.sent:
            raise live.paging.InactiveDisplay("Wake the display")
        return {"0x744c": 0, "0x164e": 1}

    def test_blank_during_admission_refuses_without_start(self):
        live.paging.display_outputs.side_effect = [
            {"0x744c": 0, "0x164e": 1}, live.paging.InactiveDisplay("inactive")]
        with self.assertRaises(live.paging.InactiveDisplay):
            live.run(part=occupancy.ID)
        self.assertFalse(self.sent)
        self.assertFalse(list(self.s.store.root.glob("*/start.json")))

    def test_display_wake_rechecks_cooling_before_single_next_dispatch(self):
        active = {"0x744c": 0, "0x164e": 1}
        blank = live.paging.InactiveDisplay("Wake the display")
        live.paging.display_outputs.side_effect = [active, active, blank, blank, active, active]
        self.replies[2] = dict(answer="0")
        with self.assertRaisesRegex(RuntimeError, "Incorrect"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 2)
        wait = json.loads(next(self.s.store.path.glob("*_display_wait.json")).read_text())
        wake = json.loads(next(self.s.store.path.glob("*_display_wake.json")).read_text())
        self.assertEqual(wake["monotonic"] - wait["monotonic"], 2)
        self.assertGreaterEqual(self.sent[1] - wake["monotonic"], 10)

    def test_display_timeout_preserves_previous_pass_and_skips_dispatch(self):
        live.paging.display_outputs.side_effect = self.blank_after_first
        with self.assertRaisesRegex(TimeoutError, "Display wake deadline"):
            live.run(part=occupancy.ID)
        wait = json.loads(next(self.s.store.path.glob("*_display_wait.json")).read_text())
        self.assertEqual(self.now - wait["monotonic"], 120)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(self.summary()["result"]["passed"], 1)

    def test_xtx_activation_ends_display_wait_immediately(self):
        active = {"0x744c": 0, "0x164e": 1}
        live.paging.display_outputs.side_effect = [
            active, active, live.paging.InactiveDisplay("inactive"), RuntimeError("XTX=1")]
        with self.assertRaisesRegex(RuntimeError, "XTX=1"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        wait = json.loads(next(self.s.store.path.glob("*_display_wait.json")).read_text())
        self.assertEqual(self.now - wait["monotonic"], 1)

    def test_display_wait_stops_on_lost_watchdog(self):
        def display():
            if self.sent:
                self.s.monitor.is_alive.return_value = False
            return self.blank_after_first()
        live.paging.display_outputs.side_effect = display
        with self.assertRaisesRegex(RuntimeError, "Watchdog exited"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["release"], "unverified")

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

    def transition(self, obs):
        if self.sent and self.now == self.expiry:
            obs.update(worker_count=1, worker_identity=("73", "1000"))

    def test_idle_transition_only_counts_time_after_worker_exit(self):
        self.alter = self.transition
        self.replies[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID)
        first, interrupted = self.summary()["cases"]
        self.assertTrue(first["passed"])
        self.assertEqual(first["release_worker_transition"], self.sent[0] + 5)
        self.assertGreaterEqual(self.sent[1] - self.sent[0], 5 + 1 + 3 + 10)
        self.assertEqual(interrupted["release"], "unverified")
        self.assertNotIn("release_worker_transition", interrupted)

    def busy_transition(self, obs):
        self.transition(obs)
        if self.sent and self.now == self.expiry:
            # At the second stop /api/ps was empty but the card was still
            # busy with ~411 MiB above the pre-dispatch baseline.
            gpu = obs["host"]["dedicated"]
            gpu.update(busy_pct=100, power_w=155, used=gpu["used"] + 430870528)

    def test_busy_expiry_waits_for_worker_exit_and_three_fully_idle_seconds(self):
        def recovering(obs):
            self.busy_transition(obs)
            if self.sent and self.expiry < self.now < self.expiry + 4:
                obs["host"]["dedicated"]["busy_pct"] = 20
        self.alter = recovering
        self.replies[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID)
        first = self.summary()["cases"][0]
        self.assertTrue(first["passed"])
        self.assertEqual(first["transition_busy_pct"], 100)
        self.assertGreaterEqual(self.sent[1] - self.sent[0], 5 + 4 + 3 + 10)

    def test_busy_expiry_does_not_extend_release_deadline(self):
        def busy(obs):
            self.busy_transition(obs)
            if self.sent and self.now > self.expiry:
                obs["host"]["dedicated"]["busy_pct"] = 100
        self.alter = busy
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("Deadline", self.summary()["cleanup_error"])
        self.assertEqual(self.now - self.sent[0], 46)
        self.assertEqual(len(self.sent), 1)

    def late_vram_transition(self, obs):
        self.transition(obs)
        if self.sent and self.now == self.expiry:
            obs["host"]["dedicated"].update(busy_pct=19, used=4363718656)

    def test_case_22_transition_waits_for_baseline_before_counting_idle(self):
        def settling(obs):
            self.late_vram_transition(obs)
            if self.sent and self.expiry < self.now < self.expiry + 4:
                obs["host"]["dedicated"]["used"] = self.host["dedicated"]["used"] + desktop.GIB//2 + 1
        self.alter = settling
        self.replies[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID)
        first = self.summary()["cases"][0]
        self.assertTrue(first["passed"])
        self.assertEqual(first["transition_vram_used_bytes"], 4363718656)
        self.assertEqual(first["transition_busy_pct"], 19)
        self.assertGreaterEqual(self.sent[1] - self.sent[0], 5 + 4 + 3 + 10)

    def test_busy_expiry_with_persistently_unrecovered_memory_stays_unverified(self):
        def excess(obs):
            self.late_vram_transition(obs)
            if self.sent and self.now > self.expiry:
                obs["host"]["dedicated"]["used"] = self.host["dedicated"]["used"] + desktop.GIB//2 + 1
        self.alter = excess
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertEqual(self.summary()["release"], "unverified")
        self.assertIn("Deadline", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_critical_vram_during_transition_still_stops(self):
        def critical(obs):
            self.late_vram_transition(obs)
            if self.sent and self.now == self.expiry:
                gpu = obs["host"]["dedicated"]
                gpu["used"] = gpu["total"] - 2 * desktop.GIB
        self.alter = critical
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("Critical memory", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_busy_expiry_without_next_observation_is_not_release(self):
        def lose_monitor(obs):
            self.busy_transition(obs)
            if self.sent and self.now == self.expiry:
                self.s.monitor.is_alive.return_value = False
        self.alter = lose_monitor
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("Watchdog exited", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_transition_worker_must_disappear_by_next_sample(self):
        def persistent(obs):
            if self.sent and self.now >= self.expiry:
                obs.update(worker_count=1, worker_identity=("73", "1000"))
        self.alter = persistent
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("persisted", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.now, self.expiry + 1)

    def test_reoccupation_after_transition_is_a_stop(self):
        def reappear(obs):
            self.transition(obs)
            if self.sent and self.now == self.expiry:
                self.expiry += 3
        self.alter = reappear
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("Residency returned", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_replacement_while_resident_still_fails(self):
        def replace(obs):
            if self.sent and self.now >= self.sent[0] + 2 and obs["resident"]:
                obs["worker_identity"] = ("73", "1000")
        self.alter = replace
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("lost or changed", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_competing_client_during_transition_still_fails(self):
        def peer(obs):
            self.transition(obs)
            if self.sent and self.now == self.expiry:
                obs["peers"] = ["127.0.0.1:50000"]
        self.alter = peer
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        self.assertIn("Competing", self.summary()["cleanup_error"])
        self.assertEqual(len(self.sent), 1)

    def test_above_cap_samples_are_logged_without_a_power_stop(self):
        readings = [282, 269, 248, 271, 281, 295, 275]

        def replay(obs):
            if len(self.sent) == 1 and self.s.dispatched and self.s.channel:
                i = self.now - self.sent[0] - 1
                obs["host"]["dedicated"]["power_w"] = readings[i]
                self.expiry = self.now + 5
                self.s.channel.poll.return_value = i == len(readings) - 1
        self.alter = replay
        self.replies[2] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID)
        first = self.summary()["cases"][0]
        self.assertTrue(first["passed"])
        self.assertEqual((first["peak_power_w"], first["over_cap_samples"]), (295, 4))

    def test_cap_change_still_stops_immediately(self):
        def change(obs):
            if self.sent:
                obs["host"]["dedicated"]["power_cap_w"] = 273
        self.alter = change
        with self.assertRaisesRegex(RuntimeError, "power or cooling"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)

    def test_missing_power_sensor_still_stops(self):
        def missing(obs):
            if self.sent:
                obs["host"]["dedicated"]["power_w"] = None
        self.alter = missing
        with self.assertRaisesRegex(RuntimeError, "power or cooling"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)

    def test_three_thermal_warnings_still_stop_under_high_power(self):
        def hot(obs):
            if self.sent:
                obs["host"]["dedicated"].update(power_w=295, junction=95)
                if self.s.channel:
                    self.s.channel.poll.return_value = False
        self.alter = hot
        with self.assertRaisesRegex(RuntimeError, "junction temperature"):
            live.run(part=occupancy.ID)
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn("power above", self.summary()["error"])

    def fresh_supervisor(self):
        self.sent.clear()
        self.bodies.clear()
        self.inventory.reset_mock()
        self.alter = lambda obs: None
        fresh = type(self.s)()
        fresh.ctx = self.s.ctx
        self.s = live.Supervisor.return_value = fresh

    def reviewed_stop(self):
        # Build the first three historical attempts, all stopped at case 4.
        def fail_fourth(obs):
            if len(self.sent) == 4 and self.now == self.expiry:
                self.transition(obs)
                obs["worker_identity"] = None
        self.alter = fail_fourth
        with self.assertRaisesRegex(RuntimeError, "Unverified release"):
            live.run(part=occupancy.ID)
        result = self.summary()
        self.assertEqual(result["cleanup_error"], "RuntimeError: Worker changed during release")
        original = self.s.store.path.rename(self.s.store.root / occupancy.ORIGINAL_STOP)
        start = json.loads((original / "start.json").read_text())
        start["plan"]["limits"]["consecutive_over_cap_stop"] = 3
        start["plan"]["limits"]["warning_critical_c"]["junction"] = [100, 105]
        start["plan"].pop("thermal_policy")
        start["plan"].pop("power_policy")
        start["plan"].pop("measured_power")
        (original / "start.json").write_text(json.dumps(start))
        first_hash = occupancy.evidence_digest(original)
        second = self.s.store.root / occupancy.SECOND_STOP
        second.mkdir()
        start["plan"].update(cases=start["plan"]["cases"][3:], max_requests=33,
                             resume_from=original.name, resume_sha256=first_hash, carried_cases=3)
        (second / "start.json").write_text(json.dumps(start))
        result.update(cases=result["cases"][3:], resume_from=original.name, carried_cases=3,
                      attempted_this_run=1)
        case, = result["cases"]
        (second / "result.json").write_text(json.dumps(result))
        (second / (case["label"] + "_result.json")).write_text(json.dumps(case))
        second_hash = occupancy.evidence_digest(second)
        path = self.s.store.root / occupancy.POWER_RUN
        path.mkdir()
        start["plan"].update(resume_from=second.name, resume_sha256=second_hash)
        (path / "start.json").write_text(json.dumps(start))
        result.update(resume_from=second.name, release="verified", cleanup_error=None, error=occupancy.POWER_STOP)
        case.update(release="verified", cleanup_error=None, error=occupancy.POWER_STOP, hardware=False, answer=None)
        (path / "result.json").write_text(json.dumps(result))
        (path / (case["label"] + "_result.json")).write_text(json.dumps(case))
        (path / "samples.jsonl").write_text("fixture")
        self.enterContext(patch.dict(occupancy.REVIEWED, {original.name: first_hash,
                                                          second.name: second_hash,
                                                          path.name: occupancy.evidence_digest(path)}))
        # Generate the fourth attempt through the actual queue with the
        # virtual watchdog. It verifies 18 more cases, then stops at case 22.
        self.fresh_supervisor()
        def fail_22(obs):
            if len(self.sent) == 19 and self.now == self.expiry:
                self.transition(obs)
                obs["worker_identity"] = None
        self.alter = fail_22
        latest = occupancy.RELEASE_RUN
        earlier = {k: v for k, v in occupancy.REVIEWED.items() if k not in (latest, occupancy.DISPLAY_RUN)}
        with patch.dict(occupancy.REVIEWED, earlier, clear=True), patch.object(occupancy, "CARRIED", 3), \
                patch.object(occupancy, "REVIEWED_STOP", occupancy.POWER_RUN):
            with self.assertRaisesRegex(RuntimeError, "Unverified release"):
                live.run(part=occupancy.ID, resume=occupancy.POWER_RUN)
        self.assertEqual(self.summary()["result"]["passed"], 21)
        path = self.s.store.path.rename(self.s.store.root / latest)
        occupancy.REVIEWED[latest] = occupancy.evidence_digest(path)
        self.fresh_supervisor()
        # The fifth attempt verified every dispatch, then failed the display
        # check during the gap between case 29 and case 30.
        def display():
            if len(self.sent) == 8:
                raise RuntimeError(occupancy.DISPLAY_STOP.removeprefix("RuntimeError: "))
            return {"0x744c": 0, "0x164e": 1}
        earlier[latest] = occupancy.REVIEWED[latest]
        with patch.dict(occupancy.REVIEWED, earlier, clear=True), patch.object(occupancy, "CARRIED", 21), \
                patch.object(occupancy, "REVIEWED_STOP", latest), \
                patch.object(live.paging, "display_outputs", side_effect=display):
            with self.assertRaisesRegex(RuntimeError, "Display comparison"):
                live.run(part=occupancy.ID, resume=latest)
        self.assertEqual(self.summary()["result"]["passed"], 29)
        path = self.s.store.path.rename(self.s.store.root / occupancy.DISPLAY_RUN)
        occupancy.REVIEWED[path.name] = occupancy.evidence_digest(path)
        self.fresh_supervisor()
        return path

    def test_offline_resume_preview_skips_29_and_retains_bounds(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["preview", occupancy.ID, "--resume", occupancy.REVIEWED_STOP, "--sleep"]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["max_requests"], 7)
        self.assertEqual(data["carried_cases"], 29)
        self.assertEqual(data["cases"][0]["label"], "ctx32768_in10240_middle_high")
        self.assertEqual(data["display_wait_seconds"], 120)
        self.assertEqual(data["release_policy"], "occupancy-release-v4")
        self.assertNotIn("repeat_rule", data)
        self.assertEqual(data["power_policy"], "occupancy-power-v2")
        self.assertEqual(data["limits"]["power_cap_w"], 272)
        self.assertEqual(data["limits"]["warning_critical_c"]["junction"], [95, 100])
        self.assertNotIn("consecutive_over_cap_stop", data["limits"])
        self.assertNotIn("three consecutive over-cap samples", data["stop_on"])
        self.assertEqual(data["cases"], occupancy.preview(occupancy.plan())["cases"][29:])
        self.assertEqual(data["queue_seconds"], 5400)
        self.assertEqual(data["retries"], 0)
        self.assertIn("120 seconds", data["shutdown"])
        self.inventory.assert_not_called()

    def test_linked_resume_runs_7_once_and_reviews_combined_cases(self):
        previous = self.reviewed_stop()
        before = occupancy.evidence_digest(previous)
        self.assertEqual(main(["review", occupancy.ID]), 2)
        self.alter = self.late_vram_transition
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", occupancy.ID, "--resume", occupancy.REVIEWED_STOP, "--sleep"]), 0)
            self.assertEqual(main(["run", occupancy.ID, "--resume", occupancy.REVIEWED_STOP, "--sleep"]), 2)
        shutdown.assert_called_once_with()
        self.inventory.assert_called_once()
        self.assertEqual(len(self.sent), 7)
        self.assertEqual(self.bodies[0], occupancy.plan()["cases"][29]["request"])
        self.assertEqual(occupancy.evidence_digest(previous), before)
        attempts = [p for p in previous.parent.iterdir() if p.name not in occupancy.REVIEWED]
        self.assertEqual(len(attempts), 1)
        data = json.loads((attempts[0] / "result.json").read_text())
        self.assertTrue(data["passed"])
        self.assertEqual(len(data["cases"]), 7)
        self.assertEqual(data["resumed_at_case"], "ctx32768_in10240_middle_high")
        self.assertTrue(all(c["transition_busy_pct"] == 19 for c in data["cases"]))
        self.assertEqual(data["result"]["passed"], 36)
        self.assertEqual(len(data["matched_efforts"]), 16)
        self.assertEqual(len(list(attempts[0].glob("*_dispatch.json"))), 7)
        self.assertEqual(main(["review", occupancy.ID]), 0)
        (previous / "samples.jsonl").write_text("changed")
        self.assertEqual(main(["review", occupancy.ID]), 2)

    def test_display_stop_cannot_hide_a_dispatch_or_incomplete_pass(self):
        previous = self.reviewed_stop()
        unexpected = previous / "ctx32768_in10240_middle_high_dispatch.json"
        unexpected.write_text("{}")
        occupancy.REVIEWED[previous.name] = occupancy.evidence_digest(previous)
        with self.assertRaisesRegex(RuntimeError, "dispatch history"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        unexpected.unlink()
        result = json.loads((previous / "result.json").read_text())
        result["cases"][-1]["passed"] = False
        (previous / "result.json").write_text(json.dumps(result))
        occupancy.REVIEWED[previous.name] = occupancy.evidence_digest(previous)
        with self.assertRaisesRegex(RuntimeError, "Incomplete prior pass"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.inventory.assert_not_called()
        self.assertFalse(self.sent)

    def test_resume_refuses_modified_evidence_before_inventory_or_shutdown(self):
        previous = self.reviewed_stop()
        (previous / "samples.jsonl").write_text("changed")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", occupancy.ID, "--resume", occupancy.REVIEWED_STOP, "--sleep"]), 2)
        shutdown.assert_not_called()
        self.inventory.assert_not_called()
        self.assertFalse(self.sent)
        self.assertEqual({p.name for p in previous.parent.iterdir()}, set(occupancy.REVIEWED))

    def test_resume_refuses_changed_original_even_with_intact_second_stop(self):
        previous = self.reviewed_stop()
        (previous.parent / occupancy.ORIGINAL_STOP / "result.json").write_text("{}")
        with self.assertRaisesRegex(RuntimeError, "changed"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.inventory.assert_not_called()
        self.assertFalse(self.sent)

    def test_resume_refuses_old_id_and_inconsistent_lineage(self):
        previous = self.reviewed_stop()
        with self.assertRaises(ValueError):
            live.run(part=occupancy.ID, resume=occupancy.ORIGINAL_STOP)
        with self.assertRaises(ValueError):
            live.run(part=occupancy.ID, resume=occupancy.SECOND_STOP)
        with self.assertRaises(ValueError):
            live.run(part=occupancy.ID, resume=occupancy.POWER_RUN)
        with self.assertRaises(ValueError):
            live.run(part=occupancy.ID, resume=occupancy.RELEASE_RUN)
        start = json.loads((previous / "start.json").read_text())
        start["plan"]["resume_sha256"] = "wrong"
        (previous / "start.json").write_text(json.dumps(start))
        occupancy.REVIEWED[previous.name] = occupancy.evidence_digest(previous)
        with self.assertRaisesRegex(RuntimeError, "lineage"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.inventory.assert_not_called()
        self.assertFalse(self.sent)

    def test_resume_requires_verified_release_after_power_stop(self):
        previous = self.reviewed_stop().parent / occupancy.POWER_RUN
        result = json.loads((previous / "result.json").read_text())
        result["release"] = result["cases"][0]["release"] = "unverified"
        (previous / "result.json").write_text(json.dumps(result))
        occupancy.REVIEWED[previous.name] = occupancy.evidence_digest(previous)
        with self.assertRaisesRegex(RuntimeError, "unverified recovery"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.inventory.assert_not_called()
        self.assertFalse(self.sent)

    def test_resume_cannot_skip_admission_or_retry_a_second_stop(self):
        self.reviewed_stop()
        self.inventory.return_value["blockers"] = ["unreviewed fault"]
        with self.assertRaisesRegex(RuntimeError, "unreviewed fault"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.assertFalse(self.sent)
        self.inventory.return_value["blockers"] = []
        self.replies[1] = EOFError()
        with self.assertRaises(EOFError):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.assertEqual(self.summary()["result"]["passed"], 29)
        self.assertEqual(self.summary()["result"]["attempted"], 30)
        self.assertFalse(self.summary()["passed"])
        with self.assertRaisesRegex(RuntimeError, "history"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.assertEqual(len(self.sent), 1)

    def test_resume_refuses_unknown_or_absent_parent(self):
        with self.assertRaises(ValueError):
            live.run(part=occupancy.ID, resume="unknown")
        with self.assertRaises(ValueError):
            live.run(part=allocation.ID, resume=occupancy.REVIEWED_STOP)
        with self.assertRaisesRegex(RuntimeError, "history"):
            live.run(part=occupancy.ID, resume=occupancy.REVIEWED_STOP)
        self.inventory.assert_not_called()
