"""Build the two approved, local-only evidence packs from a normalized layer."""
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

from ingest import decode

DATA_ROOT = Path(__file__).with_name("data") / "local-downloads" / "idea-gis-beijing"
PACKAGE_VERSION = "1"
PROFILE_VERSION = "1"

CMAB_FIELDS = ("merged_id", "Height", "Function", "Age", "Quality", "Structure", "Style")
OSM_FIELDS = ("building", "all_tags", "name", "osm_way_id", "fid")


@dataclass(frozen=True)
class Source:
    id: str
    layer: str
    file: str
    sha256: str
    reference_file: str
    reference_sha256: str
    dictionary_version: str
    fields: tuple[str, ...]


SOURCES = (
    Source("cmab-beijing-r1", "cmab_buildings", "derived/cmab_beijing_buildings.gpkg",
           "3e4793f704ada18934befcbff658afd4fb1a182ee65c454b669872189fcd7ce2",
           "raw/cmab_beijing_3127/metadata.csv",
           "f3fd74831152999d39e2c0d1714f1b364631ea76f9e26400b3888815e599ba31",
           "cmab-exact-dictionary-r1", CMAB_FIELDS),
    Source("osm-beijing-r1", "osm_buildings", "derived/osm_beijing_buildings.gpkg",
           "750e5eb113b8e822184a5f44fe755851de2860e94e246887c43b58c28457d85a",
           "derived/provenance/OSM_TAG_AUDIT.json",
           "c601bebf6ca00383faa79a21b959e2148bd6f3bcfcc21af610af35c4a6b7472b",
           "osm-tag-audit-r1", OSM_FIELDS),
)

# Exact decoded values approved for this experiment. No sampling or free text.
CATEGORY_VALUES = {
    "cmab-beijing-r1": {
        "Function": ("Business", "Industry", "Office", "Other", "Public service", "Residence"),
        "Quality": ("M",), "Structure": ("M",), "Style": ("M",),
    },
    "osm-beijing-r1": {"building": ("apartments", "greenhouse", "house", "roof", "yes")},
}


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def fingerprint(value):
    return hashlib.sha256(json_bytes(value)).hexdigest()


def file_sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class EvidencePack:
    source: Source
    root: Path
    version: str
    binding: dict
    facts: tuple[dict, ...]
    allowed_fact_ids: tuple[str, ...]
    catalogue: tuple[dict, ...]
    gates: dict

    def manifest(self):
        return {
            "version": self.version, "binding": self.binding,
            "source": {"file": self.source.file, "reference_file": self.source.reference_file,
                       "reference_sha256": self.source.reference_sha256},
            "facts": self.facts, "outgoing_evidence_ids": self.allowed_fact_ids,
            "field_catalogue": self.catalogue, "role_gates": self.gates,
        }

    @property
    def fingerprint(self):
        return fingerprint(self.manifest())

    def is_current(self):
        try:
            return (self.source in SOURCES
                    and self.binding["profile_version"] == PROFILE_VERSION
                    and self.binding["package_version"] == PACKAGE_VERSION
                    and self.binding["categorical_allowlist_sha256"] ==
                    fingerprint(CATEGORY_VALUES.get(self.source.id, {}))
                    and file_sha256(self.root / self.source.file) == self.source.sha256
                    and file_sha256(self.root / self.source.reference_file) == self.source.reference_sha256)
        except OSError:
            return False

    def outgoing_facts(self):
        allowed = set(self.allowed_fact_ids)
        return [{"id": fact["id"], "field": fact["field"], "type": fact["type"], "value": fact["value"],
                 "method": fact["method"], "population": fact["population"], "source": fact["source"]["label"]}
                for fact in self.facts if fact["id"] in allowed]

    def review_data(self):
        # This is local browser context, separate from the provider body.
        return decode(json_bytes({"version": self.version, "facts": self.outgoing_facts(), "gates": self.gates}))


