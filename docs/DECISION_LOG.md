# GIS decisions

- Accepted Alpha integration. Its frozen decision baseline is retained for regression.
- Approved G1 design with changes. Existing settings default to building_legacy. Generic Explore runs separately with the existing polygon projection and validity rules. It skips building part exclusions and the Berlin window. Spatial matching is outside this adapter.
- Use the optional requirements-generic.txt environment. The local configuration uses [mapping/1](../field_mapping.schema.json). JSON Schema checks structure. generic_foundation.serialize also checks live source identity, revisions and semantic constraints. User declarations record responsibility. Future evidence must bind to configuration_sha256 and both source identities.
- G2 keeps mapping/1 readable for Explore. To migrate, copy field references into a fresh mapping/2 draft with explicit parsing, nullable declaration and relative_tolerance_percent. Use revise to clear approval, then review the definition, support, aggregation, temporal basis, conditions, uncertainty and meaningful zero. A user declaration supports only conditional comparison. Never carry old decisions forward.
- From the checkout run python -B generic_example.py with requirements-generic.txt installed. The example creates two temporary polygon files, maps fields, records a synthetic declaration and prints the first case and fact. Use Fraction on rational strings before display rounding. Scope or rule changes require a new binding. Legacy project migration and disclosure changes remain outside G3.
- G3 uses the same loopback bridge and FootprintMap with a distinct generic workspace. The server computes display values and limits from exact quantities. generic-evidence/1 binds objective, both sources, algorithm, configuration and observed results. generic-project/1 stores case-bound reviews separately. Recompute on rebind. A matching hash proves neither authorship nor scientific validity. Numeric conversion requires a confirmed mapping, complete user declaration and compatible registry dimensions. No generic provider route.

## Local example

From a Python session in the checkout, using the bundled synthetic layers:

```python
from tempfile import TemporaryDirectory
from workspace import Workspace
from generic_foundation import explore

with TemporaryDirectory() as folder:
    workspace = Workspace(folder)
    workspace.open_example()
    config = {"version": "mapping/1", "mode": "generic_spatial", "mappings": []}
    result = explore(workspace.bundles, config)
    print(result["suggestions"])
```

Choose fields via profile identity, supply a stable ID and policy, and call revise(draft) before review. Use review(row, provenance, confirmation="confirmed") to confirm intent. An explicit semantic="user_declared" creates a user-defined declaration. Replace the row and serialize(config, bundles) before persisting locally. Read with json.loads and validate against the current bundles again. See tests/test_generic_foundation.py for complete examples.
