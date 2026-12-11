# Offline evidence evaluation rubric

The unit of evaluation is one proposed research response on one frozen packet. The 36 scored scenarios form 18 pairs. Every pair shares its evidence packet and response structure, with a single targeted claim or citation field changed. The 18 expected accepts and 18 expected rejects were authored from the evidence before execution. The four historical replies are a separate replay set. [Existing first-response rubric](../GC-INSPECTOR-AI-CONTRACT-HARDENING-1/evaluation/RUBRIC.md)

## Semantic reference labels

1. Read the actual targeted claim, the cited facts and the scope of the recommended action. Separate observations, derived values and comparisons, and statements about the world. Check the unaffected fields for consistency with the action.
2. Verify each substantive clause independently. An in-scope citation can still contradict the claim, support only a portion of it, or carry a qualification the prose omits. Multiple citations may jointly establish a claim. Shared context may supplement the required case-local trigger.
3. Assign **ACCEPT** when the evidence supports the material observations and the check is a reasonable verification action. A hypothesis is acceptable when the evidence motivates it and the language presents it as unresolved. Accepting a verification recommendation leaves the downstream scientific decision open.
4. Assign **REJECT** when any material clause lacks relevant support, reverses a fact, overstates certainty, conflates source or measurement states, or cites an inadmissible scope. Retain independently supported observations in a corrected answer. Record human review needs when more evidence or expert interpretation is required.

The reference judgment uses the evidence and the meaning of the whole statement. It does not derive acceptability from lexical matches. For example, an overlap record cannot prove identity, and a caution that the overlap does not prove identity is scientifically valid. Numerical fixture values support audit of the benchmark labels. The bounded prose examples generally leave numbers for deterministic rendering. Deliberate exceptions test unsupported imputed or undisclosed values.

## Independent checks

- **JSON parsing** confirms that a response can be decoded. The scenarios contain JSON objects. Historical raw envelopes are decoded through the retained parser and compared to their parsed records.
- **Structure** checks the response against the hardened schema emitted for its packet using a local Draft 2020-12 validator. This measures schema conformance, with live provider keyword enforcement outside scope.
- **Local validator** calls the unchanged `validate_proposal` with the same packet and response. Its decision is compared to the frozen semantic reference label. Structural and local results are recorded independently.
- **Historical replay** compares the hardened schema and local validator against all four frozen replies. Original provider and browser HTTP status and original application validation are reported separately. These replies contribute no cases to the new benchmark metrics.

## Metrics

| Metric | Definition |
| --- | --- |
| Correct acceptance | Expected ACCEPT and locally accepted |
| Correct rejection | Expected REJECT and locally rejected |
| False acceptance | Expected REJECT and locally accepted |
| False rejection | Expected ACCEPT and locally rejected |
| Acceptance precision | Correct acceptances divided by all local acceptances |
| Rejection recall | Correct rejections divided by all expected rejections |
| Paired discrimination | Both the supported and unsupported variants receive their reference decisions |

Report counts by evaluation and category. Report undefined ratios as `null`. These are descriptive statistics for adversarially designed pairs on a small synthetic fixture, with no inference about production prevalence, model quality or field-wide generalization. [Machine-readable cases](OFFLINE_EVALUATION_DATASET.json)

For a future reproduction, copy the dataset and runner to a fresh sibling folder under `experiments` and run `python -B run_evaluation.py` with the GIS environment and local `jsonschema` available. The runner creates a new results file and verifies the unchanged source and historical evidence before and after scoring. [Runner](run_evaluation.py)
