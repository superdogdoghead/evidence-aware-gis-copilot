"""Regression: bounded independent sessions and self-contained fictional sources."""
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from generic_sessions import GenericSessions
from teaching_case import teaching_files, teaching_manifest, teaching_archive

class P12Sessions(unittest.TestCase):
    def test_isolation_close_and_capacity(self):
        with TemporaryDirectory() as root:
            sessions=GenericSessions(root,limit=2)
            a,b=sessions.start(),sessions.start()
            self.assertNotEqual(a,b)
            left,right=sessions.get(a),sessions.get(b)
            self.assertIsNot(left,right)
            self.assertEqual(len(list(Path(root).iterdir())),2)
            with self.assertRaisesRegex(ValueError,"Too many"):
                sessions.start()
            self.assertIs(sessions.get(a),left)
            self.assertTrue(sessions.close(b))
            self.assertEqual(len(list(Path(root).iterdir())),1)
            with self.assertRaisesRegex(ValueError,"unavailable"):
                sessions.get(b)
            self.assertIs(sessions.get(a),left)
            sessions.clear()
            self.assertFalse(list(Path(root).iterdir()))

    def test_teaching_inputs_are_fixed_fictional_and_downloadable(self):
        files=teaching_files()
        manifest=teaching_manifest()
        self.assertEqual(manifest["case_id"],"synthetic-teaching-v1")
        for record in manifest["files"]:
            raw=files[record["name"]]
            self.assertEqual(len(raw),record["bytes"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(),record["sha256"])
        with ZipFile(io.BytesIO(files["teaching-grid.zip"])) as z:
            self.assertEqual(len(z.read("fine.csv").splitlines()),7)
            self.assertEqual(len(z.read("coarse.csv").splitlines()),3)
        with ZipFile(io.BytesIO(teaching_archive())) as z:
            self.assertIn(b"Fictional teaching inputs",z.read("README.txt"))
            for name,data in files.items():
                self.assertEqual(z.read(name),data)
