"""G5.2 Attribute Comparability Preflight offline Chrome acceptance script.

Usage:
  python -B evaluation/g52_browser.py OUTPUT_DIRECTORY
  python -B evaluation/g52_browser.py OUTPUT_DIRECTORY --real-data PRIMARY COMPARISON
"""
import argparse
import hashlib
import json
from pathlib import Path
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
from inspector_bridge import Bridge, Session, Workspace


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_synthetic_preflight_suite(folder: Path):
    dx, dy = 0.00014, 0.00009

    def poly(x0, x1):
        ax, bx = 10.0 + x0 * dx, 10.0 + x1 * dx
        ay, by = 50.0, 50.0 + dy
        return dict(type="Polygon", coordinates=[[[ax, ay], [bx, ay], [bx, by], [ax, by], [ax, ay]]])

    p_feats = [
        dict(type="Feature", id="P1", properties={"height_m": 12.0, "class_pred": "residential", "energy_kWh": 100.0}, geometry=poly(0, 1)),
        dict(type="Feature", id="P2", properties={"height_m": 18.0, "class_pred": "commercial", "energy_kWh": 250.0}, geometry=poly(3, 4)),
    ]
    c_feats = [
        dict(type="Feature", id="C1", properties={"height_cm": 1220.0, "fclass": "residential", "power_MW": 1.0}, geometry=poly(0, 1)),
        dict(type="Feature", id="C2", properties={"height_cm": 1800.0, "fclass": "retail", "power_MW": 2.0}, geometry=poly(3, 4)),
    ]
    p_path = folder / "g52_syn_primary.geojson"
    c_path = folder / "g52_syn_comparison.geojson"
    aoi_path = folder / "g52_syn_aoi.geojson"
    p_path.write_text(json.dumps(dict(type="FeatureCollection", features=p_feats)), encoding="utf8")
    c_path.write_text(json.dumps(dict(type="FeatureCollection", features=c_feats)), encoding="utf8")
    aoi_geom = box(10.0 - 0.5 * dx, 50.0 - 0.5 * dy, 10.0 + 1.5 * dx, 50.0 + 1.5 * dy)
    aoi_path.write_text(json.dumps(dict(
        type="FeatureCollection",
        features=[dict(type="Feature", properties={"name": "syn_aoi"}, geometry=mapping(aoi_geom))],
    )), encoding="utf8")
    return p_path, c_path, aoi_path


def make_real_data_aoi(folder: Path, comp_path: Path):
    c_layer = next(l["name"] for l in engine.inspect_file(comp_path, comp_path.suffix.lower()) if l["supported"])
    ds, native = engine.load_layer(comp_path, comp_path.name, c_layer)
    to_wgs = Transformer.from_crs(ds["provenance"]["source_crs"], "OGC:CRS84", always_xy=True).transform
    wgs_geoms = [transform(g, to_wgs, interleaved=False) for g in native.values() if g is not None and g.is_valid]
    minx = min(g.bounds[0] for g in wgs_geoms)
    miny = min(g.bounds[1] for g in wgs_geoms)
    maxx = max(g.bounds[2] for g in wgs_geoms)
    maxy = max(g.bounds[3] for g in wgs_geoms)
    dx, dy = (maxx - minx) * 0.25, (maxy - miny) * 0.25
    aoi_path = folder / "real_preflight_aoi.geojson"
    aoi_path.write_text(json.dumps(dict(
        type="FeatureCollection",
        features=[dict(type="Feature", properties={"name": "central_subregion_aoi"},
                       geometry=mapping(box(minx + dx, miny + dy, maxx - dx, maxy - dy)))],
    )), encoding="utf8")
    return aoi_path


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


def run_synthetic_preflight(page, url: str, out: Path, p_path: Path, c_path: Path, aoi_path: Path):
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

    # Preflight panel must appear in geometry-only mode showing 0 comparable · N/A and advisory suggestions
    loc("#preflightPanel").wait_for()
    pf_all = page.evaluate("view.preflight")
    assert pf_all["summary"]["expected_comparable_evaluations"] == 0
    assert "0 comparable" in loc("#preflightPanel").inner_text()
    assert any(s["primary_field"] == "height_m" and s["comparison_field"] == "height_cm" for s in pf_all["suggestions"])
    assert any(s["primary_field"] == "class_pred" and s["comparison_field"] == "fclass" for s in pf_all["suggestions"])
    assert all(s["confirmation"] == "pending" and s["semantic"] == "unverified" for s in pf_all["suggestions"])

    # Click "+ Add as pending draft" on a suggestion -> must stay pending/unverified (never auto-confirmed)
    loc("#preflightPanel summary").nth(1).click()
    loc("#preflightPanel button").first.click()
    assert "Stale preflight" in loc("#preflightPanel").inner_text()
    assert page.evaluate("document.querySelectorAll('#rows > details').length") == 1

    # Run comparison with pending draft -> status is pending_pairing, 0 comparable
    loc("#run").click()
    wait_ok()
    pf_pending = page.evaluate("view.preflight")
    assert pf_pending["readiness"][0]["status"] == "pending_pairing"
    assert pf_pending["readiness"][0]["expected_evaluable_1to1"] == 0

    # Apply AOI -> verify denominators drop from 2 to 1 and preflight binding changes
    loc("#aoiMode").select_option("explicit")
    loc("#aoiFile").set_input_files(aoi_path)
    wait_ok()
    loc("#run").click()
    wait_ok()
    pf_aoi = page.evaluate("view.preflight")
    assert pf_aoi["denominators"]["primary"] == {"full_layer": 2, "in_scope": 1, "one_to_one_candidates": 1}
    assert pf_aoi["binding"] != pf_pending["binding"]
    page.screenshot(path=out / "synthetic-preflight.png", full_page=True)

    # Export Markdown and verify 2b. Attribute comparability preflight section
    loc("#deliver").click()
    wait_ok()
    with page.expect_download() as dl:
        loc("#markdown").click()
        wait_ok()
    md_path = out / "synthetic-preflight.md"
    dl.value.save_as(md_path)
    md_text = md_path.read_text(encoding="utf8")
    assert "### 2b. Attribute comparability preflight" in md_text
    assert "0 comparable · N/A" in md_text

    return {
        "all_binding": pf_all["binding"],
        "aoi_binding": pf_aoi["binding"],
        "all_denominators": pf_all["denominators"],
        "aoi_denominators": pf_aoi["denominators"],
        "suggestions_count": len(pf_all["suggestions"]),
    }


