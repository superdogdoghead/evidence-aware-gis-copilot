"""Local-only archival records. No file paths or network capabilities."""
from decimal import Decimal, localcontext
from fractions import Fraction
import json

import engine
from transport import decode
from generic_comparison import compare, spatial_settings
from generic_foundation import canonical, digest, revision, COMPARISON_VALIDATOR, ROLES
from generic_metrics import PARSER, REGISTRY

MODE = "generic_spatial"
VERSION = "comparison/3"
SNAP = "generic-evidence/1"
PROJECT = "generic-project/1"
STATES = ("Review completed", "Needs investigation", "Excluded from further review", "Decision recorded")


def require(ok, message="Corrupt or incompatible generic evidence"):
    if not ok:
        raise ValueError(message)


def display(value, signed=False):
    """Minimum two decimal places, six fractional places max. Exact strings stay separate."""
    if value is None:
        return "undefined"
    q = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = max(32, len(str(q.numerator)) + 10)
        number = Decimal(q.numerator) / Decimal(q.denominator)
        text = format(number, ".6f").rstrip("0")
        if q and abs(number) < Decimal("0.000001"):
            text = format(number, ".4E")
        else:
            text += "0" * max(0, 2 - len(text.split(".")[1]))
        return ("+" if signed and q > 0 else "") + text


def presentation(fact):
    m = fact.get("metrics")
    if not m:
        return {}
    return {k: display(m[k], k in ("signed", "relative_percent"))
            for k in ("primary", "comparison", "absolute", "signed", "relative_percent", "absolute_limit") if k in m}


def geometry(bundles, config, cases=None):
    scopes = spatial_settings(bundles, config)[0]
    crs, window = engine.projectors(bundles, berlin=False)
    groups = engine.select_geometries(bundles, {"scopes": scopes}, crs, window, exclude_building_parts=False)[0]
    features = {}
    for slot, group in groups.items():
        links = {} if cases is None else {uid: c["id"] for c in cases for uid in c["members"][slot]}
        if cases is not None:
            require(set(links) == set(group) and len(group) == sum(len(c["members"][slot]) for c in cases))
        features[slot] = {uid: dict(shape=engine.drawing(g), case=links.get(uid)) for uid, g in group.items()}
    return dict(mode=MODE, features=features, window=[], context=[],
                bounds=engine.union_bounds(g for group in groups.values() for g in group.values()))


def seal(body):
    return dict(body, sha256=digest(body))


def snapshot(bundles, config, objective):
    require(isinstance(objective, str) and objective.strip(), "Enter a research objective")
    result = compare(bundles, config)
    return seal(dict(mode=MODE, version=SNAP, implementation=VERSION, objective=objective, result=result))


def validate(s):
    require(s["mode"] == MODE and s["version"] == SNAP and s["implementation"] == VERSION,
            "Incompatible evidence version")
    require(s["sha256"] == digest({k: v for k, v in s.items() if k != "sha256"}))
    r = s["result"]
    meta = r["metadata"]
    config = meta["configuration"]
    require(r["mode"] == meta["mode"] == MODE and r["binding"] == digest(meta)
            and meta["configuration_sha256"] == digest(config)
            and COMPARISON_VALIDATOR.is_valid(config["mapping"]))
    rows = {m["id"]: m for m in config["mapping"]["mappings"]}
    cases = {c["id"]: c for c in r["cases"]}
    require(len(cases) == len(r["cases"]) and len(rows) == len(config["mapping"]["mappings"]))
    require(all(revision(m) == m["revision"] for m in rows.values()))
    seen = set()
    for f in r["facts"]:
        pair = f["case_id"], f["mapping_id"]
        require(pair not in seen and f["revision"] == rows[pair[1]]["revision"] and f["binding"] == r["binding"])
        seen.add(pair)
        require(f["evidence_id"] == digest([cases[pair[0]], {k: v for k, v in f.items() if k != "evidence_id"}]))
    require(len(seen) == len(rows) * len(cases))
    return cases


def project(s, reviews, selected):
    cases = validate(s)
    require(selected in cases or (not cases and selected is None))
    require(isinstance(reviews, dict))
    for key, row in reviews.items():
        require(key in cases and row["case"] == key and row["snapshot"] == s["sha256"]
                and row["state"] in STATES and isinstance(row["note"], str))
    return seal(dict(mode=MODE, version=PROJECT, snapshot=s, reviews=reviews, selected=selected))


def reopen(text, bundles=None):
    p = decode(text)
    require(canonical(p) == canonical(project(p["snapshot"], p["reviews"], p["selected"])))
    s = p["snapshot"]
    meta = s["result"]["metadata"]
    if meta["parser"] != PARSER or meta["registry"] != REGISTRY:
        return p, "incompatible"
    if not bundles or set(bundles) != set(ROLES.values()):
        return p, "sources unavailable"
    if meta["sources"] != {k: engine.layer_identity(v) for k, v in bundles.items()}:
        return p, "source mismatch"
    fresh = snapshot(bundles, meta["configuration"], s["objective"])
    return p, "current" if fresh["sha256"] == s["sha256"] else "stale computation"


def markdown(p):
    """Indent untrusted text as literal blocks, including every newline."""
    s = p["snapshot"]
    require(p == project(s, p["reviews"], p["selected"]))
    result = s["result"]
    meta = result["metadata"]
    lines = ["# Spatial research · local full evidence", "",
             "Candidates are not verified identities. Declarations are conditional. Literal agreement does not "
             "verify taxonomy. Review is a workflow state. Hashes check integrity only. Inspect before sharing."]

    def block(title, value):
        lines.extend(["", "## " + title, ""])
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)
        lines.extend("    " + line for line in text.splitlines())

    block("Research objective", s["objective"])
    counts = result["summary"]
    lines.extend(["", "## Findings", "",
                  f'{counts["case_count"]} spatial candidates. {counts["overall"]["comparable"]} of '
                  f'{counts["overall"]["evaluations"]} mapping evaluations are comparable.',
                  "", "Differences use comparison minus primary. Absolute limits are inclusive. "
                  "Rounded values below are for display. See the evidence appendix for exact values.", ""])
    for f in result["facts"]:
        m = f.get("metrics")
        text = ", ".join(f["reasons"]) or f["state"]
        if m:
            view = presentation(f)
            text = f'{view["signed"]} {m["unit"]} · {m["direction"]} · absolute {view["absolute"]} {m["unit"]}'
            text += " · relative " + (view["relative_percent"] + "%" if m["relative_percent"] is not None
                                       else "undefined (" + m["relative_reason"] + ")")
            if "within_absolute" in m:
                text += " · " + ("within" if m["within_absolute"] else "outside") + " ±" + view["absolute_limit"]
        if "literal_equal" in f:
            text = ("Literal match" if f["literal_equal"] else "Literal disagreement") + " · " + text
        label = f'{f["case_id"]} / {f["mapping_id"]} · {text} · [{f["evidence_id"][:12]}]'
        lines.extend("    " + line for line in label.splitlines())
    block("Snapshot", {k: s[k] for k in ("sha256", "version", "implementation")})
    block("Sources and methods", {k: v for k, v in meta.items() if k not in ("unit_table", "configuration")})
    block("Scope, thresholds and mappings", meta["configuration"])
    block("Populations and denominators · eligible = current scope", result["summary"])
    for f in result["facts"]:
        block("Evidence · exact observations and citation", f)
    block("Candidate membership", result["cases"])
    for item in p["reviews"].values():
        block("Review", {k: item[k] for k in ("case", "state", "snapshot")})
        block("Notes", item["note"])
    return "\n".join(lines) + "\n"
