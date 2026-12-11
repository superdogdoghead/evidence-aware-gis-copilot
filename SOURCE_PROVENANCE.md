# Semantic Intelligence Alpha source provenance

Source intake on 11 December 2026 in Asia/Shanghai.

| Input | Verified identity |
| --- | --- |
| Public base | `superdogdoghead/evidence-aware-gis-copilot`, V1.0.0 parent commit `5b1c42e48051bcd2404be4f06835e300e7624eb9` |
| Original Alpha, 42 files | `32862d49fb53c06fd02dde96d6ad03de80b6b8c43d572947f9e6a1177fa7bf1f` |
| Hardened Alpha, 43 files | `54b1e721f2a058ee4a929f4ee5d3132ce31f2d5869dc8ec903fa87125756b4f1` |
| Frozen offline evaluation, six files | `d63f2a479212a0e9734cf0dcc78a723ea26498ac3c49d1f0553979cad6f06fd6` |

Each snapshot manifest and all its listed files were checked byte-for-byte before intake. The three manifest digests identify source snapshots without original Git metadata. This development line begins with a controlled snapshot import on the published parent. It has no claimed earlier Alpha commit. The original source copies remain in place. [Public base](https://github.com/superdogdoghead/evidence-aware-gis-copilot/commit/5b1c42e48051bcd2404be4f06835e300e7624eb9) · [File mapping and classifications](PORT_MANIFEST.md) · [Exact input manifests](provenance/manifests/)

The retained intake archive `evidence-aware-gis-copilot-alpha-intake-32862d49.zip` still has SHA-256 `42649a6de192a364094454d2dc6d9664d9cbbf74ceb92bb0837a9996c9471cbb`. The workspace completion report records its local custody path. The branch distributes synthetic fixtures, an offline test harness, and selected frozen benchmark artifacts. Real Berlin extracts, raw provider requests and responses, private inputs, the unapproved preview capture, keys and tokens, local capture hooks, dependency installations and caches are outside the branch. The base MIT and inherited third-party notices are retained. The Python and browser runtime requirements are unchanged. [Licensing](LICENSING.md) · [Notices](THIRD_PARTY_NOTICES.md)

## Historical verification

The 36-case benchmark recorded 21 correct decisions, nine false accepts, and six false rejects. This baseline reproduced the same structural and local validator result for every case. The storey-direction pair remains a follow-up.

| Historical DeepSeek reply | Provider HTTP | Application outcome |
| --- | ---: | --- |
| C0947 integration | 200 | Rejected |
| C0947 energy | 200 | Accepted |
| Synthetic C0001 integration | 200 | Rejected |
| Berlin morphology | 200 | Rejected |

The historical live outcomes remain frozen. The browser integration in this branch uses the controlled synthetic pair with local mock approval. [Frozen evaluation results, including digests and historical outcomes](evaluation/frozen/EVALUATION_RESULTS.json)

## Reproduction and recovery

The supported startup is `Start-GIS-Copilot.ps1`. Its default is Inspector with request budget zero. `-Mode Release` retains the published workbench. The test harness uses the pinned Python runtime and the existing evaluation-only `jsonschema`, Playwright and local Chrome. Runtime installation does not require the test libraries. Run both commands from the branch root using a Python environment that already has the test libraries. [Startup guide](INSPECTOR_QUICKSTART.md)

```powershell
python -B evaluation/verify_baseline.py focused
python -B evaluation/verify_baseline.py integration --screenshot inspector-synthetic-recommendation.png
```

For recovery, first verify original source bytes against the exact manifests and use the mapping in PORT_MANIFEST.md to identify each imported file or adapter. Use the clean V1.0.0 checkout to run the historical release. The development commit directly descends from the documented parent and can be retrieved by its exact recorded SHA. The original Alpha source copies and intake archive remain available for independent recovery.
