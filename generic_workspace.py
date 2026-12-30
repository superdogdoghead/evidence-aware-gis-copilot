"""A local polygon workspace owns its isolated active source pair."""
import base64
from collections import Counter
import json

import engine
from generic_aoi import bbox_aoi_from_analysis, parse_aoi_geojson, validate_aoi_config
from generic_export import export_review_csv, export_review_gpkg
from generic_foundation import ROLES, explore, field_ref, review, revise, canonical, digest
from generic_comparison import spatial_settings
from generic_preflight import preflight_report
from generic_snapshot import (MODE, STATES, geometry, markdown, presentation, project,
                              reopen, require, snapshot)
from workspace import Workspace


def configure(bundles, data):
    rows = []
    for item in data["rows"]:
        refs = {role: field_ref(role, bundles[slot][0], item[role]) for role, slot in ROLES.items()}
        draft = revise(dict(id=item["id"], **refs, origin="user_defined", declaration=None,
                            **{k: item[k] for k in ("method", "declared_type", "units", "parsing",
                               "tolerance", "relative_tolerance_percent", "missing", "provenance")}))
        declaration = item["declaration"]
        rows.append(review(draft, item["provenance"], confirmation=item["confirmation"],
                           semantic="user_declared" if declaration else "unverified", declaration=declaration))
    cfg = dict(mapping=dict(mode=MODE, version="mapping/2", mappings=rows),
               rule=data["rule"], scopes=data["scopes"])
    if data.get("aoi") is not None:
        validate_aoi_config(data["aoi"])
        cfg["aoi"] = data["aoi"]
    return cfg


