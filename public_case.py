"""Frozen, public-data case file allowlist; no bundled source records.

The optional directory is explicitly configured by the operator.  A request
can read only these exact names and byte hashes.  No external download occurs.
"""
from hashlib import sha256
from pathlib import Path

WINDOWS_FILES = {
    "census.zip": (22784397, "9f9f8f73f6ca68f6ff63846466f9fa0ece57dbb3e7d6af4c080aa44c98cc2283"),
    "residential-footprint-density.tif": (2768, "91d47ecd37ab123f3dba7a184c5217adf25d18203101b9a6023ddaa45c67678d"),
    "sqrt-residential-density.tif": (2768, "eb3db2046f19bd03f19809cc9d3a6b1df98bb5ced17b961522faaa5fdcabbf97"),
}

CLOUD_FILES = {
    "census.zip": WINDOWS_FILES["census.zip"],
    "residential-footprint-density.tif": (1568, "451c0f9604b9f6012210ffb8104a06936b4aec211c8403a5a92a65703fd51ebb"),
    "sqrt-residential-density.tif": (1568, "7b7b27248ce45391ceba7f87f6b538cb324bf9c41207fb0b10995cf6708da2c6"),
}
PACKS = {
    "dec29-residential": WINDOWS_FILES,
    "dec29-expanded-residential": CLOUD_FILES,
}

def read_checked(root, name, files):

    if not root or name not in files:
        raise ValueError("Frozen public case file unavailable")
    root = Path(root).resolve()
    p = (root / name).resolve()
    n, h = files[name]
    if p.parent != root or not p.is_file() or p.stat().st_size != n:
        raise ValueError("Frozen public case file unavailable or changed")
    with p.open("rb") as f:
        data = f.read(n + 1)
    if len(data) != n or sha256(data).hexdigest() != h:
        raise ValueError("Frozen public case file hash mismatch")
    return data


def local_pack(root):
    if root:
        for pack, files in PACKS.items():
            try:
                for name in files:
                    read_checked(root, name, files)
            except (ValueError, OSError):
                continue
            return pack
    return None

def case_file(root, name):
    pack = local_pack(root)
    if pack is None:
        raise ValueError("Frozen public case unavailable")
    return read_checked(root, name, PACKS[pack])

def case_manifest(root):
    def specs(files):
        return [{"name": n, "bytes": s, "sha256": h}
                for n, (s, h) in files.items()]
    pack = local_pack(root)
    return {"case_id": "flensburg-public-building-era-v1",
            "provided_locally": pack is not None, "local_pack": pack,
            "packs": [{"id": name, "files": specs(files)}
                      for name, files in PACKS.items()],
            "files": specs(PACKS[pack]) if pack else []}

