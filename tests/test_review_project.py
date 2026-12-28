import json
from copy import deepcopy
import unittest
from generic_review_project import (save_review_project, reopen_review_project, synthetic_payload,
    MAX_NOTES_BYTES, MAX_NOTE_BYTES)
from generic_point_review import analyze_points, export_point_csv, _sha, _json
from generic_area_allocation import allocate_area, export_area_csv


def run(mode,payload):return analyze_points(**payload) if mode=="point" else allocate_area(**payload)
def save_request(mode,payload,source_mode="imported",notes=None,ui=None):
    result=run(mode,payload)
    primary=result["cases"] if mode=="point" else result["sources"]
    secondary=result["polygons"] if mode=="point" else result["targets"]
    pk="point_key" if mode=="point" else "source_key";sk="polygon_key" if mode=="point" else "target_key"
    return {"mode":mode,"payload":payload,"audit_sha256":result["sha256"],"source_mode":source_mode,
            "names":{"primary":"source.geojson","comparison":"target.geojson"},
            "review_notes":notes if notes is not None else {primary[0][pk]:"Review evidence\n中文备注"},
            "ui":ui if ui is not None else {"filter":"all","selected":primary[0][pk],"secondary":secondary[0][sk]}}

def reopen(mode,payload,project):return reopen_review_project({"mode":mode,"payload":payload,"project":project})
def reseal(manifest):
    manifest["sha256"]=_sha({k:v for k,v in manifest.items() if k!="sha256"})
    return _json(manifest)