class LocalResearch:
    def __init__(self, path):
        self.files = Workspace(path)
        self.current = None
        self.threshold_report = None
        self.demo_roles = set()

    def stage(self, role, *args):
        self.current = None
        self.files.bundles.pop(role, None)
        return self.files.stage(role, *args)

    def act_demo(self, pair, config):
        s = snapshot(pair, config, "Synthetic forest canopy height")
        p = project(s, {}, s["result"]["cases"][0]["id"])
        return self.present(pair, config, p, "current")

    def act(self, action, data):
        bundles = self.files.bundles
        if action == "demo":
            from pathlib import Path
            from generic_example import example
            from generic_foundation import revision
            require(not bundles and not self.files.staged, "Open a fresh tab for the example")
            files = [Path(__file__).parent / "fixtures" / f"canopy{i}.geojson" for i in range(2)]
            pair = {slot: engine.load_layer(path, path.name, "Features")
                    for slot, path in zip(ROLES.values(), files)}
            _, config = example(12, 1220, ("m", "cm"), tolerance=dict(value=.2, unit="m"))
            row = config["mapping"]["mappings"][0]
            for (role, slot), field in zip(ROLES.items(), ("canopy_m", "height_cm")):
                row[role] = field_ref(role, pair[slot][0], field)
            row["revision"] = revision(row)
            result = self.act_demo(pair, config)
            self.files.bundles = pair
            self.demo_roles = set(pair)
            return result
        if action == "open":
            self.current = None
            self.files.open(data)
            self.demo_roles.discard(data["role"])
            ds = bundles[data["role"]][0]
            return dict(mode=MODE, source=engine.layer_identity(bundles[data["role"]]),
                        validity=dict(Counter(f["geometry_status"] for f in ds["features"])))
        if action == "aoi_upload":
            raw = data.get("text")
            require(isinstance(raw, str) and raw.strip(), "Choose a GeoJSON AOI file")
            aoi = parse_aoi_geojson(raw.encode("utf8"), data.get("name", "aoi.geojson"), data.get("crs", ""))
            return dict(mode=MODE, aoi=aoi)
        if action == "aoi_bbox":
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            crs, _ = engine.projectors(bundles, berlin=False)
            aoi = bbox_aoi_from_analysis(data.get("bounds"), crs)
            return dict(mode=MODE, aoi=aoi)
        if action in ("context", "context_location"):
            # Presentation-only: no file writes, evidence mutation or network calls.
            from generic_reference import project_reference, map_location
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            crs, _ = engine.projectors(bundles, berlin=False)
            if action == "context":
                return dict(mode=MODE, reference=project_reference(data.get("geojson"), crs))
            return dict(mode=MODE, location=map_location(data.get("centre"), data.get("bounds"), crs))
        if action in ("threshold_sensitivity", "threshold_reopen", "threshold_export"):
            from generic_threshold_sensitivity import compare_thresholds, reopen_report, csv_rows, geojson_features
            require(self.current and data.get("snapshot") == self.current["sha256"],
                    "Stale sensitivity baseline")
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            cfg = configure(bundles, data["draft"])
            require(digest(cfg) == self.current["result"]["metadata"]["configuration_sha256"]
                    and data["draft"].get("objective") == self.current["objective"],
                    "Stale sensitivity baseline configuration")
            if action == "threshold_sensitivity":
                self.threshold_report = None
                self.threshold_report = compare_thresholds(bundles, self.current, data["rules"])
            elif action == "threshold_reopen":
                self.threshold_report = None
                from transport import decode
                self.threshold_report = reopen_report(bundles, self.current, decode(data["text"]))
            else:
                r = self.threshold_report
                require(r and r["sha256"] == data.get("report_sha256")
                        and r["baseline_sha256"] == self.current["sha256"]
                        and data.get("rules") == [a["rule"] for a in r["alternatives"]],
                        "Stale sensitivity schemes")
                kind = data.get("kind")
                if kind == "json":
                    return dict(mode=MODE, text=json.dumps(r, ensure_ascii=False, indent=2, allow_nan=False),
                                mime="application/json")
                if kind == "geojson":
                    return dict(mode=MODE, text=geojson_features(bundles, r, data.get("label")), mime="application/geo+json")
                return dict(mode=MODE, text=csv_rows(r, kind), mime="text/csv")
            return dict(mode=MODE, report=self.threshold_report)
        if action == "preflight":
            require(self.current and data.get("snapshot") == self.current["sha256"], "Stale snapshot")
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            cfg = configure(bundles, data)
            require(
                digest(cfg) == self.current["result"]["metadata"]["configuration_sha256"],
                "Stale snapshot: configuration does not match active snapshot",
            )
            return dict(mode=MODE, preflight=preflight_report(bundles, cfg, self.current["result"]))
        if action == "version_review":
            from generic_version_review import evaluate
            require(set(bundles)==set(ROLES.values()) and not self.demo_roles,"Open both current original sources first")
            return dict(mode=MODE, report=evaluate(self.current,bundles,data))
        if action == "project_reference":
            require(type(data) is dict and set(data) == {"snapshot", "sources"}, "Invalid project reference")
            require(self.current and data["snapshot"] == self.current["sha256"], "Stale snapshot")
            require(set(bundles) == set(ROLES.values()) and not self.demo_roles, "Original project sources required")
            refs = [engine.layer_identity(bundles[slot])["fingerprint"] for slot in ROLES.values()]
            require(refs == data["sources"], "Project source mismatch")
            result = self.current["result"]
            return dict(task="polygon", sources=refs, result_sha256=self.current["sha256"],
                        method_sha256=result["metadata"]["configuration_sha256"],
                        counts=dict(cases=len(result["cases"]),
                                    candidate_pairs=result["summary"]["spatial"]["candidate_pairs"],
                                    no_candidate=sum(c["relation"] == "no_candidate" for c in result["cases"])))
        if action == "deliver":
            require(self.current and data["snapshot"] == self.current["sha256"], "Stale snapshot")
            p = project(self.current, data["reviews"], data["selected"], data.get("history"))
            kind = data["kind"]
            require(kind in ("project", "evidence", "markdown", "gpkg", "csv_features", "csv_pairs", "bundle"))
            if kind == "bundle":
                from generic_polygon_bundle import build_polygon_bundle
                raw, counts = build_polygon_bundle(bundles, p, scope=data.get("export_scope", "all"),
                                                   case_ids=data.get("case_ids"))
                return dict(mode=MODE, encoding="base64", data=base64.b64encode(raw).decode("ascii"),
                            mime="application/zip", counts=counts)
            if kind == "gpkg":
                raw, counts = export_review_gpkg(
                    bundles, p, scope=data.get("export_scope", "all"), case_ids=data.get("case_ids")
                )
                return dict(
                    mode=MODE, encoding="base64",
                    data=base64.b64encode(raw).decode("ascii"),
                    mime="application/geopackage+sqlite3", counts=counts,
                )
            if kind in ("csv_features", "csv_pairs"):
                exported = export_review_csv(
                    bundles, p, scope=data.get("export_scope", "all"), case_ids=data.get("case_ids")
                )
                text = exported["features_csv"] if kind == "csv_features" else exported["pairs_csv"]
                return dict(mode=MODE, text=text, mime="text/csv", counts=exported["counts"])
            if kind == "markdown":
                return dict(mode=MODE, text=markdown(p), mime="text/markdown")
            evidence = dict(mode=MODE, snapshot=self.current, reviews=p["reviews"])
            if p.get("history"):
                evidence["history"] = p["history"]
            value = p if kind == "project" else evidence
            text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
            if kind == "project":
                require(len(canonical({"text": text}).encode()) < 31*1024*1024, "Reduce scope for project reopen")
            return dict(mode=MODE, text=text, mime="application/json")
        require(action in ("compare", "explore", "reopen", "dirty"), "Generic research is local only")
        if action == "dirty":
            self.threshold_report = None
            self.current = None
            return dict(mode=MODE)
        p = None
        status = "current"
        if action == "reopen":
            p, status = reopen(data["text"], bundles)
            config = p["snapshot"]["result"]["metadata"]["configuration"]
        else:
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            require(len(self.demo_roles) != 1, "Replace the remaining synthetic layer before comparing your own data")
            config = configure(bundles, data)
            if action == "compare":
                s = snapshot(bundles, config, data["objective"])
                p = project(s, {}, next((c["id"] for c in s["result"]["cases"]), None))
        return self.present(bundles, config, p, status)

    def present(self, bundles, config, p, status):
        self.threshold_report = None
        result = dict(mode=MODE, status=status, states=STATES, project=p)
        cases = None
        if p:
            r = p["snapshot"]["result"]
            cases = r["cases"]
            result["display"] = {f["evidence_id"]: presentation(f) for f in r["facts"]}
            result["raw"] = {f["evidence_id"]: canonical(f.get("observations")) for f in r["facts"]}
        if status == "current":
            result["explore"] = explore(bundles, config["mapping"], spatial_settings(bundles, config)[0])
            result["map"] = geometry(bundles, config, cases)
            if p:
                result["preflight"] = preflight_report(bundles, config, p["snapshot"]["result"])
                self.current = p["snapshot"]
        if status != "current" or not p:
            self.current = None
        return result
