"""Point-review experiment handoff; reuse the existing audited computation.
Raw sources are never included in the exported project. Hashes detect inconsistent
bytes, not authorship. Historic notes are not validated identity.
"""
from collections import Counter
import math
import platform
from pathlib import Path
from hashlib import sha256
import re
import shapely
import pyproj
from generic_foundation import digest, canonical
from generic_review_project import (
    _parse_project, _config, _names, _notes, _ui, _keys, _summary,
    _checked_audit, _payload, _canonical, _fingerprint,
    _sha, export_point_csv,
)
from transport import decode

SCHEMA = "point-experiment-handoff/1"
MAX_BYTES = 2 * 1024 * 1024
CODE_FILES = ("generic_point_review.py", "generic_review_project.py", "transport.py", "project_experiment.py")
RUNTIME_KEYS = {"python", "shapely", "geos", "pyproj", "proj", "code_sha256"}
CATEGORY_KEYS = {"E": "eligible", "R": "review", "U": "unmatched", "I": "invalid"}
REF = re.compile(r"[a-f0-9]{64}\Z")


def require(ok, message="Invalid point experiment"):
    if not ok:
        raise ValueError(message)


def runtime():
    root = Path(__file__).resolve().parent
    return dict(python=platform.python_version(), shapely=shapely.__version__,
                geos=shapely.geos_version_string, pyproj=pyproj.__version__, proj=pyproj.proj_version_str,
                code_sha256={f: sha256((root / f).read_text(encoding="utf8").encode("utf8")).hexdigest() for f in CODE_FILES})


def status(row):
    return {"interior_unique": "E", "no_candidate": "U", "invalid": "I", "invalid_point": "I"}.get(row["status"], "R")


def categories(result):
    return "".join(status(c) for c in result["cases"])


def counts(codes):
    c = Counter(codes)
    return dict(points=len(codes), **{v:c[k] for k,v in CATEGORY_KEYS.items()})


def _browser_numbers(value):
    """Match normal JS File JSON serialization for numeric values, fail closed for lossy ints."""
    if type(value) is int:
        require(abs(value) <= 2**53-1, "Input contains integers outside the safe exact browser range")
    if type(value) is float:
        require(math.isfinite(value), "Nonfinite input number")
        if value.is_integer() and abs(value) < 1e21:
            return int(value)
    if type(value) is list:
        return [_browser_numbers(x) for x in value]
    if type(value) is dict:
        return {k:_browser_numbers(v) for k,v in value.items()}
    return value


def raw_payload(files, refs, config):
    from project_workbench import profile_source
    require(type(files) is list and len(files) == 2, "Two exact originals are required")
    require(type(refs) is list and len(refs)==2 and all(isinstance(h,str) and REF.fullmatch(h) for h in refs) and refs[0]!=refs[1], "Invalid source fingerprints")
    profiles = [profile_source(file) for file in files]
    require([p["sha256"] for p in profiles] == refs, "Exact original file SHA-256 mismatch; cannot reproduce")
    require([p["role"] for p in profiles] == ["point","polygon"], "Original source roles differ")
    collections = [_browser_numbers(decode(f["text"].encode("utf8"))) for f in files]
    cfg = _config("point",config)
    payload = dict(point_collection=collections[0],polygon_collection=collections[1],**cfg)
    _payload("point",payload)
    return payload


