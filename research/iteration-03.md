# Iteration 03 · Wind diaphragm shear

## Protocol registered before any grade · 2026-12-30 UTC

**Question.** On one real PLE development task, does offering the frozen verification
bundle improve the delivered work and official local score at the same action and
time caps? The comparator can still check its work using general shell operations.
A null result with no adoption gives little information about check effectiveness.

**Freeze.** Lab revision `8c238a26b2ca1cd08282edda09cab36170f641ef`,
official kit `40357c967e22240509792623c54ffd4a61e044d3`. Keep all production
files, prompts, weights, protected tests, prior rows, original inputs, grader and
solver-authored artifacts intact. No new retrieval experiment or promotion.
The development adapter is separate in `~/PLE-Pilot`. Original copies live
under `~/PLE/work/iteration-03/original`. The two runs must agree on all four
source digests, CLI version, task, dataset commit, requested model, reasoning
effort and resource limits. The second run does not receive first-run outputs,
feedback or coaching.

| File | SHA-256 at registration |
|---|---|
| entry/harness.py | `851bb0df2aaf2f618b833ffba8544eebbd3639b6e16cacd66e0a98e93eb33cf8` |
| entry/taskbridge.py | `2f15766091ff1be44d58128d690177c7756c75e06650a46f706533e6b31b12a6` |
| ~/PLE-Pilot/pilot.py | `180cb08dbb247544238b41e9786f154b612f8ed71fe923876107d5d2220d58df` |
| ~/PLE-Pilot/remote.py | `1228a8834d60b25fc4989b11f1c8cefdacbf5bbd92be2120cd74a3f43128733e` |

## Paired comparison

- Run `wind-diaphragm-shear` once per arm in order, base then verify. Use
  separate ephemeral CLI sessions with no saved memories, subagents or web
  search. Same Codex CLI 0.180.0, `gpt-6.3-astra`, medium. Cap each at 40
  adapter operations and 1,800 solver seconds. The kit timeout can shorten this
  cap, so compare the effective limits too. Finish is free. A shell operation
  can batch work. These caps do not equate token consumption.
- The base arm gets the shared remote shell and preview. Verify also receives
  the frozen instructions, check_file, check_limit and finish review. Codex
  controls the conversation and context. This tests the bundle in the URL
  development interface. It does not evaluate entry/serve.py, the weight
  ranking rule, the synthetic retrieval method, or competition eligibility.
- Before each arm check WSL ChatGPT authentication, matching workspace, included
  usage eligibility and available allowance, model and effort, and authenticated
  access to the gated dataset. User confirms workspace credit spending disabled.
  No paid API, extra credits, external model, LLM judge, automatic retry,
  alternate model or submission. Stop on any unconfirmed condition.
  Require checks-only grading in the dev manifest and downloaded task.
- Use official eval/run.py, local WebSocket, one attempt, one trial, no export.
  Keep unique raw folders under `~/ple-pilot-runs`, outside sync. Record the
  exact dataset revision from results.json. Preserve failures. An incomplete or
  unmeasured baseline triggers infrastructure review before proceeding.
  Do not tune between arms.

## Outcomes and disconfirmation

1. Primary contrast is verify minus base official normalized score. Count a
   score only with a completed solver, successful kit process, exactly one
   matching task and measured=true. A measured zero is valid. No imputation.
   A nonpositive difference fails to show a grade gain on this pair.
2. Report uncached input (total less cached), cached input and output tokens,
   solver seconds, kit task seconds, actions by type, underlying remote execs,
   timeout and review counts separately. Missing usage precludes an efficiency
   claim. Keep grade and cost separate. No dollar conversion.
3. Count working, saved, source-bound and file checks by pass, fail and
   unresolved. File integrity does not establish numerical correctness.
   A failed or incomplete check followed by a pass on the same local label
   is a recheck. Count a repair only if the saved change and relevant
   independent evidence support it. A check passing beyond its demonstrated
   scope provides no evidence for the broader claim. Distinguish an erroneous
   pass on a checked requirement from a requirement never checked.
4. After both runs, identify any previously met requirement lost and any newly
   met requirement from the permitted reports and saved artifacts. Locate the
   earliest supported consequential failure in discovery, lost information,
   source applicability, reasoning, artifact construction, verification or
   allocation. Mark unknown if evidence is insufficient. Do not infer loss
   from a missing citation or a repair from a grade change. Choose one next
   intervention and a prediction that could refute it only after this review.
5. One ordered pair provides a task-specific observation. No transfer,
   statistical, inference-savings or policy-adoption claim follows from it.
   Keep task content, credentials, transcripts and personal identifiers out of
   these notes.

## Local checks before the pilot

The Linux CLI installation resolved the missing executable. The lab controls
matched iteration 02. All 29 offline tests passed. The four protected suites
reproduced 38 rows and the previous matrix and ablation reproduced 48 and 192
rows exactly. These are synthetic regressions. No case was counted as fresh.

The unmodified and updated adapter simulations passed. The development adapter
now preserves the remote timeout indication used by the serving loop and logs
only check type, action index, within-run target number and outcome for checks.
It records effective solver limits and the evaluator process exit code. The
official parser accepted both command lines up to the intercepted dataset
resolution call with no judge endpoint or key. Harbor and local Docker passed
the kit checks. These preflight observations carry no benchmark score.
