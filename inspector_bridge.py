"""Minimal isolated loopback bridge. File browsing works independently of it."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from pyproj.exceptions import ProjError
from shapely.errors import GEOSException
from workspace import Workspace, delivery, public_result
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic

from research import HERE, mock_proposal, packet, present, request_body, serialize, validate_proposal
from semantic import known_fixture
from transport import (DEEPSEEK_HOST, DEEPSEEK_KEY, DEEPSEEK_MODEL, DEEPSEEK_PATH, DEEPSEEK_STAGE_OBSERVER,
                       MappingError, decode, deepseek_transport, read_deepseek_output)

ENDPOINT = f"https://{DEEPSEEK_HOST}{DEEPSEEK_PATH}"
FILES = {"/": ("catalog.html", "text/html"), "/legacy": ("index.html", "text/html"), "/index.html": ("index.html", "text/html"),
         "/styles.css": ("styles.css", "text/css"), **{
             "/" + name: (name, "text/javascript") for name in ("probe.js", "map.js", "assistant.js", "alpha.js")
         }}
FILES.update({"/evidence-check": ("evidence-check.html", "text/html"), "/evidence-check.js": ("evidence-check.js", "text/javascript"), "/evidence-check.css": ("evidence-check.css", "text/css")})
FILES.update({"/generic": ("generic.html", "text/html"), "/generic.js": ("generic.js", "text/javascript"),
              "/generic.css": ("generic.css", "text/css"), "/generic-i18n.js": ("generic-i18n.js", "text/javascript"), "/review-triage.js": ("review-triage.js", "text/javascript")})
FILES.update({"/point-review": ("point.html", "text/html"), "/point-review?guided=1": ("point.html", "text/html"), "/point.css": ("point.css", "text/css"),
              "/point.js": ("point.js", "text/javascript")})
FILES.update({"/area-allocation": ("area.html", "text/html"), "/area.css": ("area.css", "text/css"),
              "/area.js": ("area.js", "text/javascript")})
FILES.update({"/audit-map-view.js": ("audit-map-view.js", "text/javascript"), "/point-drilldown.css": ("point-drilldown.css", "text/css")})
FILES.update({"/compact.css": ("compact.css", "text/css")})
FILES.update({"/workstation.css": ("workstation.css", "text/css"), "/workstation.js": ("workstation.js", "text/javascript"),
              "/grid-support": ("grid.html", "text/html"), "/grid-support?workflow=1": ("grid.html", "text/html"), "/grid-support?cross-scale=1": ("grid.html", "text/html"), "/grid.js": ("grid.js", "text/javascript"), "/grid-workflow.js": ("grid-workflow.js", "text/javascript"), "/grid-workflow.css": ("grid-workflow.css", "text/css")})
FILES.update({"/raster-zonal": ("zonal.html", "text/html"), "/zonal.js": ("zonal.js", "text/javascript"), "/zonal.css": ("zonal.css", "text/css")})
FILES.update({"/ancillary-area": ("weighted.html", "text/html"), "/weighted.js": ("weighted.js", "text/javascript"), "/weighted.css": ("weighted.css", "text/css")})
FILES.update({"/attribute-transfer": ("transfer.html", "text/html"), "/transfer.js": ("transfer.js", "text/javascript"), "/transfer.css": ("transfer.css", "text/css")})
FILES.update({"/project": ("project-workbench.html", "text/html"), "/health": ("project-workbench.html", "text/html"),
              "/source-health.js": ("source-health.js", "text/javascript"), "/source-health.css": ("source-health.css", "text/css"),
              "/project-workbench.css": ("project-workbench.css", "text/css"),
              "/project-workbench.js": ("project-workbench.js", "text/javascript"),
              "/project-link.js": ("project-link.js", "text/javascript"),
              "/generic?project=1": ("generic.html", "text/html"),
              "/point-review?guided=1&project=1": ("point.html", "text/html")})
FILES.update({"/grid-support?cross-scale=1&case=flensburg": ("grid.html", "text/html"), "/grid-support?cross-scale=1&case=teaching": ("grid.html", "text/html"), "/public-case-inputs": ("public-case-inputs.html", "text/html"), "/case-help.js": ("case-help.js", "text/javascript"), "/flensburg-case.js": ("flensburg-case.js", "text/javascript")})
FILES.update({"/home": ("catalog.html", "text/html"), "/catalog": ("catalog.html", "text/html"),
              "/catalog.css": ("catalog.css", "text/css"), "/catalog.js": ("catalog.js", "text/javascript")})
FILES.update({"/observation-validation.js": ("observation-validation.js", "text/javascript"), "/observation-validation.css": ("observation-validation.css", "text/css")})
FILES.update({"/research-workflow.js": ("research-workflow.js", "text/javascript"), "/grid-reference.js": ("grid-reference.js", "text/javascript"), "/grid-project.js": ("grid-project.js", "text/javascript"), "/grid-clip.js": ("grid-clip.js", "text/javascript"), "/grid-cross-scale.js": ("grid-cross-scale.js", "text/javascript"), "/grid-cross-scale.css": ("grid-cross-scale.css", "text/css")})
FILES.update({"/threshold-sensitivity.js": ("threshold-sensitivity.js", "text/javascript"),
              "/threshold-sensitivity.css": ("threshold-sensitivity.css", "text/css")})
FILES.update({"/scenario-comparison": ("scenario.html", "text/html"), "/scenario.js": ("scenario.js", "text/javascript"), "/scenario.css": ("scenario.css", "text/css")})
FILES.update({"/research-table.js": ("research-table.js", "text/javascript"), "/interval-diagnostics": ("interval.html", "text/html"), "/interval.js": ("interval.js", "text/javascript"), "/interval.css": ("interval.css", "text/css")})
PREVIEW_SECONDS = 180


class Session:
    def __init__(self, budget, mock, workspace):
        self.workspace = workspace
        self.epoch = 0
        self.budget = budget
        self.mode = ("mock" if mock else "deepseek" if budget and re.fullmatch(
            r"[A-Za-z0-9_.-]{1,512}", os.environ.get(DEEPSEEK_KEY, "")) else "offline")
        self.attempted = 0
        self.lock = Lock()
        self.pending = None
        self.busy = False
        self.records = []

    def info(self):
        with self.lock:
            return {"mode": self.mode, "budget": self.budget, "used": self.attempted,
                    "remaining": self.budget - self.attempted, "busy": self.busy}

    def audit(self):
        with self.lock:
            return {"mode": self.mode, "budget": self.budget, "attempts": list(self.records),
                    "cost": "Not measured; reconcile provider billing separately for any live attempt."}

    def invalidate(self):
        with self.lock:
            self.pending = None
            self.epoch += 1

    def preview(self, value):
        if type(value) is not dict or set(value) != {"preset", "custom", "kind", "case", "fingerprint", "sharing", "pool_mode"}:
            raise ValueError("Invalid preview request.")
        result = self.workspace.require_result(value["fingerprint"])
        evidence, aliases = packet(result, value["preset"], value["custom"], value["kind"], value["case"], value["sharing"], value["pool_mode"])
        encoded = request_body(evidence, DEEPSEEK_MODEL)
        if len(encoded) > 24 * 1024:
            raise ValueError("The evidence packet exceeds the prototype's request limit.")
        token, digest = token_urlsafe(24), sha256(encoded).hexdigest()
        with self.lock:
            self.pending = (token, digest, monotonic() + PREVIEW_SECONDS, encoded, evidence, aliases, value["preset"], self.epoch, result["fingerprint"], result["diagnostics"]["evaluated_cases"])
        return {"token": token, "sha256": digest, "body": encoded.decode("utf-8"), "bytes": len(encoded),
                "endpoint": ENDPOINT, "model": DEEPSEEK_MODEL, "case_count": len(aliases), "locally_evaluated": result["diagnostics"]["evaluated_cases"],
                "scope": evidence["pool_rule"], "excluded": result["diagnostics"]["evaluated_cases"] - len(aliases),
                "shared_field_values": evidence.get("shared_field_values", []),
                "expires_seconds": PREVIEW_SECONDS, **self.info()}

    def submit(self, value):
        if type(value) is not dict or set(value) != {"token", "sha256", "approved"} or value["approved"] is not True:
            raise ValueError("Explicit approval of the preview is required.")
        if (type(value["token"]) is not str or type(value["sha256"]) is not str or
                not re.fullmatch(r"[A-Za-z0-9_-]{32}", value["token"]) or
                not re.fullmatch(r"[a-f0-9]{64}", value["sha256"])):
            raise ValueError("Invalid approval reference.")
        with self.lock:
            if self.mode == "offline":
                raise ValueError("Offline mode. No provider dispatch is available in this session.")
            if self.busy:
                raise ValueError("One request is already in progress.")
            if self.attempted >= self.budget:
                raise ValueError("Session request budget exhausted.")
            current = self.pending
            if (not current or not compare_digest(current[0], value["token"]) or
                    not compare_digest(current[1], value["sha256"]) or monotonic() >= current[2]):
                raise ValueError("The preview is expired, changed, or already used. Prepare a new preview.")
            self.pending = None
            self.attempted += 1
            attempt = self.attempted
            self.busy = True
        _, digest, _, encoded, evidence, aliases, preset, epoch, result_fingerprint, population = current
        record = {"attempt": attempt, "mode": self.mode, "approved_sha256": digest, "bytes": len(encoded),
                  "kind": evidence["request_kind"], "preset": preset, "cases_provided": len(aliases),
                  "model": DEEPSEEK_MODEL, "locally_evaluated": population,
                  "aliases": aliases, "result_fingerprint": result_fingerprint, "usage": {}, "stages": [],
                  "started_utc": datetime.now(timezone.utc).isoformat()}
        start = monotonic()
        try:
            if self.mode == "mock":
                raw = mock_proposal(evidence, attempt)
            else:
                def trace(stage, detail):
                    record["stages"].append({"stage": stage, **detail})

                observer = DEEPSEEK_STAGE_OBSERVER.set(trace)
                try:
                    code, response = deepseek_transport(encoded)
                    record["http_status"] = code
                    raw, record["usage"] = read_deepseek_output(code, response)
                finally:
                    DEEPSEEK_STAGE_OBSERVER.reset(observer)
            answer = validate_proposal(raw, evidence)
            with self.lock:
                if self.epoch != epoch:
                    raise ValueError("This response belongs to a previous goal or dataset binding. Prepare another preview.")
            record["status"] = "validated"
            record["choices"] = answer
            result = present(answer, aliases, evidence)
        except ValueError as error:
            record["status"] = "rejected_or_failed"
            record["error"] = str(error)
            raise
        finally:
            record["duration_seconds"] = round(monotonic() - start, 3)
            with self.lock:
                self.records.append(record)
                self.busy = False
        return {**result, "model": DEEPSEEK_MODEL, "started_utc": record["started_utc"], "usage": record["usage"], "goal": evidence["goal"], "kind": evidence["request_kind"],
                "case_count": len(aliases), "excluded": population - len(aliases), "scope": evidence["pool_rule"],
                "fingerprint": result_fingerprint, "sha256": digest, **self.info()}


class Bridge(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, session):
        super().__init__(("127.0.0.1", port), Handler)
        self.session = session
        self.state_lock = Lock()
        from generic_sessions import GenericSessions
        self.generic_sessions = GenericSessions(session.workspace.path)
        self.public_case_dir = os.environ.get("GIS_COPILOT_PUBLIC_CASE_DIR")
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.authority

    def server_close(self):
        self.generic_sessions.clear()
        super().server_close()


class Handler(BaseHTTPRequestHandler):
    def answer(self, code, body, content_type="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, value):
        self.answer(code, serialize(value))

    def host_ok(self):
        return self.headers.get("Host") == self.server.authority

    def do_GET(self):
        if not self.host_ok():
            self.json(403, {"error": "Use the advertised loopback URL."})
        elif self.path == "/api/status":
            self.json(200, self.server.session.info())
        elif self.path == "/api/audit":
            self.json(200, self.server.session.audit())
        elif self.path in ("/api/teaching-case", "/api/teaching-case/download") or self.path.startswith("/api/teaching-case/file/"):
            from teaching_case import teaching_manifest, teaching_files, teaching_archive
            try:
                if self.path == "/api/teaching-case":
                    self.json(200, teaching_manifest())
                elif self.path == "/api/teaching-case/download":
                    self.answer(200, teaching_archive(), "application/zip")
                else:
                    raw = teaching_files().get(self.path.removeprefix("/api/teaching-case/file/"))
                    if raw is None:
                        self.json(404, {"error": "Unknown fictional input"})
                    else:
                        self.answer(200, raw, "application/octet-stream")
            except (ModuleNotFoundError, OSError, ValueError):
                self.json(400, {"error": "Install requirements-generic.txt to use the teaching case."})
        elif self.path == "/api/public-case":
            from public_case import case_manifest
            self.json(200, case_manifest(self.server.public_case_dir))
        elif self.path.startswith("/api/public-case/file/"):
            from public_case import case_file
            try:
                raw = case_file(self.server.public_case_dir, self.path.removeprefix("/api/public-case/file/"))
            except (ValueError, OSError):
                self.json(404, {"error": "Frozen public case file unavailable or changed"})
            else:
                self.answer(200, raw, "application/octet-stream")
        elif self.path in FILES:
            name, content_type = FILES[self.path]
            self.answer(200, (HERE / "inspector" / name).read_bytes(), content_type)
        else:
            self.json(404, {"error": "Unknown local route."})

    def do_POST(self):
        if not self.host_ok() or self.headers.get("Origin") != self.server.origin:
            self.json(403, {"error": "Same-origin loopback approval required."})
            return
        session, workspace = self.server.session, self.server.session.workspace
        parts = urlsplit(self.path)
        try:
            self.connection.settimeout(30)
            size = int(self.headers.get("Content-Length", "0"))
            if parts.path in ("/api/evidence-check", "/api/evidence-project"):
                from generic_evidence_reception import check, MAX_UPLOAD
                if not 0 < size <= MAX_UPLOAD or self.headers.get_content_type() != "application/octet-stream":
                    raise ValueError("Choose ZIP or JSON evidence up to 64 MiB.")
                raw=self.rfile.read(size)
                if len(raw)!=size:
                    raise ValueError("Incomplete evidence upload.")
                if parts.path == "/api/evidence-project":
                    self.answer(200, check(raw, project_download=True), "application/json")
                    return
                result=check(raw)
            elif parts.path.startswith("/api/generic/"):
                with self.server.state_lock:
                    result = self.generic_action(parts, size)
            elif parts.path == "/api/stage":
                query = parse_qs(parts.query)
                with self.server.state_lock:
                    result = workspace.stage(query.get("role", [""])[0], query.get("name", [""])[0],
                                             self.rfile, size)
            else:
                if not 0 < size <= 32 * 1024 * 1024 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Invalid local request size or content type.")
                value = decode(self.rfile.read(size))
                if type(value) is not dict:
                    raise ValueError("Expected a JSON object.")
                if parts.path == "/api/approve":
                    result = session.submit(value)
                else:
                    with self.server.state_lock:
                        result = self.workspace_action(parts.path, value)
        except (ValueError, UnicodeError, RecursionError, TypeError, AttributeError, KeyError, IndexError, OverflowError) as error:
            text = str(error) if isinstance(error, ValueError) else "Invalid local request."
            self.json(400, {"error": text, **session.info()})
            return
        except (GEOSException, ProjError, OSError, sqlite3.Error):
            self.json(400, {"error": "The local file or geometry operation could not complete. Check the source, layer and CRS.",
                            **session.info()})
            return
        self.json(200, result)

    def generic_action(self, parts, size):
        action = parts.path.removeprefix("/api/generic/")
        owner = self.headers.get("X-Workspace")
        if action in ("start", "close"):
            if not 0 < size <= 1024 or self.headers.get_content_type() != "application/json" or decode(self.rfile.read(size)) != {}:
                raise ValueError("Invalid workspace request")
            if action == "start":
                return {"owner": self.server.generic_sessions.start()}
            return {"closed": self.server.generic_sessions.close(owner)}
        local = self.server.generic_sessions.get(owner)
        if action == "stage":
            query = parse_qs(parts.query)
            return local.stage(query["role"][0], query["name"][0], self.rfile, size)
        if not 0 < size <= 32 * 1024 * 1024 or self.headers.get_content_type() != "application/json":
            raise ValueError("Invalid generic request size or type")
        return local.act(action, decode(self.rfile.read(size)))

    @staticmethod
    def transfer_payload(value):
        # Browser submits source file text, not JavaScript-normalized numeric objects.
        if not isinstance(value, dict):
            raise ValueError("Transfer payload must be a JSON object")
        result = dict(value)
        for name in ("point_collection", "polygon_collection"):
            raw = result.get(name)
            if not isinstance(raw, str):
                raise ValueError("Transfer sources must be original UTF-8 GeoJSON text")
            if len(raw.encode("utf8")) > 16 * 1024 * 1024:
                raise ValueError("Transfer source exceeds 16 MiB")
            result[name] = decode(raw.encode("utf8"))
        return result

    def workspace_action(self, path, value):
        session = self.server.session
        workspace = session.workspace
        if path == "/api/attribute-transfer":
            from generic_attribute_transfer import audit_attribute_transfer
            return {"audit": audit_attribute_transfer(**self.transfer_payload(value))}
        if path == "/api/attribute-transfer-deliver":
            from generic_attribute_transfer import audit_attribute_transfer, review_attribute_transfer, deliver_attribute_transfer
            if set(value) != {"payload", "audit_sha256", "decisions", "confirmed"} or value["confirmed"] is not True:
                raise ValueError("Explicit current transfer delivery confirmation required")
            audit = audit_attribute_transfer(**self.transfer_payload(value["payload"]))
            review = review_attribute_transfer(audit, value["decisions"], value["audit_sha256"])
            from generic_point_review import _json
            delivery = deliver_attribute_transfer(audit, review, confirmed=True)
            # Canonical seal uses Python JSON types, including 0.0 vs 0. Do not let
            # browser JSON.parse/stringify change these tokens before download.
            return {**{k: v for k, v in delivery.items() if k not in ("evidence", "geojson")},
                    "evidence_json": _json(delivery["evidence"]), "geojson_json": _json(delivery["geojson"])}
        if path == "/api/attribute-transfer-reopen":
            from generic_attribute_transfer import audit_attribute_transfer, reopen_attribute_transfer
            if set(value) != {"payload", "evidence"}:
                raise ValueError("Reopen requires original inputs, exact configuration and saved evidence")
            audit = audit_attribute_transfer(**self.transfer_payload(value["payload"]))
            raw = value["evidence"]
            if not isinstance(raw, str) or len(raw.encode("utf8")) > 16 * 1024 * 1024:
                raise ValueError("Saved evidence must be original UTF-8 JSON text up to 16 MiB")
            restored = reopen_attribute_transfer(audit, decode(raw.encode("utf8")))
            return restored
        if path == "/api/review-gpkg":
            from generic_review_gpkg import export_review_gpkg
            return export_review_gpkg(value)
        if path == "/api/review-project-save":
            from generic_review_project import save_review_project
            return save_review_project(value)
        if path == "/api/review-project-reopen":
            from generic_review_project import reopen_review_project
            return reopen_review_project(value)
        if path in ("/api/raster-zonal-preflight", "/api/raster-zonal", "/api/raster-zonal-reopen", "/api/raster-zonal-demo"):
            try:
                from generic_raster_zonal import preflight, analyze_zones, export_zones, reopen_zones, demo
            except ModuleNotFoundError as error:
                raise ValueError("Install requirements-generic.txt (Rasterio) for the raster workspace.") from error
            if path == "/api/raster-zonal-preflight":
                if set(value) != {"raster_base64"}: raise ValueError("Original GeoTIFF bytes required.")
                return preflight(**value)
            if path == "/api/raster-zonal-demo":
                if value: raise ValueError("No demo inputs expected.")
                return demo()
            if path == "/api/raster-zonal-reopen":
                if set(value) != {"payload", "evidence"}: raise ValueError("Reopen requires original raster, polygons, configuration and saved evidence.")
                return reopen_zones(value["payload"], value["evidence"])
            return export_zones(analyze_zones(**value))
        if path in ("/api/raster-weighted-area","/api/raster-weighted-area-reopen","/api/raster-weighted-area-demo"):
            from generic_raster_weighted import compare_raster, reopen_raster, demo
            from generic_ancillary_area import export_comparison
            if path == "/api/raster-weighted-area-demo":
                if value:raise ValueError("No demo inputs expected")
                return demo()
            if path == "/api/raster-weighted-area-reopen":
                if set(value)!={"payload","evidence"}:raise ValueError("Original source, target, raster, settings and evidence required")
                return reopen_raster(value["payload"],value["evidence"])
            return export_comparison(compare_raster(**value))
        if path == "/api/ancillary-area":
            from generic_ancillary_area import compare_ancillary, export_comparison
            return export_comparison(compare_ancillary(**value))
        if path == "/api/ancillary-area-reopen":
            from generic_ancillary_area import reopen_comparison
            if set(value) != {"payload", "evidence"}:
                raise ValueError("Reopen requires original three files, configuration and saved evidence")
            return reopen_comparison(value["payload"], value["evidence"])
        if path == "/api/grid-allocation-workflow":
            from generic_grid_allocation_workflow import run_workflow
            return run_workflow(**value)
        if path == "/api/grid-allocation-reopen":
            from generic_grid_allocation_workflow import reopen_workflow
            if set(value) != {"payload", "evidence"}:
                raise ValueError("Original workflow payload and sealed evidence required")
            return reopen_workflow(value["payload"], value["evidence"])
        if path == "/api/interval-diagnostics":
            from generic_interval_diagnostics import comparison
            if set(value) != {"raw","config","reference_raw"}: raise ValueError("Interval table, declarations and optional reference required")
            return comparison(**value)
        if path == "/api/interval-diagnostics-reopen":
            from generic_interval_diagnostics import reopen
            if set(value) != {"raw","config","reference_raw","evidence"}: raise ValueError("Original interval inputs and saved evidence required")
            return reopen(**value)
        if path == "/api/scenario-comparison":
            from generic_scenario_comparison import comparison
            if set(value) != {"raw","config","reference_raw"}: raise ValueError("Scenario table, declaration and optional reference required")
            return comparison(**value)
        if path == "/api/scenario-comparison-reopen":
            from generic_scenario_comparison import reopen
            if set(value) != {"raw","config","reference_raw","evidence"}: raise ValueError("Original scenario inputs and saved evidence required")
            return reopen(**value)
        if path == "/api/grid-research-chain":
            from generic_research_chain import compare
            if set(value) != {"a","b","sensitivity","evidence"}:
                raise ValueError("Original parent inputs, fingerprints and explicit range choice required")
            return compare(**value)
        if path == "/api/grid-controlled-benchmark":
            from generic_controlled_grid_benchmark import run_controlled
            from generic_research_bundle import with_bundle
            return with_bundle(run_controlled(**value))
        if path == "/api/grid-controlled-benchmark-reopen":
            from generic_controlled_grid_benchmark import reopen_controlled
            if set(value) != {"payload","evidence"}:
                raise ValueError("Original controlled inputs and saved evidence required")
            from generic_research_bundle import with_bundle
            return with_bundle(reopen_controlled(value["payload"],value["evidence"]))
        if path == "/api/grid-cross-scale":
            from generic_grid_cross_scale import reconcile
            return reconcile(**value)
        if path == "/api/grid-cross-scale-reopen":
            from generic_grid_cross_scale import reopen
            if set(value) != {"payload", "evidence"}:
                raise ValueError("Original fine/coarse files, definitions and sealed evidence required")
            return reopen(value["payload"], value["evidence"])
        if path == "/api/grid-support":
            from generic_grid_support import reconstruct_grid
            if set(value) != {"raw", "config"}:
                raise ValueError("Grid support requires raw source and explicit metadata")
            return reconstruct_grid(value["raw"], value["config"])
        if path in ("/api/observation-validation", "/api/observation-validation-reopen"):
            from generic_observation_validation import validate, reopen_validation
            if path.endswith("-reopen"):
                if set(value) != {"request", "evidence"}:
                    raise ValueError("Current allocation request and saved validation required")
                return reopen_validation(value["request"], value["evidence"])
            return validate(**value)
        if path == "/api/area-allocation":
            from generic_area_allocation import allocate_area, export_area_csv
            result = allocate_area(**value)
            return {"result": result, "csv": export_area_csv(result)}
        if path in ("/api/project-point-record", "/api/project-point-replay"):
            from project_experiment import record, replay
            return (record if path.endswith("-record") else replay)(value)
        if path == "/api/source-health":
            from source_health import inspect_health
            return inspect_health(value)
        if path in ("/api/project-source-preflight", "/api/project-manifest-seal", "/api/project-manifest-open"):
            from project_workbench import profile_source, seal_manifest, open_manifest_text
            return {"/api/project-source-preflight": profile_source,
                    "/api/project-manifest-seal": seal_manifest,
                    "/api/project-manifest-open": open_manifest_text}[path](value)
        if path == "/api/guided-point-preflight":
            from generic_guided_preflight import guided_point_preflight
            return guided_point_preflight(value)
        if path == "/api/point-review":
            from generic_point_review import analyze_points, export_point_csv
            result = analyze_points(**value)
            return {"result": result, "csv": export_point_csv(result)}
        if path == "/api/open":
            session.invalidate()
            return {"layers": workspace.open(value)}
        if path == "/api/example":
            session.invalidate()
            return workspace.open_example()
        if path == "/api/compare":
            session.invalidate()
            result = workspace.compare(value)
            return {"result": self.with_sharing(public_result(result))}
        if path == "/api/dirty":
            session.invalidate()
            workspace.invalidate_result()
            return {"invalidated": True}
        if path == "/api/invalidate":
            session.invalidate()
            return {"invalidated": True}
        if path == "/api/preview":
            return session.preview(value)
        if path == "/api/reopen":
            session.invalidate()
            restored = workspace.reopen(value)
            return {**restored, "result": self.with_sharing(restored["result"])}
        if path == "/api/export":
            return delivery(workspace, value)
        raise ValueError("Unknown local route.")


    @staticmethod
    def with_sharing(result):
        return {**result, "semantic_value_sharing": known_fixture(result["metadata"])}

    def log_message(self, _format, *_args):
        pass


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8794)
    parser.add_argument("--budget", type=int, default=0, choices=range(7))
    parser.add_argument("--mock", action="store_true", help="Local validation fixture. Never connects to a provider.")
    args = parser.parse_args(argv)
    os.environ["PROJ_NETWORK"] = "OFF"
    with TemporaryDirectory(prefix="spatial-inspector-alpha-") as scratch, \
            Bridge(args.port, Session(args.budget, args.mock, Workspace(scratch))) as server:
        print(f"GIS Copilot · {server.origin}/home · {server.session.mode} · budget {args.budget}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    import sys
    main(sys.argv[1:])
