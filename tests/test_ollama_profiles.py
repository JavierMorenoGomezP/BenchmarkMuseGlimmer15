"""Profile service simulation. Never invoke pkexec, systemctl or the actual unit."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools import ollama_profiles as helper


class TemporaryProfiles(unittest.TestCase):
    def setUp(self):
        self.drop = Path(self.enterContext(tempfile.TemporaryDirectory()))/"unit.d"/"test.conf"
        self.enterContext(patch.object(helper,"DROP",self.drop))
        self.enterContext(patch.object(helper,"command",side_effect=AssertionError))
        self.enterContext(patch.object(helper,"check_process"))
        self.initial = {helper.KV:"q4_0","OLLAMA_NO_CLOUD":"1"}
        self.active = self.initial.copy()
        self.pid = 42
        self.actions = []
        def systemctl(*args):
            self.actions.append(args[0])
            if args[0]=="daemon-reload":
                self.active = self.initial.copy()
                if self.drop.exists():
                    for line in self.drop.read_text().splitlines()[1:]:
                        key,value = line.split('"')[1].split("=")
                        self.active[key] = value
            elif args==("try-restart",helper.UNIT):
                self.pid+=1
            else:
                raise AssertionError(args)
        self.enterContext(patch.object(helper,"systemctl",side_effect=systemctl))
        self.enterContext(patch.object(helper,"settings",side_effect=lambda:self.active.copy()))
        self.idle = self.enterContext(patch.object(helper,"idle_pid",side_effect=lambda:self.pid))
        # Pretend only the fixture directory is administrator-owned.
        original = Path.lstat
        def lstat(path):
            info = original(path)
            if path==self.drop.parent:
                return Mock(st_uid=0,st_mode=info.st_mode)
            return info
        self.enterContext(patch.object(Path,"lstat",lstat))

    def test_restore_after_all_profiles(self):
        conn = Mock()
        conn.recv.side_effect = [b"B",b"C",b"D",b"restore"]
        helper.serve(conn)
        self.assertEqual(self.actions,["daemon-reload","try-restart"]*4)
        self.assertFalse(self.drop.exists())
        self.assertEqual(self.active,self.initial)
        conn.sendall.assert_called_with(b"restored")

    def test_engineering_q4_then_one_q8_switch_and_restore(self):
        conn = Mock()
        conn.recv.side_effect = [b"I",b"B",b"restore"]
        helper.serve(conn)
        self.assertGreater(conn.settimeout.call_args.args[0],16*3600)
        self.assertEqual([c.args[0] for c in conn.sendall.call_args_list],[b"ready",b"ok",b"restored"])
        self.assertEqual(self.actions.count("try-restart"),2)
        self.assertEqual(self.active,self.initial)

    def test_engineering_disallows_other_profiles_and_repeated_extension(self):
        for commands in ([b"I",b"C"],[b"I",b"I"],[b"I",b"B",b"C"],[b"I",b"B",b"B"]):
            conn = Mock()
            conn.recv.side_effect = commands
            with self.assertRaises(RuntimeError):
                helper.serve(conn)
            self.assertFalse(self.drop.exists())
            self.assertEqual(self.active,self.initial)

    def test_one_q8_switch_covers_the_entire_workbench(self):
        conn = Mock()
        conn.recv.side_effect = [b"B",b"restore"]
        helper.serve(conn)
        self.assertGreater(conn.settimeout.call_args.args[0],295*60)
        self.assertEqual(self.actions.count("try-restart"),2)
        conn.sendall.assert_called_with(b"restored")

    def test_restore_waits_only_for_transient_residency(self):
        session = helper.Profiles()
        session.switch(b"B")
        self.idle.side_effect = [helper.ResidentBusy(),self.pid,self.pid+1]
        with patch.object(helper.time,"sleep") as sleep:
            session.restore()
        sleep.assert_called_once_with(1)
        self.assertEqual(self.active,self.initial)
        self.assertFalse(session.dirty)

    def test_restore_refuses_persistent_residency_or_replaced_process(self):
        session = helper.Profiles()
        session.switch(b"B")
        self.idle.side_effect = helper.ResidentBusy()
        with patch.object(helper.time,"monotonic",side_effect=[0,30]), self.assertRaises(helper.ResidentBusy):
            session.restore()
        self.idle.side_effect = [helper.ResidentBusy(),self.pid+1]
        with patch.object(helper.time,"sleep"), self.assertRaisesRegex(RuntimeError,"changed"):
            session.restore()
        self.assertEqual(self.actions.count("try-restart"),1)
        self.assertTrue(session.dirty)

    def test_disconnect_and_invalid_requests_restore(self):
        for command in (b"",b"D",b"other"):
            conn = Mock()
            conn.recv.side_effect = [b"B",command]
            if command:
                with self.assertRaises(RuntimeError):
                    helper.serve(conn)
            else:
                helper.serve(conn)
            self.assertFalse(self.drop.exists())
            self.assertEqual(self.active,self.initial)

    def test_busy_before_restart_removes_only_own_drop_in(self):
        session = helper.Profiles()
        session.switch(b"B")
        self.idle.side_effect = RuntimeError("foreign worker")
        with self.assertRaises(RuntimeError):
            session.restore()
        self.assertEqual(self.actions.count("try-restart"),1)
        self.assertFalse(self.drop.exists())

    def test_never_replace_existing_admin_drop_in(self):
        self.drop.parent.mkdir(mode=0o755)
        self.drop.write_text("owner configuration")
        with self.assertRaises(FileExistsError):
            helper.Profiles().switch(b"B")
        self.assertEqual(self.drop.read_text(),"owner configuration")
        self.assertFalse(self.actions)

    def test_reject_unknown_starting_profile(self):
        self.active[helper.KV]="f16"
        with self.assertRaises(RuntimeError):
            helper.Profiles()
        self.assertFalse(self.actions)
