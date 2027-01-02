# Heat diagnosis · correct aggregation can mask a wrong model

**Qwen4 baseline, December 31.** The unmodified kit measured **22.8571%**.
Correcting the documented registration forfeits alone would recover at most
**2.86 percentage points** with feasibility still closed. Both delivered
annual energy totals reconcile closely with their underlying tables but differ
from the independent recomputations by **8.24% and 12.73%**.

[Analysis plan](iteration-06-heat.md) · [Broader results](iteration-06-results.md)
· [Operating-point follow-up plan](iteration-06-balance.md)

## Reconcile official credit

**January 1 verification update.** The shortened verification attempt
`i04-q4-verify-r1h` received 0% for an empty submission. The evaluator
graded zero items. There is no ZIP for the preregistered workbook check
and no basis for a requirement transition table. All reconciliation below
applies to the baseline alone. See the [stop record](iteration-06-delivery-results.md).

The measured record is `i04-q4-base-r1d`. The interrupted heat attempt remains
unmeasured. The recovered record has a complete serving status, one captured
ZIP and no capture error. Kit reward and normalized paper score agree. The
subsidiary client score uses a different rule.

| Item in report order | Initially passing | Registration forfeits | Credited | Failed | Hard gate |
|---|---:|---:|---:|---:|---|
| 1 | 19 | 2 | 17 | 9 | Closed |
| 2 | 17 | 2 | 15 | 11 | Closed |
| Total | 36 | 4 | 32 | 20 | Both closed |

The two items share the same 28 family identities. The two hard register
omissions correspond to the two binding IDs forfeited in paper scoring.
Both uncounted families otherwise passed on both items. With zero objective
credit, 0.4 × 32/56 reproduces 22.8571%. Crediting all four without changing
anything else gives 25.7143%. Nine of the failed families recur on both
items. They account for 18 of the 20 failures. The register has 43 rows,
one wrong row, 90.48% hard recall and 83.33% overall recall.

## Independent arithmetic check on the saved package

Read the captured ZIP without running any supplied code. The report uses
literal cells only. Across three workbooks the reader identified one hourly
power table and one annual summary per book. It linked the two scored items
by unique exact equality to each reported declaration. The third workbook
was excluded from the comparison. Duplicate declarations, ambiguous units,
unknown or formula-backed inputs prevent this attribution.

For each scored workbook, independently multiply each power row by the
duration in hours and sum it. Also compare the total power with the sum of
the three component powers and the total annual energy with the annual
components. Use the absolute relative discrepancy for the internal checks.
Use the independent recomputation as the denominator for the external check.

| Measurement | Item 1 | Item 2 |
|---|---:|---:|
| Rows checked | 180 | 180 |
| Maximum component-sum discrepancy per power row | 0.000241% | 0.000330% |
| Annual total from duration × power versus declaration | 0.000071% | 0.000064% |
| Largest annual component discrepancy | 0.000077% | 0.000684% |
| Declared annual energy above external recomputation | 8.2355% | 12.7283% |

This rules out a simple summation error of comparable magnitude in the
delivered tables. It cannot validate operating assumptions, input selection,
the equations behind any power series, or the governing scope. Neither
external result was fed to an agent. No design was regraded or edited.
The independent discrepancies do not by themselves explain all failed flags.

## Which parts of the calculation could account for the gap?

**January 1 follow-up.** A change limited to the 14 high-load rows cannot
close either discrepancy if the rest of the schedule is unchanged. A
change limited to fan power also falls short. This eliminates two narrow
explanations. It leaves the upstream power model, schedules, applicable
requirements and coupled control behavior unresolved.

The separate audit reads all three delivered workbooks without grade data.
It matched 180 unique combinations of wet bulb, dry bulb and duration across
all three. Each workbook totals 8,759.995 hours. Checks on the 540 reported
temperature ranges showed a maximum absolute difference of 0.001 °F from
return minus supply. All design-point range and approach differences fell
below 0.02 °F. Annual make-up water differed by less than 0.001% from the
sum of the rates times duration and less than 0.002% from the three
reported components. These are internal closure checks.

Demand differed at 180, 180 and 169 of 180 aligned periods over the three
pairs. Aggregate annual load-hours differed by +53.47%, +72.04% and +12.10%
in workbook order. No single positive scale factor reconciles any pair at
the registered precision. The generated summary mentions multiple locations.
The word screen establishes neither an obligation to serve a common load
nor the equivalence of service. Treat each workbook separately. A change in
demand between sites may be entirely legitimate.

In each workbook the same 14 periods exceed both the design load and a
reported capacity number. Their duration represents 2.26% of the year.
The capacity label did not establish the boundary of the rated system.
This comparison does not establish an operating violation.

| Workbook in archive order | Annual energy in 14 periods | Chiller share | Pump share | Fan share |
|---|---:|---:|---:|---:|
| 1 | 4.303% | 88.36% | 10.45% | 1.19% |
| 2 | 2.923% | 89.52% | 9.46% | 1.02% |
| 3 | 3.588% | 86.88% | 11.94% | 1.18% |

To compare denominators, let D be declared annual energy and R be the
independent recomputation. An excess of (D − R) / R requires a reduction
of (D − R) / D from the declaration. The two measured excesses therefore
require reductions of **7.609% and 11.291%**. The upper bound on any
localized correction is one minus the ratio of unchanged energy to D,
allowing the entire sum of absolute row discrepancies to favor that
explanation. Even replacing all 14 high-period readings by zero could
remove at most **4.303%** across the three books. At least **3.306 and
6.988 percentage points** of the original declarations would have to
come from elsewhere. The equivalent fan-only ceiling is **1.188%**.
The comparison uses the maximum bound across all books, so it requires
no link from an individual scored item to a book.

