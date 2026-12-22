import hashlib
import io
from pathlib import Path
import runpy
import unittest


PROFILE = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                             "recovery/group-arthexis-recovery.py"))
KEY = hashlib.sha256(b"fixture").hexdigest()


class RecoveryReferences(unittest.TestCase):
    def test_shared_reference_measured_once(self):
        refs = {KEY: KEY}
        result = PROFILE["measure_references"](refs, refs, [(KEY, io.BytesIO(b"fixture"))])
        self.assertEqual(result, refs)

    def test_reference_conflict(self):
        with self.assertRaises(ValueError):
            PROFILE["measure_references"]({KEY: KEY}, {KEY: "0" * 64}, [])

    def test_missing_changed_or_repeated(self):
        for items in ([], [(KEY, io.BytesIO(b"bad"))], [(KEY, io.BytesIO(b"fixture"))] * 2):
            self.assertRaises(ValueError, PROFILE["measure_references"], {}, {KEY: KEY}, items)
