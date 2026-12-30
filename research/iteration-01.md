# First offline PLE iteration • 29 December 2026

**Keep saved field checks. Keep the existing lookup weights.** Checking the
actual field fixed the stale export in controlled replays. An explicit revision
and scope helped when the caller knew which requirement governed. An incorrect
target still caused a false pass. This is the best lead for the next experiment.

These are synthetic comparisons. No model, judge or official grader ran.
Provider cost was $0. The original implementation and its tests are preserved in
a private local Git history. See the [registered design](offline-plan.md),
[trial log](log.md) and [candidate ideas](ideas.md).

## What changed

The shared Python policy in [entry/harness.py](../entry/harness.py) extends
`check_limit` in verify, joint and adaptive modes. The base and memory modes
have no new tools. The existing serving loop already routes these calls through
the task interface. No new serving module, protocol message or runner allowlist
entry was needed.

For example, the following call compares a dimension taken from a saved file
with a limit supplied independently. The path and field names are illustrative.

```json
{
  "key": "clearance",
  "saved": {
    "path": "design.json",
    "pointer": "/items/0/clearance",
    "unit_pointer": "/items/0/unit"
  },
  "op": ">=",
  "limit": 1,
  "limit_unit": "m"
}
```

If units are specified outside the file, omit `unit_pointer` and pass `unit`.
For competing requirements replace the three limit fields with a `binding`
object. It takes the independently established scope and revision plus up to
12 candidate constraints, each with scope, revision, operator and both limit
fields. A single distinct matching requirement must remain after unit conversion.
Ambiguity, unreadable data and unsupported units leave the check unresolved.

A shell, write, edit or MCP operation marks previous successful saved checks
stale. A fresh parse cannot reinstate them. The policy retains unresolved keys
for review and, in memory modes, for its compact summary. An extra saved check
costs a task command. Conservative invalidation can require an unnecessary
read after an unrelated operation. The existing two-review limit still applies.

## Paired evidence

| Synthetic comparison | Original correct | Candidate correct | Repaired | Lost |
|---|---:|---:|---:|---:|
| Working number vs saved field, original six cases | 3/6 | 6/6 | 3 | 0 |
| Same comparison, expanded set including those six | 3/12 | 12/12 | 9 | 0 |
| After an edit, reparse alone vs invalidate and reread | 1/2 | 2/2 | 1 | 0 |
| First supplied requirement vs exact scope and revision | 2/8 | 8/8 | 6 | 0 |
| Second file layout, frozen before evaluation | 2/6 | 6/6 | 4 | 0 |

The rows overlap and use different controls. Do not sum them. For the 12
exports the candidate retained two valid passes and one blocked malformed file.
It rejected two out-of-limit values and blocked seven additional invalid fields
as unresolved. A block does not mean the agent repaired the file. For the
source comparison, the first supplied requirement is a deliberately weak
scripted choice. It says nothing about how often a model picks the first source.

Removing the saved argument restored the original export decisions. Removing
source matching restored the first-source decisions. Removing invalidation
alone left an earlier pass in place after an adverse edit. The intermediate
build failed one recovery test when malformed arguments changed future state.
The corrected build passed all protected tests.