def validate(experiment, run=None):
    require(type(experiment) is dict and set(experiment)=={"schema","sources","review_project","runtime","categories","sha256"})
    require(experiment["schema"]==SCHEMA)
    refs=experiment["sources"]
    require(type(refs) is list and len(refs)==2 and all(isinstance(h,str) and REF.fullmatch(h) for h in refs) and refs[0]!=refs[1])
    require(type(experiment["review_project"]) is dict)
    saved=_parse_project(_canonical(experiment["review_project"],"review project"))
    require(saved["mode"]=="point" and saved["source_mode"]=="imported")
    _config("point",saved["config"]); _names(saved["names"]); _fingerprint(saved["audit_sha256"],"audit")
    codes=experiment["categories"]
    require(isinstance(codes,str) and 0<len(codes)<=50000 and set(codes)<=set(CATEGORY_KEYS))
    # Notes are validated against the recomputed keys when replaying. Here positional keys
    # are checked to bound a handoff without importing the originals.
    keys={f"point-{i:06d}" for i in range(1,len(codes)+1)}
    _notes(saved["review_notes"],keys)
    rt=experiment["runtime"]
    require(type(rt) is dict and set(rt)==RUNTIME_KEYS)
    require(all(isinstance(rt[k],str) and 0<len(rt[k])<=120 for k in RUNTIME_KEYS-{"code_sha256"}))
    require(type(rt["code_sha256"]) is dict and set(rt["code_sha256"])==set(CODE_FILES))
    require(all(isinstance(h,str) and REF.fullmatch(h) for h in rt["code_sha256"].values()))
    require(isinstance(experiment["sha256"],str) and REF.fullmatch(experiment["sha256"]))
    require(digest({k:v for k,v in experiment.items() if k!="sha256"})==experiment["sha256"],"Experiment integrity mismatch")
    require(len(canonical(experiment).encode("utf8")) <= MAX_BYTES, "Experiment exceeds 2 MiB")
    if run is not None:
        require(run["task"]=="point" and run["sources"]==refs and run["result_sha256"]==saved["audit_sha256"] and run["counts"]==counts(codes), "Experiment disagrees with run reference")
    return experiment


def record(value):
    require(type(value) is dict and set(value)=={"files","sources","config","audit_sha256","review_notes","ui"})
    payload=raw_payload(value["files"],value["sources"],value["config"])
    result=_checked_audit("point",payload,value["audit_sha256"])
    cfg=_config("point",value["config"])
    names=_names(dict(primary=value["files"][0]["name"],comparison=value["files"][1]["name"]))
    primary,secondary=_keys("point",result)
    saved=dict(schema="gis-review-project/1",mode="point",source_mode="imported",names=names,
               config=cfg,audit_sha256=result["sha256"],source_summary=_summary("point",result),
               review_notes=_notes(value["review_notes"],primary),ui=_ui("point",value["ui"],primary,secondary))
    saved["sha256"]=_sha(saved)
    exp=dict(schema=SCHEMA,sources=value["sources"],review_project=saved,runtime=runtime(),categories=categories(result))
    exp["sha256"]=digest(exp)
    return validate(exp)


def replay(value):
    require(type(value) is dict and set(value)=={"files","experiment"})
    exp=validate(value["experiment"])
    require(runtime()==exp["runtime"], "Recorded analysis software/dependency version differs; exact replay not verified")
    saved=exp["review_project"]
    payload=raw_payload(value["files"],exp["sources"],saved["config"])
    result=_checked_audit("point",payload,saved["audit_sha256"])
    require(_summary("point",result)==saved["source_summary"], "Recomputed source summary differs")
    require(categories(result)==exp["categories"], "Recomputed category sequence differs")
    primary,secondary=_keys("point",result)
    _notes(saved["review_notes"],primary);_ui("point",saved["ui"],primary,secondary)
    return dict(result=result,csv=export_point_csv(result),project=saved,experiment_sha256=exp["sha256"])


def compare(a,b):
    validate(a); validate(b)
    require(a["sources"]==b["sources"] and a["runtime"]==b["runtime"],"Compare only identical ordered inputs and analysis software")
    ac,bc=a["categories"],b["categories"]
    require(len(ac)==len(bc),"Common original point roster differs")
    changes=Counter(x+y for x,y in zip(ac,bc) if x!=y)
    changed=[f"point-{i:06d}" for i,(x,y) in enumerate(zip(ac,bc),1) if x!=y]
    p,q=a["review_project"],b["review_project"]
    return dict(parameters={k:[p["config"][k],q["config"][k]] for k in p["config"] if p["config"][k]!=q["config"][k]},
                transitions=dict(sorted(changes.items())),changed_count=len(changed),changed_keys=changed,
                note_counts=[sum(bool(v.strip()) for v in x["review_notes"].values()) for x in (p,q)])
