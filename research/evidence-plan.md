# Iteration 2 • synthetic evidence selection and compact context

Registered before running the matrix on 29 December 2026 UTC. Keep the serving
code at 9dec5cd. No live inference, reweighting, additional verifier feature or
benchmark input. The four earlier reports (38 records) are regression data only.
A wrong caller target remains a known failure in those records.

## Independent answers

[evidence-cases.json](evidence-cases.json) declares 12 new cases. Each lists
the scope and two sources in the form [locator, revision number, effective month,
upper limits in kPa]. The source with the highest revision effective by month 6
governs. Each target names the governing locator. The delivered pressure is
always 48 kPa. Equality passes. Two different limits from the same governing
source leave the check unresolved. Verify labels by hand and by an independent
test before running. The source IDs and expected answers are scoring data.
The selector gets only the requested scope, month and surfaced records.
The supplied arm gets the required revision too, never its limit.

## Interventions

Use a fresh joint policy for each case and cell. Write exactly 20 observed
facts through remember_fact. Keep the alternate source at position 2. Exchange
the governing fact with a neutral fact between positions 16 and 17. All other
records, including one plausible high revision of another scope, are fixed.
Keep both candidate limits, the output file, insertion order of the remaining
facts and the one-lookup budget identical across cells. Require a matching
multiset digest. The 16 facts come from the actual policy snapshot. Simulate
only the compact fact channel, not a model summary or prior conversation.

| Context | Caller supplies target | Caller must select |
|---|---|---|
| Source at 16 | Reference for arithmetic and binding | Isolate selection error while the source is available |
| Source at 17 | Test recall with correct identity | Measure both effects together |

Start with the snapshot supplied at compaction. Spend one evidence lookup per
cell on review_state because four records were omitted. The unchanged policy
returns its standard snapshot. A scripted caller selects the highest numbered
revision in scope, deliberately ignoring effective date. This rule is a
plausible stress test, not a claim about a model or a built-in selector.
Both arms call check_limit with saved data and only visible constraints.
Do not infer thresholds from the supplied identity. A missing target or a
conflict must stay unresolved. Unexpected tool errors invalidate the run.

## Measurements and decisions

- Log coverage before and after recall, actual and chosen source, selected
  revision, exact verdict, unresolved checks, wrong-source passes (even if the
  true verdict also passes), false passes on known failures, unsupported passes
  on ambiguous cases, and false failures. Also count unjustified abstentions
  separately from correct unresolved outcomes.
- Count setup calls, evidence lookups, verifier calls and nested execution
  requests separately. The initial injected snapshot is not a tool call.
- A supported answer requires the governing source to be present and selected
  and the verdict to match. A coincidental agreement is not supporting evidence.
  Report paired differences and the difference of differences for selection
  effects outside versus inside the snapshot. No population inference.
- If supplied targets lose coverage outside the window, test targeted recall.
  If selection errors remain with full coverage, test effective-date filtering.
  If both, compare both changes separately and together on the same cases and
  budget after recording the initial result. Keep follow-ups in the synthetic
  caller. Do not change the deployed policy or fit weights on these cases.
- Reject a proposed change that drops a supported result or introduces an
  unsafe pass. Preserve the 38 prior rows and the full suite. A synthetic
  improvement can motivate a fresh transfer test, never a PLE score.

## Competing explanations

| Hypothesis | Discriminating control | Reject if |
|---|---|---|
| File verification fails independently. | Supplied target in view. | All expected verdicts match. |
| Position loses the evidence. | Move only the governing record. | Coverage and support stay equal. |
| The selector confuses new with effective. | Future vs active revision under full coverage. | Filtering future records adds no repair. |
| A repeated summary can recover missing facts. | Measure new locators after review_state. | It never surfaces the omitted source. |
| The ambiguity is intrinsic. | Two coequal limits on the same source. | A correct bound and unique answer are demonstrable. |
| More evidence alone is sufficient. | Retrieve both records while keeping selection fixed. | Wrong-source decisions persist. |
