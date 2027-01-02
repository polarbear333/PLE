# Iteration 06 · Which checks change the design?

**January 1, 2027 UTC · Pilot close.** Keep the frozen Qwen4 controls.
The two recovered pilot baselines average **18.65%**. Both verification
attempts earned **0%** with no submission. Wind suffered host interruptions
and heat was stopped on request after about 42 minutes of inference access.
Neither comparison isolates the effect of verification. On the heat baseline,
independent recomputation disagrees with internally consistent power tables.
In two new synthetic families, targeted checks
increased safe, feasible outputs but introduced three new protected failures.
A fixed verification reserve reduced unsafe outcomes at the expense of repairs.
Neither intervention qualifies for adoption.

[Study plan](iteration-06.md) · [Post-repair test](iteration-06-recheck.md) ·
[Reproduction](iteration-06-runbook.md) · [Wind loss localization](iteration-06-wind-results.md) ·
[Heat consistency audit](iteration-06-heat-results.md) ·
[Delivery and model interruption audit](iteration-06-delivery-results.md)

## Real PLE evidence

The official kit recorded one measured baseline task in `i04-q4-base-r1c`.
The supervisor exited with status 15 during the other task. The cause remains
unknown. Heat is unmeasured in that run. A new heat-only session
`i04-q4-base-r1d` completed at **22.86%**. The measured baseline average
weights wind and heat equally, regardless of the number of scenario checks.
The wind verification session started after a server handoff retry. The first
handoff detected a busy port before any trial directory existed.
Use the local pilot report for later measurements.

**Verification interruption.** The wind verification run ended after 51 tool
requests, three successful script writes and a terminal InternalServerError.
Windows entered standby several times. Basalt reloaded its worker at least
twice. The kit measured a zero and rejected the empty export. On the same
task checksum the descriptive change is **−14.4444 points**. No scenarios
were graded. A matched change in registration or hard feasibility cannot
be inferred.

**Heat verification stop.** The first startup failed before allocation
while the discrete GPU was unavailable. With the RTX 5080 restored, the
original entry passed both function-call checks. Inference stopped at
01:54:38 UTC on January 1 at the user's request, following a completed
response. The kit then handled the model error, captured the task state and
graded it. The supervisor exited at 01:59:27 UTC. No task files were changed
by the operator. The task record and paper reward agree on a measured zero.
The empty output failed artifact validation. The raw difference on heat
is −22.8571 points. Across both tasks the descriptive change is −18.65075
points. Neither zero has scenario grades. No engineering transitions, matched
inference savings or promotion can be inferred.

**Where to look next on heat.** A grade-blind audit reconciled 540 temperature
rows and the three annual water balances. Even eliminating all power in the
14 periods above reported design load would remove at most 4.303% of declared
energy. The independent measurements would require reductions of 7.609% and
11.291%. The fan-only ceiling is 1.188%. If all other rows remain fixed,
neither isolated explanation works. Investigate an ordinary operating point
that contributes heavily to annual energy, with independent source evidence.
The workbooks have different demands despite matching weather. Do not assume
that one site's load is the right baseline for another.

| Wind baseline | Measured |
|---|---:|
| Official normalized score | 14.4444% |
| Scenarios passing all hard requirements | 0 of 7 |
| Credited / unregistered / failed observations | 91 / 106 / 55 |
| Filed / wrong register rows | 33 / 2 |
| Register precision / hard recall | 93.94% / 63.64% |
| Objective credit | 0 |
| Captured files / parse success | 1 / yes |
| Agent duration / serving requests | 18,505 s / 160 |
| Input / cached subset / output tokens | 8,793,207 / 7,008,024 / 481,275 |

The normalized score comes from the kit task record cross-checked against
paper reward. The scenario counts follow from the disjoint failed and
unregistered lists and the reported pass fractions. All seven imply 36
observations each. The register and scenario counts have different units.