These are mathematical limits on isolated changes to nonnegative power.
They do not rule out a change in controls that affects many hours, errors
in the hours themselves or a difference in which loads should be served.
No parameter has been fitted to an external answer. Component size alone
cannot establish which component is wrong.

**Discriminating control.** A synthetic change to one chiller output,
the row total, peak and annual values preserved the internal energy,
temperature and water checks. Only the independently supplied synthetic
law exposed it. Removing that law restored the miss. Separate return
temperature, duration and water mutations were detected. Row reordering
and equivalent units preserved decisions. An initial decimal conversion
produced a spurious residual around 10⁻²⁶ percent. Scaling to gallons per
hour with integer factors removed that numerical difference.

## How much can one independent reading establish?

The [point study](iteration-06-probes.md) examined the same unedited
capture. There were three workbooks, three DXF drawings, a requirements
register and a narrative. The inventory did not establish a separately
authenticated performance table with matching equipment, revision, units
and operating coordinates. No independently grounded power value could
be recovered from this package alone. This is a limitation of the evidence
available for replay. The agent may have had access to other source material.

| Workbook | Peak-demand point, annual share | Largest point at or below design load | Maximum reduction from any three points |
|---|---:|---:|---:|
| 1 | 1.030% | 2.746% | 7.418% |
| 2 | 0.700% | 2.000% | 5.852% |
| 3 | 0.859% | 2.261% | 6.517% |

With fixed durations and nonnegative power, the most energy that could
be removed by changing k rows comes from zeroing the k largest contributions.
The bound again allows the full absolute row residual in favor of the
explanation. Even the most favorable three-row reduction falls below
7.609%. At least four rows must differ to explain the first gap and at
least five to explain the second, across all possible book assignments.
One shared modeling mistake can affect many rows. These lower bounds count
affected rows, not distinct mistakes. They apply only if discrepancies
are confined to reported operating power.

**Negative control.** Five artificial two-point histories contained six
wrong power readings. Each rule had one check per history. With a trusted
independent table, peak-first and contribution-first each detected two
defects, missed four and made no false accusations. The two strategies
missed different defects. Both refused a copy of a biased answer. Removing
the source left five checks unresolved and all six defects undetected.
These are deliberately constructed contrasts. Their frequencies cannot
estimate prevalence. Use contribution to prioritize a search for a shared
error and retain peak checks for capacity. Neither check certifies a table.

## Earliest supported failure

The kit shows 496 tool requests, including 484 shell operations. The first
nonzero exit occurred at step 43, a key lookup error. Across the trajectory
there were 32 nonzero exits, including four with timeout code 124. Eleven
of the 23 nonzero commands showing a traceback contained a key lookup
error as the last recognized error type. The first and last explicit write
operations occurred at steps 160 and 467. There were later failures through
step 483 and subsequent successful shell exits. Shell operations can also
write files. An exit code cannot establish a repaired engineering check.

- **Computation and recovery.** Repeated key lookups and late timeouts are
  observable sources of additional work. No experiment identifies their
  exact opportunity cost.
- **Verification.** The missing hard bindings have a directly measurable
  consequence. Reading back the final register could detect them only if
  the corresponding requirements had already been acquired and recorded.
- **Reasoning or specification interpretation.** The discrepancy between
  internally consistent tables and external recomputation survives at
  delivery. The reports cannot distinguish these causes from source or
  scope errors. The first underlying modeling mistake remains unidentified.
- **Evidence acquisition and state compression.** The kit does not establish
  which governing assumptions survived compaction. Do not attribute a
  missing binding to forgetting without an observable transition.
- **Delivery.** The kit captured and graded a valid package. There is no
  evidence that a missing final file explains the score.

Time was 21,416 agent seconds with 33,088,828 input tokens, including
27,409,508 cached tokens, and 443,100 output tokens. These are diagnostics.
The original serving harness does not measure cumulative server execution.

## Next falsifiable step

Compare the registered verification arm on the exact same identities.
Count improvements and regressions separately for initial family failures
and lost registration credit. Test whether independent discrepancies persist.
If they do, the smallest relevant intervention would be to recompute a
representative ordinary-load point with large annual energy contribution
using independently sourced inputs before
propagating it to the annual table. Keep the check distinct from re-summing
the same series. Include peak operation as a separate capacity check.
Never use the score or another site's demand to construct an expected
value. A replay cannot demonstrate an official improvement.

Reproduce locally with the lab environment and fresh output path.

```bash
.venv/bin/python -m tools.heat_audit "$CONTROL" heat-rejection-life-cycle-cost i04-q4-base-r1d --out "$NEW_JSON"
```

For a completed pair append the measured verification label before `--out`.
The comparison requires compatible code, task checksum, model, judge,
dataset and task limits. Never treat an incomplete arm as zero.

Reproduce the separate workbook-only diagnostic from a single-task kit run.
Use a different output path. The original comparison reproduced byte for
byte after factoring out the literal reader. The independent diagnostic
also reproduced byte for byte at lab snapshot `52fd60d`.

```bash
.venv/bin/python -m tools.balance_audit "$CONTROL/runs/i04-q4-base-r1d" --out "$NEW_BALANCE_JSON"
.venv/bin/python -m tools.point_probe "$NEW_POINT_JSON"
```

The point study uses private candidate revisions `d604d0e` and `71691a3`.
The cumulative bound is indexed by row count starting with zero. Select
the first count whose bound reaches the separately measured reduction
for each item. No item identity, grade or external answer enters the
row selection or synthetic source check.