def build_pack(dataset, root=DATA_ROOT):
    """Return no pack for an arbitrary upload, including a changed copy of an approved layer."""
    layer = dataset["layer"]
    source_hash = dataset["provenance"]["fingerprint_sha256"]
    source = next((item for item in SOURCES if item.sha256 == source_hash and item.layer == layer), None)
    if source is None:
        return None

    reference = root / source.reference_file
    if file_sha256(reference) != source.reference_sha256:
        raise ValueError("The reviewed evidence reference has changed.")
    schema = [{"field": field["name"], "type": field["type"], "source_type": field["source_type"]}
              for field in sorted(dataset["fields"], key=lambda field: field["name"])]
    types = {field["field"]: field["type"] for field in schema}
    population = len(dataset["features"])
    if not population or any(field not in types for field in source.fields):
        raise ValueError("The dataset cannot be bound to the reviewed field schema.")
    binding = {
        "dataset_id": source.id, "source_sha256": source.sha256, "layer": layer,
        "feature_count": population, "field_schema_sha256": fingerprint(schema), "field_schema": schema,
        "profile_version": PROFILE_VERSION, "dictionary_version": source.dictionary_version,
        "package_version": PACKAGE_VERSION,
        "categorical_allowlist_sha256": fingerprint(CATEGORY_VALUES.get(source.id, {})),
    }
    version = f"{source.id}.p{PROFILE_VERSION}.{source.dictionary_version}.e{PACKAGE_VERSION}"
    facts, outgoing, catalogue, gates = [], [], [], {}
    records = dataset["features"]
    original = {"label": "GeoPackage attributes in the verified imported layer", "path": source.file}
    dictionary = {"label": "Exact source field name in the CMAB metadata dictionary",
                  "path": source.reference_file, "version": source.dictionary_version}
    tag_origin = {"label": "Parsed OSM tags retained by the GeoPackage",
                  "path": source.file, "source_audit": source.reference_file}
    app_origin = {"label": "Normalized GIS dataset contract and verified local importer",
                  "path": "ingest.py / DATASET_CONTRACT.md"}

    def fact(field, kind, value, method, provenance, share=True):
        evidence_id = f"{version}/{field}/{kind}"
        facts.append({"id": evidence_id, "dataset": source.id, "layer": layer, "field": field, "type": kind,
                      "value": value, "method": method, "source": provenance,
                      "population": {"scope": "All records in the imported layer", "denominator": population},
                      "package_version": version})
        if share:
            outgoing.append(evidence_id)
        return evidence_id

    def profile(field, values, field_type, provenance, method):
        present = [value for value in values if value is not None]
        counts = Counter(present)
        fact(field, "profile", {"type": field_type, "null_count": population - len(present),
                               "non_null_count": len(present), "unique_count": len(counts)},
             method, provenance)
        return counts

    cmab = source.fields == CMAB_FIELDS
    definitions = {}
    if cmab:
        with reference.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["Name"] in source.fields:
                    if row["Name"] in definitions:
                        raise ValueError("The dictionary contains duplicate exact field names.")
                    definitions[row["Name"]] = row["Description"]
    for field in source.fields:
        counts = profile(field, [row["attributes"].get(field) for row in records], types[field], original,
                         "Count decoded non-null values, nulls and distinct non-null values across all features.")
        definition = definitions.get(field)
        catalogue.append({"field": field, "type": types[field], "description": definition or "", "unit": None})
        if cmab:
            ref = fact(field, "dictionary", {"exact_match": definition is not None, "definition": definition},
                       "Compare the original field name with the dictionary Name column, case sensitively.",
                       dictionary, share=definition is not None)
            if field == "Age" and definition == "Building age":
                gates[field] = {"role": "categorical", "ref": ref}
        if field in {"Height", "merged_id"} and counts and types[field] == "number":
            fact(field, "numeric_range", {"min": min(counts), "max": max(counts), "unit": None},
                 "Calculate the inclusive range of non-null decoded numeric values.",
                 original, share=field == "Height")
        approved = CATEGORY_VALUES.get(source.id, {}).get(field)
        if approved:
            fact(field, "category_frequency", [{"value": value, "count": counts[value]}
                                                for value in approved if value in counts],
                 "Count exact decoded categories and publish only explicitly reviewed category labels.",
                 original)

    if not cmab:
        tags = [decode(row["attributes"]["all_tags"]) for row in records]
        if any(type(tag) is not dict or any(type(value) is not str for value in tag.values()) for tag in tags):
            raise ValueError("OSM tag JSON is not a string-valued object.")
        fact("all_tags", "json_format", {"valid_objects": len(tags), "encoding": "JSON text"},
             "Parse the stored text for every feature and verify that each key has a string value.", tag_origin)
        profile("building:levels", [tag.get("building:levels") for tag in tags], "nested tag string", tag_origin,
                "Parse all_tags and count records with and without the exact nested key and distinct values.")
        verified_building = sum(tag.get("building") == row["attributes"]["building"] and "building" in tag
                                for tag, row in zip(tags, records, strict=True))
        ref = fact("building", "source_tag", {"exact_tag_matches": verified_building,
                                             "definition": "Original OSM building classification tag"},
                   "Compare each dedicated building column value with the same tag in the stored JSON.",
                   tag_origin)
        if verified_building == population:
            gates["building"] = {"role": "categorical", "ref": ref}
        fact("osm_way_id", "identifier_scope",
             {"kind": "Original OSM way identifier", "relation_id_present": sum(
                 row["attributes"].get("osm_id") is not None for row in records)},
             "Use the typed retained OSM identifier columns and count non-null relation IDs.", tag_origin)
        fid_matches = sum(row["source_id"] == row["attributes"]["fid"] for row in records)
        fact("fid", "identifier_scope", {"kind": "GeoPackage table primary key", "source_id_matches": fid_matches},
             "Compare the local importer source_id with the stored table primary key, without exposing values.",
             app_origin)
        profile("key", [row["key"] for row in records], "application key", app_origin,
                "Count normalized feature keys. The importer scopes the key to the dataset identity and native record key.")
        fact("key", "identifier_scope", {"kind": "Application feature key, scoped to the imported dataset"},
             "Read the importer key construction. It is distinct from the original OSM identifier and the table key.",
             app_origin)

    return EvidencePack(source, root, version, binding, tuple(facts), tuple(outgoing), tuple(catalogue), gates)