**First observable failure.** The trajectory shows a Python execution error
at step 16. Eight nonzero exit markers occurred through step 56. Three later
tracebacks appeared with zero exit markers, so their presence alone cannot
establish failed execution. Workbook loading was mentioned in 15 commands
starting at step 24. Four also mentioned the register, from step 51 to 160.
The last explicit file-write tool event was at step 152. A shell command
can write files too. Those markers cannot establish the last artifact edit,
the validity of a review, or why a requirement went missing.

**First demonstrated consequential loss.** The final scenario reports show
15 common unregistered identities and six common failed identities across all
seven scenarios. The first group accounts for 105 of 106 missing observations.
With no change in feasibility, converting just those 105 into passes would
add at most 16.67 percentage points under the coverage term. This arithmetic
assumes every recovered observation passes. It does not imply that more
register rows would satisfy the underlying engineering constraints.

| Failure class | Supported inference |
|---|---|
| Computation | Early errors are visible. Their effect on the final score is unresolved. |
| Verification | Repeated omissions survived to delivery. They warrant a saved-artifact comparison against the available requirements. |
| Engineering reasoning and specification interpretation | Demonstrated failures remain. The reports cannot separate a wrong model from wrong inputs or interpretation. |
| Acquisition, state compression and recovery | Attribution requires contemporaneous evidence of what was known and invalidated. The reports do not supply it. |
| Delivery | One file captured and parsed. No evidence that a missing final artifact explains this wind result. |

The original entry hashes, kit and model configuration are unchanged. Basalt
placed 0.5 GiB in host RAM on the retry versus 5.5 GiB on the prior load.
This dynamic difference and missing server execution timings preclude an
efficiency claim. The task-only recovery cannot manufacture an intact matched
pilot directory. The sample covers two of 29 development tasks. At the
observed rate, 29 fresh tasks would take about 160.8 agent hours plus an initial
8.5 hours of judging and 12 hours for checks and handoff. Roughly 127 hours
remained after the heat baseline. At 00:38 UTC on January 1, 119.3 hours
remained. Including the interrupted wind session raises the projection
to 190.7 hours. Either scenario exceeds the available time. Preserve partial
coverage, the original labels and the handoff reserve.

## Why the previous selector failed

We regenerated 200 sealed archives byte-for-byte in their structured values
and reproduced all 1,000 observed G2 decisions. Every counterfactual keeps
the retained versions, reference identity and five rankers fixed. We reconstructed
the hidden readings from the synthetic generator and independently checked
each pass indicator. The evaluator alone constructs counterfactual observations.
Runtime, discovery and the new query rules have no access to synthetic labels.

Of 143 permissible versions wrongly excluded, corrected readings alone were
sufficient for 52, corrected classifications alone for 52, either for 23, and
both were required for 16. Of 23 unsafe admissions, six were corrected by the
reference readings and 17 by classification. No disagreement remained under
complete information in this generator. Fixing one deficiency can still expose
a different failure in another version.

| Information given to frozen G2 and P4 | Safe / 200 | Unsafe | New unsafe vs A0 | Withheld | False exclusions / admissions, versions | Regret on eligible archives |
|---|---:|---:|---:|---:|---:|---:|
| A0 observed | 123 | 10 | 0 | 67 | 143 / 23 | 1.143 on 133 |
| A1 reference only | 133 | 7 | 0 | 60 | 146 / 18 | 0.887 on 140 |
| A2 other candidates only | 137 | 9 | 2 | 54 | 78 / 32 | 0.414 on 146 |
| A3 all readings | 140 | 7 | 0 | 53 | 72 / 23 | 0.501 on 147 |
| A4 classifications only | 136 | 4 | 1 | 60 | 70 / 13 | 1.782 on 140 |
| A5 both | 155 | 0 | 0 | 45 | 0 / 0 | 0.736 on 155 |

Here safe means independently meeting the simulated absolute and no-regression
rules. It need not mean fully feasible. The exclusion and admission counts
are over retained versions, including versions no selector chose. Regret is
the best eligible retained score less the selected score, conditional on a
choice. The groups change across arms. Do not add these losses together.

