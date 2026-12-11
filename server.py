"""Loopback-only GIS file bridge. Uploads are temporary and never served as static files."""

import argparse
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import unquote

os.environ["PROJ_NETWORK"] = "OFF"
from analysis_planner import AnalysisPlanner
from evidence_pack import build_pack
from ingest import IngestError, decode, inspect_file, normalized
from local_context import MAX_CONTEXT_BYTES, context_provenance, project_context
from mapping_provider import DEEPSEEK_KEY, MappingError, MappingProvider, METADATA
from research_explanation import ResearchExplanationProvider


ROOT = Path(__file__).resolve().parent
BASELINE = ROOT.parent / "gis-first-prototype-m3"
MAX_UPLOAD = 25 * 1024 * 1024
MAX_OPEN = 8
SESSION_SECONDS = 900
ASSETS = {"index.html", "analysis.js", "map.css", "general.css", "studio.css", "app.js", "map-view.js", "dataset.js", "suggestions.js", "review.js", "natural-analysis.js", "research-result.js", "research-conversation.js", "research-report.js", "local-project.js"}
DEMO_ASSETS = {"index.html", "analysis.js", "assistant-panel.js", "context-labels.js", "gis-tools.js", "map-data.js", "map.css", "map.js", "workbench.js"}
LOCAL_DEMOS = {
    "beijing": ROOT / "experiments/GC-PORTFOLIO-VISUAL-POLISH-1/sample/research-project.gis-project.json",
    "new-york": ROOT / "experiments/GC-PORTFOLIO-FINAL-RELEASE-1/nyc-demo/research-project.gis-project.json",
}
FIXTURES = {"chinese": "fictional-chinese-buildings.geojson", "parcels": "fictional-parcels.gpkg",
            "mapping": "fictional-mapping-evaluation.geojson"}


