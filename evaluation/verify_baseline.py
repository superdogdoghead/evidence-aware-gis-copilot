"""Reproduce the public-safe Inspector baseline checks using the sibling test runtime."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from inspector_bridge import Session
from matching import ROLES as MATCHING_ROLES
from research import packet, present, request_body, schema_for, validate_proposal
from semantic import NUMERIC_RATIONALE, ROLES, comparison_direction
from transport import DEEPSEEK_KEY
from workspace import Workspace, delivery, layer_identity

FROZEN = ROOT / "evaluation" / "frozen"
FIXTURE_FINGERPRINT = "adee9a516eef26bc486760c6be0654d59578272556a6e55a734b6c56c63ef93a"
HASHES = {
    "provenance/manifests/original-alpha.csv": "32862d49fb53c06fd02dde96d6ad03de80b6b8c43d572947f9e6a1177fa7bf1f",
    "provenance/manifests/hardened-alpha.csv": "54b1e721f2a058ee4a929f4ee5d3132ce31f2d5869dc8ec903fa87125756b4f1",
    "provenance/manifests/offline-benchmark.csv": "d63f2a479212a0e9734cf0dcc78a723ea26498ac3c49d1f0553979cad6f06fd6",
    "evaluation/frozen/OFFLINE_EVALUATION_DATASET.json": "5d50c843f5551429cdc1ed958a20edd42f02ad0f984042ca75bc49f883c99b26",
}


# Cross-platform PROJ/GEOS floating-point tolerances for strongest_pair overlap metrics.
# Ratios stay within 1e-9; area differences on ~400 m² polygons can show ~3.6e-9 m²
# cancellation across Windows MSVC vs Linux glibc, so area metrics use abs_tol=1e-7 m² (0.1 mm²).
GEOMETRY_TOLERANCES = {
    "iou": (1e-9, 1e-9),
    "alkis_overlap_ratio": (1e-9, 1e-9),
    "osm_overlap_ratio": (1e-9, 1e-9),
    "intersection_m2": (1e-9, 1e-7),
    "area_difference_m2": (1e-9, 1e-7),
}


def assert_evidence_packet_equivalent(actual, expected, *, path="$", in_strongest_pair=False):
    """Compare live evidence packet against frozen baseline.

    All structure, identifiers, classifications, booleans, strings, integers, and non-geometry
    numeric values must match exactly. Only the five GEOS/PROJ-derived scalar overlap metrics
    inside strongest_pair allow tight cross-platform floating-point tolerance.
    """
    if type(actual) is not type(expected):
        raise AssertionError(f"Type mismatch at {path}: {type(actual).__name__} != {type(expected).__name__}")
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise AssertionError(f"Key mismatch at {path}: {set(actual) ^ set(expected)}")
        for key in expected:
            assert_evidence_packet_equivalent(
                actual[key], expected[key],
                path=f"{path}.{key}", in_strongest_pair=(in_strongest_pair or key == "strongest_pair"),
            )
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise AssertionError(f"Length mismatch at {path}: {len(actual)} != {len(expected)}")
        for idx, (a, b) in enumerate(zip(actual, expected)):
            assert_evidence_packet_equivalent(
                a, b, path=f"{path}[{idx}]", in_strongest_pair=in_strongest_pair,
            )
    elif isinstance(expected, float):
        field = path.rsplit(".", 1)[-1]
        if in_strongest_pair and field in GEOMETRY_TOLERANCES:
            rel_tol, abs_tol = GEOMETRY_TOLERANCES[field]
            if not (math.isfinite(actual) and math.isfinite(expected)
                    and math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=abs_tol)):
                raise AssertionError(f"Geometry metric drift at {path}: {actual!r} vs {expected!r}")
        elif actual != expected:
            raise AssertionError(f"Exact float mismatch at {path}: {actual!r} != {expected!r}")
    elif actual != expected:
        raise AssertionError(f"Value mismatch at {path}: {actual!r} != {expected!r}")


def read(path):
    return json.loads(path.read_bytes())


def rejected(function, message):
    try:
        function()
    except ValueError as exc:
        assert message in str(exc), exc
    else:
        raise AssertionError(f"Expected reject: {message}")


def schema(value):
    body = json.loads(request_body(value, "deepseek-flash"))
    assert body["reasoning"] == {"effort": "none"} and body["max_output_tokens"] == 1300
    result = body["text"]["format"]["schema"]
    Draft202012Validator.check_schema(result)
    return Draft202012Validator(result)


def recorded_outcomes():
    dataset = read(FROZEN / "OFFLINE_EVALUATION_DATASET.json")
    previous = read(FROZEN / "EVALUATION_RESULTS.json")
    expected = {row["case_id"]: (row["schema_valid"], row["local_outcome"]) for row in previous["scenario_results"]}
    assert len(expected) == len(dataset["scenarios"]) == 36
    assert expected["CIT-02-ACCEPT"] == expected["CIT-02-REJECT"] == (True, "ACCEPT")
    current = {**expected, "CIT-02-REJECT": (True, "REJECT")}
    for row in dataset["scenarios"]:
        value, reply = row["evidence_packet"], row["proposed_response"]
        structure = schema(value).is_valid(reply)
        try:
            validate_proposal(reply, value)
        except ValueError:
            decision = "REJECT"
        else:
            decision = "ACCEPT"
        assert (structure, decision) == current[row["case_id"]], row["case_id"]
    assert previous["overall"]["correct_acceptance"] + previous["overall"]["correct_rejection"] == 21
    assert previous["overall"]["false_acceptance"] == 9 and previous["overall"]["false_rejection"] == 6
    assert [row["recorded_local_outcome"] for row in previous["historical_offline_replay"]] == [
        "REJECT", "ACCEPT", "REJECT", "REJECT"]
    rows = {row["case_id"]: row for row in dataset["scenarios"]}
    accepted = rows["CIT-02-ACCEPT"]
    reversed_row = rows[accepted["paired_case_id"]]
    assert reversed_row["case_id"] == "CIT-02-REJECT"
    assert reversed_row["evidence_packet"] == accepted["evidence_packet"]
    assert reversed_row["proposed_response"]["primary"]["focus_evidence"] == accepted["proposed_response"]["primary"]["focus_evidence"]
    assert accepted["expected_outcome"] == "ACCEPT" and reversed_row["expected_outcome"] == "REJECT"
    rejected(lambda: validate_proposal(reversed_row["proposed_response"], accepted["evidence_packet"]), "local direction")
    return accepted


def numeric_direction_checks(workspace, result, frozen, settings):
    evidence = frozen["evidence_packet"]
    answer = frozen["proposed_response"]
    focus = answer["primary"]["focus_evidence"]
    local = evidence["facts"][focus]
    assert tuple(ROLES) == MATCHING_ROLES and tuple(ROLES.values()) == ("primary", "comparison")
    assert comparison_direction(local) == "comparison_gt_primary"
    assert comparison_direction({**local, "primary": local["comparison"], "comparison": local["primary"],
                                 "difference_under_recorded_basis": -2}) == "primary_gt_comparison"
    for signed in (0, "no difference"):
        assert comparison_direction({**local, "status": "numeric_agreement",
                                     "difference_under_recorded_basis": signed}) == "equal"
    for status in ("verify_compatibility", "verify_value", "missing", "unmapped"):
        assert comparison_direction({**local, "status": status}) == "not_comparable"
    assert comparison_direction({**local, "primary": {"state": "null"}}) == "not_comparable"
    assert comparison_direction({**local, "difference_under_recorded_basis": float("inf")}) == "not_comparable"

    # Reverse the actual GIS inputs and their declarations, without recomputing the delta here.
    bundles = workspace.bundles
    workspace.bundles = dict(zip(MATCHING_ROLES, reversed(tuple(bundles[role] for role in MATCHING_ROLES))))
    reversed_settings = {**settings, **{key: dict(zip(MATCHING_ROLES, (settings[key]["osm"], settings[key]["alkis"])))
                                        for key in ("fields", "declarations", "scopes")}}
    try:
        reversed_result = workspace.compare(reversed_settings)
        row = next(case for case in reversed_result["cases"]
                   if case["attribute_checks"]["storeys"].get("delta") == -2)
        swapped, _ = packet(reversed_result, "integration", "", "case", row["key"])
        swapped_focus = swapped["cases"][0]["case_evidence"]["L"]
        assert comparison_direction(swapped["facts"][swapped_focus]) == "primary_gt_comparison"
    finally:
        workspace.bundles, workspace.result = bundles, result

    height = evidence["cases"][0]["case_evidence"]["H"]
    assert evidence["facts"][height]["verified_unit_expression"]["comparison_m"] == 14.0208
    assert comparison_direction(evidence["facts"][height]) == "not_comparable"
    forged = deepcopy(evidence)
    forged["cases"][0]["claim_rules"]["numeric"][height] = ["comparable_difference"]
    borrowed = {**answer, "primary": {**answer["primary"], "focus_evidence": height, "evidence_ids": [height, focus]}}
    rejected(lambda: validate_proposal(borrowed, forged), "cited focus fact")

    hidden, aliases = packet(result, "integration", "", "case", "C0001", ["use", "height"])
    hidden_storeys = hidden["facts"][focus]
    assert hidden_storeys["difference_under_recorded_basis"] == "comparison higher"
    assert "value" not in hidden_storeys["primary"] and "value" not in hidden_storeys["comparison"]
    assert all(value["concept"] != "storeys" for value in hidden["shared_field_values"])
    neutral = {**answer, "primary": {**answer["primary"], "why": NUMERIC_RATIONALE}}
    local_response = present(validate_proposal(neutral, hidden), aliases, hidden)["explanation"]["facts"][focus]
    assert local_response == {**hidden_storeys, "comparison_direction": "comparison_gt_primary"}
    assert "comparison_direction" not in hidden_storeys
    contradiction = {**neutral, "primary": {**neutral["primary"],
                     "consequence": "If Primary has more storeys than Comparison, a join could attach the wrong value."}}
    rejected(lambda: validate_proposal(contradiction, hidden), "ordering belongs")


def focused():
    for path, digest in HASHES.items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    for options in (("--help",), ("--inspector", "--help")):
        subprocess.run([sys.executable, "-B", "server.py", *options], cwd=ROOT,
                       check=True, capture_output=True, timeout=15)
    frozen = recorded_outcomes()
    with TemporaryDirectory(prefix="inspector-baseline-verification-") as directory:
        workspace = Workspace(directory)
        example = workspace.open_example()
        result = workspace.compare(example["settings"])
        assert result["fingerprint"] == FIXTURE_FINGERPRINT and len(result["cases"]) == 3
        assert result["cases"][0]["attribute_checks"]["storeys"]["delta"] == 2
        saved = {"version": "inspector-project-1", "sources": {key: layer_identity(bundle)
                                                                for key, bundle in workspace.bundles.items()},
                 "settings": example["settings"], "comparison_fingerprint": result["fingerprint"], "decisions": {}}
        assert workspace.reopen(saved)["result"]["fingerprint"] == FIXTURE_FINGERPRINT
        product = delivery(workspace, {"fingerprint": FIXTURE_FINGERPRINT, "decisions": {}})
        assert product["comparison_fingerprint"] == FIXTURE_FINGERPRINT and len(product["cases"]) == 3
        numeric_direction_checks(workspace, result, frozen, example["settings"])

        value, _ = packet(result, "integration", "", "investigation", None)
        bounds = lambda v: schema_for(v)["properties"]["priorities"]
        assert (bounds(value)["minItems"], bounds(value)["maxItems"]) == (3, 3)
        assert (bounds({**value, "cases": value["cases"][:1]})["minItems"],
                bounds({**value, "cases": value["cases"][:1]})["maxItems"]) == (1, 1)
        rejected(lambda: schema_for({**value, "cases": []}), "at least one eligible case")
        actual = frozen["proposed_response"]
        evidence = frozen["evidence_packet"]
        valid = schema(evidence)
        valid.validate(actual)
        bad = deepcopy(actual)
        bad["primary"]["focus_evidence"] = evidence["cases"][0]["case_evidence"]["H"]
        rejected(lambda: validate_proposal(bad, evidence), "unsupported by its focus fact")
        bad = deepcopy(actual)
        duplicate = {"check": actual["primary"]["check"], "evidence_ids": actual["primary"]["evidence_ids"]}
        bad["supporting_checks"] = [duplicate]
        rejected(lambda: validate_proposal(bad, evidence), "repeated")
        bad["supporting_checks"] *= 3
        assert not valid.is_valid(bad)
        rejected(lambda: validate_proposal(bad, evidence), "supporting checks")

        inputs = {"preset": "integration", "custom": "", "kind": "case", "case": "C0001",
                  "fingerprint": FIXTURE_FINGERPRINT, "sharing": ["use", "storeys", "height"], "pool_mode": "fixed"}
        session = Session(2, True, workspace)
        old = session.preview(inputs)
        new = session.preview({**inputs, "preset": "energy"})
        approve = lambda preview: {"approved": True, "token": preview["token"], "sha256": preview["sha256"]}
        assert old["sha256"] != new["sha256"]
        rejected(lambda: session.submit(approve(old)), "expired, changed, or already used")
        with patch("inspector_bridge.mock_proposal", return_value=actual):
            current = session.preview(inputs)
            assert_evidence_packet_equivalent(
                json.loads(json.loads(current["body"])["input"][0]["content"]),
                evidence,
            )
            assert session.submit(approve(current))["explanation"]["case"] == "C0001"
            rejected(lambda: session.submit(approve(current)), "expired, changed, or already used")
        assert Session(0, False, workspace).info()["mode"] == "offline"

    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    assert unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
    print("PASS focused: CIT-02 corrected, other frozen decisions preserved, numeric direction and privacy, GIS and persistence, schema, approval and six release tests.")


def numeric_mock_service(port):
    """Run the actual Inspector with the frozen replies injected only at the mock boundary."""
    data = read(FROZEN / "OFFLINE_EVALUATION_DATASET.json")
    rows = {row["case_id"]: row for row in data["scenarios"]}
    accepted = rows["CIT-02-ACCEPT"]
    reversed_row = rows[accepted["paired_case_id"]]

    def recorded_reply(_packet, attempt):
        response = deepcopy((reversed_row if attempt == 1 else accepted)["proposed_response"])
        if attempt == 3:
            response["primary"]["why"] = NUMERIC_RATIONALE
        return response

    import runpy

    sys.argv = ["server.py", "--inspector", "--port", str(port), "--budget", "3", "--mock"]
    with patch("inspector_bridge.mock_proposal", side_effect=recorded_reply), \
            patch("inspector_bridge.deepseek_transport", side_effect=AssertionError("External request in mock service")):
        runpy.run_path(str(ROOT / "server.py"), run_name="__main__")


def integration(screenshot):
    from playwright.sync_api import expect, sync_playwright

    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    env = {key: value for key, value in os.environ.items()
           if key not in (DEEPSEEK_KEY, "GEMINI_API_KEY", "MINIMAX_API_KEY")}
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "mock-service", "--port", str(port)]
    fixture = next(row for row in read(FROZEN / "OFFLINE_EVALUATION_DATASET.json")["scenarios"]
                   if row["case_id"] == "CIT-02-ACCEPT")
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as app:
        try:
            deadline = monotonic() + 15
            while True:
                try:
                    with urlopen(url + "api/status", timeout=1) as response:
                        assert json.load(response)["mode"] == "mock"
                    break
                except OSError:
                    if app.poll() is not None:
                        raise RuntimeError(app.stdout.read().decode("utf-8", errors="replace"))
                    if monotonic() >= deadline:
                        raise RuntimeError("The offline mock application did not start within 15 seconds.")
                    sleep(0.1)
            with sync_playwright() as runtime:
                browser = runtime.chromium.launch(channel="chrome", headless=True,
                                                  args=["--disable-background-networking", "--no-proxy-server"])
                context = browser.new_context(viewport={"width": 1600, "height": 1050}, accept_downloads=True)
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
                page = context.new_page()
                page.goto(url)
                click = lambda name: page.get_by_role("button", name=name, exact=True).click()
                view = lambda name: page.get_by_role("navigation", name="Research workflow").get_by_role(
                    "button", name=name, exact=True).click()

                def response(endpoint, action, status=200):
                    with page.expect_response(lambda reply: reply.url == url.rstrip("/") + endpoint) as wait:
                        action()
                    result = wait.value
                    assert result.status == status, result.text()
                    return result.json()

                response("/api/example", lambda: click("Open synthetic example"))
                comparison = response("/api/compare", lambda: click("Compare datasets"))["result"]
                assert comparison["fingerprint"] == FIXTURE_FINGERPRINT and len(comparison["cases"]) == 3
                view("Compare")
                page.get_by_label("Research goal", exact=True).select_option("integration")
                page.get_by_role("searchbox", name="Find a component or source ID").fill("C0001")
                page.locator('[data-case="C0001"]').click()
                expect(page.get_by_role("heading", name="C0001", exact=True)).to_be_visible()
                dialog = page.get_by_role("dialog", name="Review exact outgoing request")
                panel = page.locator("#ai-analysis")

                def approve_numeric(share_storeys, status=200, deselect=False):
                    receipt = response("/api/preview", lambda: click("Explain for my research"))
                    assert not receipt["shared_field_values"]
                    labels = ("Use labels", "Storey values", "Height values") if share_storeys or deselect else ("Use labels", "Height values")
                    for label in labels:
                        receipt = response("/api/preview", lambda: dialog.get_by_label(label, exact=True).check())
                    if deselect:
                        receipt = response("/api/preview", lambda: dialog.get_by_label("Storey values", exact=True).uncheck())
                    encoded = page.locator("#approval-bytes").text_content().encode("utf-8")
                    assert sha256(encoded).hexdigest() == receipt["sha256"]
                    evidence = json.loads(json.loads(encoded)["input"][0]["content"])
                    if share_storeys:
                        assert evidence == fixture["evidence_packet"]
                    else:
                        focus = fixture["proposed_response"]["primary"]["focus_evidence"]
                        fact = evidence["facts"][focus]
                        assert all("value" not in fact[role] for role in ROLES.values())
                        assert fact["difference_under_recorded_basis"] == "comparison higher"
                        assert all(row["concept"] != "storeys" for row in receipt["shared_field_values"])
                    page.locator("#approve-box").check()
                    return response("/api/approve", lambda: click("Run approved mock fixture"), status=status)

                denied = approve_numeric(True, status=400)
                assert "local direction" in denied["error"]
                expect(panel).to_contain_text("Explanation unavailable")
                expect(panel).not_to_contain_text("Primary reports more")
                shown = approve_numeric(True)
                assert shown["mode"] == "mock" and shown["explanation"]["case"] == "C0001"
                assert shown["explanation"]["primary"]["check"] == "numeric"
                expect(panel).to_contain_text("Illustrative fixture wording")
                expect(panel).to_contain_text("Verified local evidence")
                expect(panel).to_contain_text("comparison minus primary +2 storeys")
                direction = "Comparison is higher than Primary under the recorded basis."
                expect(panel).to_contain_text(direction)
                shown = approve_numeric(False, deselect=True)
                fact = shown["explanation"]["facts"][shown["explanation"]["primary"]["focus_evidence"]]
                assert fact["comparison_direction"] == "comparison_gt_primary"
                assert "value" not in fact["primary"] and "value" not in fact["comparison"]
                storeys = panel.get_by_role("listitem").filter(has_text="Storeys · Primary:")
                expect(storeys).to_contain_text("Primary: present, kept local / Comparison: present, kept local")
                expect(storeys).to_contain_text(direction)
                expect(storeys).not_to_contain_text("comparison minus primary")
                panel.screenshot(path=screenshot)
                page.get_by_label("Review status", exact=True).select_option("Needs investigation")
                note = "Synthetic baseline review. 请核对楼层与建筑用途。"
                page.get_by_label("Research note").fill(note)
                click("Save review")
                view("Deliver")
                decision = {"status": "Needs investigation", "note": note}
                for title in ("Download readiness report", "Export review JSON", "Save project"):
                    with page.expect_download() as downloaded:
                        click(title)
                    contents = Path(downloaded.value.path()).read_bytes().decode("utf-8")
                    if title == "Download readiness report":
                        assert contents.startswith("# Research readiness\n\n")
                        assert contents == page.locator("#report").get_attribute("data-download")
                        for heading in ("Sources and eligibility", "Comparison and priority evidence",
                                        "Recorded decisions", "Limits and next checks"):
                            assert f"\n\n## {heading}\n" in contents
                        assert f"C0001 · Needs investigation · {note}\n" in contents
                        continue
                    data = json.loads(contents)
                    assert data["comparison_fingerprint"] == FIXTURE_FINGERPRINT
                    if title == "Export review JSON":
                        assert next(row for row in data["cases"] if row["key"] == "C0001")["review"] == decision
                    else:
                        assert data["version"] == "inspector-project-1"
                        assert data["sources"] == comparison["metadata"]["sources"]
                        assert data["settings"] == comparison["metadata"]["settings"]
                        assert data["decisions"]["C0001"] == decision
                project = downloaded.value.path()
                restored = response("/api/reopen", lambda: page.locator("#project-file").set_input_files(project))
                assert restored["decisions"]["C0001"] == decision
                browser.close()
        finally:
            if app.poll() is None:
                app.terminate()
                app.wait(timeout=10)
    print("PASS integration: synthetic GIS comparison, reversed reply rejected, correct reply accepted, direction shown with storeys withheld, project reopen and three exports.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["focused", "integration", "mock-service"])
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--port", type=int)
    args = parser.parse_args()
    os.environ["PROJ_NETWORK"] = "OFF"
    if args.suite == "focused":
        blocked = AssertionError("Network is unavailable in focused checks")
        with patch.object(socket.socket, "connect", side_effect=blocked), patch.object(socket, "getaddrinfo", side_effect=blocked):
            focused()
    elif args.suite == "mock-service" and args.port:
        numeric_mock_service(args.port)
    elif args.suite == "mock-service":
        parser.error("mock-service requires a loopback port")
    elif not args.screenshot:
        parser.error("integration requires a screenshot output path")
    else:
        integration(args.screenshot)
