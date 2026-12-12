"""Reproduce the public-safe Inspector baseline checks using the sibling test runtime."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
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
from research import packet, request_body, schema_for, validate_proposal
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
    for row in dataset["scenarios"]:
        value, reply = row["evidence_packet"], row["proposed_response"]
        structure = schema(value).is_valid(reply)
        try:
            validate_proposal(reply, value)
        except ValueError:
            decision = "REJECT"
        else:
            decision = "ACCEPT"
        assert (structure, decision) == expected[row["case_id"]], row["case_id"]
    assert previous["overall"]["correct_acceptance"] + previous["overall"]["correct_rejection"] == 21
    assert previous["overall"]["false_acceptance"] == 9 and previous["overall"]["false_rejection"] == 6
    assert [row["recorded_local_outcome"] for row in previous["historical_offline_replay"]] == [
        "REJECT", "ACCEPT", "REJECT", "REJECT"]
    return next(row for row in dataset["scenarios"] if row["case_id"] == "CIT-02-ACCEPT")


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
            assert json.loads(json.loads(current["body"])["input"][0]["content"]) == evidence
            assert session.submit(approve(current))["explanation"]["case"] == "C0001"
            rejected(lambda: session.submit(approve(current)), "expired, changed, or already used")
        assert Session(0, False, workspace).info()["mode"] == "offline"

    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    assert unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
    print("PASS focused: source identities, both entry modes, all 36 frozen decisions, GIS and persistence, schema, approval and six release tests.")


def integration(screenshot):
    from playwright.sync_api import expect, sync_playwright

    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    env = {key: value for key, value in os.environ.items()
           if key not in (DEEPSEEK_KEY, "GEMINI_API_KEY", "MINIMAX_API_KEY")}
    command = ["pwsh", "-NoProfile", "-File", str(ROOT / "Start-GIS-Copilot.ps1"),
               "-Port", str(port), "-PythonPath", sys.executable, "-Mock", "-Budget", "2"]
    fixture = next(row for row in read(FROZEN / "OFFLINE_EVALUATION_DATASET.json")["scenarios"]
                   if row["case_id"] == "CIT-02-ACCEPT")
    with TemporaryDirectory(prefix="inspector-baseline-browser-") as scratch:
        log_path = Path(scratch) / "launcher.log"
        with log_path.open("wb") as log:
            app = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = monotonic() + 15
            while True:
                try:
                    with urlopen(url + "api/status", timeout=1) as response:
                        assert json.load(response)["mode"] == "mock"
                    break
                except OSError:
                    if monotonic() >= deadline or app.poll() is not None:
                        raise RuntimeError(log_path.read_text(encoding="utf-8", errors="replace"))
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

                def response(endpoint, action):
                    with page.expect_response(lambda reply: reply.url == url.rstrip("/") + endpoint) as wait:
                        action()
                    result = wait.value
                    assert result.ok, result.text()
                    return result.json()

                response("/api/example", lambda: click("Open synthetic example"))
                comparison = response("/api/compare", lambda: click("Compare datasets"))["result"]
                assert comparison["fingerprint"] == FIXTURE_FINGERPRINT and len(comparison["cases"]) == 3
                view("Compare")
                page.get_by_label("Research goal", exact=True).select_option("integration")
                page.get_by_role("searchbox", name="Find a component or source ID").fill("C0001")
                page.locator('[data-case="C0001"]').click()
                expect(page.get_by_role("heading", name="C0001", exact=True)).to_be_visible()
                receipt = response("/api/preview", lambda: click("Explain for my research"))
                assert not receipt["shared_field_values"]
                dialog = page.get_by_role("dialog", name="Review exact outgoing request")
                for label in ("Use labels", "Storey values", "Height values"):
                    receipt = response("/api/preview", lambda: dialog.get_by_label(label, exact=True).check())
                encoded = page.locator("#approval-bytes").text_content().encode("utf-8")
                assert sha256(encoded).hexdigest() == receipt["sha256"]
                evidence = json.loads(json.loads(encoded)["input"][0]["content"])
                assert evidence == fixture["evidence_packet"]
                schema(evidence).validate(fixture["proposed_response"])
                validate_proposal(fixture["proposed_response"], evidence)
                page.locator("#approve-box").check()
                shown = response("/api/approve", lambda: click("Run approved mock fixture"))
                assert shown["mode"] == "mock" and shown["explanation"]["case"] == "C0001"
                panel = page.locator("#ai-analysis")
                expect(panel).to_contain_text("Illustrative fixture wording")
                expect(panel).to_contain_text("Verified local evidence")
                expect(panel).to_contain_text("comparison minus primary +2 storeys")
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
                subprocess.run(["taskkill", "/PID", str(app.pid), "/T", "/F"], capture_output=True, check=False)
                app.wait(timeout=10)
    print("PASS integration: launcher, synthetic comparison, recorded proposal validation, browser mock recommendation, project reopen and three exports.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["focused", "integration"])
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    os.environ["PROJ_NETWORK"] = "OFF"
    if args.suite == "focused":
        blocked = AssertionError("Network is unavailable in focused checks")
        with patch.object(socket.socket, "connect", side_effect=blocked), patch.object(socket, "getaddrinfo", side_effect=blocked):
            focused()
    elif not args.screenshot:
        parser.error("integration requires a screenshot output path")
    else:
        integration(args.screenshot)
