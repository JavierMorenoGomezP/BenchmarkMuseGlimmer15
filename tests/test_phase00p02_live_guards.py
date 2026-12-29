import copy
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

from glimmerbench import first_run as live, phase00p02_live_guards as g
from glimmerbench import profile
import test_phase00p01_inventory as fixtures


class ClientAccounts(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.account = root / "client-user"
        self.account.write_text("owner\n")
        self.owner = root / "owner"
        self.home = root / "caller"
        self.uid = os.getuid()
        self.other = self.uid + 1
        self.qwen = self.owner / g.SMOKE
        self.qwen.parent.mkdir(parents=True)
        self.legacy = root / f"ollabench-{self.other}.lock"
        self.local = root / f"ollabench-{self.uid}.lock"
        self.enterContext(patch.object(g, "CLIENT_USER", self.account))
        self.enterContext(patch.object(g, "LEGACY_DIR", root))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.lookup = self.enterContext(patch.object(g.pwd, "getpwnam", return_value=SimpleNamespace(
            pw_uid=self.other, pw_dir=str(self.owner))))

    def test_preflight_and_admission_never_create_owner_files(self):
        self.assertEqual(len(g.lock_access_issues()), 2)
        with self.assertRaisesRegex(RuntimeError, "smoke.lock"), g.shared_locks():
            self.fail()
        self.assertFalse(any(f.exists() for f in (self.qwen, self.legacy, self.local)))
        self.qwen.touch()
        with self.assertRaisesRegex(RuntimeError, "owner or type"), g.shared_locks():
            self.fail()
        self.lookup.side_effect = KeyError
        with self.assertRaisesRegex(RuntimeError, "Unknown shared lock owner"), g.shared_locks():
            self.fail()

    def test_cross_account_uses_original_inodes_and_excludes_all_clients(self):
        self.qwen.touch()
        self.legacy.touch()
        own_smoke = self.home / g.SMOKE
        own_smoke.parent.mkdir(parents=True)
        own_smoke.touch()
        owned = {p.stat().st_ino for p in (self.qwen, self.legacy)}
        real_stat = os.fstat

        def fake_owner(fd):
            st = real_stat(fd)
            if st.st_ino in owned:
                return SimpleNamespace(st_uid=self.other, st_mode=st.st_mode)
            return st

        with patch.object(g.os, "fstat", side_effect=fake_owner):
            self.assertEqual(g.lock_access_issues(), [])
            self.assertFalse(self.local.exists())
            with g.shared_locks():
                for path in (self.qwen, self.legacy, own_smoke, self.local):
                    with path.open() as handle, self.assertRaises(BlockingIOError):
                        g.fcntl.flock(handle, g.fcntl.LOCK_EX | g.fcntl.LOCK_NB)
            self.legacy.unlink()
            with self.assertRaisesRegex(RuntimeError, "ollabench-"), g.shared_locks():
                self.fail()
            self.assertFalse(self.legacy.exists())

    def test_no_setting_keeps_original_same_account_paths(self):
        self.account.unlink()
        self.assertEqual(list(g.lock_files()), [(self.home / g.SMOKE, self.uid, False),
                                                (self.local, self.uid, True)])


class Guards(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.Desktop()
        fixture.setUp()
        self.base = fixture.sample
        self.base["memory_bytes"].update(SwapFree=100, SwapTotal=100)
        self.kernel = {k:0 for k in g.desktop.FAULTS}
        self.obs = dict(kernel=self.kernel, service=self.kernel.copy(), independent=False, worker_count=0, peers=[],
                        resident=[], host=copy.deepcopy(self.base))
        self.streaks = {}

    def check(self):
        return g.evaluate(self.obs, self.base, self.kernel, None, self.streaks)

    def test_idle_critical_and_warning_streaks(self):
        self.assertFalse(self.check())
        self.obs["host"]["dedicated"]["edge"] = 80
        for _ in range(2):
            self.assertTrue(self.check())
        with self.assertRaises(RuntimeError):
            self.check()
        self.obs["host"]["dedicated"]["edge"] = 90
        with self.assertRaises(RuntimeError):
            self.check()

    def test_hotspot_warning_boundary_and_reset(self):
        gpu = self.obs["host"]["dedicated"]
        for value in (95, 99.9, 94.9, 95, 95):
            gpu["junction"] = value
            self.assertEqual(bool(self.check()), value >= 95)
            self.assertEqual(g.recovered(self.obs, self.base), value < 95)
        with self.assertRaisesRegex(RuntimeError, "junction temperature"):
            self.check()

    def test_hotspot_immediate_stop_and_lower_driver_limit(self):
        gpu = self.obs["host"]["dedicated"]
        for value, critical in ((100, 110), (100, None), (93, 93)):
            gpu.update(junction=value, junction_crit=critical)
            with self.subTest(value=value, critical=critical), self.assertRaisesRegex(RuntimeError, "Critical"):
                self.check()

    def test_peers_identity_paging_and_faults(self):
        for key,value in (("peers",["127.0.0.1:99"]), ("resident",[{"name":"other"}]),
                          ("independent",True), ("kernel",None), ("service",{"kernel":1})):
            with self.subTest(key=key), patch.dict(self.obs,{key:value}), self.assertRaises(RuntimeError):
                self.check()
        self.obs["host"]["swap_pages"]["pswpout"] += 1
        with self.assertRaises(RuntimeError):
            self.check()

    def test_shared_locks_and_crash_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            q,old=root/"q.lock", root/"old.lock"
            q.touch()
            with g.shared_locks(q,old):
                for pair in ((q,old), (old,q)):
                    with self.assertRaises(BlockingIOError), g.shared_locks(*pair):
                        pass
            evidence=g.Evidence(root/"runs"/"first")
            evidence.admit()
            evidence.start({"boot":"old"})
            with self.assertRaises(RuntimeError):
                g.Evidence(evidence.root).admit()
            evidence.write("result",{"release":"verified"})
            with self.assertRaises(RuntimeError):
                evidence.admit()

    def test_ndjson_and_clipped_responses(self):
        row=dict(model=profile()["tag"], done=True, done_reason="stop", eval_count=8,
                 prompt_eval_count=32, message={"role":"assistant","content":"12"})
        for changes, answer in (({},True),({"done_reason":"length"},False)):
            data=json.dumps({**row, **changes}).encode()+b"\n"
            self.assertEqual(live.read_answer(io.BytesIO(data),time.monotonic())["answer"],answer)
        for data in (b"",b"{}",data+data):
            with self.assertRaises(ValueError):
                live.read_answer(io.BytesIO(data), time.monotonic())

    def test_release_requires_load_and_stable_recovery(self):
        s=live.Supervisor()
        s.kernel=self.kernel
        s.base=self.base
        s.deadline=time.monotonic()+300
        s.loaded=True
        def snapshot(end):
            s.last_sample=next(samples)
            return self.obs
        samples=iter([10,11,12,13])
        s.snapshot=snapshot
        self.assertEqual(s.cleanup(),"verified")
        self.obs["host"]["dedicated"]["used"]+=g.desktop.GIB
        self.assertFalse(g.recovered(self.obs,self.base))

    def test_stalled_worker_is_cancelled(self):
        s=live.Supervisor()
        child=s.ctx.Process(target=time.sleep,args=(60,))
        child.start()
        start=time.monotonic()
        s.stop_child(child)
        self.assertFalse(child.is_alive())
        self.assertLess(time.monotonic()-start,5)

    def test_deadline_and_lost_watchdog(self):
        s=live.Supervisor()
        s.deadline=s.last_sample=time.monotonic()
        with self.assertRaises(TimeoutError):
            s.snapshot(s.deadline)
        s.deadline+=20
        s.monitor=Mock()
        s.monitor.is_alive.return_value=False
        with self.assertRaises(RuntimeError):
            s.snapshot(s.deadline)


def fixture_monitor(pipe, parent):
    g.child_guard(parent)
    fixture = fixtures.Desktop()
    fixture.setUp()
    host = fixture.sample
    kernel = {k:0 for k in g.desktop.FAULTS}
    for index in range(16):
        active = 4 <= index <= 6
        host["dedicated"]["busy_pct"] = 20 if active else 0
        resident = [dict(name=profile()["tag"], digest=profile()["digest"], context_length=4096,
                         size=1000,size_vram=900)] if active else []
        pipe.send((time.monotonic(),dict(host=host, kernel=kernel, service=kernel,
                                         independent=False, worker_count=0, peers=[], resident=resident)))
        time.sleep(0.55)


def fixture_request(pipe, parent, body, *, socket_timeout):
    assert socket_timeout == 180
    g.child_guard(parent)
    pipe.send(("port",12345))
    if pipe.recv() != "start":
        return
    row=dict(model=body["model"], done=True, done_reason="stop", eval_count=8,
             prompt_eval_count=32, message={"role":"assistant","content":"12"})
    pipe.send(("result",live.read_answer(io.BytesIO(json.dumps(row).encode()+b"\n"),time.monotonic())))


class FirstQueueIntegration(unittest.TestCase):
    def test_complete_queue_and_refuse_second_attempt(self):
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            q=root/"q.lock"
            q.touch()
            lock=g.shared_locks
            instance=live.Supervisor()
            instance.store=g.Evidence(root/"runs"/live.first.ID)
            kernel={k:0 for k in g.desktop.FAULTS}
            inv=dict(blockers=[],current_kernel=kernel,previous_kernel=kernel)
            with patch.object(live,"Supervisor",return_value=instance), \
                 patch.object(g,"shared_locks",side_effect=lambda:lock(q,root/"old.lock")), \
                 patch.object(live.inventory,"inventory",return_value=inv), \
                 patch.object(live,"request",fixture_request), patch.object(g,"monitor",fixture_monitor), \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(live.run(),0)
                with self.assertRaises(RuntimeError):
                    live.run()
            result=json.loads((instance.store.path/"result.json").read_text())
            self.assertTrue(result["passed"])
            self.assertEqual(result["release"],"verified")


def crash_after_start(root):
    store=g.Evidence(Path(root))
    store.start({"boot":"fixture-before-reboot"})
    import os
    os._exit(9)


class InterruptedAttempt(unittest.TestCase):
    def test_persisted_start_survives_abrupt_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"runs"/"first"
            child=live.mp.get_context("spawn").Process(target=crash_after_start,args=(str(root),))
            child.start()
            child.join(5)
            self.assertEqual(child.exitcode,9)
            start,=root.glob("*/start.json")
            self.assertEqual(json.loads(start.read_text()),{"boot":"fixture-before-reboot"})
            self.assertFalse(start.with_name("result.json").exists())
            with self.assertRaises(RuntimeError):
                g.Evidence(root).admit()
