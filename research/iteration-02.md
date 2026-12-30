# Second offline iteration • evidence selection and recall

**Improve retrieval first, then check applicability before choosing a source.**
A second review of the same 16 facts never recovered the governing fact in slot
17. A caller that preferred the highest revision also chose four future
revisions even with all necessary evidence in view. The two defects need
different fixes.

This is a synthetic experiment with a scripted caller. The serving code,
verifier and weighting are unchanged. No model, benchmark data, judge, paid
call or official evaluation was used. Provider cost was $0.

## Matched 2×2 result

The [plan](evidence-plan.md) and [12 independent answers](evidence-cases.json)
were committed at 0c40f78 before measurement. The fresh cases cover five
passes, five failures and two unresolved conflicts. Each case appears in
every cell. Counts are out of 12, not 48 independent tasks.

| Governing fact | Target | Covered after review | Correct verdict | Supported answer | Wrong-source passes | False passes on failures | Unresolved |
|---|---|---:|---:|---:|---:|---:|---:|
| Inside | Supplied | 12 | 12 | 12 | 0 | 0 | 2 |
| Inside | Select | 12 | 9 | 8 | 3 | 2 | 2 |
| Outside | Supplied | 0 | 2 | 0 | 0 | 0 | 12 |
| Outside | Select | 0 | 3 | 0 | 7 | 4 | 0 |

A **supported answer** requires the governing source to be present and
selected and the verdict to be correct. A correct unresolved verdict counts
when the selected source contains conflicting limits. A missing document
alone is not evidence of that conflict.

- **Availability.** Moving the governing fact outside reduced coverage by 12
  in both columns. The supplied arm still knew the revision, but could not
  establish a limit. Ten of its 12 abstentions were unnecessary against full
  evidence. The other two matched the verdict for the wrong reason.
- **Selection.** With the source visible, choosing the latest revision lost
  four supported answers, including three passes on the wrong source. Two
  should have failed and one was a coincidental pass. The fourth was a false
  failure.
- **Interaction.** With evidence omitted, choosing from the remaining facts
  replaced abstentions with seven wrong-source passes. Four should have
  failed, one should have been unresolved and two happened to pass correctly.
  The increase in wrong-source passes attributable to selection was seven
  outside versus three inside, a difference of four cases. The effect on
  supported answers was zero outside versus minus four inside because neither
  caller could support an answer once the source was missing.

## Calls and controls

| Cell | Fact writes | Evidence lookups | Verifier calls | Nested file executions |
|---|---:|---:|---:|---:|
| Inside, supplied | 240 | 12 | 12 | 10 |
| Inside, select | 240 | 12 | 12 | 10 |
| Outside, supplied | 240 | 12 | 12 | 0 |
| Outside, select | 240 | 12 | 12 | 12 |

Each trial used a fresh joint policy. Setup stored 20 observed facts. The
only placement change exchanged slots 16 and 17. The experiment checked
identical fact sets and immutable file bytes. The delivered pressure was
48 kPa throughout. The as-of month was 6. The caller was either supplied
the governing revision without its value, or selected the highest numbered
revision in scope. It never saw the answer key.

The compact snapshot was injected once, as in the harness. The one allowed
lookup called review_state. The experiment used the real saved-field and
binding logic with a synthetic, local execution adapter. An unresolved
binding can stop before a nested file read. Setup, lookups and verifier
calls are separate from nested executions. This isolates the fact channel.
A live agent could also use earlier messages, generated notes or original
documents. Their effect remains unknown.

## Source of the repairs

After recording the first matrix, we compared two research-only changes.
A simulated query selected up to 16 records of the requested scope from
task memory for the same one lookup. The other rule excluded future
revisions before choosing the newest eligible one. Neither received the
governing source ID. The existing runtime has no scoped query.

