"""Bounded local project inventory. No original data are stored by this API."""
from hashlib import sha256
import re
from generic_guided_preflight import _decode_file, _role, _profile
from generic_foundation import digest, canonical

MAX_MANIFEST = 2 * 1024 * 1024

MAX_SOURCES = 12
MAX_RUNS = 24
MAX_SOURCE = 16 * 1024 * 1024
MAX_PROJECT = 48 * 1024 * 1024
HASH = re.compile(r"[0-9a-f]{64}")
PROJECT = re.compile(r"[0-9a-f]{32}")
SOURCE_KEYS = {"name", "sha256", "size", "role", "layer", "crs", "crs_source", "features", "valid", "invalid"}
RUN_KEYS = {"task", "sources", "result_sha256", "method_sha256", "counts"}


def require(condition, message="Invalid project manifest"):
    if not condition:
        raise ValueError(message)


def safe_name(name):
    return (isinstance(name, str) and 0 < len(name.encode("utf8")) <= 256
            and not any(ord(c) < 32 or ord(c) == 127 or c in "/\\:" for c in name)
            and name.lower().endswith((".geojson", ".json")))


def profile_source(value):
    require(type(value) is dict and set(value) == {"name", "text"}, "Expected one local source")
    require(safe_name(value["name"]), "Use a local GeoJSON file name")
    collection, size = _decode_file(value["text"], 0)
    role, types = _role(collection, 0)
    profile = _profile(collection, 0, role, types)
    return dict(name=value["name"], sha256=sha256(value["text"].encode("utf8")).hexdigest(), size=size,
                role=role, layer="Features", crs=profile["crs"], crs_source=profile["crs_source"],
                features=profile["feature_count"], valid=profile["valid_count"], invalid=profile["invalid_count"])


def validate_body(body):
    require(type(body) is dict and set(body) == {"schema", "project_id", "title", "sources", "runs"})
    require(body["schema"] == "gis-workbench/1" and isinstance(body["project_id"], str)
            and PROJECT.fullmatch(body["project_id"]))
    require(isinstance(body["title"], str) and 0 < len(body["title"]) <= 120
            and not any(ord(c) < 32 for c in body["title"]))
    sources = body["sources"]
    require(type(sources) is list and len(sources) <= MAX_SOURCES)
    index = {}
    for s in sources:
        require(type(s) is dict and set(s) == SOURCE_KEYS and safe_name(s["name"]))
        require(isinstance(s["sha256"], str) and HASH.fullmatch(s["sha256"]) and s["sha256"] not in index)
        require(type(s["size"]) is int and 0 < s["size"] <= MAX_SOURCE)
        require(s["role"] in ("polygon", "point") and s["layer"] == "Features")
        require(isinstance(s["crs"], str) and 0 < len(s["crs"]) <= 160)
        require(s["crs_source"] in ("geojson_wgs84_default", "legacy_declaration", "explicit"))
        require(all(type(s[k]) is int and 0 <= s[k] <= 1000000 for k in ("features","valid","invalid")))
        require(s["features"] == s["valid"] + s["invalid"] and s["valid"] > 0)
        index[s["sha256"]] = s
    require(sum(s["size"] for s in sources) <= MAX_PROJECT)
    runs = body["runs"]
    require(type(runs) is list and len(runs) <= MAX_RUNS)
    for r in runs:
        require(type(r) is dict and set(r) in (RUN_KEYS, RUN_KEYS | {"experiment"}) and r["task"] in ("polygon", "point"))
        require(type(r["sources"]) is list and len(r["sources"]) == 2 and r["sources"][0] != r["sources"][1])
        require(all(isinstance(x, str) and HASH.fullmatch(x) for x in r["sources"]))
        # Removed sources may exist only as historical hashes, never as current.
        available = [index.get(x) for x in r["sources"]]
        expected = ["polygon", "polygon"] if r["task"] == "polygon" else ["point", "polygon"]
        require(all(s is None or s["role"] == role for s,role in zip(available, expected)))
        require(all(isinstance(r[k], str) and HASH.fullmatch(r[k]) for k in ("result_sha256", "method_sha256")))
        keys = {"cases", "candidate_pairs", "no_candidate"} if r["task"] == "polygon" else {"points", "eligible", "review", "unmatched", "invalid"}
        require(type(r["counts"]) is dict and set(r["counts"]) == keys)
        require(all(type(v) is int and 0 <= v <= 100000000 for v in r["counts"].values()))
        if r["task"] == "point":
            require(r["counts"]["points"] == sum(r["counts"][x] for x in ("eligible", "review", "unmatched", "invalid")))
        if "experiment" in r:
            from project_experiment import validate
            validate(r["experiment"],r)
    require(len(canonical(body).encode("utf8")) <= MAX_MANIFEST - 100, "Project handoff exceeds 2 MiB")
    return body


def seal_manifest(value):
    body = validate_body(value)
    return {**body, "sha256": digest(body)}


def reopen_manifest(value):
    require(type(value) is dict and "sha256" in value)
    body = {k:v for k,v in value.items() if k != "sha256"}
    require(isinstance(value["sha256"], str) and HASH.fullmatch(value["sha256"]))
    validate_body(body)
    require(digest(body) == value["sha256"], "Project manifest integrity mismatch")
    return value

def open_manifest_text(value):
    from transport import decode
    require(type(value) is dict and set(value) == {"text"} and isinstance(value["text"], str))
    raw = value["text"].encode("utf8")
    require(0 < len(raw) <= MAX_MANIFEST, "Project manifest too large or empty")
    return reopen_manifest(decode(raw))
