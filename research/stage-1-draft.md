# Can a verifier catch a requirement the solver never exported?

Private working draft. The final harness commit, competition link, development
artifacts and two-model results remain unverified. Do not publish this draft.

## What went wrong

In a wind design pilot, the agent checked six files and eleven numbers after
its last edit. Every check passed. The delivered design met all hard
requirements in zero of seven scenarios. All eleven numeric checks read a
solver-generated summary outside the submitted archive. This made them
insensitive to omissions from the workbook the evaluator actually read.

That pilot used an external Codex development adapter. The baseline scored
25.71% and the verification run scored 23.49%. Both used the same model
request, operation ceiling, time limit and dataset revision. The verification
run used 5,553 fewer output tokens and 120.1 fewer solver seconds. A single
ordered pair cannot establish an efficiency gain. It does identify a failure
that can be tested without running another model.

We traced an applicable owner requirement into the engineering decisions of
both runs. The lower-scoring archive omitted that owner's clause from its
register while retaining related entries from another source. The standard
reports showed 13 additional unregistered observations overall. They account
for 2.06 points of the 2.22-point gap arithmetically. Restoring a citation
alone might still leave the underlying design wrong.

## How the serving loop works

```mermaid
flowchart LR
    E[Official evaluator] <-->|WebSocket| H[Python serving loop]
    H <-->|One injected model| M[Model endpoint]
    H --> P[Task-local checks and review]
    P -->|Read final files| E
    E --> D[Delivered archive]
    D --> G[Independent grading]
```

The submitted server runs a single conversation. The model receives tools
for task operations, then sees their results. The check tools read back
files through the same evaluator protocol. An edit, shell invocation or MCP
operation makes earlier measurements stale. Unresolved checks can trigger
up to two reviews while time remains. The evaluator grades after the task.
Codex manages experiments between runs and has no place in the serving image.

## Register experiment

The experimental verifier keeps a separate list of clauses identified from
the original sources. It records document, clause, scope, revision, source
location, uncertainty, value and units. After export, it opens the named
member of the submitted ZIP. A version of a file outside that ZIP cannot
repair a missing row in the checked member.

Replaying the two archived packages exposed a flaw in the first proposed
check. Neither register had its own revision column. Requiring a complete
column mapping up front would have hidden the original omission. We now
check for document and clause first, then separately check the fields
that establish applicability. The replay located the owner clause in the
145-row baseline and reported it missing from the 150-row verification
register. Neither replay established full source authority.

Even when the ledger contained the right clause, the report could hide
it. In a controlled test we put a missing clause after 15 rows with
incomplete fields. The first 12 issues mentioned only partial matches.
We now show omissions first and let the agent request the next page.
Adding the clause made the omission disappear but correctly left the
unverified fields open. Removing it again exposed a regression. We also
tested an independent formula elsewhere in the same column. Reading
the exact addresses recovered the valid literal without accepting a
cached formula result.

This check cannot find a clause the agent failed to discover. It also
cannot infer revision precedence from a label or verify the result of a
formula from a cached cell. An independent offline experiment tested spacing,
reaction balance, peak shear and chord forces on a deliberately simple span.
Its assumptions exclude multi-span and irregular designs.

## How we decide what to keep

The primary measurement is the change in the official normalized score on
matched tasks. We average repeats within a task before combining tasks. We
check whether a single pair drives the result and report regressions even
when the mean rises. A change needs evidence of use, a repeatable gain and
no protected regression. The ranking exponent stays fixed at one.

The real serving trial uses the official kit and the local
Qwen4-35B-A3B-Abliterated-NVFP4 pack through Basalt. The two pilots use
programmatic grading. The earlier adapter comparison and synthetic tests
are excluded from serving-loop averages.
