"""Static receiving checks do not replace exact-source replay."""
from io import BytesIO
from pathlib import Path
import copy, hashlib, json, stat, struct, unittest, warnings
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from generic_example import example
from generic_polygon_bundle import build_polygon_bundle
from generic_snapshot import snapshot,project
from generic_evidence_reception import check,MAX_ARCHIVE
from generic_review_project import synthetic_payload,save_review_project
from generic_point_review import analyze_points

def sha(raw):return hashlib.sha256(raw).hexdigest()
def unpack(raw):
 with ZipFile(BytesIO(raw)) as z:return {k:z.read(k) for k in z.namelist()}
def repack(files):
 b=BytesIO()
 with ZipFile(b,"w",compression=ZIP_DEFLATED) as z:
  for k,v in files.items():z.writestr(k,v)
 return b.getvalue()
def rehash(files,member):
 m=json.loads(files["manifest.json"]);key="files" if "files" in m else "artifacts"
 m[key][member]={"bytes":len(files[member]),"sha256":sha(files[member])}
 files["manifest.json"]=json.dumps(m).encode()
 return files

class ReceptionTests(unittest.TestCase):
 def setUp(self):
  self.b,c=example(intervals=([(0,10),(20,30)],[(0,5),(5,10),(20,30)]))
  self.s=snapshot(self.b,c,"Fictional package")
  self.ids=[x["id"] for x in self.s["result"]["cases"]]
  self.p=project(self.s,{self.ids[0]:dict(snapshot=self.s["sha256"],case=self.ids[0],state="Review completed",note="prior note")},self.ids[0])
  self.raw=build_polygon_bundle(self.b,self.p,scope="filtered",case_ids=self.ids[:1])[0]
 def test_polygon_new_old_and_empty(self):
  r=check(self.raw);self.assertEqual(r["identity_sha256"],self.s["sha256"]);self.assertEqual(r["verified_members"],8)
  self.assertFalse(r["originals_replayed"]);self.assertEqual(r["summary"]["gis_cases"],1)
  files=unpack(self.raw);del files["review.qgs"];m=json.loads(files["manifest.json"]);del m["files"]["review.qgs"];del m["qgis_project"];files["manifest.json"]=json.dumps(m).encode()
  self.assertEqual(check(repack(files))["verified_members"],7)
  self.assertEqual(check(build_polygon_bundle(self.b,self.p,scope="filtered",case_ids=[])[0])["summary"]["gis_cases"],0)
 def test_download_only_exact_verified_polygon_project(self):
  self.assertEqual(check(self.raw, project_download=True),unpack(self.raw)["project.json"])
  with self.assertRaisesRegex(ValueError,"Verified polygon ZIP required"):
   check(json.dumps(self.p).encode(),project_download=True)
  files=unpack(self.raw);files["project.json"]+=b" "
  with self.assertRaisesRegex(ValueError,"hash mismatch"):
   check(repack(files),project_download=True)
  files=unpack(self.raw);files["README.txt"]+=b" "
  with self.assertRaisesRegex(ValueError,"hash mismatch"):
   check(repack(files),project_download=True)
  files=unpack(self.raw);files["../project.json"]=files["project.json"]
  with self.assertRaisesRegex(ValueError,"Unsafe"):
   check(repack(files),project_download=True)
 def test_tamper_missing_unknown_mixed(self):
  f=unpack(self.raw);f["report.md"]+=b"\nchanged"
  with self.assertRaisesRegex(ValueError,"hash mismatch"):check(repack(f))
  with self.assertRaisesRegex(ValueError,"Markdown differs"):check(repack(rehash(f,"report.md")))
  f=unpack(self.raw);del f["gis/candidate-pairs.csv"]
  with self.assertRaisesRegex(ValueError,"Missing or unexpected"):check(repack(f))
  f=unpack(self.raw);m=json.loads(f["manifest.json"]);m["schema"]="polygon-review-bundle/99";f["manifest.json"]=json.dumps(m).encode()
  with self.assertRaisesRegex(ValueError,"Unsupported ZIP"):check(repack(f))
  f=unpack(self.raw);other=project(self.s,{},self.ids[-1]);f["project.json"]=json.dumps(other).encode()
  with self.assertRaisesRegex(ValueError,"project and evidence disagree"):check(repack(rehash(f,"project.json")))
  f=unpack(self.raw);f["gis/review-features.csv"]=f["gis/review-features.csv"].replace(b"prior note",b"fake note")
  with self.assertRaisesRegex(ValueError,"CSV feature/project"):check(repack(rehash(f,"gis/review-features.csv")))
 def test_zip_entry_security_bounds(self):
  for name in ("../escape","/absolute","a\\evil","folder/../evil","C:/evil"):
   with self.subTest(name=name):
    # ZipInfo normalises the platform path separator on Windows during
    # fixture creation. Inject the exact wire name into both ZIP headers
    # so the Windows test exercises an actual backslash, not a safe slash.
    wire=name.replace("\\","/")
    f=unpack(self.raw);f[wire]=b"bad"
    raw=repack(f)
    if wire!=name:
     self.assertEqual(raw.count(wire.encode()),2)
     raw=raw.replace(wire.encode(),name.encode())
    with self.assertRaisesRegex(ValueError,"Unsafe"):check(raw)
  bb=BytesIO()
  with warnings.catch_warnings():
   warnings.simplefilter("ignore")
   with ZipFile(bb,"w") as z:
    z.writestr("manifest.json",b"{}");z.writestr("manifest.json",b"{}")
  with self.assertRaisesRegex(ValueError,"duplicate"):check(bb.getvalue())
  bb=BytesIO()
  with ZipFile(bb,"w") as z:
   sy=ZipInfo("manifest.json");sy.create_system=3;sy.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(sy,b"target")
  with self.assertRaisesRegex(ValueError,"member type"):check(bb.getvalue())
  bad=bytearray(self.raw);cd=bad.index(b"PK\x01\x02");struct.pack_into("<I",bad,cd+24,MAX_ARCHIVE+1)
  with self.assertRaisesRegex(ValueError,"Uncompressed"):check(bytes(bad))
  with self.assertRaisesRegex(ValueError,"trailing"):check(self.raw+b"x")
 def test_project_json_checked_not_replayed(self):
  r=check(json.dumps(self.p).encode());self.assertEqual(r["identity_sha256"],self.s["sha256"]);self.assertEqual(r["verified_members"],0)
  p=synthetic_payload("point");audit=analyze_points(**p)
  saved=save_review_project({"mode":"point","payload":p,"audit_sha256":audit["sha256"],"review_notes":{},"source_mode":"synthetic",
      "names":{"primary":"p.geojson","comparison":"g.geojson"},"ui":{"filter":"all","selected":None,"secondary":None}})
  r=check(saved["project_json"].encode());self.assertEqual(r["schema"],"gis-review-project/1");self.assertFalse(r["originals_replayed"])
  self.assertTrue(all(x["kind"]=="canonical_collection" for x in r["originals"]))
  with self.assertRaises(ValueError):check(b'{"schema":"gis-review-project/1","schema":"other"}')