def run_real_beijing_preflight(page, url: str, out: Path, p_path: Path, c_path: Path, aoi_path: Path):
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
    pf_all = page.evaluate("view.preflight")

    # Verify Height in CMAB has NO corresponding height field in OSM
    p_fields = {f["field"]: f for f in pf_all["fields"]["primary"]}
    c_fields = {f["field"]: f for f in pf_all["fields"]["comparison"]}
    height_key = next((k for k in p_fields if k.lower() == "height"), None)
    if height_key:
        assert p_fields[height_key]["unpaired_reason"] == "no_corresponding_field"
        assert p_fields[height_key]["range"] is not None

    # Pair a categorical field (e.g. Type/class_pred/Age) with OSM building/fclass WITHOUT declaration ->
    # verify taxonomy_unverified, needs_definition, 0 comparable (literal equality NOT treated as accuracy!)
    p_cat = next((k for k in ("class_pred", "Type", "Age") if k in p_fields), next(iter(p_fields)))
    c_cat = next((k for k in ("fclass", "building") if k in c_fields), next(iter(c_fields)))
    loc("#add").click()
    row = loc("#rows > details").last
    selects = row.locator("select")
    selects.nth(0).select_option(p_cat)
    selects.nth(1).select_option(c_cat)
    selects.nth(2).select_option("categorical")
    selects.last.select_option("confirmed")
    loc("#run").click()
    wait_ok()
    pf_cat_all = page.evaluate("view.preflight")
    r_all = pf_cat_all["readiness"][0]
    assert r_all["status"] == "needs_definition"
    assert "taxonomy_unverified" in r_all["reasons"]
    assert r_all["expected_evaluable_1to1"] == 0
    assert page.evaluate("view.project.snapshot.result.summary.overall.comparable") == 0
    assert page.evaluate("view.project.snapshot.result.summary.overall.disagreement_rate") is None
    page.screenshot(path=out / "beijing-preflight-all.png", full_page=True)

    # Apply explicit AOI and verify denominators & preflight binding update consistently
    loc("#aoiMode").select_option("explicit")
    loc("#aoiFile").set_input_files(aoi_path)
    wait_ok()
    loc("#run").click()
    wait_ok()
    pf_cat_aoi = page.evaluate("view.preflight")
    assert pf_cat_aoi["binding"] != pf_cat_all["binding"]
    assert pf_cat_aoi["denominators"]["primary"]["in_scope"] < pf_cat_all["denominators"]["primary"]["in_scope"]
    assert pf_cat_aoi["denominators"]["primary"]["one_to_one_candidates"] == page.evaluate(
        "view.project.snapshot.result.summary.spatial_summary.components.one_to_one"
    )
    page.screenshot(path=out / "beijing-preflight-aoi.png", full_page=True)

    return {
        "input_hashes": {
            "primary_name": p_path.name,
            "primary_sha256": sha256_file(p_path),
            "comparison_name": c_path.name,
            "comparison_sha256": sha256_file(c_path),
        },
        "height_field_check": p_fields.get(height_key) if height_key else None,
        "tested_categorical_pair": [p_cat, c_cat],
        "all_sources_denominators": pf_cat_all["denominators"],
        "all_sources_readiness": r_all,
        "aoi_denominators": pf_cat_aoi["denominators"],
        "aoi_readiness": pf_cat_aoi["readiness"][0],
        "all_binding": pf_cat_all["binding"],
        "aoi_binding": pf_cat_aoi["binding"],
    }


def main():
    parser = argparse.ArgumentParser(description="G5.2 Attribute Comparability Preflight Chrome acceptance")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--real-data", nargs=2, metavar=("PRIMARY", "COMPARISON"), type=Path)
    args = parser.parse_args()

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    report = {}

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
            syn_p, syn_c, syn_aoi = make_synthetic_preflight_suite(Path(folder))
            p1 = context.new_page()
            p1.on("pageerror", lambda e: errors.append(str(e)))
            report["synthetic"] = run_synthetic_preflight(p1, url, out, syn_p, syn_c, syn_aoi)
            assert not errors, errors

            if args.real_data:
                rp, rc = args.real_data
                real_aoi = make_real_data_aoi(Path(folder), rc)
                p2 = context.new_page()
                p2.on("pageerror", lambda e: errors.append(str(e)))
                report["real_data"] = run_real_beijing_preflight(p2, url, out, rp, rc, real_aoi)
                assert not errors, errors

            report["external_api_calls"] = server.session.attempted
            assert server.session.attempted == 0
        finally:
            browser.close()
            server.shutdown()

    (out / "g52_acceptance_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("G5.2 ACCEPTANCE PASS", json.dumps({
        "synthetic_aoi_binding": report["synthetic"]["aoi_binding"],
        "real_data_aoi_binding": report.get("real_data", {}).get("aoi_binding"),
        "external_api_calls": report["external_api_calls"],
    }))


if __name__ == "__main__":
    main()
