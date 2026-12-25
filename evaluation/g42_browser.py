"""G4.2 Spatial Review Reliability & Navigation offline Chrome acceptance script.

Usage:
  python -B evaluation/g42_browser.py OUTPUT_DIRECTORY
  python -B evaluation/g42_browser.py OUTPUT_DIRECTORY --real-data PRIMARY COMPARISON
"""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from inspector_bridge import Bridge, Session, Workspace


def make_large_synthetic_pair(folder: Path, count: int = 520):
    """Create a deterministic synthetic dataset with >500 cases including 1:N and no_candidate."""
    dx, dy = 0.00014, 0.00009
    p_feats, c_feats = [], []
    # Case 0: one-to-many (1 primary -> 2 comparison)
    ax, bx = 10.0, 10.0 + dx
    ay, by = 50.0, 50.0 + dy
    p_feats.append(dict(type="Feature", properties={"fid": "P0_1toN"},
                        geometry=dict(type="Polygon", coordinates=[[[ax, ay], [bx, ay], [bx, by], [ax, by], [ax, ay]]])))
    for j, (u0, u1) in enumerate([(0.0, 0.75), (0.65, 1.0)]):
        x0, x1 = 10.0 + u0 * dx, 10.0 + u1 * dx
        c_feats.append(dict(type="Feature", properties={"osm_id": f"C0_{j}"},
                            geometry=dict(type="Polygon", coordinates=[[[x0, ay], [x1, ay], [x1, by], [x0, by], [x0, ay]]])))
    # Remaining count-1 disjoint primary polygons -> >500 no_candidate cases
    cols = 25
    for i in range(1, count):
        r, col = divmod(i, cols)
        x0 = 10.0 + (col + 2) * dx * 2.0
        y0 = 50.0 + (r + 1) * dy * 2.0
        x1, y1 = x0 + dx, y0 + dy
        p_feats.append(dict(type="Feature", properties={"fid": f"P{i}"},
                            geometry=dict(type="Polygon", coordinates=[[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]])))
    p_path = folder / "g42_large_primary.geojson"
    c_path = folder / "g42_large_comparison.geojson"
    p_path.write_text(json.dumps(dict(type="FeatureCollection", features=p_feats)), encoding="utf8")
    c_path.write_text(json.dumps(dict(type="FeatureCollection", features=c_feats)), encoding="utf8")
    return p_path, c_path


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


def click_case_on_map(page, case_id: str):
    """Fit the map around a case's first member polygon and click a guaranteed interior point."""
    pt = page.evaluate("""(cid) => {
      const c = view.project.snapshot.result.cases.find(x => x.id === cid);
      const slot = c.members.alkis.length ? "alkis" : "osm";
      const uid = c.members[slot][0];
      const shape = map.shapes[slot].get(uid);
      const b = shape.bounds;
      map.fit(b, 80);
      // Sample bbox center first, then a 13x13 interior grid using Canvas isPointInPath
      // so concave/L-shaped polygons are hit cleanly without clicking neighboring buildings.
      const ctx = map.hitContext;
      const cands = [[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]];
      for (let i = 1; i <= 13; i++) {
        for (let j = 1; j <= 13; j++) {
          cands.push([b[0] + (b[2] - b[0]) * (i / 14), b[1] + (b[3] - b[1]) * (j / 14)]);
        }
      }
      let best = null;
      for (const [wx, wy] of cands) {
        if (!ctx.isPointInPath(shape.path, wx, wy)) continue;
        // Prefer a point not overlapping any other case's polygon.
        let otherHit = false;
        for (const s of map.sources) {
          for (const [oid, sh] of map.shapes[s]) {
            if (view.map.features[s][oid].case === cid) continue;
            const ob = sh.bounds;
            if (wx < ob[0] || wx > ob[2] || wy < ob[1] || wy > ob[3]) continue;
            if (ctx.isPointInPath(sh.path, wx, wy)) { otherHit = true; break; }
          }
          if (otherHit) break;
        }
        if (!otherHit) { best = [wx, wy]; break; }
        if (!best) best = [wx, wy];
      }
      if (!best) best = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2];
      return {wx: best[0], wy: best[1]};
    }""", case_id)
    page.wait_for_timeout(120)
    coords = page.evaluate("""({wx, wy}) => {
      const [x, y] = map.pixelAt(wx, wy);
      return {x, y};
    }""", pt)
    page.locator("#canvas").click(position=coords)
    page.wait_for_timeout(120)