class Bridge(ThreadingHTTPServer):
    def __init__(self, port, scratch, mapping=None, planner=None, explanation=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.scratch = Path(scratch)
        self.uploads = {}
        self.lock = Lock()
        self.mapping = mapping if mapping is not None else MappingProvider()
        self.planner = planner if planner is not None else AnalysisPlanner()
        self.explanation = explanation(self.planner) if explanation else ResearchExplanationProvider(self.planner)

    def expire(self):
        for token in [key for key, entry in self.uploads.items() if entry[2] <= time.monotonic()]:
            path, _, _, uploaded, _ = self.uploads.pop(token)
            if uploaded:
                path.unlink(missing_ok=True)

    def service_actions(self):
        if self.lock.acquire(blocking=False):
            try:
                self.expire()
            finally:
                self.lock.release()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *_):
        pass

    def send(self, status, body, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-src 'self' blob:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, value):
        self.send(status, json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode())

    def allowed(self, write=False):
        if self.headers.get("Host") != self.server.host or (write and (
            self.headers.get("Origin") != self.server.origin or self.headers.get("X-GIS-Local") != "1"
        )):
            self.json(403, {"error": "Only requests from the local workbench are accepted."})
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/api/mapping/status":
            planner = self.server.planner.provider_status()
            return self.json(200, self.server.mapping.provider_status() | {
                "planner_live": planner.get("configured", False) and planner.get("external_transmission", False),
                "private_demo": (BASELINE / "index.html").is_file(),
                "local_demos": [name for name, path in LOCAL_DEMOS.items() if path.is_file()],
            })
        if self.path == "/favicon.ico":
            return self.send(204, b"")
        name = "index.html" if self.path == "/" else self.path.removeprefix("/")
        if self.path.startswith("/api/demo/") and self.headers.get("Sec-Fetch-Site") == "same-origin":
            path = LOCAL_DEMOS.get(name.removeprefix("api/demo/"))
            if path and path.is_file():
                return self.send(200, path.read_bytes())
            return self.json(404, {"error": "Local project is unavailable."})
        if name == "beijing-context.json":
            path = ROOT / "experiments/GC-PORTFOLIO-VISUAL-POLISH-1/beijing-context.json"
        elif name in ASSETS:
            path = ROOT / name
        elif name.startswith("flensburg/") and name[10:] in DEMO_ASSETS and self.headers.get("Sec-Fetch-Site") in ("same-origin", "none"):
            path = BASELINE / name[10:]
        else:
            return self.json(404, {"error": "Resource unavailable."})
        if not path.is_file():
            return self.json(404, {"error": "Local application asset is missing."})
        kind = {"js": "text/javascript", "css": "text/css", "html": "text/html"}.get(path.suffix[1:], mimetypes.guess_type(path.name)[0])
        self.send(200, path.read_bytes(), (kind or "application/octet-stream") + "; charset=utf-8")

    def read_body(self, max_size):
        if self.headers.get("Transfer-Encoding"):
            raise IngestError("Send a request with a known content length.")
        size = int(self.headers.get("Content-Length", 0))
        if not 0 < size <= max_size:
            raise IngestError(f"Payload must be smaller than {max_size:,} bytes.", "size_limit")
        body = self.rfile.read(size)
        if len(body) != size:
            raise IngestError("The upload was incomplete.")
        return body

    def do_POST(self):
        if not self.allowed(write=True):
            return
        try:
            if self.path == "/api/upload":
                result = self.upload()
            elif self.path == "/api/context/local":
                result = self.context_local()
            elif self.path in ("/api/open", "/api/fixture", "/api/discard", "/api/mapping/preview",
                               "/api/mapping/suggest", "/api/mapping/invalidate",
                               "/api/analysis/preview", "/api/analysis/submit", "/api/analysis/invalidate",
                               "/api/analysis/anchor", "/api/analysis/distance", "/api/analysis/reference",
                               "/api/analysis/intersection", "/api/analysis/remove-source",
                               "/api/research/preview", "/api/research/submit", "/api/research/invalidate"):
                if self.headers.get_content_type() != "application/json":
                    raise IngestError("Expected a JSON request.")
                payload = decode(self.read_body(4096))
                if type(payload) is not dict:
                    raise IngestError("Expected a JSON object.")
                if self.path == "/api/research/preview":
                    result = self.server.explanation.start_preview(payload)
                elif self.path == "/api/research/submit":
                    result = self.server.explanation.submit(payload)
                elif self.path == "/api/research/invalidate":
                    result = self.server.explanation.invalidate(payload)
                elif self.path == "/api/analysis/reference":
                    result = self.server.planner.set_reference(payload)
                elif self.path == "/api/analysis/intersection":
                    result = self.server.planner.calculate_intersection(payload)
                elif self.path == "/api/analysis/remove-source":
                    result = self.server.planner.remove_source(payload)
                elif self.path == "/api/analysis/anchor":
                    result = self.server.planner.set_anchor(payload)
                elif self.path == "/api/analysis/distance":
                    result = self.server.planner.calculate_distance(payload)
                elif self.path == "/api/analysis/preview":
                    result = self.server.planner.start_preview(payload)
                elif self.path == "/api/analysis/submit":
                    result = self.server.planner.submit_current(payload)
                elif self.path == "/api/analysis/invalidate":
                    result = self.server.planner.invalidate(payload)
                elif self.path == "/api/mapping/preview":
                    result = self.server.mapping.preview(payload)
                elif self.path == "/api/mapping/suggest":
                    result = self.server.mapping.submit(payload)
                elif self.path == "/api/mapping/invalidate":
                    result = self.server.mapping.invalidate(payload)
                elif self.path == "/api/fixture":
                    variant = payload.get("fixture")
                    if type(variant) is not str or variant not in FIXTURES:
                        raise IngestError("Choose a bundled fixture.")
                    name = FIXTURES[variant]
                    result = self.stage(ROOT / "fixtures" / name, name, False)
                elif self.path == "/api/discard":
                    self.discard(payload.get("token"))
                    result = {"discarded": True}
                else:
                    result = self.open_layer(payload)
            else:
                return self.json(404, {"error": "Resource unavailable."})
        except IngestError as error:
            return self.json(413 if error.code == "size_limit" else 400, {"error": str(error), "code": error.code})
        except MappingError as error:
            return self.json(400, {"error": str(error), "code": "mapping_suggestion_unavailable"})
        except (ValueError, KeyError, TypeError, RecursionError, sqlite3.Error):
            return self.json(400, {"error": "The dataset or its metadata could not be read.", "code": "invalid_dataset"})
        except (OSError, RuntimeError):
            return self.json(400, {"error": "The dataset or its coordinate transformation is unavailable.", "code": "invalid_dataset"})
        self.json(200, result)

    def context_local(self):
        if self.headers.get_content_type() != "application/octet-stream":
            raise IngestError("Choose one local GeoJSON context file.")
        token = self.headers.get("X-GIS-Source")
        planner = self.server.planner
        with planner.lock:
            source = planner.sources.get(token)
            if not source or not source.active:
                raise IngestError("The primary layer is no longer available.")
        raw = self.read_body(MAX_CONTEXT_BYTES)
        paths = project_context(raw, source.display_crs, source.display_extent)
        with planner.lock:
            if not source.active:
                raise IngestError("The primary layer changed during context import.")
        return {"source": token, "paths": paths, "provenance": context_provenance(raw)}

    def upload(self):
        name = unquote(self.headers.get("X-GIS-Filename", ""))
        extension = Path(name).suffix.lower()
        if not name or len(name) > 160 or re.search(r'[\\/:\x00-\x1f]', name):
            raise IngestError("Choose a file by name using the file picker.")
        if extension not in {".geojson", ".json", ".gpkg"}:
            raise IngestError("Supported formats are GeoJSON and GeoPackage. ZIP Shapefile and raster formats are outside this milestone.")
        if self.headers.get_content_type() != "application/octet-stream":
            raise IngestError("Expected a single binary file upload.")
        with tempfile.NamedTemporaryFile(dir=self.server.scratch, suffix=extension, delete=False) as stream:
            path = Path(stream.name)
            try:
                stream.write(self.read_body(MAX_UPLOAD))
            except BaseException:
                stream.close()
                path.unlink(missing_ok=True)
                raise
        try:
            return self.stage(path, name, True)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def stage(self, path, name, uploaded):
        available = inspect_file(path, path.suffix.lower())
        with self.server.lock:
            self.server.expire()
            if len(self.server.uploads) >= MAX_OPEN:
                raise IngestError("Too many pending imports. Cancel an import or restart the local workbench.")
            token = secrets.token_urlsafe(24)
            self.server.uploads[token] = (path, name, time.monotonic() + SESSION_SECONDS, uploaded, available)
        return {"token": token, "name": name, "layers": available}

    def discard(self, token):
        if type(token) is not str:
            return
        with self.server.lock:
            entry = self.server.uploads.pop(token, None)
            if entry and entry[3]:
                entry[0].unlink(missing_ok=True)

    def open_layer(self, payload):
        token, layer, crs = (payload.get(key) for key in ("token", "layer", "crs"))
        if (set(payload) - {"token", "layer", "crs"} or type(token) is not str
                or type(layer) is not str or (crs is not None and type(crs) is not str)):
            raise IngestError("Select a layer and optionally confirm an EPSG code.")
        with self.server.lock:
            self.server.expire()
            entry = self.server.uploads.get(token)
            if not entry:
                raise IngestError("The temporary import is unavailable. Choose the file again.")
            path, name, _, uploaded, available = entry
            if layer not in {item["name"] for item in available}:
                raise IngestError("Choose an available layer.")
            native_geometries = []
            result = normalized(path, name, layer, crs or None, capture_geometry=native_geometries)
            self.server.uploads.pop(token)
            if uploaded:
                path.unlink(missing_ok=True)
                if Path(name).suffix.lower() == ".gpkg":
                    try:
                        pack = build_pack(result)
                        if pack and pack.is_current():
                            result["mapping_evidence"] = {"token": self.server.mapping.issue(pack),
                                                          "version": pack.version}
                    except (OSError, ValueError, KeyError, TypeError):
                        result["mapping_evidence_unavailable"] = "The reviewed evidence package is unavailable."
            elif path == ROOT / "fixtures" / FIXTURES["mapping"]:
                result["field_declarations"] = METADATA
                result["metadata_revision"] = 0
                if self.server.mapping.mode != "deepseek":
                    result["mapping_demo"] = self.server.mapping.issue()
        result["analysis_source"] = self.server.planner.register(result, native_geometries)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--mapping-provider", choices=("mock", "mock-503", "gemini", "deepseek"), default="mock")
    parser.add_argument("--allow-external-ai-transmission", action="store_true",
                        help="Allow one DeepSeek request after approval of the exact evidence preview")
    parser.add_argument("--live-planner", action="store_true",
                        help="Enable one opt-in DeepSeek plan per process after exact-byte browser approval")
    parser.add_argument("--verified-free-tier", action="store_true", help="Author has verified the project is Free Tier without paid billing")
    args = parser.parse_args()
    if args.mapping_provider == "gemini" and not args.verified_free_tier:
        parser.error("Gemini mode requires --verified-free-tier and explicit approval in the browser.")
    if args.allow_external_ai_transmission and args.mapping_provider != "deepseek":
        parser.error("--allow-external-ai-transmission applies only to DeepSeek.")
    if args.live_planner and (args.mapping_provider != "deepseek" or args.allow_external_ai_transmission):
        parser.error("--live-planner requires DeepSeek mode with mapping transmission disabled.")
    if args.live_planner and not re.fullmatch(r"[A-Za-z0-9_.-]{1,512}", os.environ.get(DEEPSEEK_KEY, "")):
        parser.error("Configure a valid DEEPSEEK_API_KEY in this process before starting live planning.")
    provider = MappingProvider(args.mapping_provider, args.verified_free_tier,
                               allow_external_ai_transmission=args.allow_external_ai_transmission)
    planner = AnalysisPlanner(enable_live=args.live_planner)
    with tempfile.TemporaryDirectory(prefix="general-gis-") as scratch, Bridge(args.port, scratch, provider, planner) as server:
        print(f"GIS workbench at {server.origin}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["--inspector"]:
        from inspector_bridge import main as inspector_main

        inspector_main(sys.argv[2:])
    else:
        main()