**Counterexample.** A saved value of 25% meets the old minimum of 25% and
violates the current minimum of 26%. With both revisions available, naming the
old revision as authoritative still produced a pass. The checker tests label
consistency. It has no independent way to discover authority. The [PLE paper,
section 3.2](https://arxiv.org/html/2610.30537v2#S3.SS2) describes the challenge
of obsolete revisions and unrelated documents.

## What heuristic learning contributed

The [Atari experiment prompt](https://github.com/Trinkle23897/learning-beyond-gradients/blob/main/atari/atari57/atari57_prompt_template.txt)
motivated a simplification trial after a repair. The [ImageNet seed](https://github.com/Trinkle23897/beating-neural-nets/blob/main/prompts/imagenet/6.3/seed.md)
and [exploration skill](https://github.com/Trinkle23897/beating-neural-nets/blob/main/prompts/imagenet/6.3/revised/explore-policy/SKILL.md)
suggest separating missing observations from ranking mistakes. We applied those
ideas as development procedures. The [published fitted weights](https://trinkle23897.github.io/beating-neural-nets/)
belong to other domains. Our experiment varied one explicit cost exponent on
synthetic lookups. No benchmark data was used for fitting.

**Compression.** We merged stale-state handling, omitted empty saved issues
from summaries and shortened the verification instructions. Across the 22
development comparisons the verdicts and edit triggers stayed the same.
These counts cover `Policy("verify").instructions()` and compact JSON for
`Policy("verify").tools(serve.tool)`. They exclude common server prompts.

| Revision | Instruction characters | Tool schema characters | Total |
|---|---:|---:|---:|
| Supplied 12816b1 | 413 | 763 | 1,176 |
| Before compression 6679f25 | 1,043 | 1,446 | 2,489 |
| Retained b6e34e3 | 575 | 1,446 | 2,021 |

The final policy costs 845 extra characters over the baseline. Scripted
calls bypass model interpretation, so the shorter instructions still need a
model comparison before claiming any effect on tool choice or input tokens.

**Weight selection.** Only optional probes compete. Each rule greedily takes
affordable probes in order under the same per-case cap. The score for each
candidate is `min(p, 1-p) × impact / cost^w`. Score the selected set by summing
the independently assigned missed losses of skipped probes. Lower is better.
These hand-authored outcomes are sensitivity tests, not calibrated estimates.

| Development rule | Residual loss | Cost used | Lookups | Better / worse / tied vs current |
|---|---:|---:|---:|---:|
| Current, w = 1 | 13 | 11 | 9 | 0 / 0 / 5 |
| Ignore cost, w = 0 | 8 | 12 | 6 | 2 / 1 / 2 |
| Square root cost, w = 0.5 | 1 | 12 | 7 | 2 / 0 / 3 |
| Squared cost, w = 2 | 13 | 11 | 9 | 0 / 0 / 5 |
| Cheapest first | 13 | 11 | 9 | 0 / 0 / 5 |
| Highest entropy first | 19 | 11 | 9 | 0 / 1 / 4 |

The frozen square root rule reduced reserved loss from 13 to 10. It improved
one case, lost another and tied twice. It spent 9 units for four lookups,
compared with 7 for six. The gain came from examining a costly drawing.
The regression came from examining an irrelevant annex instead of two cheaper
checks. **Reject the challenger.** The automatic selection rule excludes any
candidate with a per-case regression and retains the incumbent on a tie.

## Limits and next experiment

The saved check supports bounded UTF-8 JSON up to 1 MiB, scalar numbers,
explicit nonempty JSON pointers and the existing units. It cannot establish
completeness or certify an engineering design. The model must request the
check, choose the correct locator and supply the independent limit. Review is
advisory. No external service or persistent cross-task memory was added.

**Next, vary evidence availability and target selection independently.**
Use fresh synthetic equipment records. Place the governing record inside or
outside the 16 facts shown by the compact summary. Cross that with a supplied
target or a target chosen from the visible evidence. Hold the file, competing
limits and lookup budget fixed. Log source coverage, false passes, unresolved
cases and calls. If restoring a missing record fixes the error, improve recall.
If the full evidence still yields a wrong target, test source selection.
Reserve new cases before running this comparison.

## Reproduce locally

The workspace arrived without a Git repository. The private repository is
`work/offline-history.git` with the project root as its work tree. Baseline
`12816b13a5c0bd23daa629a816a7c1e652629bda` contains the unmodified source.
The runner verifies the extracted baseline file against its SHA-256 digest.
The final experimental revision is `b6e34e36cbcc4696e9ab03e941c65a828944ab8c`.
Follow-up tests in `38d666d` protect the retired reserved examples.

Windows PowerShell, from the project root, using the prepared Python 3.12.10
environment. The project-local python3 launcher lets the original scripts run
subprocesses unchanged. Replace the label prefix for each repeat.

```powershell
$env:PATH = "$(Resolve-Path .venv/Scripts);$env:PATH"
$env:PYTHONUTF8 = '1'
$prefix = 'repeat-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
python3 tools/controls.py
.venv/Scripts/python.exe -m unittest discover -s tests -v
python3 tools/offline.py "$prefix-binding" binding
python3 tools/offline.py "$prefix-layout" reserved
python3 tools/probes.py "$prefix-dev"
python3 tools/probes.py "$prefix-test" --frozen "$prefix-dev"
git --git-dir=work/offline-history.git --work-tree=. log --oneline
```

Raw reports are in `work/offline/<label>/report.json` for v01-read, v02-bind,
v03-compact, v04-recovery, v05-reserved, p01-dev and p02-reserved. The v00-baseline
directory holds the baseline archive, dependency versions, previews and initial
test transcripts. The q01-final directory holds final controls, tests and
previews. The second layout and reserved ranking scenarios are now regression
examples and must not be reused as unseen evidence.

The original WSL 2 distribution could not mount its missing disk. Docker,
uv and Harbor were not found on PATH. The official kit was absent. Drive C
had about 413 GiB free. The offline work used Windows and the local virtual
environment. The [pinned kit](https://github.com/google-research/ple/blob/40357c967e22240509792623c54ffd4a61e044d3/kit/README.md)
checks model connectivity. These first paired commands only print previews.

```text
python3 tools/run.py astra-base --model astra --policy base
python3 tools/run.py astra-verify --model astra --policy verify
```

Those previews compare the full verify profile with base. To isolate the
saved checker in future funded experiments, also compare the original and
new verify snapshots under matched conditions. No official grading, model
connectivity, credentials, eligibility or submission readiness was verified.