def assert_case_highlighted_in_list(page, case_id: str):
    btn = page.locator(f'#list button[data-id="{case_id}"]')
    assert btn.count() == 1, f"Case {case_id} not rendered in #list DOM"
    assert btn.get_attribute("aria-current") == "true", f"Case {case_id} not highlighted"
    assert page.locator("#list button").count() <= 200, "Pagination cap exceeded"


def verify_dataset(page, url: str, out: Path, p_path: Path, c_path: Path, tag: str):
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

    total_cases = page.evaluate("view.project.snapshot.result.cases.length")
    assert total_cases >= 501, f"Expected >=501 cases for pagination check, got {total_cases}"
    sha_initial = page.evaluate("view.project.snapshot.sha256")

    # --- P0.1: Select a case, record review, go to Import, re-click Check spatial correspondence ---
    target_idx = min(23, total_cases - 1)
    review_case_id = page.evaluate("(i) => view.project.snapshot.result.cases[i].id", target_idx)
    loc(f'#list button[data-id="{review_case_id}"]').click()
    note = f"{tag} review note on {review_case_id}\nMust survive identical re-run"
    loc("#side select").select_option("Needs investigation")
    loc("#side textarea").fill(note)
    assert page.evaluate("Object.keys(view.project.reviews).length") == 1

    loc("#import").click()
    loc("#checkSpatial").click()
    wait_ok()
    sha_rerun = page.evaluate("view.project.snapshot.sha256")
    assert sha_rerun == sha_initial, "Identical re-run changed snapshot SHA"
    assert page.evaluate("Object.keys(view.project.reviews).length") == 1, "Review lost on identical re-run!"
    assert page.evaluate("selected") == review_case_id, "Selected case lost on identical re-run!"
    assert loc("#side textarea").input_value() == note
    page.screenshot(path=out / f"{tag}-01-p0-preserved.png", full_page=True)

    # --- P1.1: Map clicks on case #201 (idx 200), #501 (idx 500), and last case (idx -1) ---
    checked_indices = {}
    for label, idx in [("case_201", 200), ("case_501", 500), ("case_last", total_cases - 1)]:
        cid = page.evaluate("(i) => view.project.snapshot.result.cases[i].id", idx)
        click_case_on_map(page, cid)
        assert page.evaluate("selected") == cid
        assert_case_highlighted_in_list(page, cid)
        checked_indices[label] = {
            "id": cid,
            "page_info": loc("#pageInfo").inner_text(),
            "rendered_buttons": loc("#list button").count(),
        }
        if label == "case_501":
            page.screenshot(path=out / f"{tag}-02-p1-map-case501-in-list.png", full_page=True)

    # --- P1.2: Filter exclusion -> map click does NOT silently clear filter, offers locate button ---
    loc("#filterRelation").select_option("one_to_many")
    excluded_id = page.evaluate("""() => view.project.snapshot.result.cases.find(c => c.relation === "no_candidate").id""")
    click_case_on_map(page, excluded_id)
    assert loc("#filterRelation").input_value() == "one_to_many", "Filter was silently cleared!"
    assert loc("#listNotice").is_visible(), "Filter exclusion notice not shown"
    assert excluded_id in loc("#listNoticeText").inner_text()
    page.screenshot(path=out / f"{tag}-03-p1-filter-excluded-notice.png", full_page=True)
    loc("#clearAndLocate").click()
    assert loc("#filterRelation").input_value() == "all"
    assert not loc("#listNotice").is_visible()
    assert_case_highlighted_in_list(page, excluded_id)

    # --- P0.3: Unsaved review guard when changing threshold + stale export block + historical archive ---
    loc("#settings > details > summary").click()
    loc("#iou").fill("0.9")
    loc("#iou").dispatch_event("input")
    assert "Historical" in loc("#side").inner_text()
    assert not loc("#side textarea").count()
    # Stale snapshot must still block Deliver
    loc("#deliver").click()
    assert "Current comparison required" in loc("#message").inner_text()

    # Refresh profiles with unsaved review after modifying parameters must NOT bypass guard
    loc("#refresh").click()
    loc("#unsavedDialog[open]").wait_for()
    loc("#unsavedCancel").click()
    assert not loc("#unsavedDialog[open]").count()
    assert page.evaluate("view.project.snapshot.sha256") == sha_initial

    # Clicking Compare candidates with unsaved review must open guard dialog
    loc("#run").click()
    loc("#unsavedDialog[open]").wait_for()
    page.screenshot(path=out / f"{tag}-04-p0-unsaved-dialog.png", full_page=True)
    # Cancel keeps prior stale state untouched
    loc("#unsavedCancel").click()
    assert not loc("#unsavedDialog[open]").count()
    assert page.evaluate("view.project.snapshot.sha256") == sha_initial

    # Continue without saving -> creates new snapshot, does NOT transfer old review, archives as historical
    loc("#run").click()
    loc("#unsavedDialog[open]").wait_for()
    loc("#unsavedContinue").click()
    wait_ok()
    sha_changed = page.evaluate("view.project.snapshot.sha256")
    assert sha_changed != sha_initial
    assert page.evaluate("Object.keys(view.project.reviews).length") == 0, "Old review transferred to new snapshot!"
    assert "Historical reviews" in loc("#side").inner_text(), "Prior review not archived as historical!"

    # --- P0.4: Save new project WITH historical archive -> reload -> reopen -> rebind ---
    loc("#deliver").click()
    wait_ok()
    with page.expect_download() as dl:
        loc("#save").click()
        wait_ok()
    proj_file = out / f"{tag}-saved-project.json"
    dl.value.save_as(proj_file)
    saved_obj = json.loads(proj_file.read_text(encoding="utf8"))
    saved_sha = saved_obj["snapshot"]["sha256"]
    assert saved_sha == sha_changed
    assert len(saved_obj.get("history", [])) == 1, "Historical archive missing from saved project JSON!"
    assert saved_obj["history"][0]["snapshot"] == sha_initial
    assert saved_obj["history"][0]["reviews"][review_case_id]["note"] == note

    # Also verify Markdown export includes the historical archive
    with page.expect_download() as dl_md:
        loc("#markdown").click()
        wait_ok()
    md_file = out / f"{tag}-report.md"
    dl_md.value.save_as(md_file)
    assert "Historical review archive" in md_file.read_text(encoding="utf8")

    # Reload -> Reopen -> historical archive must survive BEFORE and AFTER rebind
    page.reload()
    loc("body:not([inert])").wait_for()
    loc("#project").set_input_files(proj_file)
    loc("body:not([inert])").wait_for()
    assert "sources unavailable" in loc("#side").inner_text()
    assert "Historical reviews" in loc("#side").inner_text(), "Historical reviews lost after reopen!"
    loc("#import").click()
    load_layers(page, p_path, c_path)
    loc("#rebind").click()
    wait_ok()
    assert page.evaluate("view.project.snapshot.sha256") == saved_sha
    assert page.evaluate("historicalReviews.length") == 1, "Historical reviews lost after rebind!"
    assert "Historical reviews" in loc("#side").inner_text()

    return {
        "tag": tag,
        "total_cases": total_cases,
        "snapshot_sha256": sha_initial,
        "changed_threshold_sha256": sha_changed,
        "rebound_sha256": saved_sha,
        "p0_same_snapshot_preserved": True,
        "p0_unsaved_guard_and_archive": True,
        "p1_map_list_checks": checked_indices,
        "p1_filter_excluded_notice": excluded_id,
    }


def main():
    parser = argparse.ArgumentParser(description="G4.2 Spatial Review Reliability & Navigation Chrome acceptance")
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
            syn_p, syn_c = make_large_synthetic_pair(Path(folder), count=520)
            p1 = context.new_page()
            p1.on("pageerror", lambda e: errors.append(str(e)))
            report["synthetic_520"] = verify_dataset(p1, url, out, syn_p, syn_c, "synthetic_520")
            assert not errors, errors

            if args.real_data:
                p2 = context.new_page()
                p2.on("pageerror", lambda e: errors.append(str(e)))
                report["real_data"] = verify_dataset(p2, url, out, args.real_data[0], args.real_data[1], "real_data")
                assert not errors, errors

            report["external_api_calls"] = server.session.attempted
            assert server.session.attempted == 0
        finally:
            browser.close()
            server.shutdown()

    (out / "g42_acceptance_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("G4.2 ACCEPTANCE PASS", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