| Held-out family, 100 archives each | A0 safe | A1 | A2 | A3 | A4 | A5 | A5 minus A0, paired 95% interval |
|---|---:|---:|---:|---:|---:|---:|---:|
| Thermal | 62 | 66 | 66 | 68 | 70 | 78 | +9 to +23 pp |
| Drag | 61 | 67 | 71 | 72 | 66 | 77 | +9 to +23 pp |

A2 reduced false exclusions relative to A1 by 29 and 39 versions per 100
archives respectively. The paired intervals were −42 to −16 and −52 to −27.
A1 reduced unsafe choices from five to two on thermal and left drag at five.
Reference validation alone has mixed support. The new P4 incident versus
conservative P0 was a missing genuine C3 reference pass on thermal, corrected
by A1.

P1 and P4 disagreed only five times. In all five P4 preserved more previously
observed passes. P1 won three, P4 two. P4 had lower independently verified
coverage in three. Its mean regret exceeded P1 by 0.058 points, with a paired
95% interval of −0.107 to +0.249. There is no established advantage for either
ranking rule. The full report retains all P0–P4 comparisons by family.

## Recovery costs and state validity

All 900 original nonlinear traces, including actions and outcomes, reproduced.
The 300 cases per arm are 100 seeds at three horizons. Incumbent-only
exploration matched forward execution.

| Outcome | Forward | Provisional |
|---|---:|---:|
| Ever / finally feasible | 131 / 110 | 122 / 96 |
| Lost feasibility after a revision | 21 | 26 |
| Withheld / delivered infeasible | 35 / 155 | 4 / 200 |
| Mean productive edits | 5.41 | 3.97 |
| Coverage / objective utility | 25.64 / 18.40 | 29.64 / 16.19 |

Four cases gained feasibility and 18 lost it, a net −4.67 pp with a paired
95% interval of −8.67 to −1.00. Rechecking the first feasible bytes against
the final constraints confirmed invalidation in all 21 and 26 lost cases.
Holding the requirements constant removed all such losses. Revision alone
does not explain why fewer provisional trajectories ever reached feasibility.

Keeping restore costs but removing checkpoint charges raised final feasibility
from 96 to 107. The original error draws depend on elapsed time, so the
comparison also changes those draws. Indexing the draws by productive edit
instead gave 94 charged and 106 free. Without revisions and with edit-indexed
draws, forward reached 142, charged 122 and free 136. Checkpointing competes
with productive edits even when sources are stable.

Partial credit added 4.00 points while objective credit fell 2.21 points.
The net utility change of +1.79 has a paired interval of −1.29 to +4.80.
The utility permits higher means alongside fewer complete designs. Continue
to report feasibility, withheld and delivered-infeasible outcomes separately.

## Verification under the same synthetic budget

The frozen rules ran on two development and two transfer families, 150 seeds
per family, twice per seed. Each row below uses all 300 starting cases in that
family. Each count pair lists peak load first and coupled mismatch second.
Synthetic utility pays 40 times true coverage plus 60 for true hard feasibility.
Withheld outputs receive zero. A protected violation may coexist with a high
utility. The independent safety screen is mandatory.

| Strategy | Safe and feasible | Unsafe | New unsafe vs V0 | Withheld | Mean check cost | Mean repairs |
|---|---:|---:|---:|---:|---:|---:|
| V0 no checks | 159 / 157 | 6 / 14 | 0 / 0 | 32 / 34 | 0 / 0 | 2.84 / 2.87 |
| V1 random | 165 / 171 | 5 / 5 | 1 / 0 | 24 / 29 | 4.46 / 4.49 | 1.49 / 1.50 |
| V2 consequence | 174 / 180 | 6 / 5 | 2 / 1 | 11 / 19 | 4.48 / 4.47 | 1.48 / 1.50 |
| V3 uncertainty | 175 / 171 | 7 / 8 | 3 / 2 | 22 / 25 | 4.48 / 4.48 | 1.48 / 1.50 |
| V4 eligibility or selection change | 193 / 200 | 4 / 4 | 0 / 3 | 11 / 19 | 2.27 / 2.51 | 2.03 / 1.93 |
| V5 estimated value per cost | 194 / 201 | 5 / 3 | 1 / 2 | 12 / 17 | 2.20 / 2.47 | 2.04 / 1.93 |
| V6 exhaustive, extra budget | 251 / 262 | 2 / 0 | 0 / 0 | 10 / 2 | 14.77 / 15.22 | 2.94 / 2.96 |

