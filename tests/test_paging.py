import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from glimmerbench import first_run, paging


class PagingTests(unittest.TestCase):
    def test_plans(self):
        idle = paging.plan(paging.IDLE, True)
        load = paging.plan(paging.LOAD)
        self.assertNotIn("request",idle)
        self.assertEqual(idle["max_requests"],0)
        self.assertIn("120 seconds",idle["shutdown"])
        self.assertEqual(load["max_requests"],1)
        self.assertEqual(load["request"], paging.first.plan()["request"])

    def test_service_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"memory.current").write_text("123")
            (root/"memory.swap.current").write_text("456")
            stats=root/"memory.stat"
            stats.write_text("pswpin 2\npswpout 3\npgmajfault 9\n")
            result=paging.service_sample(root)
            self.assertEqual([result[k] for k in paging.COUNTERS],[2,3,9])
            self.assertEqual(result["swap_bytes"],456)
            stats.write_text("pgmajfault 0")
            with self.assertRaises(KeyError):
                paging.service_sample(root)

    def test_control_can_never_dispatch(self):
        s=first_run.Supervisor()
        s.plan=paging.plan(paging.IDLE)
        s.kernel=s.base={}
        s.last_sample=2
        def snapshot(end):
            s.last_sample += 1
            return {}
        with tempfile.TemporaryDirectory() as tmp:
            s.store.path=Path(tmp)
            s.snapshot=snapshot
            with patch.object(s.ctx,"Process",side_effect=AssertionError), patch.object(first_run.guard,"evaluate",return_value=[]), patch.object(first_run.guard,"recovered",return_value=True):
                s.execute(paging.IDLE)
            s.sample_file.close()
            self.assertEqual(s.result["idle_seconds"],30)
            self.assertFalse((s.store.path/"dispatch.json").exists())

    def test_successor_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs=Path(tmp)
            previous=runs/paging.repeat.ID/paging.PREVIOUS
            previous.mkdir(parents=True)
            (previous/"result.json").write_bytes(b"fixture")
            with patch.object(paging,"FILES",{"result.json":hashlib.sha256(b"fixture").hexdigest()}):
                self.assertEqual(paging.prerequisites(paging.IDLE,runs,"boot"),paging.PREVIOUS)
                with self.assertRaises(RuntimeError):
                    paging.prerequisites(paging.LOAD,runs,"boot")
                control=runs/paging.IDLE/"control"
                control.mkdir(parents=True)
                (control/"start.json").write_text(json.dumps({"boot":"boot","plan":{"id":paging.IDLE}}))
                result=dict(passed=True,release="verified",status="completed",result={"idle_seconds":30.2})
                (control/"result.json").write_text(json.dumps(result))
                self.assertEqual(paging.prerequisites(paging.LOAD,runs,"boot"),"control")
                with self.assertRaises(RuntimeError):
                    paging.prerequisites(paging.LOAD,runs,"new")
                (control/"result.json").write_text(json.dumps({**result,"release":"unverified"}))
                with self.assertRaises(RuntimeError):
                    paging.prerequisites(paging.LOAD,runs,"boot")

    def test_service_swap_stops_even_when_host_sample_has_no_delta(self):
        import time
        from unittest.mock import Mock
        s=first_run.Supervisor()
        s.plan=paging.plan(paging.LOAD)
        now=time.monotonic()
        s.last_sample=now-2
        s.deadline=now+3
        s.monitor=Mock()
        s.reader=Mock()
        group={"inode":1,"pswpin":0,"pswpout":100,"pgmajfault":20,"swap_bytes":0}
        obs={"host":{"swap_pages":{"pswpin":0,"pswpout":101}},"ollama_cgroup":group}
        s.reader.recv.side_effect=[(now-1,obs),(now,{**obs,"ollama_cgroup":{**group,"pswpout":102}})]
        s.snapshot(s.deadline)
        with self.assertRaisesRegex(RuntimeError,"cgroup paging"):
            s.snapshot(s.deadline)
        self.assertEqual(s.paging_delta["ollama_pages"]["pswpout"],2)
        self.assertEqual(s.paging_delta["host_pages"]["pswpout"],0)

    def test_idle_window_restarts_after_busy_sample(self):
        from unittest.mock import Mock
        import test_phase00p01_inventory as fixtures
        fixture = fixtures.Desktop()
        fixture.setUp()
        s = first_run.Supervisor()
        s.plan = paging.plan(paging.LOAD)
        s.store = Mock()
        s.ctx = Mock()
        s.ctx.Pipe.return_value = (Mock(), Mock())
        kernel = {k:0 for k in first_run.guard.desktop.FAULTS}
        report = {"current_kernel":kernel, "previous_kernel":kernel,
                  "blockers":[first_run.guard.desktop.GPU_IDLE_ISSUE],
                  "host":{"dedicated":{"busy_pct":1}}}
        samples = []
        def snapshot(end):
            elapsed = len(samples)
            samples.append(elapsed)
            if elapsed > 41:
                self.fail("Quiet window never completed")
            s.last_sample = 100 + elapsed
            base = fixture.sample
            return dict(host={**base,"dedicated":{**base["dedicated"],"busy_pct":int(elapsed == 10)}},
                        resident=[],worker_count=0,peers=[],independent=False,kernel=kernel,service=kernel)
        s.snapshot = snapshot
        with patch.object(paging,"prerequisites"), patch.object(first_run.inventory,"inventory",return_value=report):
            s.admit([paging.LOAD])
        self.assertEqual(samples[-1], 41)

    def test_wait_cannot_hide_other_blockers(self):
        import test_phase00p01_inventory as fixtures
        fixture = fixtures.Desktop()
        fixture.setUp()
        base = fixture.sample
        for busy, ram, workers in [(None,12,0),(1,3,0),(1,12,1)]:
            host={**base,"dedicated":{**base["dedicated"],"busy_pct":busy},
                  "memory_bytes":{**base["memory_bytes"],"MemAvailable":ram*1024**3}}
            obs=dict(host=host,resident=[],worker_count=workers,peers=[])
            self.assertFalse(first_run.guard.recovered(obs,base,waiting_for_gpu=True))

    def test_display_repeats_keep_original_settings(self):
        for old,new in ((paging.IDLE,paging.IGPU_IDLE),(paging.LOAD,paging.IGPU_LOAD)):
            a,b=paging.plan(old),paging.plan(new)
            for key in ("request","max_requests","queue_seconds","control_seconds","quiet_baseline_seconds",
                        "chat_seconds","release_seconds","idle_window_search_seconds","stop_on"):
                self.assertEqual(a.get(key),b.get(key))
        self.assertIn(paging.IGPU_IDLE,paging.IDLE_PARTS)

    def test_igpu_display_condition(self):
        with tempfile.TemporaryDirectory() as tmp:
            drm=Path(tmp)
            for card,device,state in (("card2","0x164e","enabled"),("card1","0x744c","disabled")):
                (drm/card/"device").mkdir(parents=True)
                (drm/card/"device/device").write_text(device)
                connector=drm/(card+"-HDMI-A-1")
                connector.mkdir()
                (connector/"enabled").write_text(state)
            self.assertEqual(paging.display_outputs(drm),{"0x164e":1,"0x744c":0})
            (drm/"card2-HDMI-A-1/enabled").write_text("disabled")
            (drm/"card2-HDMI-A-1/status").write_text("connected")
            with self.assertRaisesRegex(paging.InactiveDisplay, "iGPU=0, XTX=0.*card2-HDMI-A-1"):
                paging.display_outputs(drm)
            (drm/"card1-HDMI-A-1/enabled").write_text("enabled")
            with self.assertRaisesRegex(RuntimeError, "iGPU=0, XTX=1") as failure:
                paging.display_outputs(drm)
            self.assertNotIsInstance(failure.exception, paging.InactiveDisplay)
            (drm/"card1-HDMI-A-1/enabled").write_text("disabled")
            (drm/"card2-HDMI-A-1/status").write_text("disconnected")
            with self.assertRaisesRegex(RuntimeError, "No connected iGPU"):
                paging.display_outputs(drm)
            (drm/"card1-HDMI-A-1/enabled").write_text("unknown")
            with self.assertRaisesRegex(RuntimeError, "Unknown display"):
                paging.display_outputs(drm)
            (drm/"card1-HDMI-A-1/enabled").unlink()
            with self.assertRaises(FileNotFoundError):
                paging.display_outputs(drm)

    def test_old_control_cannot_unlock_display_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs=Path(tmp)
            load=runs/paging.LOAD/paging.LAST_LOAD
            load.mkdir(parents=True)
            (runs/paging.IDLE/"old-control").mkdir(parents=True)
            with patch.object(paging,"LOAD_FILES",{}):
                self.assertEqual(paging.prerequisites(paging.IGPU_IDLE,runs,"boot"),paging.LAST_LOAD)
                with self.assertRaises(RuntimeError):
                    paging.prerequisites(paging.IGPU_LOAD,runs,"boot")
