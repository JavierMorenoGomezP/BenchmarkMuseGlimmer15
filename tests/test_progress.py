from contextlib import redirect_stdout
from datetime import datetime
import io
import unittest
from unittest.mock import patch

from glimmerbench import progress, first_run as live, phase02p01_reuse as reuse
from test_phase02p01_reuse import QueueFixture


class Estimates(unittest.TestCase):
    def test_calendar_days_relative_to_queue_start(self):
        start = datetime(2026, 12, 31, 23, 58)
        for seconds, expected in ((60,"23:59"),(180,"00:01 +1"),(86580,"00:01 +2"),(172980,"00:01 +3")):
            self.assertEqual(progress.finish_time(start.date(),start.timestamp(),seconds),expected)

    def test_first_eta_then_weighted_correction_and_carried_prefix(self):
        cases = [dict(target_input=16384,effort="low"),dict(target_input=98304,effort="high",
                request={"options":{"num_predict":36000}})]
        plan = dict(id="test",estimated_minutes=[5,15],cases=cases)
        start = datetime(2026, 12, 31, 23, 55).timestamp()
        out = io.StringIO()
        with patch.object(progress.time,"time",side_effect=[start,start,start+120]), \
                patch.object(progress.time,"monotonic",side_effect=[0,0,120]),redirect_stdout(out):
            eta = progress.Progress(plan,3)
            eta.announce(0,"small")
            eta.announce(1,"large")
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0],"[4/5] small | ETA 00:05 +1")
        self.assertGreater(eta.seconds[1],5*eta.seconds[0])
        self.assertTrue(lines[1].startswith("[5/5] large | ETA "))
        self.assertGreater(lines[1].split("ETA ")[1],"00:05 +1")


class Cooling(QueueFixture):
    def test_hot_finish_mandatory_hold_even_if_next_sample_is_cold(self):
        def warm(obs):
            if self.sent and self.now == self.sent[-1]+1:
                obs["host"]["dedicated"]["junction"] = 85.01 if len(self.sent)==1 else 85
        self.alter = warm
        self.assertEqual(live.run(part=reuse.ID),0)
        self.assertEqual(self.sent[1]-self.sent[0],1+20+3+1)
        self.assertEqual(self.sent[2]-self.sent[1],1+3+1)

    def test_hot_timeout_and_one_orange_notice(self):
        def warm(obs):
            if self.sent:
                obs["host"]["dedicated"].update(junction=86,mem=66)
                obs["host"]["cpu_c"] = 65.5
        self.alter = warm
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaisesRegex(RuntimeError,"cooling gate failed after 140s"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent),1)
        text = out.getvalue()
        self.assertEqual(text.count("\033[38;5;208m"),1)
        self.assertIn("Cooling 32s",text)
        self.assertIn("GPU junction 86°C",text)
        self.assertIn("GPU memory 66°C",text)
        self.assertIn("CPU 65.5°C",text)
        self.assertNotIn("iGPU ",text)

    def test_watchdog_during_mandatory_wait(self):
        def warm(obs):
            if self.sent:
                obs["host"]["dedicated"]["junction"] = 87
                if self.now == self.sent[0]+8:
                    obs["host"]["swap_pages"]["pswpin"] = 1
        self.alter = warm
        with self.assertRaisesRegex(RuntimeError,"Paging changed"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent),1)

    def test_orange_after_30_and_continue_below_66(self):
        def warm(obs):
            if len(self.sent)==1 and self.now <= self.sent[0]+34:
                obs["host"]["integrated"]["edge"] = 66
        self.alter = warm
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(live.run(part=reuse.ID),0)
        self.assertIn("Cooling 33s | iGPU 66°C",out.getvalue())
        self.assertEqual(self.sent[1]-self.sent[0],1+36+1)

    def test_temperature_rebound_before_dispatch(self):
        def rebound(obs):
            if self.sent and self.now == self.sent[0]+5:
                obs["host"]["cpu_c"] = 66
        self.alter = rebound
        with self.assertRaisesRegex(RuntimeError,"rebounded"):
            live.run(part=reuse.ID)
        self.assertEqual(len(self.sent),1)
