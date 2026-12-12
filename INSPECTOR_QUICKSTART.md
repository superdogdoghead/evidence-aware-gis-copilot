# Spatial Data Inspector development baseline

Use Python 3.12 and PowerShell 7 on Windows. Set up the pinned runtime once, or supply an existing compatible interpreter with `-PythonPath`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
pwsh -NoProfile -File .\Start-GIS-Copilot.ps1
```

For **Generic Spatial Research**, install `requirements-generic.txt` in the same environment instead of requirements.txt. Start the same local server at budget zero and follow the header link to [/generic](http://127.0.0.1:8783/generic). Use one generic tab. Open both polygon layers, explore fields, pair and confirm mappings, then compare. Conditional numeric results require complete definitions and compatible units. Save under Deliver before changing inputs. Reopen the project and rebind the same two sources to restore current status. Local exports include raw data.

Open [the loopback workspace](http://127.0.0.1:8783/). Startup defaults to Inspector and zero requests. Select **Open synthetic example**, then **Compare datasets**. Select a case to explore the footprint match and evidence. Use **Deliver** to download a review, project, or readiness report. To reopen a project, first load the same source bytes and layers. Use Ctrl+C in the launch terminal to stop the server.

The synthetic example is available offline and includes an intentional unit mismatch and missing fields. Bring your own regional GeoJSON or GeoPackage for other analyses. The import, GIS calculations, rule-based suggestions, and export need no provider credential. To exercise the exact approval flow locally, run the launcher with `-Mock -Budget 2`. Fixture responses are labelled as illustrative wording. External DeepSeek use requires an explicitly authorized nonzero `-Budget`, a process credential, and approval of the exact request in the browser.

Use `-Mode Release` on the same launcher for the original V1.0.0 workbench and its fictional project. [V1.0.0 quickstart](QUICKSTART.md)

The numeric-direction failure and remaining evidence-grounding limitations are recorded in the frozen benchmark. [Evidence contract](inspector/EVIDENCE_CONTRACT.md) · [Frozen benchmark](evaluation/frozen/EVALUATION_RESULTS.json) · [Source provenance](SOURCE_PROVENANCE.md)
