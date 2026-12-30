"""Offline large-window occupancy, conditional admission and durable evidence."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from glimmerbench import desktop, first_run as live, phase06p01_expansion as phase, queue
from glimmerbench.__main__ import main
from test_phase03p02_occupancy import LookupFixture, stream


class ExpansionPlan(unittest.TestCase):
    def test_preview_and_real_lookup_tables(self):
        for flag in ([], ["--sleep"]):
            out = io.StringIO()
            with patch("socket.socket", side_effect=AssertionError), patch("subprocess.run", side_effect=AssertionError), \
                    patch.object(phase, "prerequisite", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(main(["preview", phase.ID, *flag]), 0)
            p = json.loads(out.getvalue())
            self.assertFalse(p["live_enabled"])
            self.assertEqual("120 seconds" in p["shutdown"], bool(flag))
            self.assertEqual([p[k] for k in ("base_requests", "max_requests", "retries", "release_seconds",
                                             "queue_seconds", "reserve_tokens")], [36, 48, 0, 45, 86400, 512])
            self.assertNotIn("output_tokens", p)
            self.assertEqual(p["configuration"], "large-occupancy-v2")
            self.assertEqual(p["chat_seconds"], 14708)
            self.assertEqual(p["contexts"], [196608, 262144, 524288, 1048576])
            self.assertEqual(len({s["label"] for s in p["cases"]}), 48)
        for i, ctx in enumerate(p["contexts"]):
            for j, fill in enumerate((25, 50, 75)):
                target = ctx*fill//100
                upper = target * 1001 // 1000
                allowance = ctx - upper - 512
                self.assertGreater(allowance, 16384)
                start = i*12 + j*4
                block = p["cases"][start:start+4]
                self.assertCountEqual([c["effort"] for c in block], ["low", "medium", "high", "xhigh"])
                self.assertEqual(len({c["prompt_sha256"] for c in block}), 1)
                for spec in block:
                    self.assertEqual(spec["target_input"], target)
                    self.assertEqual(spec["conditional"], ctx == 1048576)
                    self.assertEqual(spec["chat_seconds"], 300+(upper+199)//200+(allowance+59)//60)
                    body = phase.request(spec)
                    self.assertEqual(body["options"], dict(num_ctx=ctx, num_predict=allowance, temperature=0,
                                                           num_batch=512, seed=7900))
                    self.assertFalse(body["truncate"])
                    self.assertEqual(body["think"], spec["effort"])
                    self.assertEqual(body["keep_alive"], "5s")
                text = body["messages"][0]["content"]
                self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), spec["prompt_sha256"])
                rows = text.splitlines()[2:-2]
                self.assertLessEqual(abs(len(rows)*7 + 182 - target), 4)
                self.assertEqual(len({line[:6] for line in rows}), len(rows))
                key, value = rows[len(rows)//2].rstrip(",").split(": ")
                self.assertTrue(text.endswith(f"print(values[{key}])"))
                self.assertEqual(spec["expected_visible"], value)
        with self.assertRaises(RuntimeError):
            phase.request(dict(spec, prompt_sha256="changed"))

    def test_dynamic_cap_and_input_boundary(self):
        for spec in phase.plan()["cases"][::4]:
            opts = spec["request"]["options"]
            cap = opts["num_predict"]
            upper = opts["num_ctx"] - cap - 512
            row = dict(label=spec["label"], requested_context=opts["num_ctx"], target_input=spec["target_input"],
                       output_allowance=cap, submission=spec["expected_visible"], tool_calls=False,
                       normal_stop=True, metrics=dict(prompt_eval_count=upper, eval_count=cap-1, done_reason="stop"))
            phase.assess(row, [])
            self.assertTrue(row["answer"])
            row["metrics"]["eval_count"] = cap
            phase.assess(row, [])
            self.assertEqual(row["quality"]["outcome"], "length")
            row["metrics"]["eval_count"] = cap+1
            with self.assertRaisesRegex(RuntimeError, "generation count"):
                phase.assess(row, [])
            row["metrics"].update(eval_count=20000, prompt_eval_count=upper+1)
            with self.assertRaisesRegex(RuntimeError, "occupancy"):
                phase.assess(row, [])
            row["output_allowance"] = 16384
            with self.assertRaisesRegex(RuntimeError, "allowance"):
                phase.assess(row, [])
            opts["num_predict"] = 16384
            with self.assertRaisesRegex(RuntimeError, "allowance"):
                phase.request(spec)
        with self.assertRaises(ValueError):
            phase.output_allowance(1024, 1024)

    def test_long_stream_is_consumed_without_saving_oversized_submission(self):
        case = phase.plan()["cases"][0]
        cap = case["request"]["options"]["num_predict"]
        chunk = json.loads(stream("", done=False).readline())
        chunk["message"]["thinking"] = "x"
        encoded = (json.dumps(chunk) + "\n").encode()
        tail = stream(case["expected_visible"], eval_count=40001).read()
        response = live.read_answer(io.BytesIO(encoded*40000 + tail), live.time.monotonic(),
                                    expected=None, max_output=cap)
        self.assertEqual(response["submission"], case["expected_visible"])
        self.assertTrue(response["thinking"])
        oversized = live.read_answer(stream("1"*32000), live.time.monotonic(), expected=None, max_output=cap)
        self.assertIsNone(oversized["submission"])
        self.assertIsNone(oversized["visible_integer"])

    def test_missing_and_changed_prior_evidence(self):
        with tempfile.TemporaryDirectory() as d, patch.object(phase.previous, "prerequisite"):
            root = Path(d)
            path = root / phase.previous.ID / phase.PREVIOUS
            with self.assertRaisesRegex(RuntimeError, phase.PREVIOUS):
                phase.prerequisite(root)
            path.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "changed"):
                phase.prerequisite(root)

    def test_projection_uses_worst_matched_loss_and_strict_floors(self):
        rows = [dict(requested_context=c["request"]["options"]["num_ctx"], fill_percent=c["fill_percent"],
                     effort=c["effort"], hardware=True, comparison_verified=True, input_verified=True,
                     release="verified", headroom=True, min_free_vram_bytes=6*desktop.GIB,
                     min_available_ram_bytes=12*desktop.GIB) for c in phase.plan()["cases"][:36]]
        def gate():
            return phase.million_gate(rows, phase.MILLION)
        self.assertTrue(gate()["allow"])
        rows[-1]["min_free_vram_bytes"] = 5*desktop.GIB
        self.assertEqual(gate()["vram"]["projected_bytes"], 3*desktop.GIB)
        self.assertFalse(gate()["allow"])
        rows[-1]["min_free_vram_bytes"] += 1
        self.assertTrue(gate()["allow"])
        rows[-2]["min_available_ram_bytes"] = 10*desktop.GIB
        self.assertEqual(gate()["ram"]["projected_bytes"], 6*desktop.GIB)
        self.assertFalse(gate()["allow"])
        rows[-2]["min_available_ram_bytes"] = None
        with self.assertRaisesRegex(RuntimeError, "measurements"):
            gate()
        rows[-1]["release"] = "unverified"
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            gate()
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            phase.million_gate(rows[:-1], phase.MILLION)


class ExpansionQueue(LookupFixture):
    def setUp(self):
        super().setUp()
        self.inventory.return_value.update(model=dict(model_context=phase.MILLION, serving_context=32768),
                                          service=dict(unit_settings={"CONTEXT_LENGTH": "32768"}))
        self.cases = phase.plan()["cases"]
        self.replies = {i: dict(answer=c["expected_visible"], prompt_eval_count=c["target_input"]+1)
                        for i,c in enumerate(self.cases, 1)}
        self.prior = self.enterContext(patch.object(phase, "prerequisite", return_value=phase.PREVIOUS))
        self.settings = self.enterContext(patch.object(phase.matched, "runtime_settings",
            side_effect=lambda *args: dict(n_ctx=[self.s.expected_context]*2, n_batch=[512]*2, n_ubatch=[512]*2,
                                           prompt_tokens=self.replies[len(self.sent)]["prompt_eval_count"])))

    def test_all_tiers_with_durable_gate_and_one_countdown(self):
        def monitor(obs):
            if self.s.expected_context == phase.MILLION:
                gate = json.loads((self.s.store.path/"million_gate.json").read_text())
                self.assertTrue(gate["allow"])
                self.assertGreaterEqual(len(self.s.case_results), 36)
        self.alter = monitor
        shutdown = Mock()
        out = io.StringIO()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)), redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 0)
        shutdown.assert_called_once_with()
        self.assertEqual(self.bodies, [phase.request(c) for c in self.cases])
        self.assertEqual(self.s.ctx.Process.call_args.kwargs["kwargs"]["socket_timeout"], 8585)
        self.assertIn("48/48 verified", out.getvalue())
        self.assertIn("1M  admitted", out.getvalue())
        self.assertIn("786,433", out.getvalue())
        self.assertIn("785,658", out.getvalue())
        self.assertIn("48,493", out.getvalue())
        self.assertEqual(self.summary()["result"]["correct"], 48)
        self.assertEqual(main(["review", phase.ID]), 0)
        (self.s.store.path / "million_gate.json").write_text('{"allow":true}')
        self.assertEqual(main(["review", phase.ID]), 2)
        with self.assertRaisesRegex(RuntimeError, "already exists"):
            live.run(part=phase.ID)

    def test_512k_has_headroom_but_projection_blocks_1m(self):
        def memory(obs):
            if self.sent and self.now == self.sent[-1]+1:
                gpu = obs["host"]["dedicated"]
                free = 4 if self.s.expected_context == 524288 else 5
                gpu["used"] = gpu["total"] - free*desktop.GIB
        self.alter = memory
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["run", phase.ID]), 0)
        self.assertEqual(len(self.sent), 36)
        self.assertEqual(max(b["options"]["num_ctx"] for b in self.bodies), 524288)
        self.assertIn("1M  skipped", out.getvalue())
        self.assertIn("36/36 verified", out.getvalue())
        data = self.summary()
        self.assertTrue(data["comparison_verified"])
        self.assertEqual(data["result"]["million_gate"]["vram"]["projected_bytes"], 2*desktop.GIB)
        self.assertEqual(main(["review", phase.ID]), 0)
        (self.s.store.path / "ctx1048576_fake_dispatch.json").write_text("{}")
        self.assertEqual(main(["review", phase.ID]), 2)

    def test_model_limit_and_quality_misses(self):
        self.inventory.return_value["model"]["model_context"] = 524288
        self.replies[1].update(answer="0")
        self.replies[4].update(answer="", done_reason="length", eval_count=146895)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 36)
        data = self.summary()
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["result"]["correct"], 34)
        self.assertEqual(data["result"]["million_gate"]["reasons"], ["model context below 1M"])
        self.assertEqual(data["result"]["by_effort"]["xhigh"]["length"], 1)
        self.assertEqual(main(["review", phase.ID]), 0)

    def test_unexpected_runtime_cap_stops_and_records_counts(self):
        self.replies[1].update(answer="", done_reason="length", eval_count=16384)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.summary()["result"]["verified"], 0)
        self.assertIn("16384 generated, 146895 requested", self.summary()["error"])
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(main(["review", phase.ID]), 2)

    def test_prompt_size_is_measured(self):
        self.replies[1]["prompt_eval_count"] = 32768
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Unverified occupancy", self.summary()["error"])
        self.assertEqual(self.summary()["release"], "verified")
        self.assertEqual(main(["review", phase.ID]), 2)

    def test_mismatched_counts_within_tolerance(self):
        self.replies[2]["prompt_eval_count"] += 1
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.summary()["result"]["verified"], 1)

    def test_low_headroom_stops_before_gate(self):
        self.minimum_at(25, 3 * desktop.GIB)
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertEqual(len(self.sent), 25)
        self.assertFalse((self.s.store.path / "million_gate.json").exists())
        self.assertEqual(self.summary()["result"]["verified"], 24)

    def test_prerequisite_failure_has_no_poweroff(self):
        self.prior.side_effect = RuntimeError("Missing evidence")
        shutdown = Mock()
        with patch.object(live, "run_queue", side_effect=lambda parts, **kw: queue.run_queue(
                parts, shutdown=shutdown, **kw)):
            self.assertEqual(main(["run", phase.ID, "--sleep"]), 2)
        self.assertFalse(self.sent)
        self.inventory.assert_not_called()
        shutdown.assert_not_called()

    def test_model_below_512k_refused_before_start(self):
        self.inventory.return_value["model"]["model_context"] = 262144
        self.assertEqual(main(["run", phase.ID]), 2)
        self.assertFalse(self.sent)
        self.assertFalse(self.s.store.path.exists())
