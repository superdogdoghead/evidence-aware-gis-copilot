"""Portable evidence handoff for an already recomputed connected experiment.

No new GIS method, no raw source uploads in the archive and no implied independent validation.
"""
import base64
import hashlib
import io
import json
import platform
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ARTIFACTS = {
    "evidence_json": "evidence/reconciliation.json",
    "csv": "evidence/coarse-summary.csv",
    "allocation_json": "evidence/allocation.json",
    "paired_json": "evidence/paired-validation.json",
    "source_geojson": "derived/source-support.geojson",
    "target_geojson": "derived/targets.geojson",
    "observation_csv": "derived/published-observations.csv",
}
SCHEMA = "research-workflow-bundle/1"
def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")

def source_record(sha, receipt):
    return {"selected_csv_sha256": sha, "preclip_receipt": receipt,
            "original_archive_or_csv_sha256": (receipt.get("archive_sha256") or receipt["source_sha256"]) if receipt else sha}

def build_bundle(output):
    """Package actual server results; never accept arbitrary client archive paths."""
    r = output["result"]
    control = r.get("controlled_benchmark")
    if not control or control.get("mode") != "same_source_controlled_published_support":
        raise ValueError("A completed controlled experiment is required")
    if json.loads(output["evidence_json"]) != json.loads(encode(r)):
        raise ValueError("Evidence bytes disagree with result")
    blobs = {name: output[key].encode("utf-8") for key, name in ARTIFACTS.items()}
    for key, sha in control["artifact_sha256"].items():
        if digest(blobs[ARTIFACTS[key]]) != sha:
            raise ValueError("Derived artifact fingerprint mismatch")
    evidence = blobs[ARTIFACTS["evidence_json"]]
    blobs["project.json"] = encode({"schema": "grid-research-project/1",
                                    "evidence": output["evidence_json"],
                                    "evidence_bytes_sha256": digest(evidence)})
    root = Path(__file__).resolve().parent
    # A content identifier for the actual executable code, rather than a guessed git commit.
    files = sorted(root.glob("generic_*.py")) + [root / n for n in ("engine.py", "ingest.py", "inspector_bridge.py", "requirements.txt", "requirements-generic.txt")]
    manifest = {
        "schema": SCHEMA, "workflow": "controlled-grid-redistribution",
        "result_sha256": r["sha256"], "evidence_sha256": digest(evidence),
        "inputs": {
            "fine": source_record(r["fine_csv_bytes_sha256"], r.get("fine_preclip")),
            "coarse": source_record(r["coarse_binding"]["csv_bytes_sha256"], r["coarse_binding"].get("preclip")) if r.get("coarse_binding") else None,
            "weight": {"original_geotiff_sha256": control["raster_raw_sha256"]},
        },
        "parameters": {k: r[k] for k in ("fine_config", "fine_mapping", "coarse_config", "agreement")},
        "raster_config": control["raster_config"],
        "stages": [
            {"step": "grid_reconstruction", "status": "computed", "fingerprint": r["fine_binding"]["reconstruction_sha256"]},
            {"step": "controlled_source_and_target", "status": "computed", "fingerprint": control["derived_source_sha256"]},
            {"step": "uniform_and_raster_weighted_allocation", "status": "computed", "fingerprint": control["allocation_sha256"]},
            {"step": "same_source_paired_validation", "status": "computed", "fingerprint": control["paired_validation_sha256"]},
            {"step": "cross_scale_reconciliation", "status": "computed", "fingerprint": r["sha256"]},
        ],
        "totals": r["totals"], "balance": control["balance"],
        "metrics": r["paired_import"]["full_metrics"],
        "limitations": r["limitations"] + control["limitations"],
        "runtime": {"python": platform.python_version(), "packages": {n: version(n) for n in ("numpy", "shapely", "pyproj", "rasterio")},
                    "code_sha256": {p.name: digest(p.read_bytes()) for p in files}},
        "raw_inputs_included": False,
        "review_before_sharing": True,
    }
    blobs["README.txt"] = ("GIS Copilot | Controlled spatial redistribution research bundle\n"
        "This is a same-source spatial-configuration experiment, not independent validation, a heat-demand estimate, or a prediction of absent cells.\n"
        "Official coarse publication values are for reconciliation ONLY, never model input.\n"
        "1. Inspect manifest.json for scope, input fingerprints, method settings, metrics, and limitations.\n"
        "2. Keep the exact original fine and optional coarse CSV/ZIP plus original native GeoTIFF separately. These are NOT bundled.\n"
        "3. Open GIS Copilot > research workflow > Restore a research project, select project.json, rebind originals, review confirmations, rebuild and recompute.\n"
        "4. Match the recomputed evidence fingerprint to manifest.json. Verify file hashes before using artifacts.\n"
        "The archive includes derived geometries and published observation values; review licenses and privacy before sharing. Hashes prove byte consistency, not authenticity.\n").encode("utf-8")
    manifest["artifacts"] = {name: {"sha256": digest(data), "bytes": len(data)} for name, data in blobs.items()}
    blobs["manifest.json"] = encode(manifest)
    if sum(map(len, blobs.values())) > 64*1024*1024:
        raise ValueError("Research bundle exceeds 64 MiB uncompressed; reduce scope")
    stream = io.BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in sorted(blobs.items()):
            # Fixed member timestamp; deterministic for same code, dependencies and result.
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            archive.writestr(info, data)
    return stream.getvalue()

def with_bundle(output):
    """Add a portable bundle to the response without modifying sealed evidence."""
    try:
        bundle = build_bundle(output)
    except ValueError as exc:
        # Valid analytical output remains usable if optional bundle hits its size bound.
        return {**output, "research_bundle_error": str(exc)}
    return {**output, "research_bundle_base64": base64.b64encode(bundle).decode("ascii")}
