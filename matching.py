"""Live candidate graph, extracted from the independent Berlin benchmark methodology."""
from collections import Counter, defaultdict
from shapely import STRtree

VERSION = "footprint-candidate-graph-1"
RULES = {"permissive": [2, .30, .50, .05], "main": [4, .50, .65, .10], "strict": [8, .65, .80, .20]}
ROLES = ("alkis", "osm")  # Stable renderer slots. In the alpha they mean primary and comparison.
MAX_PAIRS = 300_000


def intersection_rows(left, right):
    right_items = list(right.items())
    tree = STRtree([polygon for _, polygon in right_items])
    pairs = []
    for a, first in left.items():
        for index in sorted(tree.query(first, predicate="intersects")):
            if len(pairs) == MAX_PAIRS:
                raise ValueError("This comparison exceeds 300,000 intersecting pairs. Use a smaller study window.")
            b, second = right_items[index]
            area = first.intersection(second).area
            pairs.append({"alkis": a, "osm": b, "relation": "positive_area" if area > 0 else "boundary_only",
                          "intersection_m2": area, "alkis_m2": first.area, "osm_m2": second.area,
                          "area_difference_m2": second.area - first.area,
                          "alkis_overlap_ratio": area / first.area, "osm_overlap_ratio": area / second.area,
                          "iou": area / (first.area + second.area - area)})
    return pairs


def passes(row, rule):
    min_area, iou, big, small = rule
    a, b = row["alkis_overlap_ratio"], row["osm_overlap_ratio"]
    return row["intersection_m2"] >= min_area and (row["iou"] >= iou or (max(a, b) >= big and min(a, b) >= small))


def candidate_components(pairs, sort_keys):
    neighbors = defaultdict(set)
    for pair in pairs:
        left, right = ("alkis", pair["alkis"]), ("osm", pair["osm"])
        neighbors[left].add(right)
        neighbors[right].add(left)
    visited, groups = set(), []
    for root in sorted(neighbors, key=lambda node: (node[0], sort_keys[node[0]][node[1]])):
        if root in visited:
            continue
        pending, members = [root], {s: [] for s in ROLES}
        while pending:
            node = pending.pop()
            if node in visited:
                continue
            visited.add(node)
            members[node[0]].append(node[1])
            pending.extend(neighbors[node] - visited)
        for source in ROLES:
            members[source].sort(key=sort_keys[source].get)
        a, b = (len(members[s]) for s in ROLES)
        classification = ("one_to_one" if (a, b) == (1, 1) else "one_to_many" if a == 1
                          else "many_to_one" if b == 1 else "ambiguous_many_to_many")
        groups.append((f"C{len(groups)+1:04d}", classification, members))
    return groups


def evaluate(polygons, sort_keys, pairs, rule):
    accepted = [p for p in pairs if passes(p, rule)]
    groups = candidate_components(accepted, sort_keys)
    membership = {s: {uid: key for key, _, members in groups for uid in members[s]} for s in ROLES}
    counts = dict(Counter(kind for _, kind, _ in groups))
    summary = {"component_counts": counts, "candidate_pairs": len(accepted),
               "pair_relation": dict(Counter(p["relation"] for p in pairs))}
    for source in ROLES:
        hits = {p[source] for p in pairs}
        positive = {p[source] for p in pairs if p["relation"] == "positive_area"}
        summary[source] = {"tested": len(polygons[source]), "intersects_any": len(hits),
                           "positive_area_any": len(positive), "boundary_only_any": len(hits - positive),
                           "no_candidate": len(polygons[source]) - len(membership[source])}
    return groups, membership, summary
