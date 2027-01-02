# Wind diagnosis · where the additional misses occurred

**Interim decision, December 31.** Prioritize the source-to-register step in
the next matched analysis. Of 132 scenario observations credited in both
historical runs, Qwen4 retained 79, left 35 unregistered and failed 18.
An offline check surfaced 13 unverified citation leads from the same run's
early tool results. None established a governing revision. Keep the new
index out of the active pilot.

[Prespecified comparisons](iteration-06-wind.md) · [Iteration 06 results](iteration-06-results.md)

## What changed across the three measured runs

The standard kit records have the same dataset revision, task checksum,
scenario identities, implied count of 36 observations per scenario, and
disjoint miss lists. All three delivered packages were captured and parsed.
Credit is inferred from absence in both miss lists. These are dependent
observations on one task. The earlier adapter runs used a different model,
time budget and interface. This comparison localizes losses and cannot
measure the effect of changing models or enabling verification.

| Result on the two earlier runs | Qwen4 credit | Qwen4 failed | Qwen4 unregistered | Total |
|---|---:|---:|---:|---:|
| Both credited | 79 | 18 | 35 | 132 |
| One credited | 9 | 2 | 35 | 46 |
| Neither credited | 3 | 35 | 36 | 74 |
| All | 91 | 55 | 106 | 252 |

Three requirement identities failed in all seven scenarios of all three runs.
Four others were always unregistered. A classification can move either way.
Eight observations failed in both earlier runs and were unregistered in
Qwen4. Seven were unregistered in both earlier runs and failed in Qwen4.
Restoring a citation can expose an existing engineering defect.

## How far along the failure can be traced

| Captured register | Body rows | Distinct document–clause pairs | Documents | Repeated keys | Judged rows |
|---|---:|---:|---:|---:|---:|
| Qwen4 baseline | 60 | 58 | 12 | 2 | 33 |
| Earlier adapter baseline | 145 | 130 | 19 | 10 | 47 |
| Earlier adapter verify | 150 | 114 | 17 | 22 | 43 |

The three registers contain nonempty cells in all six columns, no formula
keys and no dedicated revision column. Nonempty unit text does not establish
a compatible unit. Multiple rows per key can be appropriate for different
scopes. Kit register counts and physical worksheet row counts are distinct.

All 58 Qwen4 keys occur in both earlier packages after case folding. The
earlier intersection contains another 56 pairs. Only 45 have specific enough
clause labels for the early text comparison. Of these, 40 had a document
and clause token somewhere in one early response. But the same rule matched
279 of 431 mismatched pairs assembled from these documents and clause tokens.
Same-line matches were 2 of 45 and 11 of 431. On Qwen4's own 53 testable
registered keys, same-response matches reached 50 and same-line matches
reached zero. These tests cannot establish which citations the agent knew.

**A stronger trace.** Without a register or any scoring data as input, an
index read the observed responses preceding the first explicit file write.
It recovered 25 distinct dotted clause leads between repeated document codes
within a single response. The first source block starts at step 6. Twelve
leads matched the saved register. Of 13 absent pairs, 11 occurred in both
earlier packages and two in neither. These 13 came from four document
blocks. No absent lead established a governing revision or applicability.

The earliest visible opportunity to retain some evidence precedes the
first recorded execution error at step 16. The first conclusive evidence
of the omission is the final workbook. The replay does not establish whether
compaction discarded anything, whether an omission was deliberate, or how
many leads map to an actual scoring loss. No historical key or grade enters
the candidate. The exploratory 870-byte locator table refers into 110,707
bytes of observed text. It cannot replace that evidence.

## Can the current register check expose this?

The existing check compares only the clauses a model explicitly records.
It cannot by itself detect an omitted clause that never reached those records.
The experimental module keeps at most 128 identifiers and locations in
task-local memory. It stops collecting on the first explicit write or edit,
and attaches hints to the first page of a successful saved-register check.
A shell operation can also write files, so the cutoff is an approximation.
Hints never populate verified records, determine applicability, override
failures, affect ranking weights or certify compliance.

| Offline replay on the captured Qwen4 ZIP | Indexed | Absent | Shown | Added UTF-8 bytes | Workbook reads |
|---|---:|---:|---:|---:|---:|
| Off | 0 | 0 | 0 | 0 | 1 |
| Preceding header | 36 | 21 | 18 | 1,021 | 1 |
| Repeated document code | 25 | 13 | 13 | 817 | 1 |

The replay used a supplied locator from the saved package and the existing
literal reader. It did not invoke a model or rerun any recorded command.
The observed baseline did not have this feature. An actual benefit still
depends on the model recording a requirement, selecting the right sheet
and calling the tool. No grade was recomputed. Extra bytes are per check,
with no estimate of token cost, model time or decision quality.

## Negative controls and transfer limits

Each generated layout has 120 paired synthetic cases. Association precision
counts identifiers attached to a real generated clause, regardless of its
applicability. Relevant recall requires a missing applicable clause to appear
in the bounded returned hints. The final column gives paired 95% intervals
for repeated minus preceding recall, resampling whole cases 2,000 times.

| Layout | Precision, preceding / repeated | Relevant recall, preceding / repeated | Recall difference, pp |
|---|---:|---:|---:|
| Bracketed | 100% / 100% | 98.9% / 98.9% | 0 [0, 0] |
| Single header | 100% / undefined | 100% / 0% | −100 [−100, −100] |
| Split across responses | 100% / undefined | 33.4% / 0% | −33.4 [−35.4, −31.3] |
| Revision conflicts | 100% / 100% | 99.4% / 99.4% | 0 [0, 0] |
| Mixed tables and documents | 64.9% / 61.9% | 82.7% / 65.9% | −16.9 [−20.6, −13.3] |

In the conflict layout, 1,279 of 1,622 displayed leads were distractions
under either rule. Conflicting revisions were visible, but the tool could
not resolve them. In mixed text the repeated-header variant surfaced 480
false associations among 1,261 hints. A leading decimal can be a quantity.
Repeated boundaries reduce hint volume but do not reliably identify clauses.
Independent adjudication of applicability remains necessary. Neither arm is
ready for promotion.

## Reproduction

The historical records remain private and read-only. From the candidate
lab use the development environment and fresh output paths. Supply the
existing kit run roots in target, earlier baseline, earlier verify order.

```bash
.venv/bin/python -m tools.wind_audit wind-diaphragm-shear "$TARGET" "$OLD_BASE" "$OLD_VERIFY" --out "$NEW_JSON"
.venv/bin/python -m tools.source_replay lock "$NEW_STUDY"
.venv/bin/python -m tools.source_replay screen "$NEW_STUDY"
.venv/bin/python -m tools.source_replay replay "$NEW_STUDY" --run "$TARGET" --task wind-diaphragm-shear
.venv/bin/python -m tools.index_contrasts "$NEW_STUDY"
```

The initial kit replay used the wrong success envelope. An offline-only
translation fixed it. The synthetic screen reproduced byte for byte after
that change. Normalizing case in the overlap helper also left all reported
counts unchanged. The frozen acquisition and recovery studies remain in
the prior lab. The candidate was built separately.

The local runner accepts `--source-index off`, `preceding` or `paired`
only with Qwen4, verify, register and original feedback on a development run.
Leaving out the switch omits the module. The three prepared snapshots differ
only in submission configuration. No new serving experiment has run on this
candidate. Keep the existing pilot and export reserve.
