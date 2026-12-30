# Iteration 03 results · Wind diaphragm shear

**Keep the serving policy and weights frozen.** Verification scored 23.49%,
2.22 percentage points below the baseline, while using fewer tokens. All 17
provided checks passed. They did not establish that the delivered package
covered the governing requirements.

This is one matched pair on a real PLE development task, scored locally by
the pinned official kit. The [protocol](iteration-03.md) was saved at
`9479cdf8dbd1db76058063e6b0126acd165e6ae0` before grading. The development
adapter gives Codex control of the conversation. No production serving-loop,
synthetic retrieval, heuristic ranking or competition result follows from it.

## Matched observations

Both solvers used ChatGPT-authenticated Codex CLI 0.180.0, gpt-6.3-astra,
medium, in independent ephemeral sessions. Both received 40 operations and
1,800 solver seconds. Dataset commit
`a10b6d1b56534e2b029615b9df903e13d0a20ad7`, kit, CLI, model request, hashes
and effective limits matched. Included usage was available before each arm.
The user confirmed paid overflow was disabled. Verify started after the
included window reset. No paid API, extra credit purchase, alternative
provider, LLM judge, retries or export.

| Measurement | Base | Verify | Verify minus base |
|---|---:|---:|---:|
| Official measured score | 0.257143 | 0.234921 | −0.022222 |
| Complete, kit exit 0 | Yes | Yes | — |
| Hard-feasible scenarios | 0/7 | 0/7 | 0 |
| Uncached input tokens | 87,142 | 70,230 | −16,912 |
| Cached input tokens | 2,059,226 | 1,431,190 | −628,036 |
| Output tokens | 25,233 | 19,680 | −5,553 |
| Solver seconds | 643.2 | 523.1 | −120.1 |
| Official task seconds | 650 | 529 | −121 |
| Approximate elapsed seconds from plan to final kit exit record | 777.6 | 596.4 | −181.2 |
| Adapter operations | 33 | 39 | +6 |
| Shell / preview operations | 31 / 2 | 22 / 0 | −9 / −2 |
| Underlying remote executions | 31 | 39 | +8 |
| File / numeric checks | 0 / 0 | 6 / 11 | +6 / +11 |
| Review prompts / remote timeouts | 0 / 0 | 0 / 0 | 0 / 0 |

The kit and CLI token totals agree exactly. Uncached input is input less
cached input. Elapsed estimates use local file timestamps and include setup.
The base arm incurred the initial container build. Use solver timing when
comparing agent work. The tokens and operations measure different resources.
A shell call can batch many actions. Order, cache conditions, solver variation
and different constructions confound any causal efficiency claim.

## Where the score moved

Both saved ZIPs matched the corresponding graded ZIP byte for byte. Each
contained five nonempty files, passed CRC inspection and parsed successfully.
The official results use the final local scoring rule. With no hard-feasible
scenarios, both scores equal 0.4 times the credited fraction. The subsidiary
client metric called `combined_score` is not the official score.

| Client report | Base | Verify | Change |
|---|---:|---:|---:|
| Credited family–scenario pairs | 162 | 148 | −14 |
| Failed | 41 | 42 | +1 |
| Unregistered | 49 | 62 | +13 |
| Registered families | 28 | 26 | −2 |
| Judged register rows | 47 | 43 | −4 |
| Matched / wrong rows | 44 / 3 | 42 / 1 | −2 / −2 |
| Precision | 93.62% | 97.67% | +4.06 pp |
| Hard-requirement recall | 87.88% | 81.82% | −6.06 pp |

The 36 families in each of seven scenarios share a design. These 252
observations are dependent. Verify gained 16 credits, lost
30, kept 132 and shared 74 misses. It scored lower in every scenario.
Catalogue and PDF registration improved. Footprint, zone assignment, screen
and deck-capacity coverage regressed. Both had persistent model, spacing,
shear, reaction and chord agreement problems. The two miss categories are
disjoint in these reports. The net 13 additional unregistered observations
account for 2.06 points of the 2.22-point gap arithmetically. Adding citations
alone has no guaranteed recovery because an unregistered item can also be
technically deficient.

