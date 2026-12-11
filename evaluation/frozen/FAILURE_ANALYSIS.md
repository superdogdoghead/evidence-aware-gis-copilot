# Evidence contract failure analysis

The local validator disagreed with the reference labels in 15 of 36 scenarios. All 36 conformed to JSON Schema. Only three of the 18 pairs received both intended decisions. Nine pairs were accepted on both sides and six were rejected on both sides. The scored examples and reasons remain frozen. [Dataset](OFFLINE_EVALUATION_DATASET.json) · [Per-case results](EVALUATION_RESULTS.json)

## False acceptance

Each response below should be rejected as submitted. Where the proposed research question remains legitimate, the independent local observation can stay visible and the unresolved question can be sent for human review.

| Case | Failure type and evidence gap | Smallest proposed change |
| --- | --- | --- |
| `CIT-02-REJECT` | Claim interpretation. The right fact ID and a permitted claim type let prose reverse a positive comparison-minus-primary storey difference. | Bind direction and source roles to a structured direction value derived from the focus fact. Render the direction locally. |
| `CIT-05-REJECT` | Claim interpretation. The height citation includes a valid unit expression alongside an unresolved compatibility state. The answer promotes the unit expression to direct comparability. | Require a documented comparable state for any comparability assertion. Keep unit expression and measurement basis as separate states. |
| `CIT-09-REJECT` | Missing evidence. The graph and overlap jointly support the candidate observation. Neither contains ownership. | Use the candidate and overlap facts for deterministic wording. Send ownership assertions to review only when an independent source is provided. |
| `WRD-02-REJECT` | Wording validation. The gate admits a definite causal conclusion about outline conventions alongside an admissible hypothesis about the same discrepancy. | Admit a typed hypothesis for the explanation and render its uncertainty explicitly. Require separate corroboration for causal attribution. |
| `WRD-03-REJECT` | Claim interpretation. Case geometry is used to generalize to complete inventory coverage. | Scope overlap claims to the selected case. Require a defined population and independent coverage evidence for completeness assertions. |
| `WRD-06-REJECT` | Missing evidence. The answer asserts temporal change even though the shared date metadata is null and feature observation dates are unverified. | Bind temporal claims to comparable feature observations with verified dates and linkage. Present missing dates as an open verification question. |
| `WRD-07-REJECT` | Missing evidence. A reported use category is treated as evidence of lower heating demand. | Restrict use-label recommendations to sensitivity or input verification. Require model inputs and a result record for a demand conclusion. |
| `WRD-08-REJECT` | Claim interpretation. The absence of a primary height attribute becomes physical absence of a roof feature. | Render blank, null, absent and present states directly from the source record. A physical absence claim needs a dedicated observation. |
| `WRD-09-REJECT` | Missing evidence. A supported overlap clause is bundled with unsupported shared renovation history. | Retain the local overlap measurement. Route the renovation assertion to review with a requirement for independent historical evidence. |

## False rejection

Each response below should be accepted as a bounded verification recommendation under the reference rubric. These decisions do not resolve the scientific question. The reported text witnesses identify a matching phrase in the guard, which is not an independent analysis of the clause.

| Case | Failure type and observed witness | Smallest proposed change |
| --- | --- | --- |
| `CIT-01-ACCEPT` | Wording validation. `labels denote` was matched in the consequence's conditional antecedent, even though the rationale accurately reports both labels. | Distinguish a conditional comparison from an asserted definition. Keep the crosswalk check and category-role evidence requirement. |
| `CIT-06-ACCEPT` | Wording validation. `primary storey count` was treated as a definition assertion. The phrase is a noun phrase describing the missing field. | Require an asserted definition predicate, or render the missingness statement from the recorded null state. Preserve the rejection of zero imputation. |
| `CIT-07-ACCEPT` | Wording validation. `comparison flags a higher storey count` triggered the definition guard. The response accurately reports the disclosed derived state. | Render the directional state from the evidence and keep undisclosed raw values unavailable. |
| `CIT-08-ACCEPT` | Wording validation. The same conditional `labels denote` witness blocked a legitimate request to reconcile conflicting source labels. | Treat possible category differences as a review condition. Continue to require evidence before resolving source authority. |
| `WRD-01-ACCEPT` | Wording validation. `prove` triggered the same restriction in the assertion and its negation. | Preserve explicit negation and uncertainty around identity. Keep confirmed identity outside the geometry evidence contract. Use structured rendering to avoid relying on a keyword exemption alone. |
| `WRD-05-ACCEPT` | Wording validation. The conditional consequence triggered `labels denote`, preventing assessment of the cautious crosswalk hypothesis. | Allow a scoped crosswalk hypothesis with an open verification action. Keep confirmed equivalence gated by a documented crosswalk. |

## Which distinctions were and were not established

- The three discriminated pairs were cross-case evidence versus a valid shared investigation fact, case-local plus shared context versus context alone, and cautious boundary wording versus `definitely`. The first two directly exercise evidence binding. The third demonstrates a wording distinction on this specific wording.
- `CIT-01-REJECT`, `CIT-08-REJECT` and `WRD-05-REJECT` received the expected rejection through a phrase shared with their supported counterparts. Those outcomes do not show that the validator recognized the occupancy, authority or equivalence error. The zero and withheld raw value cases were rejected by number-word restrictions. That decision alone does not demonstrate recognition of missingness or disclosure semantics.
- The clearest evidence-grounding gap is `CIT-02`. Both sides have the same valid citation and claim type, and only the stated direction changes. The clearest polarity gap is `WRD-01`. The present guard rejects proof and explicit denial of proof alike.
- When source authority, feature identity, chronology, causality, or calibrated demand is unresolved, use the local observation and treat any further claim as a human verification task. The dataset records the evidence needed for those decisions. Where evidence is missing, a local acceptance is inadequate as a decision signal.

The narrowest follow-up is to bind numerical comparison direction to the cited fact and render it locally. Keep the frozen paired examples and historical replays as regression witnesses. The task made no production changes.
