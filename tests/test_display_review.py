import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from glimmerbench import display_review as review


class DisplayReview(unittest.TestCase):
    def setUp(self):
        boot = "a" * 32
        self.init = {"MESSAGE": "[drm] Initialized amdgpu 3.64.0 for 0000:0e:00.0 on minor 2",
                     "__MONOTONIC_TIMESTAMP": "7429000", "_BOOT_ID": boot}
        self.event = {"MESSAGE": "amdgpu 0000:0e:00.0: [drm] REG_WAIT timeout 1us * 100000 tries "
                                 "- optc31_disable_crtc line:145",
                      "_BOOT_ID": boot, "__CURSOR": "event-A", "__MONOTONIC_TIMESTAMP": "7637000"}
        self.rows = [self.init, self.event]
        self.counts = {k:int(k == "GPU/display") for k in review.desktop.FAULTS}
        self.enterContext(patch.object(review.desktop, "gpu", return_value={"pci":"0000:0e:00.0", "driver":"amdgpu"}))
        self.enterContext(patch.object(review.desktop.platform, "release", return_value=review.profile()["kernel"]))
        self.enterContext(patch.object(review.desktop, "read", return_value=boot))
        self.enterContext(patch.object(review.time, "monotonic", return_value=600))
        self.enterContext(patch.object(review.desktop, "journal", return_value=self.counts))
        self.enterContext(patch.object(review.desktop, "command", side_effect=lambda *a: "\n".join(map(json.dumps,self.rows))))
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(review, "REVIEW", Path(root)/"reviews"/"display.json"))

    def test_requires_matching_saved_review(self):
        entry = review.candidate(self.counts)
        self.assertIsNotNone(entry)
        self.assertFalse(review.recorded(entry))
        review.record()
        self.assertTrue(review.recorded(entry))
        self.event["__CURSOR"] = "event-B"
        self.assertFalse(review.recorded(review.candidate(self.counts)))
        review.REVIEW.write_text("{")
        self.assertFalse(review.recorded(entry))

    def test_changed_device_time_boot_and_other_faults_block(self):
        for fields in ({"MESSAGE":self.event["MESSAGE"].replace("0e:00", "03:00")},
                       {"MESSAGE":self.event["MESSAGE"] + " GPU reset"},
                       {"__MONOTONIC_TIMESTAMP":"27220000"}, {"_BOOT_ID":"b"*32}, {"__CURSOR":""}):
            with self.subTest(fields=fields), patch.dict(self.event, fields):
                self.assertIsNone(review.candidate(self.counts))
        for kind in self.counts:
            self.assertIsNone(review.candidate({**self.counts, kind:self.counts[kind]+1}))
        self.rows.append(self.event.copy())
        self.assertIsNone(review.candidate(self.counts))
        self.rows.clear()
        with self.assertRaises(ValueError):
            review.record()
