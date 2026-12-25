"""G5.1 Common Study Area (AOI) & GIS-ready Review Delivery offline Chrome acceptance script.

Usage:
  python -B evaluation/g51_browser.py OUTPUT_DIRECTORY
  python -B evaluation/g51_browser.py OUTPUT_DIRECTORY --real-data PRIMARY COMPARISON
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from pyproj import Transformer
from shapely import transform
from shapely.geometry import box, mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import engine
from generic_aoi import apply_aoi, parse_aoi_geojson, project_aoi
import ingest
from inspector_bridge import Bridge, Session, Workspace


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_synthetic_aoi_suite(folder: Path):
    """Create synthetic primary/comparison polygons + explicit AOI GeoJSON."""
    dx, dy = 0.00014, 0.00009

    def poly(x0, x1, y0=0.0, y1=1.0):
        ax, bx = 10.0 + x0 * dx, 10.0 + x1 * dx
        ay, by = 50.0 + y0 * dy, 50.0 + y1 * dy
        return dict(type="Polygon", coordinates=[[[ax, ay], [bx, ay], [bx, by], [ax, by], [ax, ay]]])

    # Inside AOI (x in [-1, 5.5]):
    # - 1:1 (0..1)
    # - 1:N (2..3)
    # - crossing AOI boundary (5.0..6.0, AOI ends at 5.5)
    # Boundary-only touching AOI (5.5..6.5) -> excluded
    # Outside AOI (8.0..9.0) -> excluded
    p_feats = [
        dict(type="Feature", id="900719925474099312345", properties={"tag": "inside_1to1", "secret": "HIDE"}, geometry=poly(0, 1)),
        dict(type="Feature", id="P_1toN", properties={"tag": "inside_1toN", "secret": "HIDE"}, geometry=poly(2, 3)),
        dict(type="Feature", id="P_cross", properties={"tag": "crossing", "secret": "HIDE"}, geometry=poly(5.0, 6.0)),
        dict(type="Feature", id="P_touch", properties={"tag": "boundary_only", "secret": "HIDE"}, geometry=poly(5.5, 6.5)),
        dict(type="Feature", id="P_out", properties={"tag": "outside", "secret": "HIDE"}, geometry=poly(8.0, 9.0)),
    ]
    c_feats = [
        dict(type="Feature", id="C_1to1", properties={"tag": "inside_1to1"}, geometry=poly(0, 1)),
        dict(type="Feature", id="C_1toN_a", properties={"tag": "inside_1toN"}, geometry=poly(2.0, 2.75)),
        dict(type="Feature", id="C_1toN_b", properties={"tag": "inside_1toN"}, geometry=poly(2.65, 3.0)),
        dict(type="Feature", id="C_cross", properties={"tag": "crossing"}, geometry=poly(5.0, 6.0)),
        dict(type="Feature", id="C_out", properties={"tag": "outside"}, geometry=poly(8.0, 9.0)),
    ]
    p_path = folder / "g51_syn_primary.geojson"
    c_path = folder / "g51_syn_comparison.geojson"
    aoi_path = folder / "g51_syn_aoi.geojson"
    p_path.write_text(json.dumps(dict(type="FeatureCollection", features=p_feats)), encoding="utf8")
    c_path.write_text(json.dumps(dict(type="FeatureCollection", features=c_feats)), encoding="utf8")
    aoi_geom = box(10.0 - 0.5 * dx, 50.0 - 0.5 * dy, 10.0 + 5.5 * dx, 50.0 + 1.5 * dy)
    aoi_path.write_text(json.dumps(dict(
        type="FeatureCollection",
        features=[dict(type="Feature", properties={"name": "syn_aoi"}, geometry=mapping(aoi_geom))],
    )), encoding="utf8")
    return p_path, c_path, aoi_path


def make_real_data_aoi(folder: Path, primary_path: Path, comp_path: Path):
    """Build a reproducible sub-region AOI GeoJSON in WGS84 covering the central half of comparison extent."""
    c_layers = engine.inspect_file(comp_path, comp_path.suffix.lower())
    c_layer = next(l["name"] for l in c_layers if l["supported"])
    ds, native = engine.load_layer(comp_path, comp_path.name, c_layer)
    crs_str = ds["provenance"]["source_crs"]
    to_wgs = Transformer.from_crs(crs_str, "OGC:CRS84", always_xy=True).transform
    wgs_geoms = [transform(g, to_wgs, interleaved=False) for g in native.values() if g is not None and g.is_valid]
    minx = min(g.bounds[0] for g in wgs_geoms)
    miny = min(g.bounds[1] for g in wgs_geoms)
    maxx = max(g.bounds[2] for g in wgs_geoms)
    maxy = max(g.bounds[3] for g in wgs_geoms)
    dx, dy = (maxx - minx) * 0.25, (maxy - miny) * 0.25
    aoi_geom = box(minx + dx, miny + dy, maxx - dx, maxy - dy)
    aoi_path = folder / "real_subregion_aoi.geojson"
    aoi_path.write_text(json.dumps(dict(
        type="FeatureCollection",
        features=[dict(type="Feature", properties={"name": "central_subregion_aoi"}, geometry=mapping(aoi_geom))],
    )), encoding="utf8")
    return aoi_path


def independent_aoi_check(primary_path: Path, comp_path: Path, aoi_path: Path):
    p_layer = next(l["name"] for l in engine.inspect_file(primary_path, primary_path.suffix.lower()) if l["supported"])
    c_layer = next(l["name"] for l in engine.inspect_file(comp_path, comp_path.suffix.lower()) if l["supported"])
    bundles = {
        "alkis": engine.load_layer(primary_path, primary_path.name, p_layer),
        "osm": engine.load_layer(comp_path, comp_path.name, c_layer),
    }
    aoi_cfg = parse_aoi_geojson(aoi_path.read_bytes(), aoi_path.name)
    crs, window = engine.projectors(bundles, berlin=False)
    scopes = {"alkis": {"mode": "uncertain"}, "osm": {"mode": "uncertain"}}
    geoms, records, _ = engine.select_geometries(bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False)
    aoi_geom = project_aoi(aoi_cfg, crs)
    admitted, omissions, crossing = apply_aoi(geoms, aoi_geom)
    return {
        "aoi_sha256": aoi_cfg["sha256"],
        "primary": {
            "imported": len(records["alkis"]),
            "inside_aoi": len(admitted["alkis"]),
            "outside_aoi": omissions["alkis"].get("outside_aoi", 0),
            "aoi_boundary_only": omissions["alkis"].get("aoi_boundary_only", 0),
            "crosses_aoi_boundary": len(crossing["alkis"]),
        },
        "comparison": {
            "imported": len(records["osm"]),
            "inside_aoi": len(admitted["osm"]),
            "outside_aoi": omissions["osm"].get("outside_aoi", 0),
            "aoi_boundary_only": omissions["osm"].get("aoi_boundary_only", 0),
            "crosses_aoi_boundary": len(crossing["osm"]),
        },
    }


def verify_gpkg_file(gpkg_path: Path, expected_p: int, expected_c: int, expected_snap_sha: str, expected_note: str,
                     expected_p_cross=None, expected_c_cross=None):
    db = sqlite3.connect(gpkg_path)
    try:
        db.row_factory = sqlite3.Row
        assert db.execute("PRAGMA application_id").fetchone()[0] == 0x47504B47
        contents = {r[0]: r[1] for r in db.execute("SELECT table_name, data_type FROM gpkg_contents")}
        assert {"primary_review", "comparison_review", "study_area_aoi", "candidate_pairs", "export_summary"}.issubset(contents)
        pairs = [dict(r) for r in db.execute("SELECT * FROM candidate_pairs")]
        esum = dict(db.execute("SELECT * FROM export_summary").fetchone())
    finally:
        db.close()

    p_recs, p_crs, _, p_fields = ingest.read_gpkg_layer(gpkg_path, "primary_review", None)
    c_recs, c_crs, _, _ = ingest.read_gpkg_layer(gpkg_path, "comparison_review", None)
    a_recs, a_crs, _, _ = ingest.read_gpkg_layer(gpkg_path, "study_area_aoi", None)
    assert len(p_recs) == expected_p, f"Expected {expected_p} primary rows in GPKG, got {len(p_recs)}"
    assert len(c_recs) == expected_c, f"Expected {expected_c} comparison rows in GPKG, got {len(c_recs)}"
    assert len(a_recs) == 1
    assert "secret" not in p_fields
    assert all(r[2]["snapshot_sha256"] == expected_snap_sha and r[3].is_valid for r in p_recs)
    assert all(r[2]["snapshot_sha256"] == expected_snap_sha and r[3].is_valid for r in c_recs)

    # Verify per-feature crosses_aoi_boundary totals match independent Shapely counts
    p_cross_sum = sum(r[2]["crosses_aoi_boundary"] for r in p_recs)
    c_cross_sum = sum(r[2]["crosses_aoi_boundary"] for r in c_recs)
    if expected_p_cross is not None:
        assert p_cross_sum == expected_p_cross, f"Primary crossing mismatch: {p_cross_sum} != {expected_p_cross}"
    if expected_c_cross is not None:
        assert c_cross_sum == expected_c_cross, f"Comparison crossing mismatch: {c_cross_sum} != {expected_c_cross}"

    # Verify relational closure: every exported pair's endpoints exist in primary_review and comparison_review
    p_uids = {r[2]["feature_uid"] for r in p_recs}
    c_uids = {r[2]["feature_uid"] for r in c_recs}
    for pr in pairs:
        assert pr["primary_feature_uid"] in p_uids, f"Dangling primary UID in pair: {pr['primary_feature_uid']}"
        assert pr["comparison_feature_uid"] in c_uids, f"Dangling comparison UID in pair: {pr['comparison_feature_uid']}"
        assert pr["primary_case_id"] and pr["comparison_case_id"]

    assert esum["intersecting_pairs"] == len(pairs)
    assert esum["threshold_candidate_pairs"] == sum(pr["threshold_accepted"] for pr in pairs)

    notes = [r[2]["review_note"] for r in p_recs + c_recs if r[2]["review_note"]]
    assert any(expected_note in n for n in notes), f"Expected review note not found in GPKG: {notes}"
    return {
        "primary_rows": len(p_recs),
        "primary_crs": p_crs.to_string(),
        "primary_crossing": p_cross_sum,
        "comparison_rows": len(c_recs),
        "comparison_crs": c_crs.to_string(),
        "comparison_crossing": c_cross_sum,
        "aoi_crs": a_crs.to_string(),
        "intersecting_pairs_rows": len(pairs),
        "threshold_candidate_pairs_rows": esum["threshold_candidate_pairs"],
        "excluded_cross_scope_pairs": esum["excluded_cross_scope_pairs"],
    }


def load_layers(page, p_path: Path, c_path: Path):
    loc = page.locator
    def wait_ok():
        loc("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()
    for i, fp in enumerate((p_path, c_path)):
        loc("#uploads input[type=file]").nth(i).set_input_files(fp)
        wait_ok()
        page.get_by_text("Open layer", exact=True).click()
        wait_ok()


def run_g51_flow(page, url: str, out: Path, p_path: Path, c_path: Path, aoi_path: Path, tag: str):
    page.goto(url + "/generic")
    page.get_by_text("Choose two local polygon sources", exact=False).wait_for()
    page.set_default_timeout(15000)
    loc = page.locator

    def wait_ok():
        loc("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()

    load_layers(page, p_path, c_path)
    loc("#checkSpatial").click()
    wait_ok()
    sha_all = page.evaluate("view.project.snapshot.sha256")
    all_summary = page.evaluate("view.project.snapshot.result.summary.spatial_summary")

    # Apply explicit GeoJSON AOI
    loc("#aoiMode").select_option("explicit")
    loc("#aoiFile").set_input_files(aoi_path)
    wait_ok()
    assert "Historical" in loc("#side").inner_text()
    # Stale snapshot must block Deliver before recompute
    loc("#deliver").click()
    assert "Current comparison required" in loc("#message").inner_text()

    # Recompute with AOI
    loc("#run").click()
    wait_ok()
    sha_aoi = page.evaluate("view.project.snapshot.sha256")
    assert sha_aoi != sha_all
    aoi_summary = page.evaluate("view.project.snapshot.result.summary.spatial_summary")
    assert aoi_summary["aoi"]["active"] is True
    page.screenshot(path=out / f"{tag}-01-aoi-overview.png", full_page=True)

    # Verify independent Shapely AOI counts match UI snapshot 100%
    indep = independent_aoi_check(p_path, c_path, aoi_path)
    assert aoi_summary["aoi"]["sha256"] == indep["aoi_sha256"]
    for role in ("primary", "comparison"):
        assert aoi_summary["layers"][role]["in_scope"] == indep[role]["inside_aoi"]
        assert aoi_summary["layers"][role]["outside_aoi"] == indep[role]["outside_aoi"]
        assert aoi_summary["layers"][role]["aoi_boundary_only"] == indep[role]["aoi_boundary_only"]
        assert aoi_summary["layers"][role]["crosses_aoi_boundary"] == indep[role]["crosses_aoi_boundary"]

    # Record Chinese + formula-like review note on first case
    first_cid = page.evaluate("view.project.snapshot.result.cases[0].id")
    note = "=1+1 复核完成：AOI 内重点异常"
    loc("#side select").select_option("Needs investigation")
    loc("#side textarea").fill(note)

    # Filter to anomalies -> Deliver -> Filtered GPKG & CSV export
    loc("#filterRelation").select_option("anomalies")
    filtered_ids = page.evaluate("filteredCases().map(c => c.id)")
    loc("#deliver").click()
    wait_ok()
    loc("#exportScope").select_option("all")
    page.screenshot(path=out / f"{tag}-02-deliver-gis.png", full_page=True)

    def dl(btn, dest):
        with page.expect_download() as d:
            loc("#" + btn).click()
            wait_ok()
        d.value.save_as(dest)
        return dest

    gpkg_all = dl("exportGpkg", out / f"{tag}-all.gpkg")
    csv_feat_all = dl("exportCsvFeatures", out / f"{tag}-features-all.csv")
    csv_pairs_all = dl("exportCsvPairs", out / f"{tag}-pairs-all.csv")

    gpkg_info = verify_gpkg_file(
        gpkg_all,
        aoi_summary["layers"]["primary"]["in_scope"],
        aoi_summary["layers"]["comparison"]["in_scope"],
        sha_aoi,
        note,
        expected_p_cross=indep["primary"]["crosses_aoi_boundary"],
        expected_c_cross=indep["comparison"]["crosses_aoi_boundary"],
    )

    # Verify CSV formula neutralization & Chinese note & pair closure
    feat_rows = list(csv.DictReader(io.StringIO(csv_feat_all.read_text(encoding="utf8"))))
    pair_rows = list(csv.DictReader(io.StringIO(csv_pairs_all.read_text(encoding="utf8"))))
    assert len(feat_rows) == gpkg_info["primary_rows"] + gpkg_info["comparison_rows"]
    assert len(pair_rows) == gpkg_info["intersecting_pairs_rows"]
    assert sum(1 for r in pair_rows if r["threshold_accepted"] == "1") == gpkg_info["threshold_candidate_pairs_rows"]
    reviewed_csv = [r for r in feat_rows if r["case_id"] == first_cid]
    assert reviewed_csv and reviewed_csv[0]["review_note"].startswith("'=1+1 ")
    assert "复核完成：AOI 内重点异常" in reviewed_csv[0]["review_note"]

    # Filtered export verification (including relational closure of candidate_pairs)
    filtered_summary = None
    if filtered_ids:
        loc("#exportScope").select_option("filtered")
        gpkg_filt = dl("exportGpkg", out / f"{tag}-filtered.gpkg")
        filt_p = page.evaluate("filteredCases().reduce((n, c) => n + c.members.alkis.length, 0)")
        filt_c = page.evaluate("filteredCases().reduce((n, c) => n + c.members.osm.length, 0)")
        p_f, _, _, _ = ingest.read_gpkg_layer(gpkg_filt, "primary_review", None)
        c_f, _, _, _ = ingest.read_gpkg_layer(gpkg_filt, "comparison_review", None)
        assert len(p_f) == filt_p and len(c_f) == filt_c
        pf_uids = {r[2]["feature_uid"] for r in p_f}
        cf_uids = {r[2]["feature_uid"] for r in c_f}
        db_f = sqlite3.connect(gpkg_filt)
        try:
            db_f.row_factory = sqlite3.Row
            fpairs = [dict(r) for r in db_f.execute("SELECT * FROM candidate_pairs")]
            for pr in fpairs:
                assert pr["primary_feature_uid"] in pf_uids and pr["comparison_feature_uid"] in cf_uids
            filtered_summary = dict(db_f.execute("SELECT * FROM export_summary").fetchone())
        finally:
            db_f.close()

    # Save project with AOI -> reload -> reopen -> rebind -> verify identical AOI snapshot SHA & review note
    proj_file = dl("save", out / f"{tag}-project.json")
    page.reload()
    loc("body:not([inert])").wait_for()
    loc("#project").set_input_files(proj_file)
    loc("body:not([inert])").wait_for()
    assert "sources unavailable" in loc("#side").inner_text()
    loc("#import").click()
    load_layers(page, p_path, c_path)
    loc("#rebind").click()
    wait_ok()
    assert page.evaluate("view.project.snapshot.sha256") == sha_aoi
    assert page.evaluate("(cid) => view.project.reviews[cid]?.note", first_cid) == note
    assert page.evaluate("activeAoi?.sha256") == indep["aoi_sha256"]

    return {
        "tag": tag,
        "all_sources_sha256": sha_all,
        "aoi_sha256": indep["aoi_sha256"],
        "aoi_snapshot_sha256": sha_aoi,
        "all_sources_cases": all_summary["cases"]["total"],
        "aoi_summary": aoi_summary,
        "independent_aoi_check": indep,
        "gpkg_readback": gpkg_info,
        "filtered_cases_count": len(filtered_ids),
        "filtered_export_summary": filtered_summary,
        "rebind_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description="G5.1 AOI & GIS-ready Review Delivery offline Chrome acceptance")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--real-data", nargs=2, metavar=("PRIMARY", "COMPARISON"), type=Path)
    args = parser.parse_args()

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    report = {"qgis_manual_acceptance": "NOT RUN (QGIS not installed in this environment; verified via OGC SQLite + ingest.read_gpkg_layer + Shapely)"}

    with TemporaryDirectory() as folder, Bridge(0, Session(0, False, Workspace(folder))) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        url = server.origin
        browser = pw.chromium.launch(
            channel="chrome", headless=True,
            args=["--disable-background-networking", "--no-proxy-server"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 940}, accept_downloads=True)
        context.route(
            "**/*",
            lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort(),
        )
        errors = []
        try:
            syn_p, syn_c, syn_aoi = make_synthetic_aoi_suite(Path(folder))
            p1 = context.new_page()
            p1.on("pageerror", lambda e: errors.append(str(e)))
            report["synthetic"] = run_g51_flow(p1, url, out, syn_p, syn_c, syn_aoi, "synthetic")
            assert not errors, errors

            if args.real_data:
                rp, rc = args.real_data
                real_aoi = make_real_data_aoi(Path(folder), rp, rc)
                p2 = context.new_page()
                p2.on("pageerror", lambda e: errors.append(str(e)))
                real_res = run_g51_flow(p2, url, out, rp, rc, real_aoi, "real_data")
                real_res["input_hashes"] = {
                    "primary_name": rp.name,
                    "primary_sha256": sha256_file(rp),
                    "comparison_name": rc.name,
                    "comparison_sha256": sha256_file(rc),
                }
                report["real_data"] = real_res
                assert not errors, errors

            report["external_api_calls"] = server.session.attempted
            assert server.session.attempted == 0
        finally:
            browser.close()
            server.shutdown()

    (out / "g51_acceptance_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("G5.1 ACCEPTANCE PASS", json.dumps({
        k: (v["aoi_snapshot_sha256"] if isinstance(v, dict) and "aoi_snapshot_sha256" in v else v)
        for k, v in report.items()
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
