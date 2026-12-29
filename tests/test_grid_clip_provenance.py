import copy,hashlib,json,unittest
from test_grid_csv import C,M,D,make
from generic_grid_support import reconstruct_grid
from generic_point_review import _sha
def receipt():
 return {"schema":"grid-local-clip/1","filename":"source.zip","member":"safe/table.csv","source_bytes":len(D)+200,"source_sha256":"a"*64,"archive_bytes":200,"archive_sha256":"b"*64,"subset_sha256":hashlib.sha256(D).hexdigest(),"subset_bytes":len(D),"selected_records":3,"total_records":8,"config":{**{k:M[k] for k in ("encoding","delimiter","decimal","x_field","y_field")},"crs":"EPSG:3035","bounds":[4321000,3210000,4321400,3210100]}}
def envelope(r):
 return json.dumps({**json.loads(make()),"preclip":r})
class ClippingReceipt(unittest.TestCase):
 def test_bound_and_legacy_unchanged(self):
  raw=envelope(receipt());r=reconstruct_grid(raw,C);cv=r["evidence"]["csv_conversion"];self.assertEqual(cv["preclip"]["source_sha256"],"a"*64);self.assertEqual(r,reconstruct_grid(raw,C));self.assertEqual(r["evidence"]["sha256"],_sha({k:v for k,v in r["evidence"].items() if k!="sha256"}));self.assertNotIn("preclip",reconstruct_grid(make(),C)["evidence"]["csv_conversion"])
 def test_mismatch_and_scope(self):
  for key,val in [("subset_sha256","c"*64),("selected_records",2),("archive_sha256",None),("source_bytes",999999999)]:
   r=receipt();r[key]=val
   with self.subTest(key=key),self.assertRaises(ValueError):reconstruct_grid(envelope(r),C)
  for key,val in [("x_field","y"),("crs","EPSG:3857"),("bounds",[4321000,3210000,4321500,3210100])]:
   r=receipt();r["config"][key]=val
   with self.subTest(key=key),self.assertRaises(ValueError):reconstruct_grid(envelope(r),C)
