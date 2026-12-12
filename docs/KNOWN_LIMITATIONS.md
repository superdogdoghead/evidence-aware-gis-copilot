# Known limits

- GeoJSON and GeoPackage Polygon/MultiPolygon XY only. Current import limits include 64 MiB per file, 50,000 records, 300 fields and 500,000 vertices per layer. Generic exact profiles stop above two million cells per layer. Distinct values can be sensitive and memory-intensive.
- Physical types reflect importer output. Original lexical precision cannot be recovered. Unsupported nested values, including wrapped oversized integers, are flagged invalid. Unit suffixes and normalized names are hints. Weak overlap cannot establish identity.
- [Frozen cases](../evaluation/frozen/FAILURE_ANALYSIS.md) predate the direction fix. Current decisions include eight false accepts and six false rejects. Legacy packets may include direction, spatial measures and population summaries even when raw values are withheld. L0/L1/L2 remains pending. G1 results stay local.
- Six UI/test files remain unstaged in the numeric-direction checkout. Recovery manifest, separate patches and exact backups are held outside Git in the Alpha integration experiment. Preserve them for later owner review.
- G1 does not provide generic comparisons, automatic verification, a browser interface or project migration. Use the independent configuration contract until G3.
