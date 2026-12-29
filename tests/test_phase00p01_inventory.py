import copy
import hashlib
import unittest
from unittest.mock import patch

from glimmerbench import desktop, metadata, profile, phase00p01_inventory as preflight


class Metadata(unittest.TestCase):
    def setUp(self):
        self.p = profile()
        self.p["template_sha256"] = hashlib.sha256(b"fixture-template").hexdigest()
        self.enterContext(patch.object(metadata, "profile", return_value=self.p))
        self.details = {"format":"gguf", "quantization_level":"Q4_K_S"}
        self.data = {
            "tags":{"models":[{"name":self.p["tag"], "digest":self.p["digest"], "details":self.details}]},
            "show":{"details": self.details, "model_info":{"general.architecture":"muse-glimmer",
                    "muse-glimmer.context_length":1048576, "general.parameter_count":27854794240},
                    "template":"fixture-template", "capabilities":["completion", "thinking"],
                    "thinking":{"values":self.p["advertised_efforts"], "default":"xhigh"},
                    "serving_context_length":32768},
            "version":{"version":self.p["runtime"]}, "ps":{"models":[]}}

    def test_idle_identity_and_wrong_build(self):
        report, issues = metadata.inspect(self.data.__getitem__)
        self.assertEqual(issues, [])
        self.assertNotEqual(report["model_context"], report["serving_context"])
        self.data["tags"]["models"][0]["digest"] = "0"*64
        self.data["ps"]["models"].append({})
        _, issues = metadata.inspect(self.data.__getitem__)
        self.assertEqual(set(issues), {"Changed digest", "Resident model"})

    def test_malformed_and_remote(self):
        for key, value in [("thinking", None), ("model_info", {}), ("capabilities", "thinking completion"),
                           ("serving_context_length", True)]:
            data = copy.deepcopy(self.data)
            data["show"][key] = value
            with self.assertRaises((ValueError, KeyError, TypeError)):
                metadata.inspect(data.__getitem__)
        self.data["show"]["remote_host"] = "other"
        self.assertTrue(metadata.inspect(self.data.__getitem__)[1])

    def test_transport_allowlist(self):
        with patch("http.client.HTTPConnection", side_effect=AssertionError):
            for route in ("chat", "generate", "pull", "https://example.com"):
                with self.assertRaises(ValueError):
                    metadata.read_metadata(route)


class Desktop(unittest.TestCase):
    def setUp(self):
        self.sample = {
            "kernel":profile()["kernel"],
            "dedicated":dict(device="0x744c", driver="amdgpu", total=24*desktop.GIB, used=desktop.GIB,
                             busy_pct=0, power_cap_w=272, power_w=50, clock="auto", fan_mode=2,
                             edge=40, junction=50, mem=55),
            "integrated":dict(device="0x164e", driver="amdgpu", edge=40),
            "memory_bytes":dict(MemAvailable=24*desktop.GIB, SwapTotal=1, SwapFree=1),
            "cpu_c":50, "cpu_crit":None, "psi_full_avg10":0, "disk_free_bytes":desktop.GIB,
            "swap_pages":{"pswpin":0,"pswpout":0}}

    def test_resources_identity_and_sensor_loss(self):
        self.assertEqual(desktop.concerns(self.sample), [])
        for group, key, value in [
            ("dedicated","device","0x164e"), ("dedicated","edge",80), ("dedicated","junction",None),
            ("dedicated","edge_crit",39), ("dedicated","used",21*desktop.GIB),
            ("dedicated","busy_pct",60), ("integrated","edge",95),
            ("memory_bytes","MemAvailable",6*desktop.GIB)]:
            case = copy.deepcopy(self.sample)
            case[group][key] = value
            self.assertTrue(desktop.concerns(case), key)
        self.sample["psi_full_avg10"] = 5
        self.assertTrue(desktop.concerns(self.sample))

    def test_competing_client_and_listener(self):
        def probe(*args):
            if args[0] == "systemctl":
                return ("ActiveState=active\nMainPID=1\nEnvironment=OLLAMA_NO_CLOUD=1 "
                        "OLLAMA_KV_CACHE_TYPE=q4_0 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1")
            if "-ltn" in args:
                return "LISTEN 0 4096 0.0.0.0:11434 0.0.0.0:*"
            return "0 0 127.0.0.1:11434 127.0.0.1:23456"
        with patch.object(desktop, "command", side_effect=probe), patch.object(desktop, "read", return_value="ollama"):
            report, issues = desktop.service()
        self.assertFalse(report["loopback"])
        self.assertEqual(report["established"], 1)
        self.assertEqual(len(issues), 2)

    def test_no_metadata_without_verified_listener(self):
        with patch.object(preflight.guards, "lock_access_issues", return_value=["shared lock unavailable"]), \
             patch.object(desktop, "service", return_value=({"active":True, "loopback":False}, ["listener"])), \
             patch.object(desktop, "sample", return_value=self.sample), \
             patch.object(desktop, "journal", return_value=None), \
             patch.object(preflight, "components", side_effect=PermissionError), \
             patch.object(metadata, "inspect", side_effect=AssertionError):
            data = preflight.inventory()
        self.assertFalse(data["live_enabled"])
        self.assertIn("listener", data["blockers"])
        self.assertIn("shared lock unavailable", data["blockers"])
        self.assertTrue(any("Permission denied" in item for item in data["blockers"]))
        for label in ("current_kernel", "recent_service", "previous_kernel"):
            self.assertIn(label + " journal visibility needs review", data["blockers"])
        self.assertNotIn("model", data)


class TelemetryWake(unittest.TestCase):
    def test_active_device_needs_no_wake(self):
        with patch.object(desktop, "gpu", return_value={"state":"active"}), \
             patch.object(desktop, "sample", return_value={"dedicated":dict(power_w=10,edge=35,junction=40,mem=40,busy_pct=0)}), \
             patch.object(desktop.os, "open", side_effect=AssertionError):
            self.assertEqual(desktop.awake_sample()["dedicated"]["busy_pct"], 0)

    def test_rejects_wrong_suspended_device(self):
        with patch.object(desktop, "gpu", return_value={"state":"suspended","driver":"other"}), \
             patch.object(desktop.os, "open", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                desktop.awake_sample()