| Intervention | Inside supplied | Inside select | Outside supplied | Outside select | Wrong-source passes across cells |
|---|---:|---:|---:|---:|---:|
| Original | 12 | 8 | 0 | 0 | 10 |
| Scope lookup only | 12 | 8 | 12 | 8 | 6 |
| Effective date only | 12 | 12 | 0 | 0 | 4 |
| Both | 12 | 12 | 12 | 12 | 0 |

The four middle columns count supported answers. Scope lookup repaired
20 previously unsupported answers. Filtering alone repaired four. Together
they repaired 28 and preserved all 20 supported originals, including the
two genuine conflicts in each cell. The combined arm used 48 evidence
lookups and 40 nested executions, compared with 48 and 32 for the control.
Holding lookups fixed did not hold total work fixed.

**Regression to retain.** With filtering alone and the governing record
omitted, one accidentally correct pass turned into an abstention. It had
relied on a future revision. The rule lost a raw verdict match even though
it lost no supported result. The combined intervention preserved all
previously correct verdicts. These are the same designed examples, so the
combined result does not establish transfer. Structured scope labels and
effective dates were supplied in the facts. Free-text extraction, uncertain
authority and a real model choosing to call the tool remain untested.

## Decisions and next test

Keep the production policy unchanged. In a new synthetic set, test whether a
bounded scope query works with aliases, multiple records for one subject,
conflicting releases and incomplete metadata. Keep an exact lookup control
and measure context size, lookup cost and unsupported passes. Do not tune
on the prior reserved examples or call these 12 cases unseen again.

The funded next step is a matched base vs verify pilot on the wind diaphragm
shear and cooling-system life-cycle-cost tasks. Freeze one model, task and kit
revisions, spending cap and any judge. Those profiles compare verification,
not memory retrieval. A retrieval claim needs a separate memory-enabled
comparison. No pilot has run.

## Reproduction and environment

The working lab lives in the PLE WSL 2 distribution at /home/matth/PLE on
ext4. The kit is at ple/ on commit 40357c967e22240509792623c54ffd4a61e044d3.
The original Windows project holds a copy of the research changes and
synthetic reports. Use the Linux checkout for execution.

From PowerShell, enter the lab with `wsl.exe -d PLE --cd /home/matth/PLE`.
Then run these commands inside WSL. Labels are unique. The first command
activates the local Python environment.

```bash
source .venv/bin/activate
prefix="rerun-$(date -u +%Y%m%d-%H%M%S)"
python3 tools/controls.py
.venv/bin/python -m unittest discover -s tests -v
python3 tools/replay_previous.py "$prefix"
python3 tools/evidence.py "$prefix-matrix"
python3 tools/evidence_ablation.py "$prefix-ablate" --control "$prefix-matrix"
```

The original matrix is at work/offline/i02-matrix/report.json (dbbf42a).
The registered follow-up is in the log at 10e64c1. The four-arm report is
at work/offline/i02-ablate/report.json (7ca331a). The repeats i02-repeat
and i02-ablate-repeat (e7b2bfc) add explicit zero totals and record gains
and losses on raw verdicts. The raw rows matched exactly. The 38 earlier
records include a known false pass and are preserved as behavior checks,
not a claim of 38 successes. All 29 tests passed. See work/iteration-02/
for transcripts and setup records.

Installed Python 3.12.16, uv 0.14.0, JupyterLab 4.7.0, Harbor 0.20.0 with
websockets, rootless Docker 29.1.3, Compose 2.40.3 and Buildx 0.30.1.
Both local Astra preview snapshots passed the official schema validator and
built with the official kit. Both images loaded their policy tools under
network isolation. No model connection, smoke task, grading, artifact
validation or competition eligibility check is implied. Docker reported
24 CPUs and 15.18 GiB of RAM. Check memory before the largest full-set
tasks, which the kit sizes at about 16.25 GiB including serving overhead.
The Windows drive also limits physical space for the dynamically growing
virtual disk. Neither model funding nor gated dataset access was verified.
