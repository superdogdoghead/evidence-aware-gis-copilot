"""G6.1 Professional Workflow UX Polish offline Chrome acceptance script.

Usage:
  python -B evaluation/g61_browser.py OUTPUT_DIRECTORY
  python -B evaluation/g61_browser.py OUTPUT_DIRECTORY --real-data PRIMARY COMPARISON AOI_GEOJSON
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
import time
import zipfile

from playwright.sync_api import sync_playwright
from shapely.geometry import box, mapping

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from inspector_bridge import Bridge, Session, Workspace


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_synthetic_g61_suite(folder: Path):
    dx, dy = 0.00014, 0.00009

    def poly(x0, x1, y0=0, y1=1):
        ax, bx = 10.0 + x0 * dx, 10.0 + x1 * dx
        ay, by = 50.0 + y0 * dy, 50.0 + y1 * dy
        return dict(type="Polygon", coordinates=[[[ax, ay], [bx, ay], [bx, by], [ax, by], [ax, ay]]])

    p_feats = [
        # P1: 1:1 weak overlap (IoU ~ 0.43, overlap_ratio ~ 0.60)
        dict(type="Feature", id="P1", properties={"height_m": 12.0, "class_pred": "residential"}, geometry=poly(0.0, 1.0)),
        # P2: 1:N (overlaps C2a and C2b)
        dict(type="Feature", id="P2", properties={"height_m": 18.0, "class_pred": "commercial"}, geometry=poly(3.0, 5.0)),
        # P3: crosses AOI boundary (1:1 strong overlap with C3)
        dict(type="Feature", id="P3", properties={"height_m": 22.0, "class_pred": "industrial"}, geometry=poly(6.5, 7.5)),
        # P4: outside AOI
        dict(type="Feature", id="P4", properties={"height_m": 9.0, "class_pred": "other"}, geometry=poly(12.0, 13.0)),
    ]
    c_feats = [
        dict(type="Feature", id="C1", properties={"height_cm": 1220.0, "fclass": "residential"}, geometry=poly(0.0, 2.5)),
        dict(type="Feature", id="C2a", properties={"height_cm": 1800.0, "fclass": "retail"}, geometry=poly(3.0, 3.9)),
        dict(type="Feature", id="C2b", properties={"height_cm": 1750.0, "fclass": "retail"}, geometry=poly(4.1, 5.0)),
        dict(type="Feature", id="C3", properties={"height_cm": 2200.0, "fclass": "warehouse"}, geometry=poly(6.5, 7.5)),
        dict(type="Feature", id="C4", properties={"height_cm": 900.0, "fclass": "other"}, geometry=poly(12.0, 13.0)),
    ]
    p_path = folder / "g61_syn_primary.geojson"
    c_path = folder / "g61_syn_comparison.geojson"
    aoi_path = folder / "g61_syn_aoi.geojson"
    p_path.write_text(json.dumps(dict(type="FeatureCollection", features=p_feats)), encoding="utf8")
    c_path.write_text(json.dumps(dict(type="FeatureCollection", features=c_feats)), encoding="utf8")
    # AOI covers x in [-0.5, 7.0]: P1, P2 inside; P3 crosses right boundary at x=7.0; P4 outside
    aoi_geom = box(10.0 - 0.5 * dx, 50.0 - 0.5 * dy, 10.0 + 7.0 * dx, 50.0 + 1.5 * dy)
    aoi_path.write_text(json.dumps(dict(
        type="FeatureCollection",
        features=[dict(type="Feature", properties={"name": "g61_syn_aoi"}, geometry=mapping(aoi_geom))],
    )), encoding="utf8")
    return p_path, c_path, aoi_path


def verify_gpkg_closure(gpkg_path: Path):
    conn = sqlite3.connect(str(gpkg_path))
    try:
        p_uids = {r[0] for r in conn.execute("SELECT feature_uid FROM primary_review")}
        c_uids = {r[0] for r in conn.execute("SELECT feature_uid FROM comparison_review")}
        pairs = conn.execute("SELECT primary_feature_uid, comparison_feature_uid FROM candidate_pairs").fetchall()
        dangling = [p for p in pairs if p[0] not in p_uids or p[1] not in c_uids]
        cur = conn.execute("SELECT * FROM export_summary")
        cols = [d[0] for d in cur.description]
        summary_rows = [dict(zip(cols, row)) for row in cur.fetchall()]
        return {
            "primary_rows": len(p_uids),
            "comparison_rows": len(c_uids),
            "pair_rows": len(pairs),
            "dangling_pairs": len(dangling),
            "export_summary": summary_rows,
        }
    finally:
        conn.close()


def run_workflow(page, url: str, out: Path, tag: str, p_path: Path, c_path: Path, aoi_path: Path,
                 objective: str = None, capture_screenshots: bool = False):
    t0 = time.perf_counter()
    clicks = 0
    recomputations = 0
    loc = page.locator

    def wait_ok():
        loc("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()

    def click_counted(locator):
        nonlocal clicks
        locator.click()
        clicks += 1

    page.goto(url + "/generic")
    page.get_by_text("Choose two local polygon sources", exact=False).wait_for()
    page.set_default_timeout(20000)

    # 1. Load both layers on Import
    for i, fp in enumerate((p_path, c_path)):
        loc("#uploads input[type=file]").nth(i).set_input_files(fp)
        wait_ok()
        click_counted(page.get_by_text("Open layer", exact=True))
        wait_ok()

    # P0-1a: Verify residual synthetic demo caption is completely gone
    assert loc("#demoWrap").count() == 0, "Residual #demoWrap still in DOM after file upload"
    assert "Synthetic data" not in loc("#sources").inner_text(), "Residual synthetic demo text visible"

    # P0-1b: Verify AOI panel is immediately available on 1 Import BEFORE running Check spatial correspondence
    assert loc("#aoiSlotImport #aoiPanel").is_visible(), "#aoiPanel must be visible in #aoiSlotImport on 1 Import"
    loc("#aoiMode").select_option("explicit")
    clicks += 1

    # P0-1c: Clicking Draw rectangle on map before map preview exists shows explicit guidance (no crash)
    click_counted(loc("#aoiDrawBtn"))
    msg_before_map = loc("#message").inner_text()
    assert "Map preview is not loaded yet" in msg_before_map, msg_before_map

    # P0-1d: Upload AOI GeoJSON directly on 1 Import before first spatial check
    loc("#aoiFile").set_input_files(aoi_path)
    wait_ok()
    assert aoi_path.name in loc("#aoiStatus").inner_text(), loc("#aoiStatus").inner_text()
    if capture_screenshots:
        page.screenshot(path=out / f"{tag}_01_import_aoi_ready.png", full_page=True)

    # P0-1e: Single click on Check spatial correspondence applies AOI on first run (1 recomputation, not 2)
    click_counted(loc("#checkSpatial"))
    wait_ok()
    recomputations += 1

    # Optionally set objective if requested (for exact G6.0 SHA parity verification)
    if objective:
        loc("#settings > details > summary").click()
        loc("#objective").fill(objective)
        click_counted(loc("#run"))
        wait_ok()
        # Close settings details so UI stays clean
        loc("#settings > details > summary").click()

    snap_initial = page.evaluate("view.project.snapshot")
    res_initial = snap_initial["result"]
    assert res_initial["summary"]["spatial_summary"]["aoi"]["mode"] == "polygon_geojson", "AOI must be active on first Check spatial correspondence"

    # P0-2: Verify Attribute readiness cards are compact, scannable, and never wrap mid-word
    loc("#preflightPanel").wait_for()
    assert loc("#preflightPanel .field-card").count() > 0, "Expected .field-card items in #preflightPanel"
    assert "0 comparable" in loc("#preflightPanel").inner_text()
    # Open Primary & Comparison fields sections so .field-card items are visibly rendered for layout & wrap verification
    loc("#preflightPanel details > summary", has_text="Primary fields").click()
    loc("#preflightPanel details > summary", has_text="Comparison fields").click()
    loc("#preflightPanel .field-card > summary").first.wait_for(state="visible")

    # Check tag/type single-line no-wrap and zero horizontal overflow on desktop & narrow mobile
    for vw, vh in ((1440, 940), (390, 844)):
        page.set_viewport_size({"width": vw, "height": vh})
        page.wait_for_timeout(100)
        overflow = page.evaluate("document.documentElement.scrollWidth > innerWidth")
        assert not overflow, f"Horizontal overflow at {vw}x{vh}"
        wrap_issues = page.evaluate("""() => {
            const bad = [];
            for (const el of document.querySelectorAll('#preflightPanel .tag, #preflightPanel .field-type')) {
                const cs = getComputedStyle(el);
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                if (cs.whiteSpace !== 'nowrap' || r.height > 32) {
                    bad.push({text: el.textContent, ws: cs.whiteSpace, h: r.height});
                }
            }
            return bad;
        }""")
        assert not wrap_issues, f"Mid-word wrap issues at {vw}x{vh}: {wrap_issues}"
    page.set_viewport_size({"width": 1440, "height": 940})
    page.wait_for_timeout(100)

    # Expand one field card to confirm all 3 denominators & details remain accessible
    loc("#preflightPanel .field-card > summary").first.click()
    card_body_text = loc("#preflightPanel .field-card[open] .field-card-body").first.inner_text()
    for token in ("Full ", "Scope ", "1:1 ", "In scope missing"):
        assert token in card_body_text, f"Missing {token} in expanded field card: {card_body_text}"
    if capture_screenshots:
        page.screenshot(path=out / f"{tag}_02_preflight_cards.png", full_page=False)
    # Verify no auto-confirmation
    pf_data = page.evaluate("view.preflight")
    assert all(s["confirmation"] == "pending" and s["semantic"] == "unverified" for s in pf_data["suggestions"])

    # P1-3: Triage-first layout + manual accordion persistence across 3 distinct anomaly types
    cases_meta = page.evaluate("""() => view.project.snapshot.result.cases.map(c => ({
        id: c.id,
        relation: c.relation,
        warnings: c.warnings || []
    }))""")

    pick_1n = next((c for c in cases_meta if c["relation"] in ("one_to_many", "many_to_one")), None)
    pick_weak = next((c for c in cases_meta if "weak_overlap" in c["warnings"] and (not pick_1n or c["id"] != pick_1n["id"])), None)
    pick_cross = next((c for c in cases_meta if "crosses_aoi_boundary" in c["warnings"] and c["id"] not in {pick_1n["id"] if pick_1n else "", pick_weak["id"] if pick_weak else ""}), None)
    triage_picks = [
        ("one_to_many_or_n1", pick_1n, "Needs investigation", "1:N/N:1 split candidate — verify footprint grouping in QGIS."),
        ("weak_overlap", pick_weak, "Needs investigation", "Weak overlap near threshold — inspect geometry alignment."),
        ("crosses_aoi_boundary", pick_cross, "Review completed", "跨界要素复核完成：完整原始几何已保留。"),
    ]
    assert all(p[1] is not None for p in triage_picks), f"Missing one of the 3 anomaly types: {triage_picks}"

    # Select first anomaly via search + list click
    first_case = triage_picks[0][1]
    loc("#find").fill(first_case["id"])
    page.wait_for_timeout(80)
    click_counted(loc("#list button").first)
    page.wait_for_timeout(80)

    # Verify Selected case + Review box are ABOVE overview accordions and immediately visible without scrolling!
    triage_layout = page.evaluate("""() => {
        const side = document.getElementById('side');
        const sel = side.querySelector('select');
        const ta = side.querySelector('textarea');
        const sum = document.getElementById('summaryPanel');
        const pf = document.getElementById('preflightPanel');
        const selRect = sel.getBoundingClientRect();
        const taRect = ta.getBoundingClientRect();
        const sumRect = sum.getBoundingClientRect();
        const pfRect = pf.getBoundingClientRect();
        return {
            selectedAboveSummary: taRect.bottom <= sumRect.top + 2,
            summaryOpen: sum.open,
            preflightOpen: pf.open,
            reviewVisibleInViewport: selRect.top >= 0 && taRect.bottom <= window.innerHeight,
            reviewTopPx: Math.round(selRect.top),
            reviewBottomPx: Math.round(taRect.bottom),
            viewportHeight: window.innerHeight,
            pfTopPx: Math.round(pfRect.top)
        };
    }""")
    assert triage_layout["selectedAboveSummary"], f"Review must appear above summary: {triage_layout}"
    assert triage_layout["summaryOpen"] is False, "Summary should default-collapse in triage mode"
    assert triage_layout["preflightOpen"] is False, "Preflight should default-collapse in triage mode"
    assert triage_layout["reviewVisibleInViewport"], f"Review controls must be visible without scrolling: {triage_layout}"

    loc("#side select").select_option(triage_picks[0][2])
    loc("#side textarea").fill(triage_picks[0][3])
    if capture_screenshots:
        page.screenshot(path=out / f"{tag}_03_triage_first_review.png", full_page=False)

    # Test manual accordion persistence: open #preflightPanel, switch to 2nd case -> MUST stay open!
    loc("#preflightPanel > summary").click()
    assert page.evaluate("document.getElementById('preflightPanel').open") is True

    second_case = triage_picks[1][1]
    loc("#find").fill(second_case["id"])
    page.wait_for_timeout(80)
    click_counted(loc("#list button").first)
    page.wait_for_timeout(80)
    assert page.evaluate("document.getElementById('preflightPanel').open") is True, "Manual #preflightPanel open state was lost on case switch!"
    assert page.evaluate("document.getElementById('summaryPanel').open") is False
    loc("#side select").select_option(triage_picks[1][2])
    loc("#side textarea").fill(triage_picks[1][3])

    # Manually close #preflightPanel, switch to 3rd case -> MUST stay closed!
    loc("#preflightPanel > summary").click()
    assert page.evaluate("document.getElementById('preflightPanel').open") is False
    third_case = triage_picks[2][1]
    loc("#find").fill(third_case["id"])
    page.wait_for_timeout(80)
    click_counted(loc("#list button").first)
    page.wait_for_timeout(80)
    assert page.evaluate("document.getElementById('preflightPanel').open") is False, "Manual #preflightPanel closed state was lost on case switch!"
    loc("#side select").select_option(triage_picks[2][2])
    loc("#side textarea").fill(triage_picks[2][3])

    # P1-5: Filter to Reviewed (3 cases), open 4 Deliver, verify clear filter & exact case/feature counts
    loc("#find").fill("")
    loc("#filterReview").select_option("reviewed")
    page.wait_for_timeout(80)
    click_counted(loc("#deliver"))
    wait_ok()

    filter_state_text = loc("#exportFilterState").inner_text()
    loc("#exportScope").select_option("filtered")
    page.wait_for_timeout(50)
    export_count_text = loc("#exportCount").inner_text()
    assert "Review = Reviewed" in filter_state_text, filter_state_text
    assert "3 cases" in export_count_text, export_count_text
    if capture_screenshots:
        page.screenshot(path=out / f"{tag}_04_deliver_filter_and_summary.png", full_page=True)

    # P1-4: Export Summary Markdown, Full Markdown, Evidence JSON, Filtered GPKG, Filtered CSVs, Project JSON
    def dl(btn_id, filename):
        with page.expect_download() as d:
            click_counted(loc("#" + btn_id))
            wait_ok()
        dest = out / f"{tag}_{filename}"
        d.value.save_as(dest)
        return dest

    summary_md_path = dl("summaryMarkdown", "summary.md")
    full_md_path = dl("markdown", "full.md")
    evidence_path = dl("evidence", "evidence.json")
    gpkg_filtered_path = dl("exportGpkg", "filtered.gpkg")
    csv_features_path = dl("exportCsvFeatures", "filtered_features.csv")
    csv_pairs_path = dl("exportCsvPairs", "filtered_pairs.csv")
    loc("#exportScope").select_option("all")
    gpkg_all_path = dl("exportGpkg", "all.gpkg")
    proj_path = dl("save", "project.json")

    summary_md = summary_md_path.read_text(encoding="utf8")
    full_md = full_md_path.read_text(encoding="utf8")
    evidence_json = json.loads(evidence_path.read_text(encoding="utf8"))
    snap_sha = snap_initial["sha256"]

    assert snap_sha in summary_md and snap_sha in full_md
    assert len(summary_md) < len(full_md), f"Summary ({len(summary_md)}) should be smaller than full ({len(full_md)})"
    for _, cobj, _, note in triage_picks:
        assert cobj["id"] in summary_md, f"Reviewed case {cobj['id']} missing from Summary Markdown"
        assert note in summary_md, f"Review note missing from Summary Markdown"

    # Verify GPKG relational closure (0 dangling pairs)
    gpkg_filtered_stats = verify_gpkg_closure(gpkg_filtered_path)
    gpkg_all_stats = verify_gpkg_closure(gpkg_all_path)
    assert gpkg_filtered_stats["dangling_pairs"] == 0, gpkg_filtered_stats
    assert gpkg_all_stats["dangling_pairs"] == 0, gpkg_all_stats
    assert f"{gpkg_filtered_stats['primary_rows']} primary" in export_count_text, (gpkg_filtered_stats, export_count_text)
    assert f"{gpkg_filtered_stats['comparison_rows']} comparison" in export_count_text, (gpkg_filtered_stats, export_count_text)

    # Verify CSV features & pairs row counts match filtered GPKG
    feat_rows = list(csv.DictReader(csv_features_path.read_text(encoding="utf8").splitlines()))
    pairs_rows = list(csv.DictReader(csv_pairs_path.read_text(encoding="utf8").splitlines()))
    assert len(feat_rows) == gpkg_filtered_stats["primary_rows"] + gpkg_filtered_stats["comparison_rows"]
    assert len(pairs_rows) == gpkg_filtered_stats["pair_rows"]

    # Reload -> Reopen -> Rebind -> verify identical SHA and all 3 review notes restored
    page.reload()
    loc("body:not([inert])").wait_for()
    loc("#project").set_input_files(proj_path)
    loc("body:not([inert])").wait_for()
    assert "sources unavailable" in loc("#side").inner_text()
    loc("#import").click()
    for i, fp in enumerate((p_path, c_path)):
        loc("#uploads input[type=file]").nth(i).set_input_files(fp)
        wait_ok()
        page.get_by_text("Open layer", exact=True).click()
        wait_ok()
    loc("#rebind").click()
    wait_ok()

    rebound_sha = page.evaluate("view.project.snapshot.sha256")
    rebound_reviews = page.evaluate("view.project.reviews")
    assert rebound_sha == snap_sha, (rebound_sha, snap_sha)
    assert len(rebound_reviews) == 3, rebound_reviews
    for _, cobj, state, note in triage_picks:
        assert rebound_reviews[cobj["id"]]["state"] == state
        assert rebound_reviews[cobj["id"]]["note"] == note

    sp = res_initial["summary"]["spatial_summary"]
    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "tag": tag,
        "snapshot_sha256": snap_sha,
        "rebound_sha256": rebound_sha,
        "recomputations_to_aoi_result": recomputations,
        "automated_clicks": clicks,
        "automated_timing_s": elapsed,
        "triage_layout": triage_layout,
        "summary_md_bytes": len(summary_md.encode("utf8")),
        "summary_md_lines": summary_md.count("\n") + 1,
        "full_md_bytes": len(full_md.encode("utf8")),
        "full_md_lines": full_md.count("\n") + 1,
        "export_filter_state": filter_state_text,
        "export_count_text": export_count_text,
        "gpkg_filtered": gpkg_filtered_stats,
        "gpkg_all": gpkg_all_stats,
        "spatial_summary": {
            "primary_in_aoi": sp["layers"]["primary"]["in_scope"],
            "comparison_in_aoi": sp["layers"]["comparison"]["in_scope"],
            "primary_crossing": sp["layers"]["primary"].get("crosses_aoi_boundary", 0),
            "comparison_crossing": sp["layers"]["comparison"].get("crosses_aoi_boundary", 0),
            "raw_pairs": sp["pairs"]["raw_intersecting"],
            "threshold_pairs": sp["pairs"]["threshold_candidates"],
            "components": sp["components"]["total_with_candidates"],
            "relations": {k: sp["components"][k] for k in ("one_to_one", "one_to_many", "many_to_one", "ambiguous_many_to_many", "weak_overlap_one_to_one")},
            "no_candidate": sp["cases"]["no_candidate_records"],
            "total_cases": sp["cases"]["total"],
        },
        "reviewed_cases": [
            {"kind": kind, "case_id": cobj["id"], "state": state}
            for kind, cobj, state, _ in triage_picks
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--real-data", nargs=3, metavar=("PRIMARY", "COMPARISON", "AOI"), default=None)
    parser.add_argument("--objective", default=None)
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        syn_p, syn_c, syn_aoi = make_synthetic_g61_suite(tmp)
        with Bridge(0, Session(0, False, Workspace(tmpdir))) as server, sync_playwright() as pw:
            Thread(target=server.serve_forever, daemon=True).start()
            url = server.origin
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--disable-background-networking", "--no-proxy-server"],
            )
            context = browser.new_context(viewport={"width": 1440, "height": 940}, accept_downloads=True)
            context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
            errors = []
            page = context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                report = {
                    "synthetic": run_workflow(page, url, out, "syn", syn_p, syn_c, syn_aoi, capture_screenshots=False),
                    "real_data": None,
                }
                if args.real_data:
                    rp, rc, raoi = (Path(x) for x in args.real_data)
                    report["real_data"] = run_workflow(
                        page, url, out, "beijing_g61", rp, rc, raoi,
                        objective=args.objective,
                        capture_screenshots=True,
                    )
                    report["real_data_hashes"] = {
                        "primary_sha256": sha256_file(rp),
                        "comparison_sha256": sha256_file(rc),
                        "aoi_sha256": sha256_file(raoi),
                    }
                assert not errors, f"Page errors: {errors}"
                assert server.session.attempted == 0, f"External API calls: {server.session.attempted}"
                report["external_api_calls"] = server.session.attempted
                (out / "g61_acceptance_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
                print("G6.1 ACCEPTANCE PASS", json.dumps({
                    "synthetic_sha": report["synthetic"]["snapshot_sha256"],
                    "real_sha": report["real_data"]["snapshot_sha256"] if report["real_data"] else None,
                    "external_api_calls": report["external_api_calls"],
                }))
            finally:
                browser.close()
                server.shutdown()


if __name__ == "__main__":
    main()
