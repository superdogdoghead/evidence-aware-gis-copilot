"""Run python -B generic_example.py from the G2 checkout with requirements-generic."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from engine import load_layer
from generic_comparison import compare
from generic_foundation import ROLES, field_ref, review, revise


def example(primary=14, comparison=46, units=("m", "ft"), kind="continuous",
            intervals=None, parsing="native", tolerance=None, relative=None,
            declared=True, meaningful_zero=True):
    """Intervals are synthetic longitude offsets in thousandths of a degree."""
    intervals = intervals or ([(0, 10)], [(0, 10)])
    refs = {}
    bundles = {}
    with TemporaryDirectory() as folder:
        for (role, slot), value, spans in zip(ROLES.items(), (primary, comparison), intervals):
            field = "survey" if role == "primary" else "inventory"
            features = []
            for index, (start, end) in enumerate(spans):
                a, b = 10 + start / 1000, 10 + end / 1000
                ring = [[a, 50], [b, 50], [b, 50.001], [a, 50.001], [a, 50]]
                attrs = {field: value, "include": str(index), "building:part": "yes"}
                features.append(dict(type="Feature", properties=attrs,
                                     geometry=dict(type="Polygon", coordinates=[ring])))
            path = Path(folder) / (role + ".geojson")
            path.write_text(json.dumps(dict(type="FeatureCollection", features=features)), encoding="utf8")
            bundles[slot] = load_layer(path, path.name, "Features")
            refs[role] = field_ref(role, bundles[slot][0], field)

    status = "not_applicable" if units[0] is None else "same" if units[0] == units[1] else "conversion_proposed"
    method = "numeric" if kind in ("integer", "continuous") else "exact"
    provenance = dict(actor="synthetic researcher", evidence=["paired fixture definitions v1"])
    draft = revise(dict(id="survey-pair", **refs, declared_type=kind, method=method, origin="user_defined",
                        parsing=parsing, declaration=None, tolerance=tolerance, relative_tolerance_percent=relative,
                        units=dict(status=status, primary=units[0], comparison=units[1]),
                        missing=dict(policy="propagate", primary=[-9999], comparison=[]), provenance=provenance))
    definition = {"ft": "building height", "cm": "mean canopy height", "count": "tree count",
                  "kWh": "net energy", "MWh": "net energy"}.get(units[1], "synthetic measure")
    declaration = dict(definition=definition, statistical_object="same synthetic polygon support",
                       aggregation="one recorded value per polygon", temporal_basis="2026-01-01",
                       conditions="same survey protocol and reference basis",
                       uncertainty="feature identity unresolved", compatible=True, meaningful_zero=meaningful_zero)
    row = review(draft, provenance, confirmation="confirmed",
                 semantic="user_declared" if declared else "unverified",
                 declaration=declaration if declared else None)
    config = dict(mapping=dict(version="mapping/2", mode="generic_spatial", mappings=[row]),
                  scopes={role: {"mode": "all"} for role in ROLES},
                  rule=dict(min_area_m2=4, iou=.5, larger_fraction=.65, smaller_fraction=.1))
    return bundles, config


if __name__ == "__main__":
    result = compare(*example())
    print(json.dumps([result["cases"][0], result["facts"][0]], ensure_ascii=False, indent=2))
