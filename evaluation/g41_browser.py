"""G4.1 Geometry-first Spatial Review offline Chrome acceptance script.

Usage:
  python -B evaluation/g41_browser.py OUTPUT_DIRECTORY
  python -B evaluation/g41_browser.py OUTPUT_DIRECTORY --real-data PRIMARY COMPARISON
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time

from playwright.sync_api import sync_playwright
from shapely import STRtree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import engine
from generic_snapshot import reopen
from inspector_bridge import Bridge, Session, Workspace


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_geojson(path: Path, specs, key_name, attr_name, attr_val):
    dx, dy = 0.00014, 0.00009
    features = []
    for name, x0, x1 in specs:
        ax, bx = 10.0 + x0 * dx, 10.0 + x1 * dx
        ay, by = 50.0, 50.0 + dy
        ring = [[ax, ay], [bx, ay], [bx, by], [ax, by], [ax, ay]]
        features.append(dict(
            type="Feature",
            properties={key_name: name, attr_name: attr_val, "group": "A"},
            geometry=dict(type="Polygon", coordinates=[ring]),
        ))
    path.write_text(json.dumps(dict(type="FeatureCollection", features=features)), encoding="utf8")
    return path


def make_synthetic_suite(folder: Path):
    multi_p = write_geojson(folder / "g41_multi_primary.geojson", [
        ("P1_1to1", 0, 1.0),
        ("P2_weak", 2, 3.0),
        ("P3_1toN", 4, 5.0),
        ("P4a_Nto1", 6, 6.8),
        ("P4b_Nto1", 6.7, 7.0),
        ("P5_boundary", 8, 9.0),
        ("P6_disjoint", 11, 12.0),
    ], "fid", "class_pred", "residential")
    multi_c = write_geojson(folder / "g41_multi_comparison.geojson", [
        ("C1_1to1", 0, 1.0),
        ("C2_weak", 2, 2.3),
        ("C3a_1toN", 4, 4.8),
        ("C3b_1toN", 4.7, 5.0),
        ("C4_Nto1", 6, 7.0),
        ("C5_boundary", 9, 10.0),
        ("C6_disjoint", 13, 14.0),
    ], "osm_id", "fclass", "building")

    zero_p = write_geojson(folder / "g41_zero_primary.geojson", [("Z1", 0, 1.0)], "fid", "class_pred", "res")
    zero_c = write_geojson(folder / "g41_zero_comparison.geojson", [("Z2", 20, 21.0)], "osm_id", "fclass", "bld")
    return (multi_p, multi_c), (zero_p, zero_c)


def independent_shapely_check(bundles):
    """Independently compute intersection & default-threshold candidate stats with Shapely."""
    crs, window = engine.projectors(bundles, berlin=False)
    scopes = {"alkis": {"mode": "uncertain"}, "osm": {"mode": "uncertain"}}
    geoms, records, _ = engine.select_geometries(
        bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False
    )
    left_items = list(geoms["alkis"].items())
    right_items = list(geoms["osm"].items())
    tree = STRtree([g for _, g in right_items])
    raw_pairs = pos_pairs = boundary_pairs = 0
    cand_pairs = []
    min_area, iou_thr, big_thr, small_thr = 4.0, 0.50, 0.65, 0.10
    for aid, g1 in left_items:
        for idx in tree.query(g1, predicate="intersects"):
            oid, g2 = right_items[idx]
            raw_pairs += 1
            inter = g1.intersection(g2).area
            if inter > 0:
                pos_pairs += 1
                a_r = inter / g1.area
                b_r = inter / g2.area
                iou = inter / (g1.area + g2.area - inter)
                if inter >= min_area and (iou >= iou_thr or (max(a_r, b_r) >= big_thr and min(a_r, b_r) >= small_thr)):
                    cand_pairs.append((aid, oid))
            else:
                boundary_pairs += 1
    adj = defaultdict(set)
    for aid, oid in cand_pairs:
        adj[("alkis", aid)].add(("osm", oid))
        adj[("osm", oid)].add(("alkis", aid))
    visited = set()
    comp_counts = Counter()
    matched = {"alkis": set(), "osm": set()}
    for node in adj:
        if node in visited:
            continue
        stack = [node]
        comp = {"alkis": [], "osm": []}
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            comp[cur[0]].append(cur[1])
            matched[cur[0]].add(cur[1])
            stack.extend(adj[cur] - visited)
        a, b = len(comp["alkis"]), len(comp["osm"])
        kind = ("one_to_one" if (a, b) == (1, 1) else "one_to_many" if a == 1
                else "many_to_one" if b == 1 else "ambiguous_many_to_many")
        comp_counts[kind] += 1
    return {
        "imported": {"primary": len(records["alkis"]), "comparison": len(records["osm"])},
        "valid_geometry": {"primary": len(geoms["alkis"]), "comparison": len(geoms["osm"])},
        "raw_intersecting": raw_pairs,
        "positive_area": pos_pairs,
        "boundary_only": boundary_pairs,
        "threshold_candidates": len(cand_pairs),
        "components": dict(comp_counts),
        "total_components": sum(comp_counts.values()),
        "no_candidate": {
            "primary": len(geoms["alkis"]) - len(matched["alkis"]),
            "comparison": len(geoms["osm"]) - len(matched["osm"]),
        },
        "total_cases": (
            sum(comp_counts.values())
            + (len(geoms["alkis"]) - len(matched["alkis"]))
            + (len(geoms["osm"]) - len(matched["osm"]))
        ),
    }


def load_two_layers(page, primary_path: Path, comp_path: Path):
    loc = page.locator
    def wait_ok():
        loc("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()
    for i, fpath in enumerate((primary_path, comp_path)):
        loc("#uploads input[type=file]").nth(i).set_input_files(fpath)
        wait_ok()
        page.get_by_text("Open layer", exact=True).click()
        wait_ok()


def run_geometry_flow(page, url, out: Path, primary_path: Path, comp_path: Path, tag: str,
                      check_stale=True, check_empty_scope=False):
    t0 = time.perf_counter()
    page.goto(url + "/generic")
    page.get_by_text("Choose two local polygon sources", exact=False).wait_for()
    page.set_default_timeout(15000)
    loc = page.locator

    def wait_ok():
        loc("body:not([inert])").wait_for()
        assert not loc("#message.warn").count(), loc("#message").inner_text()

    load_two_layers(page, primary_path, comp_path)
    t_import = time.perf_counter() - t0

    t1 = time.perf_counter()
    loc("#checkSpatial").click()
    wait_ok()
    t_spatial = time.perf_counter() - t1

    # Layout verification at desktop (1440x940) and narrow (390x844)
    for w, h, suf in [(1440, 940, ""), (390, 844, "-narrow")]:
        page.set_viewport_size(dict(width=w, height=h))
        page.wait_for_timeout(120)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Overflow at {w}x{h}"
        if suf == "":
            page.screenshot(path=out / f"{tag}-01-overview.png", full_page=True)
        elif tag == "synthetic":
            page.screenshot(path=out / f"{tag}-01-overview-narrow.png", full_page=True)
    page.set_viewport_size(dict(width=1440, height=940))

    side_text = loc("#side").inner_text()
    assert "Geometry-only mode" in side_text, side_text
    assert "not entity match accuracy" in side_text, side_text
    assert "not proof of missing data" in side_text, side_text

    # Anomaly filtering & list <-> map bidirectional locate
    t2 = time.perf_counter()
    loc("#filterRelation").select_option("anomalies")
    anom_label = loc("#count").inner_text()
    if loc("#list button").count() > 0:
        loc("#list button").first.click()
        loc("#locate").click()
        page.wait_for_timeout(150)
        page.screenshot(path=out / f"{tag}-02-anomaly-located.png", full_page=True)

        note = f"{tag} geometry review\nChecked footprint alignment"
        loc("#side select").select_option("Needs investigation")
        loc("#side textarea").fill(note)

        loc("#filterRelation").select_option("all")
        loc("#filterReview").select_option("Needs investigation")
        assert loc("#list button").count() == 1
        loc("#filterReview").select_option("all")
    else:
        note = None

    # Map -> List bidirectional click
    target = page.evaluate("""() => {
      const c = view.project.snapshot.result.cases.find(x => x.id !== selected && x.members.alkis.length);
      if (!c) return null;
      const b = map.shapes.alkis.get(c.members.alkis[0]).bounds;
      map.fit(b, 80);
      return c.id;
    }""")
    page.wait_for_timeout(100)
    if target:
        pt = page.evaluate("""(cid) => {
          const c = view.project.snapshot.result.cases.find(x => x.id === cid);
          const b = map.shapes.alkis.get(c.members.alkis[0]).bounds;
          const [x, y] = map.pixelAt((b[0]+b[2])/2, (b[1]+b[3])/2);
          return {x, y};
        }""", target)
        loc("#canvas").click(position=pt)
        page.wait_for_timeout(100)
    t_review = time.perf_counter() - t2

    # Save project & export
    loc("#deliver").click()
    wait_ok()
    page.screenshot(path=out / f"{tag}-03-deliver.png", full_page=True)

    def download_btn(btn, ext):
        with page.expect_download() as dl:
            loc("#" + btn).click()
            wait_ok()
        dest = out / f"{tag}-{btn}{ext}"
        dl.value.save_as(dest)
        return dest

    proj_file = download_btn("save", ".json")
    proj_data = json.loads(proj_file.read_text(encoding="utf8"))
    snap_sha = proj_data["snapshot"]["sha256"]

    # Reload -> Reopen -> sources unavailable -> Rebind -> verify identical SHA & review note
    page.reload()
    loc("body:not([inert])").wait_for()
    loc("#project").set_input_files(proj_file)
    loc("body:not([inert])").wait_for()
    assert "sources unavailable" in loc("#side").inner_text()
    assert not loc("#side textarea").count()

    loc("#import").click()
    load_two_layers(page, primary_path, comp_path)
    loc("#rebind").click()
    wait_ok()
    rebound_sha = page.evaluate("view.project.snapshot.sha256")
    assert rebound_sha == snap_sha, f"Rebound SHA mismatch: {rebound_sha} != {snap_sha}"
    if note is not None:
        loc("#filterReview").select_option("Needs investigation")
        loc("#list button").first.click()
        assert loc("#side textarea").input_value() == note
        loc("#filterReview").select_option("all")

    # Export Markdown & Evidence JSON
    loc("#deliver").click()
    wait_ok()
    md_file = download_btn("markdown", ".md")
    ev_file = download_btn("evidence", ".json")
    md_text = md_file.read_text(encoding="utf8")
    assert "## Quality summary" in md_text
    assert "Geometry-only mode" in md_text
    assert "Disagreement rate: N/A" in md_text
    assert "not entity match accuracy" in md_text
    assert "not proof of missing data" in md_text
    assert snap_sha in md_text

    # Stale snapshot invalidation check (threshold change blocks Deliver/export)
    stale_blocked = False
    if check_stale:
        loc("#compare").click()
        loc("#settings > details > summary").click()
        loc("#iou").fill("0.9")
        loc("#iou").dispatch_event("input")
        assert "Historical" in loc("#side").inner_text()
        assert not loc("#side textarea").count()
        loc("#deliver").click()
        assert "Current comparison required" in loc("#message").inner_text()
        stale_blocked = True
        # Recompute with new threshold -> new SHA
        loc("#run").click()
        wait_ok()
        new_sha = page.evaluate("view.project.snapshot.sha256")
        assert new_sha != snap_sha
        # Restore default threshold for optional empty-scope check
        loc("#iou").fill("0.5")

    empty_scope_summary = None
    if check_empty_scope:
        loc("#scope select").first.select_option("group")
        loc("#scope input").first.fill("NONEXISTENT")
        loc("#run").click()
        wait_ok()
        empty_scope_summary = page.evaluate("view.project.snapshot.result.summary.spatial_summary.layers.primary")
        assert empty_scope_summary["in_scope"] == 0
        assert empty_scope_summary["excluded_total"] == empty_scope_summary["imported"]
        assert empty_scope_summary["exclusions"] == {"scope_filter": empty_scope_summary["imported"]}
        assert empty_scope_summary["threshold_correspondence_rate"] is None
        assert empty_scope_summary["one_to_one_rate"] is None

    return {
        "tag": tag,
        "snapshot_sha256": snap_sha,
        "import_s": round(t_import, 3),
        "spatial_check_s": round(t_spatial, 3),
        "review_s": round(t_review, 3),
        "anomalies_label": anom_label,
        "stale_export_blocked": stale_blocked,
        "markdown_bytes": md_file.stat().st_size,
        "markdown_lines": len(md_text.splitlines()),
        "evidence_bytes": ev_file.stat().st_size,
        "spatial_summary": proj_data["snapshot"]["result"]["summary"]["spatial_summary"],
        "attribute_comparison": proj_data["snapshot"]["result"]["summary"]["attribute_comparison"],
        "empty_scope_primary": empty_scope_summary,
    }


def main():
    parser = argparse.ArgumentParser(description="G4.1 Geometry-first offline Chrome acceptance")
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--real-data", nargs=2, metavar=("PRIMARY", "COMPARISON"), type=Path)
    parser.add_argument("--primary-layer", default=None)
    parser.add_argument("--comparison-layer", default=None)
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
            (multi_p, multi_c), (zero_p, zero_c) = make_synthetic_suite(Path(folder))

            # 1. Synthetic multi-relation + stale invalidation + empty scope
            p1 = context.new_page()
            p1.on("pageerror", lambda e: errors.append(str(e)))
            report["synthetic"] = run_geometry_flow(
                p1, url, out, multi_p, multi_c, "synthetic", check_stale=True, check_empty_scope=True
            )
            assert not errors, errors

            # 2. Zero-candidate disjoint layers
            p2 = context.new_page()
            p2.on("pageerror", lambda e: errors.append(str(e)))
            zero_res = run_geometry_flow(
                p2, url, out, zero_p, zero_c, "zero_candidates", check_stale=False, check_empty_scope=False
            )
            assert zero_res["spatial_summary"]["pairs"]["threshold_candidates"] == 0
            assert zero_res["spatial_summary"]["components"]["total_with_candidates"] == 0
            assert zero_res["spatial_summary"]["cases"]["no_candidate_records"] == 2
            assert zero_res["attribute_comparison"]["evaluations"] == 0
            assert zero_res["attribute_comparison"]["disagreement_rate"] is None
            report["zero_candidates"] = zero_res
            assert not errors, errors

            # 3. Optional real local dataset check + independent Shapely cross-check
            if args.real_data:
                rp, rc = args.real_data
                p_layers = engine.inspect_file(rp, rp.suffix.lower())
                c_layers = engine.inspect_file(rc, rc.suffix.lower())
                p_layer = args.primary_layer or next(l["name"] for l in p_layers if l["supported"])
                c_layer = args.comparison_layer or next(l["name"] for l in c_layers if l["supported"])
                bundles = {
                    "alkis": engine.load_layer(rp, rp.name, p_layer),
                    "osm": engine.load_layer(rc, rc.name, c_layer),
                }
                indep = independent_shapely_check(bundles)
                p3 = context.new_page()
                p3.on("pageerror", lambda e: errors.append(str(e)))
                real_res = run_geometry_flow(
                    p3, url, out, rp, rc, "real_data", check_stale=True, check_empty_scope=False
                )
                assert not errors, errors
                sp = real_res["spatial_summary"]
                assert sp["pairs"]["raw_intersecting"] == indep["raw_intersecting"]
                assert sp["pairs"]["positive_area"] == indep["positive_area"]
                assert sp["pairs"]["boundary_only"] == indep["boundary_only"]
                assert sp["pairs"]["threshold_candidates"] == indep["threshold_candidates"]
                assert sp["components"]["total_with_candidates"] == indep["total_components"]
                assert sp["layers"]["primary"]["no_candidate"] == indep["no_candidate"]["primary"]
                assert sp["layers"]["comparison"]["no_candidate"] == indep["no_candidate"]["comparison"]
                assert sp["cases"]["total"] == indep["total_cases"]
                real_res["input_hashes"] = {
                    "primary_name": rp.name,
                    "primary_layer": p_layer,
                    "primary_sha256": sha256_file(rp),
                    "comparison_name": rc.name,
                    "comparison_layer": c_layer,
                    "comparison_sha256": sha256_file(rc),
                }
                real_res["independent_shapely"] = indep
                real_res["independent_match"] = True
                report["real_data"] = real_res

            report["external_api_calls"] = server.session.attempted
            assert server.session.attempted == 0
        finally:
            browser.close()
            server.shutdown()

    (out / "g41_acceptance_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    print("G4.1 ACCEPTANCE PASS", json.dumps({k: v["snapshot_sha256"] if isinstance(v, dict) and "snapshot_sha256" in v else v for k, v in report.items()}))


if __name__ == "__main__":
    main()