## Earliest supported failure and attempted repair

**Evidence transfer into the submitted register.** The strongest traceable
early break in the lower-scoring arm is at artifact generation, followed by
a verification coverage gap. Both arms received an owner requirement at
operation 4. Their final designs used the screen condition. The baseline
registered the owner clause. Verify retained related evidence, omitted the
owner clause from its workbook and received no registration credit for that
family in seven scenarios. This isolates an observable omission. It cannot
prove which clause was decisive to the grader, or distinguish forgetting
from a decision that related citations sufficed. The first time the omission
can be established conclusively is in the delivered workbook.

There is corroborating evidence across both arms. Both selected the current
topographic factor and rejected the superseded value. Neither got
registration credit for that family. A correct value in the calculations
does not ensure the register establishes the required provenance.

**Attempted repair before the offered checks.** Verify's own shear agreement
assertion failed at operation 21. At 22 it changed the audit and report,
regenerated outputs and reran the audit without the assertion recurring.
The official shear agreement check still failed across all seven scenarios.
Count this as an audit discrepancy addressed locally, with no demonstrated
engineering repair. The record does not identify the first numerical error
behind the persistent structural discrepancies.

**Tool adoption and incorrect passes.** All 17 calls to the offered tools
came after the final edit. Operations 23–28 inspected the ZIP and its five
individual files. Operations 29–39 read 11 solver-generated summary values
outside the ZIP. All 11 matched the summary previously emitted. None used a
source binding. There were no failed or unresolved tool verdicts, no repeat
attempts and no check-triggered repairs. A pass on the spacing summary
coexisted with a failed spacing requirement in all seven scenarios. Grouping
the saved rows by panel reproduces the summary under the chosen end-offset
convention. That calculation alone cannot settle how the full requirement
applies. A false engineering assurance is possible even with correct scalar
arithmetic. The number of strictly incorrect scalar verdicts is unidentified.
Do not report zero engineering misses from zero unresolved tool calls.

## Next falsifiable contrast

Test a **source-to-register check on the final workbook** against the same
verify bundle. Match the action cap and reserve a fixed number of operations
in both arms. In the challenger use four of the eleven summary checks for
register readback, comparison with the applied source clauses, a bounded
repair opportunity and recheck. Preserve the integrity checks and essential
safety checks in both arms. If four scalar checks cannot safely be displaced,
batch the same comparisons in both arms before the contrast. Keep ranking
weights fixed. Record which applied facts have a matching document, clause,
scope, value and units. Do not supply any grader labels.

Predeclare the matched repeat labels before running. Predict fewer
unregistered outcomes and a higher official score with no increase in wrong
rows and no previously credited hard requirement lost. Reject promotion if
any protected check regresses. If coverage improves without a grade gain,
investigate the unresolved engineering model comparisons independently.
Use fresh tasks for transfer. This wind task is now development evidence.

## Reproduction and preservation

WSL run IDs in `~/ple-pilot-runs/` are
`20261229-165129-base-0a3531` and `20261229-184722-verify-6a8586`.
Run labels use local time. Both grades are dated 30 December 2026 UTC.
Raw kit records and deliverables remain in their original private locations.
The executed `~/PLE-Pilot/PLE-Pilot.ipynb` selects only those two IDs and
recomputes the pair and aggregate outcome tables. To validate metadata,
output hashes and the notebook without inference, from the WSL checkout run

```bash
.venv/bin/python work/iteration-03/audit_pair.py 20261229-165129-base-0a3531 20261229-184722-verify-6a8586
.venv/bin/python work/iteration-03/test_report.py
```

The local audit manifest is `work/iteration-03/pair-audit.json`. The
unchanged 29 tests, matched controls, simulator and notebook guard tests
passed after the pair. The 38 + 48 + 192 historical rows were reproduced
before launch. The pilot made no changes to the official kit, original
artifacts, protected cases, serving policy or weights.
