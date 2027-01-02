# Iteration 7 proposal • When does a checked calculation survive delivery?

Proposed from working tree based on `2cd78e632514727228f5ffd86945a5fb3b691e34`.
This is a review and a design for a future comparison. No new PLE trial, promotion
or change to the frozen controls is part of this report.

## Decision

Keep the current serving controls. Measure where valid work disappears before
adding another decision rule. A requirement can be absent from the evidence,
present but misinterpreted, used correctly but omitted from the output, or
preserved in a file that the evaluator never receives. Only the third case
directly tests the proposed reconciliation.

### Intervention and falsifier

Retain the [registered order](iteration-04.md). Before any change to behavior,
qualify observation on synthetic fixtures and establish normal completion in
the base and verify comparison. Keep the interrupted measurements separate.
For the register comparison, hold model, tools outside the tested feature,
dataset, judge, effective limits, hardware, compaction and review budget fixed.
Use verify with the register disabled and enabled, then reverse order. This
estimates the effect of offering the entire register feature. To isolate
feedback itself, a later ablation should record and check in both arms but
only expose discrepancies in one. Charge the check to both arms.

Predict fewer omissions of recorded, applicable clauses at the last edit.
Do not award a pass for textual presence alone. Count conflicts, unrecorded
requirements, newly broken constraints, artifact absence and abstentions.
Reject deployment if only a proxy improves, an adverse transition appears
on a protected check, or serving interruptions prevent attribution. Retain
the [promotion criteria](iteration-05.md), including repeated pairs, removal
of each pair, independent guard evidence and reserved transfer. Test model
transfer as a new within-model contrast when separately authorized.

| Alternative | Case that distinguishes it | Reason to set it aside |
|---|---|---|
| Retrieve the original source | No applicable fact ever appeared | More passages with no increase in confirmed applicable facts |
| Preserve a typed requirement across compaction | Correct fact recorded before a summary, inaccessible afterward | No confirmed loss at the boundary |
| Compare the register with the saved workbook | Earlier confirmed fact omitted during export | More complete rows with lower hard feasibility |
| Recompute one high-contribution operating point independently | Table totals agree but a shared physical assumption is wrong | No independent governing inputs, or agreement at the tested point |
| Revalidate an earlier draft after a model interruption | A known valid version exists before the outage | No prior version, invalidated evidence, expiry or cancellation |

These are separate experiments. Do not combine them in the first pair.

## Evidence contract

Keep exact values, units, uncertainty, source locator, revision, scope, operator,
dependencies and version identity **inside one task**. A summary can refer
back to this record. Recheck the original when authority is disputed. Treat
retrieval hints as unverified. A write invalidates affected judgments, including
failures. An unchanged formula with new inputs still needs a fresh check.

Use anonymous per-task counters and elapsed times in development only. Track
the following events independently. Never retain raw messages, commands,
paths, equations, source values, hidden contents or cross-task identifiers.

| Observation | Evidence and interpretation |
|---|---|
| Before and after compaction | Count exact records still retrievable and facts visible at the next decision separately. Retention cannot establish model use. |
| Check and edit | Link failures, mutations, rechecks and current passes in memory. A repair needs an intervening change and a fresh independent pass on the same obligation. A change of governing revision starts a new comparison. |
| First recoverable candidate | Record elapsed time when a complete, independently checked version becomes available. Record invalidation and final revalidation separately. A successful ZIP read is insufficient. |
| Termination | Record explicit completion claim, protocol status, serving error, capture and external assessment separately. Unknown claims stay unknown. |
| Cost | Reconcile server prompt and decode times once per executed attempt, including retries, against independent request counts. Track task time, tool time and cached input separately. |

The running agent never sees external grades. Join public development outcomes
afterward. For silent failures, use externally assessed, explicitly claimed
completions with complete clean error records as denominator. Count those
failing a predefined hard acceptance test. Report uncertain and excluded counts.
Measure time to detection from a known injected error only. Otherwise report
the interval from first observed failure to verified repair and the unresolved
count. Keep restored versions separate from edits. Never infer first-error time
from a final grade.

Use signed official score deltas and per-task gains, ties and losses. Only
report a binary pass rate with a preregistered acceptance test. For repeated
trials report both any success in k and all k successful. Never infer a budget
curve by cutting the end off a trace with only one graded artifact.

## Reading the local report

From the project root, choose a new filename for every report. Output stays
under the private experiments directory. The first command reads the existing
Iteration 5 and 6 aggregate reports. The second accepts future complete
development pairs through the existing comparison checks.

```sh
python -m tools.eval_review --out review-05-06.html
python -m tools.eval_review --pair control-r1 candidate-r1 --pair control-r2 candidate-r2 --out register-review.html
```

Pass `--root` for a separate local lab. The descriptive review never replaces
the promotion audit. In particular the aggregate reports cannot reconstruct
missing server timings, completion claims or intermediate artifact versions.