class ReviewProjectTests(unittest.TestCase):
    def test_exact_roundtrip_both_modes_unmodified_algorithms(self):
        for mode in ("point","area"):
            with self.subTest(mode=mode):
                payload=synthetic_payload(mode);result=run(mode,payload);req=save_request(mode,payload,"synthetic")
                saved=save_review_project(req);manifest=saved["project"]
                self.assertEqual(saved["project_json"],_json(manifest))
                self.assertEqual(manifest["schema"],"gis-review-project/1")
                self.assertEqual(manifest["audit_sha256"],result["sha256"])
                self.assertEqual(manifest["source_mode"],"synthetic")
                self.assertNotIn("coordinates",saved["project_json"])
                self.assertNotIn("FeatureCollection",saved["project_json"])
                self.assertNotIn("result",manifest)
                self.assertEqual(set(manifest["names"]),{"primary","comparison"})
                restored=reopen(mode,payload,saved["project_json"])
                self.assertEqual(restored["result"],result)
                self.assertEqual(restored["csv"],export_point_csv(result) if mode=="point" else export_area_csv(result))
                self.assertEqual(restored["project"],manifest)
                self.assertEqual(restored["project"]["review_notes"],req["review_notes"])
                self.assertEqual(restored["project"]["ui"],req["ui"])
                self.assertEqual(save_review_project(req)["project"]["sha256"],manifest["sha256"])

    def test_original_crs_override_not_resolved_replacement(self):
        payload=synthetic_payload("point");payload["point_crs"]=None;payload["polygon_crs"]=None
        req=save_request("point",payload);saved=save_review_project(req)
        self.assertIsNone(saved["project"]["config"]["point_crs"])
        self.assertEqual(saved["project"]["source_summary"]["primary"]["crs"],"EPSG:4326")
        changed=deepcopy(payload);changed["point_crs"]="EPSG:4326"
        with self.assertRaisesRegex(ValueError,"configuration"):
            reopen("point",changed,saved["project_json"])

    def test_wrong_source_and_wrong_mode_fail_closed(self):
        p=synthetic_payload("point");s=save_review_project(save_request("point",p))
        changed=deepcopy(p);changed["point_collection"]["features"][0]["properties"]["new"]=1
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            reopen("point",changed,s["project_json"])
        same_geometry_different_order=deepcopy(p);same_geometry_different_order["point_collection"]["features"].reverse()
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            reopen("point",same_geometry_different_order,s["project_json"])
        with self.assertRaisesRegex(ValueError,"mode"):
            reopen("area",synthetic_payload("area"),s["project_json"])
        req=save_request("point",p);req["audit_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"SHA256 mismatch"):
            save_review_project(req)

    def test_tampered_config_notes_view_source_summary_and_seals(self):
        p=synthetic_payload("point");s=save_review_project(save_request("point",p));m=s["project"]
        for edit in (lambda x:x["config"].update(radius_m=99),lambda x:x["review_notes"].update({"point-000001":"changed"}),
                     lambda x:x["ui"].update(selected=None),lambda x:x["source_summary"]["primary"].update(feature_count=99),
                     lambda x:x.update(audit_sha256="0"*64)):
            changed=deepcopy(m);edit(changed)
            with self.assertRaisesRegex(ValueError,"seal mismatch"):
                reopen("point",p,_json(changed))
        changed=deepcopy(m);changed["config"]["radius_m"]=99
        with self.assertRaisesRegex(ValueError,"configuration"):
            reopen("point",p,reseal(changed))
        changed=deepcopy(m);changed["source_summary"]["primary"]["feature_count"]=99
        with self.assertRaisesRegex(ValueError,"source summary"):
            reopen("point",p,reseal(changed))
        changed=deepcopy(m);changed["review_notes"]["not-a-case"]="invalid"
        with self.assertRaisesRegex(ValueError,"existing primary"):
            reopen("point",p,reseal(changed))
        changed=deepcopy(m);changed["ui"]["secondary"]="polygon-999999"
        with self.assertRaisesRegex(ValueError,"secondary"):
            reopen("point",p,reseal(changed))

    def test_strict_json_and_size_limits(self):
        p=synthetic_payload("point");s=save_review_project(save_request("point",p));raw=s["project_json"]
        invalids=[raw.replace('"mode":"point"','"mode":"point","mode":"point"',1),
                  raw.replace('"radius_m":50','"radius_m":NaN',1),
                  raw.replace('"radius_m":50','"radius_m":1e999',1),
                  '\ufeff'+raw, raw+' trailing', " "*(2*1024*1024+1)]
        for invalid in invalids:
            with self.assertRaises(ValueError):reopen("point",p,invalid)
        with self.assertRaisesRegex(ValueError,"UTF-8 JSON text"):
            reopen("point",p,s["project"])
        req=save_request("point",p,notes={"point-000001":"x"*(MAX_NOTE_BYTES+1)})
        with self.assertRaisesRegex(ValueError,"8192"):
            save_review_project(req)
        req=save_request("point",p,notes={"point-000001":42})
        with self.assertRaisesRegex(ValueError,"must be text"):
            save_review_project(req)
        req=save_request("point",p);req["payload"]["extra"]="unexpected"
        with self.assertRaisesRegex(ValueError,"payload fields"):
            save_review_project(req)
        req=save_request("point",synthetic_payload("point"));req["extra"]="unexpected"
        with self.assertRaisesRegex(ValueError,"save request fields"):
            save_review_project(req)

    def test_safe_basename_and_synthetic_not_trusted(self):
        p=synthetic_payload("point")
        for invalid in ("../source.geojson",r"C:\private\source.geojson","C:source.geojson","/tmp/source.geojson", "x\x00.geojson", "..", "x\n.geojson"):
            req=save_request("point",p);req["names"]["primary"]=invalid
            with self.assertRaises(ValueError):save_review_project(req)
        req=save_request("point",p);req["names"]["primary"]="真实来源.geojson"
        self.assertEqual(save_review_project(req)["project"]["names"]["primary"],"真实来源.geojson")
        changed=deepcopy(p);changed["point_collection"]["features"][0]["id"]="changed"
        with self.assertRaisesRegex(ValueError,"exact built-in example"):
            save_review_project(save_request("point",changed,"synthetic"))
        area=synthetic_payload("area");area["source_collection"]["features"][0]["properties"]["population"]=99
        with self.assertRaisesRegex(ValueError,"exact built-in example"):
            save_review_project(save_request("area",area,"synthetic"))

    def test_filter_selected_and_null_unresolved_defaults(self):
        for mode in ("point","area"):
            p=synthetic_payload(mode);ui={"filter":"all","selected":None,"secondary":None}
            req=save_request(mode,p,notes={},ui=ui);saved=save_review_project(req)
            self.assertEqual(reopen(mode,p,saved["project_json"])["project"]["ui"],ui)
            for key,invalid in (("filter","bad"),("selected","missing"),("secondary","missing")):
                bad={**ui,key:invalid};req=save_request(mode,p,notes={},ui=bad)
                with self.assertRaises(ValueError):save_review_project(req)
        p=synthetic_payload("point");res=run("point",p);good=next(c["point_key"] for c in res["cases"] if c["status"]=="interior_unique")
        req=save_request("point",p,notes={},ui={"filter":"unmatched","selected":good,"secondary":None})
        with self.assertRaisesRegex(ValueError,"current review filter"):
            save_review_project(req)

    def test_resealed_valid_notes_not_authentication(self):
        p=synthetic_payload("point");s=save_review_project(save_request("point",p));m=deepcopy(s["project"])
        m["review_notes"]["point-000001"]="User-chosen edit; seal is not a signature"
        restored=reopen("point",p,reseal(m))
        self.assertEqual(restored["result"]["sha256"],s["project"]["audit_sha256"])
        self.assertIn("not a signature",restored["project"]["review_notes"]["point-000001"])

if __name__=="__main__":unittest.main()
