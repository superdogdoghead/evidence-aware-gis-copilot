"""Deterministic local polygon review delivery (all evidence, explicitly scoped GIS layers)."""
import hashlib
import io
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from generic_export import export_review_csv, export_review_gpkg
from generic_foundation import canonical
from generic_snapshot import MODE, markdown, require
from generic_qgis_project import portable_qgis_project

SCHEMA = "polygon-review-bundle/1"
# Fixed archive/SQLite metadata makes identical exports reproducible; it is NOT
# source acquisition, observation or review time.
FIXED_TIME = "1980-01-01T00:00:00.000Z"


def build_polygon_bundle(bundles, p, *, scope="all", case_ids=None):
    snapshot = p["snapshot"]
    project_text = json.dumps(p, ensure_ascii=False, indent=2, allow_nan=False)
    require(len(canonical({"text": project_text}).encode()) < 31*1024*1024,
            "Reduce scope for project reopen")
    evidence = dict(mode=MODE, snapshot=snapshot, reviews=p["reviews"])
    if p.get("history"):
        evidence["history"] = p["history"]
    csv = export_review_csv(bundles, p, scope=scope, case_ids=case_ids)
    gpkg, counts = export_review_gpkg(bundles, p, scope=scope, case_ids=case_ids,
                                      last_change=FIXED_TIME)
    require(counts == csv["counts"], "Inconsistent GIS delivery counts")
    data = {
        "project.json": project_text.encode("utf-8"),
        "evidence.json": json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8"),
        "report.md": markdown(p).encode("utf-8"),
        "gis/review-layers.gpkg": gpkg,
        "review.qgs": portable_qgis_project(gpkg, snapshot, counts),
        "gis/review-features.csv": csv["features_csv"].encode("utf-8"),
        "gis/candidate-pairs.csv": csv["pairs_csv"].encode("utf-8"),
        "README.txt": (
            "Polygon review evidence bundle | 多边形复核证据包\n"
            "Full project, evidence and Markdown include ALL cases, raw compared observations, review notes and history. "
            "GIS files alone use the declared GIS export scope. They include original valid geometries, IDs, notes and pair relations, "
            "not unrelated source attributes or original source file bytes. Inspect all files before sharing. "
            "Source permissions and attribution must be checked before redistribution; this ZIP does not grant data rights. "
            "The 1980 archive and GeoPackage timestamps are fixed reproducibility metadata, NOT acquisition or review times.\n"
            "Extract the entire ZIP, open review.qgs in QGIS 3.40 (tested version). The relative GIS path must remain intact. "
            "Primary solid / comparison dashed; colors show review state or geometry cue, not confidence or attribute-conflict status. "
            "For full evidence, see evidence.json, report.md and project.json beside the QGIS project. "
            "解压完整 ZIP，在 QGIS 中打开 review.qgs；主图层实线、对比图层虚线。颜色代表复核状态或几何警示，不代表准确率或属性冲突。\n"
            "Reopen project.json and rebind the original source files to restore current evidence. "
            "Hashes check integrity, not scientific truth. Geometric candidates are not verified real-world entity identities. "
            "No-candidate records do not establish missing data.\n"
            "完整项目、证据及 Markdown 包含全部案例、原始比较观测、复核备注及历史；仅 GIS 文件受所选导出范围限制。"
            "GIS 文件包含有效原始几何及复核字段，不包含无关属性或完整原始源文件字节。分享前请检查敏感内容、源数据授权及署名要求。"
            "1980 时间戳是固定的可复现元数据，并非采集或复核时间。重新打开 project.json 并绑定原始数据以恢复当前证据。\n"
        ).encode("utf-8"),
    }
    manifest = {
        "schema": SCHEMA, "snapshot_sha256": snapshot["sha256"],
        "project_sha256": p["sha256"], "project_scope": "all_cases",
        "gis_export_scope": scope, "gis_counts": counts,
        "qgis_project": "review.qgs",
        "sources": snapshot["result"]["metadata"]["sources"],
        "fixed_metadata_timestamp_utc": FIXED_TIME,
        "contains_sensitive_possible": ["raw compared observations", "review notes and history", "source identities", "derived original geometries"],
        "original_source_file_bytes_included": False,
        "files": {name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
                  for name, raw in sorted(data.items())},
    }
    data["manifest.json"] = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
    require(sum(len(raw) for raw in data.values()) <= 128*1024*1024, "Review bundle exceeds 128 MiB uncompressed")
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, raw in sorted(data.items()):
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=6)
    require(out.tell() <= 64*1024*1024, "Review bundle exceeds 64 MiB")
    return out.getvalue(), counts
