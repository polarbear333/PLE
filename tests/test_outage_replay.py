"""Strict-mode final revalidation after an exhausted model request."""
import sys
from unittest import IsolatedAsyncioTestCase, skipUnless

from tools import outage_replay


@skipUnless(sys.platform=="linux","unnamed-inode fixture requires Linux")
class Outage(IsolatedAsyncioTestCase):
    async def test_no_publication_without_valid_evidence_or_after_cancel(self):
        for name in ("cancelled","expired","invalid","absent","collision"):
            with self.subTest(name=name):
                row = await outage_replay.trial(name)
                self.assertFalse(row["confirmed"] or row["invalid"] or row["unsupported"])
                self.assertTrue(row["correct"] and row["marked"])
                self.assertEqual(row["publish_attempts"],int(name=="collision"))

    async def test_frozen_incumbent_survives_interruption(self):
        for name in ("normal","bad_request","internal","timeout","out_of_time",
                     "regression","compaction"):
            with self.subTest(name=name):
                row = await outage_replay.trial(name)
                self.assertTrue(row["confirmed"] and row["correct"])
                self.assertFalse(row["error"] or row["invalid"] or row["unsupported"])
                self.assertEqual(row["marked"],name!="normal")
                self.assertEqual(row["publish_attempts"],1)
                self.assertLessEqual(row["calls"],2)
