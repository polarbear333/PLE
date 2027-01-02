# Iteration 06 · Is the heat discrepancy observable without a grader?

Registered January 1, 2027 UTC before examining input coverage and
cross-workbook invariants. Existing evidence shows small errors when
summing reported outputs and two larger external differences in annual
energy. The cause remains unresolved. Test one earlier layer of evidence
on the already measured public development baseline.

Use the unchanged kit capture only. Check the ZIP identity against capture
metadata. Read bounded literal cells. Do not read any grader, task inputs,
reference, outcome report or model transcript in this analysis. Do not
execute supplied code or evaluate formulas. Withhold unsupported comparisons.
Do not infer the correct operating point from an external score. Save only
aggregate frequencies, relative discrepancies and counts of identifiable
relationships. Report all alternatives including unscored ones together.

## Proposed decisions

| Observable | Test | Limitation that would reject its use |
|---|---|---|
| Hours with consistent units | Sum the hours and compare aligned operating conditions across alternatives | Different scopes make hours incomparable |
| Conflicting states | Seek different outputs for identical reported inputs within one alternative | Unrecorded state or dependence on history can make differences valid |
| Independent component inputs | Check power by an explicit physical identity using distinct recorded inputs | A derived ratio made from the reported power is circular |
| Paired alternatives | Compare power by component when observable operating conditions align | Alternative equipment or control settings can shift power legitimately |
| Upstream evidence missing | Require the model to identify the direct inputs to one representative calculation | Asking for evidence has no value if an independent reading already exists |

First inventory only the types, shapes, units, potential links and
completeness of the generated tables. Freeze the computable tests before
calculating any residuals. Require a common key with unambiguous units
before matching operating points. Look for a non-circular discrepancy
larger than the precision of the literal cells. Predict that sums over the
reported powers cannot establish the missing physical relationship.
Report when it is impossible to check. A lack of internal disagreement
never establishes correctness.

Check the implemented measurements on a matched synthetic example, a
consistent unit transformation, an adverse intervention that preserves
the totals, shuffled rows and insufficient or conflicting inputs. A check
may flag a contradiction for investigation. It must never turn an inferred
quantity into a witnessed pass or enter the live registered comparison.

## Registered after shape inventory, before residuals

Three generated workbooks have a common 17-column table of 180 operating
points, plus design, annual water and energy fields. Each includes a supply
and return pair, a temperature range, hours, water rate, flow, thermal load
and power channels. Many row literals appear to be rounded to three decimals.
No workbook code or supplied physical model will be used.

1. Reconcile temperature range with return minus supply. Express all three
   on the same scale, converting temperature differences separately from
   points. Use an exploratory 0.002 °F absolute rounding allowance for the
   sum of three fields. Report actual worst residuals. This is a screening
   allowance, not an engineering acceptance limit.
2. Reconcile annual make-up water in thousands of gallons from minutes per
   hour times hours times gallons per minute, and separately from evaporation,
   drift and blowdown. Verify units literally. Flag absolute discrepancies
   above 0.01% of the stated total for investigation. Report peak demand
   versus maximum power only as descriptive because the scopes can differ.
3. Compare the multisets of wet bulb, dry bulb, thermal load and hours
   across alternatives. Align only unique condition keys, without copying
   one design's results to another. Report coverage and count differing
   power channels. Compare identical operating inputs and differing control
   settings separately. Do not equate different outputs with violations.
4. Within each book, group by the same thermal load and flow. Count groups
   with a spread in reported chiller power above 0.01 kW and their range
   response above or below 0.002 °F. Also compare the ratio of flow times
   range to thermal load across rows. Small variation can arise from a
   fixed multiplier. No external coefficient, regulatory rule or ground truth
   is assumed. Treat variation as a dependency clue. Without independently
   sourced inputs and a governing equation the calculation remains unresolved.
5. Quantify observability in a paired stress test. Keep power components,
   total power and annual summaries consistent under a coordinated power
   change. Compare an explicit independent synthetic relationship with its
   removal. A second mutation changes a single return temperature. Duration
   and water-rate changes probe the two water checks. Include unit
   transformations, row permutations, ambiguous input and missing data.

Use the whole package. Make no claim about which option was graded. Refuse
aggregate verdicts on missing channels or unsupported worksheets. A
discrepancy alone will never identify the first faulty model decision.

## Follow-up after exact matching

The three generated alternatives each sum to 8,759.995 hours. Only 0, 0
and 11 unique weather plus load keys match across pairs, and no compared
rows have the same observed controls. No temperature or water discrepancy
exceeds the screening thresholds. This is insufficient for a paired comparison.

Test the alternative explanation that weather is common and the supplied
thermal load changes between workbooks. Compare the multiset of wet bulb,
dry bulb and hours excluding load. Align unique points on those three values.
Quantify hours with different loads above 0.001 ton and changes in the
annual load-hours sum. Preserve duplicate groups separately. If literal
design-load and capacity scalars are available in a book, compare relative
load profiles after scaling by each declared scalar. Also test whether one
constant scaling between books is compatible with all paired loads within
0.001 ton per reading, without assuming it is correct. Use interval intersection
on positive readings. Analyze relative utilization and plateaus as descriptive
observations only. No extrapolation, cost recalculation or ranking adjustment.
If weather aligns but load changes, a comparison of unadjusted annual energy
could mix service scope with equipment performance. No engineering defect
is established unless a common required service is independently evidenced.
Compare controls with exact identity, different scales, clipping at a capacity,
duplicate and misaligned bins, and inconsistent duration.

## Scope and nominal values

All three books have identical weather-duration multisets and each has 14
rows above both its nominal design load and a capacity field. No positive
constant multiplier reconciles any pair of load profiles. Before attaching
meaning to this count, classify the fields by generic scope terms. Exclude
unit or component capacities from conclusions about system availability.
Report how many high-load periods overlap and what fraction of hours and
load-hours those periods cover. Verify the independent design-point
temperature arithmetic when design ambient, supply, return, range and
approach are identifiable. Require matching temperature units and an
explicitly labeled design point. Apply a separate 0.02 °F allowance
at this point since the inventory showed a two-decimal return.

Check if the generated summary explicitly identifies a common demand
or distinct service scopes. Use a small predefined term inventory and
report only presence. A hit is a lead for review. No hit is evidence
only of the limits of the search. No external engineering judgment
follows from comparing annual load to a design-point field.
No changes to runtime, official inputs, scores, deadlines or weights.

## Can the high-load periods account for the whole energy difference?

The same 14 weather periods cross both nominal fields in all three books
and cover 2.2555% of hours. The summary contains a plural site term.
Service equivalence remains unestablished. No crossing has been adjudicated
as a violation. All six design-point arithmetic checks reconciled.

Measure how much declared energy could be removed by changing only those
14 rows, allowing even zero power there while leaving the other hours and
all other powers unchanged. Report annual energy shares for each component
and bounds for deleting only one channel everywhere. Do not alter any
artifact. Use the saved declaration as denominator and the unchanged
duration-weighted row sums as the lower bound. Include a conservative
residual for component-sum differences. Compare the most optimistic bound
over all three workbooks with the smaller of the two previously measured
relative excesses on the same denominator. No lookup of item identities.

Predict that changing only high-load hours is insufficient. A contrary
result only leaves that explanation possible. The bound assumes nonnegative
energy, fixed hours elsewhere and no downstream changes to other operations.
It cannot exclude wrong inputs, missing terms, interacting controls or
differences in scope. Never expose these outcome comparisons to a policy.
