import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from public_case import case_manifest,case_file,local_pack

def files(raw):return {name:(len(data),hashlib.sha256(data).hexdigest()) for name,data in raw.items()}

class FrozenPublicCaseTest(unittest.TestCase):
    def test_exact_pack_and_wrong_same_name(self):
        a={'a.zip':b'census','b.tif':b'weights1','c.tif':b'root1'}
        b={**a,'b.tif':b'weights2','c.tif':b'root2'}
        with tempfile.TemporaryDirectory() as d,patch('public_case.PACKS',{'one':files(a),'two':files(b)}):
            root=Path(d)
            self.assertFalse(case_manifest(root)['provided_locally'])
            for k,v in a.items():(root/k).write_bytes(v)
            self.assertEqual(local_pack(root),'one')
            self.assertEqual(case_file(root,'a.zip'),a['a.zip'])
            (root/'b.tif').write_bytes(b['b.tif'])
            self.assertIsNone(local_pack(root))
            with self.assertRaises(ValueError):case_file(root,'a.zip')
            (root/'c.tif').write_bytes(b['c.tif'])
            self.assertEqual(local_pack(root),'two')
            with self.assertRaises(ValueError):case_file(root,'../a.zip')
    def test_symlink_escape_and_missing_dir(self):
        a={'a.zip':b'census','b.tif':b'weights','c.tif':b'root'}
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o,patch('public_case.PACKS',{'one':files(a)}):
            root=Path(d)
            self.assertFalse(case_manifest(None)['provided_locally'])
            for k,v in a.items():(root/k).write_bytes(v)
            outside=Path(o)/'b.tif';outside.write_bytes(a['b.tif']);(root/'b.tif').unlink()
            try:(root/'b.tif').symlink_to(outside)
            except OSError:self.skipTest('symlink not available')
            self.assertIsNone(local_pack(root))
            with self.assertRaises(ValueError):case_file(root,'b.tif')
