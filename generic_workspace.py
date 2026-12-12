"""One local Inspector tab owns the active generic source pair."""
from collections import Counter
import json

import engine
from generic_foundation import ROLES, explore, field_ref, review, revise, canonical
from generic_comparison import spatial_settings
from generic_snapshot import (MODE, STATES, geometry, markdown, presentation, project,
                              reopen, require, snapshot)
from workspace import Workspace


def configure(bundles, data):
    rows = []
    for item in data["rows"]:
        refs = {role: field_ref(role, bundles[slot][0], item[role]) for role, slot in ROLES.items()}
        draft = revise(dict(id=item["id"], **refs, origin="user_defined", declaration=None,
                            **{k: item[k] for k in ("method", "declared_type", "units", "parsing",
                               "tolerance", "relative_tolerance_percent", "missing", "provenance")}))
        declaration = item["declaration"]
        rows.append(review(draft, item["provenance"], confirmation=item["confirmation"],
                           semantic="user_declared" if declaration else "unverified", declaration=declaration))
    return dict(mapping=dict(mode=MODE, version="mapping/2", mappings=rows),
                rule=data["rule"], scopes=data["scopes"])


class LocalResearch:
    def __init__(self, path):
        self.files = Workspace(path)
        self.current = None

    def stage(self, role, *args):
        self.current = None
        self.files.bundles.pop(role, None)
        return self.files.stage(role, *args)

    def act(self, action, data):
        bundles = self.files.bundles
        if action == "open":
            self.current = None
            self.files.open(data)
            ds = bundles[data["role"]][0]
            return dict(mode=MODE, source=engine.layer_identity(bundles[data["role"]]),
                        validity=dict(Counter(f["geometry_status"] for f in ds["features"])))
        if action == "deliver":
            require(self.current and data["snapshot"] == self.current["sha256"], "Stale snapshot")
            p = project(self.current, data["reviews"], data["selected"])
            kind = data["kind"]
            require(kind in ("project", "evidence", "markdown"))
            if kind == "markdown":
                return dict(mode=MODE, text=markdown(p), mime="text/markdown")
            value = p if kind == "project" else dict(mode=MODE, snapshot=self.current, reviews=p["reviews"])
            text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
            if kind == "project":
                require(len(canonical({"text": text}).encode()) < 31*1024*1024, "Reduce scope for project reopen")
            return dict(mode=MODE, text=text, mime="application/json")
        require(action in ("compare", "explore", "reopen", "dirty"), "Generic research is local only")
        if action == "dirty":
            self.current = None
            return dict(mode=MODE)
        p = None
        status = "current"
        if action == "reopen":
            p, status = reopen(data["text"], bundles)
            config = p["snapshot"]["result"]["metadata"]["configuration"]
        else:
            require(set(bundles) == set(ROLES.values()), "Open both layers first")
            config = configure(bundles, data)
            if action == "compare":
                require(config["mapping"]["mappings"], "Add a mapping first")
                s = snapshot(bundles, config, data["objective"])
                p = project(s, {}, next((c["id"] for c in s["result"]["cases"]), None))
        result = dict(mode=MODE, status=status, states=STATES, project=p)
        cases = None
        if p:
            r = p["snapshot"]["result"]
            cases = r["cases"]
            result["display"] = {f["evidence_id"]: presentation(f) for f in r["facts"]}
            result["raw"] = {f["evidence_id"]: canonical(f.get("observations")) for f in r["facts"]}
        if status == "current":
            result["explore"] = explore(bundles, config["mapping"], spatial_settings(bundles, config)[0])
            result["map"] = geometry(bundles, config, cases)
            if p:
                self.current = p["snapshot"]
        if status != "current" or not p:
            self.current = None
        return result
