# Candidate policy decisions • initial draft

These proposals are unmeasured on PLE. Preserve this first draft and append new ideas with dates.

| Policy decision | Pair that separates it | Prediction and reason to drop it |
|---|---|---|
| Re-read the saved artifact before checking its limits | Same plan, one exported field rounded across a boundary | Catches a stale-value miss. Drop if the parser rejects equally many valid variants. |
| Track evidentiary conflicts by source and revision | Two plausible values, only one current | Uses the current source. Reject if it consistently trusts a later but irrelevant revision. |
| Test a checker on a known-invalid variant | Two checkers accept a valid file, only one rejects a planted error | Exposes vacuous checks. Reject a mutation if its expected verdict is ambiguous. |
| Choose the next observation by avoidable loss per unit cost | Cheap uncertain label versus a consequential unit change | Resolves the unit first under the example weights. Reject if estimates prove unstable or add cost without real improvement. |
| Construct a feasible design first, then optimize within it | Cheapest candidate violates a hard constraint and a slightly costlier one passes | Preserves a feasible fallback. Reject if it reduces quality with no gain in feasibility. |

Shared assumption to challenge: the task is correctly understood once its facts have been extracted. A counterexample is a perfectly parsed value applied to the wrong equipment. Test independent entity matching against repeated arithmetic.

## 2026-12-29 • A successful check can expire

All five ideas can still reuse a correct observation after the design changes.
Treat a saved comparison as a claim about one version of a file. After a write,
recheck that comparison even if the file still parses. Compare two edits after
the same initial pass. One preserves the physical quantity, the other crosses a
boundary. A syntax check alone cannot distinguish them. Reject invalidation if
an old pass can survive the adverse edit or a fresh equivalent value cannot
restore a pass. Record the cost of rechecking after unrelated operations.

## 2026-12-30 • A missing clause has no failed comparison

Even perfect checking of every registered row says nothing about a row that
was never created. Compare these decisions on the same saved artifacts.

| Decision | Distinguishing case | Reason to reject |
|---|---|---|
| Compare a pre-export source ledger to the submitted register | One governing clause was never exported | A valid equivalent is rejected or the omission escapes |
| Check the final ZIP instead of a working path | The loose workbook is newer than the submitted one | The loose edit can turn a failed ZIP into a pass |
| Require a location for the governing text and record uncertainty | Two revisions agree numerically but apply to different scopes | A guessed revision can silently close the issue |
| Recompute a physical invariant from delivered inputs | Summary and output agree on a wrong total | The check reads the solver total as its expected value |
| Spend review time on an adversarial counterexample | Every result passes after a deliberate boundary crossing | An unambiguous violation survives, or a valid control fails |