| Safe feasibility change for V4 | Peak load, 95% interval | Coupled mismatch, 95% interval |
|---|---:|---:|
| Against V0 | +11.33 pp [5.7, 17.3] | +14.33 pp [7.7, 21.3] |
| Against V1 | +9.33 pp [4.3, 14.3] | +9.67 pp [4.3, 15.3] |
| Against V2 | +6.33 pp [1.7, 11.0] | +6.67 pp [1.7, 12.0] |

V4 changed the pre-repair choice in 99 and 125 cases. Independent utility
improved in 77 and 77, worsened in 15 and 19. Against a no-information
continuation losing the exact same time, the final utility differences were
+12.37 and +12.50 points. Against V0 with its full repair allowance they were
+9.93 and +11.52. These are simulated costs. They omit the compute cost of
enumerating choices. The family-level intervals use 2,000 paired resamples
of seeds including all horizons, without a multiple-testing correction.

**Reject V4 for promotion.** All three new violations were on two mismatch
seeds. Both the selected and reference readings were stale on a protected
requirement. A genuine C3 pass was therefore invisible to the gate. No rule
counted stale evidence as a pass. Incomplete knowledge still allowed a regression.

### State representation

At fixed V4, the first query message averaged 4,792 / 4,830 bytes with full
evidence, 5,074 / 5,235 through the existing register, 5,895 / 6,052 with
explicit verification provenance, and 307 / 319 using only unresolved rows,
their source revision and uncertainty. The first four variants exposed the
same pending queries and gave identical outcomes. The fixed service still
used full state for counterfactuals, gating and ranking. This measures query
serialization only. A 56-byte summary combined with a one-check cap fell to
171 / 178 safe feasible outputs. This last comparison confounds brevity and
number of checks. No inference-time result follows from byte length.

### Can one post-repair check fix the problem?

A follow-up kept V4 and tested a single potential reference veto. On the
three known cases a two-unit reserve recovered all three. Only two actually
performed a recheck. The third improved because the repair sequence changed.
Fresh evaluation used 150 new seeds per family at two horizons each.

| Family and treatment | Safe feasible | Unsafe | Withheld | Rechecks | Mean repairs |
|---|---:|---:|---:|---:|---:|
| Geometric mean, V4 | 194 | 7 | 12 | 0 | 1.79 |
| Residual time only | 194 | 7 | 12 | 0 | 1.79 |
| Fixed reserve | 186 | 4 | 14 | 9 | 0.98 |
| Offset, V4 | 209 | 7 | 21 | 0 | 1.92 |
| Residual time only | 209 | 6 | 21 | 2 | 1.92 |
| Fixed reserve | 202 | 2 | 25 | 9 | 1.10 |

The fixed reserve removed eight unsafe instances without new ones but cost
15 net safe feasible outputs. The paired changes were −2.67 pp [−5.33, −0.33]
and −2.33 pp [−4.67, −0.33]. Residual time helped once and left one family
unchanged. Both missed the preregistered criterion. Treat the reserve as a
joint intervention on rechecking and repair allocation.

## Next decision

The first prerequisite for a causal comparison on both tasks is uninterrupted
execution with observable normal completion on both sides. Separate delivery failure
from registration, failed checks and hard feasibility.
The smallest real-task experiment justified so far is a single post-edit
comparison of the submitted register against applicable requirements already
in task-local evidence. Check omissions and independent engineering failures
separately. Do not use grader identities as a checklist. The existing
register-off/on experiment is the correct vehicle if the time reserve allows.
Defer stronger rollback, source compression and further ranking search.
Neither a 3-point official gain nor a 10% inference reduction has been established.
