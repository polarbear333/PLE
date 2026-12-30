# Experiment log

## C00 • Offline export controls

**Observation.** Run `python3 tools/controls.py`. The constructed fixture has two valid exports and four invalid ones. Basic parsing plus a stale internal value accepts both valid cases, rejects malformed JSON and accepts the other three bad exports. Checking the actual field against an independent 25% toy threshold rejects all four invalid cases and preserves both valid cases.

**Decision.** Test a generic read-back tool on a second schema. The demonstration provides an exact field and threshold by construction. It leaves extraction of the correct field, proof of source applicability and the effect on PLE untested. The current runtime offers general file inspection and limit checks separately. The model is responsible for connecting those checks to the right evidence.

## Template for the next round

- ID, timestamp, hypothesis, reserved cases and rejection criterion
- Code and kit revisions, actual model and judge, fixed limits and cost proxy
- Observed behavior and competing predictions
- Paired deltas, improved / regressed / unchanged, missing outcomes and repetition count
- Choice, explanation, unresolved confounder and next test

## 2026-12-29 • v00-baseline and v01-read

**Runtime observation.** With a fixed working number, file integrity missed
3/4 invalid exports in the six original controls. Both valid exports passed.
The toy read-back rejected all four bad exports. The untouched Windows suite
passed 12/13. An assertion searched for a raw path in JSON with escaped
backslashes. Checking the decoded array exactly gave 13/13 on unchanged
serving code. See the original and portable transcripts in
`work/offline/v00-baseline/`. The two pilot previews issued no model calls.

**Development decision.** Keep the portability fix. The original numeric
checker cannot tell whether the caller reused a stale value. Test a saved
comparison through the same task execution interface and invalidate it on edits.
The registered cases and alternatives are in [offline-plan.md](offline-plan.md).

**Runtime observation.** In v01-read (4363245), the scripted policy called the
original inspector and then used either a working number or a saved field.
The saved path corrected 9/12 export decisions, retained 3/12 and lost none.
Two repairs were numeric failures and seven were explicit blocks on unverifiable
fields. Removing the saved argument reproduced the original 12 decisions.
Both edits required a new comparison, including one harmless unit conversion.
Only the adverse edit changed the final verdict. Applying the first supplied
limit to the correct field still missed 6/8 source cases. See the individual
rows in `work/offline/v01-read/report.json`. Its source column repeats the
first-limit control on both sides because this run predates source matching.

**Development decision.** Preserve the numeric and edit replays. The next
intervention should match independently specified scope and revision before
assessing a limit. Compare against the same first-source order and require an
explicit unresolved response on missing or contradictory evidence. The first
source is a scripted stress test, not an observed model preference.

## 2026-12-29 • v02-bind

**Runtime observation.** With the same saved value and evidence sets, explicit
matching fixed six decisions and retained two (6679f25). Three became correct
numeric verdicts and three became unresolved instead of confident guesses.
Removing the binding reproduced every first-source decision. The export and
edit outcomes were unchanged.

**Development decision.** Keep the matching rule for further checks. Try
compressing the verification instructions and sharing the stale-state transition
between file and field checks. Reject the simplification if any exact case verdict,
review trigger or earlier protected test regresses. Measure serialized instruction
length as a character count only. Challenge the remaining assumption separately
by naming R1 instead of the governing R2 in the caller's target. Expect a false
pass even with matching. Never treat this deliberately wrong target as correct.

## 2026-12-29 • v03-compact

**Runtime observation.** All 22 verdicts and edit review prompts were unchanged
after reducing the verify instructions from 1,043 to 575 characters. The
expanded suite passed 20/21. A mixed request containing both an explicit
limit and a binding registered a permanent requirement for that key before
rejecting the request. A subsequent corrected saved comparison was blocked.

**Development decision.** Reject this intermediate build. Validate the argument
combination before registering a binding. Preserve the requirement for a real
conflict, where retrying with a handpicked threshold must not erase the issue.
Replay the suite, compare each earlier result and test removing invalidation
alone before opening the reserved layout.

## 2026-12-29 • v04-recovery and v05-reserved

**Runtime observation.** The corrected build b6e34e3 passed 21/21 tests.
All 22 earlier comparisons retained their verdicts and review triggers.
Disabling invalidation alone lost the adverse edit. With a false target
revision, the same constraints produced an incorrect pass. With the governing
target, the result was a failure as required. In a second layout frozen before
evaluation, the saved path repaired four decisions and kept both valid cases.
The six outcomes matched the independent labels. There were no losses among
previously correct comparisons. This small constructed set supplies no
population error rate.

**Development decision.** Keep the new verification capability locally.
Its scope is a specific field and a caller-supplied constraint. The caller
still needs to identify the right file, field, scope and revision. Treat the
incorrect target as an open failure. The shorter instructions saved 468
characters from v02, but the final tool schemas plus instructions were 845
characters larger than the original. This does not establish token savings.

## 2026-12-29 • p01-dev and p02-reserved

**Runtime observation.** On five scripted scenarios, changing the exponent
on lookup cost from 1 to 0.5 lowered total residual loss from 13 to 1, with
two improvements and three ties. On four reserved scenarios, loss fell from
13 to 10 with one improvement, one regression and two ties. The challenger
spent 9 cost units versus 7 for the original. One expensive lookup uncovered
a costly problem. In another case, it consumed the budget while two cheaper
repairs went undiscovered. Losses, costs and probabilities are synthetic.

**Development decision.** Reject the exponent change under the protection
rule. Keep the production ranking unchanged. Preserve the adverse comparison
as a regression test. Future tests need new reserved cases now that these
examples are known. Promoting the highest aggregate score would have lost
an established capability.

## 2026-12-29 • q01-final

**Runtime observation.** At 38d666d all 25 offline tests passed. The six
original control outputs were byte-identical to v00. Both command previews
completed without running the kit. No model calls, no judge and no PLE score.
External model spend was $0.

**Development decision.** Stop tuning. Next, distinguish selecting the wrong
source from losing the governing evidence during context compaction. Change
one condition at a time on fresh synthetic cases. The transferable rule is to
check whether decisive evidence reached the choice before changing its weight.
It applies when a separate source establishes what evidence was necessary.
See [the iteration report](iteration-01.md) for exact comparisons and replay.

## 2026-12-29 • repeat-20261229-152503

**Runtime observation.** At ad1dd98 the documented commands reproduced all
38 raw rows across the binding, layout, development ranking and reserved
ranking runs, including the known false pass. Aggregate results matched after
excluding the new run label. Every source digest in the four original reports
matched its counterpart.

**Development decision.** Preserve the frozen comparisons. Exact replay
confirms reproducibility on this machine and adds no independent samples.

## 2026-12-29 • i02-prior and i02-matrix (synthetic)

**Runtime observation.** All 38 earlier records reproduced in the PLE WSL
distribution. The new [design and source keys](evidence-plan.md) were frozen
in 0c40f78. At dbbf42a, a second review of the same compact state retrieved
none of the 12 omitted records. When the caller supplied the revision, all
12 visible cases had a supported answer and all 12 omitted cases were unresolved.
With the scripted selector and full coverage, only eight answers were supported.
Three passes used the wrong source. Outside the window there were seven such
passes, including four false passes on known failures and one approval of a
conflict. The selector was a script, not an observed PLE agent.

**Development decision.** Test recall and applicability separately. On the
same 48 cells, replace one ordinary review with one scope lookup over the
task-local records. The simulator may read at most 64 retained facts and
return at most 16, without knowing the gold revision, answer or source ID.
Separately change the caller to ignore revisions effective after month 6.
Compare neither, each and both. Expect scoped recall alone to restore coverage
but leave future-revision errors, and date filtering alone to miss hidden
records. Require zero lost supported decisions and no new unsafe passes per
case. Keep these as research adapters. The runtime does not currently expose
a scoped memory lookup. Existing policy, cost exponent and verifier stay fixed.

## 2026-12-29 • i02-ablate (synthetic)

**Runtime observation.** At 7ca331a, targeted recall recovered every omitted
source and repaired 20 of 28 unsupported decisions across the four cells.
The newest-revision rule still chose four future requirements when both
sources were available. Filtering by effective date alone repaired four
supported-answer deficits but lost one accidental verdict match outside
the window. Combining both changes repaired all 28 and lost no supported
answers. The combined condition used eight more nested reads than control
at exactly the same evidence lookup budget. All 12 cases were reused for
these diagnostic comparisons. No independent transfer result is implied.

**Development decision.** Prioritize bounded recall first. When coverage is
already complete, test whether the selected record is applicable as of the
decision date. A useful general rule is to measure coverage, selection and
verdict separately before adjusting weights. It depends on an independent
authority key for the audit. Keep the serving code unchanged until the
approach survives fresh, less structured cases. See [iteration 2](iteration-02.md).

## 2026-12-29 to 30 UTC • i02-repeat, i02-ablate-repeat and i02-final

**Runtime observation.** At e7b2bfc, all 48 matrix and 192 follow-up rows
repeated exactly. Both the initial and final Linux replays matched the 38
earlier rows by digest. All 29 offline tests passed. Two profile previews
and two official schema validations succeeded. The pinned kit built the
two isolated local images, and both imported the expected profiles without
networking. The kit and the submitted sources were unchanged.

**Development decision.** Preserve the new tests and private WSL worktree.
There are no PLE scores or paid calls. Before a matched base vs verify pilot,
confirm a model budget and authorized dataset and endpoint access. That pilot
would test verification, not the simulated retrieval intervention.

## 2026-12-30 UTC • i03-preflight and wind pilot registration

**Observation.** Recovered the missing Linux executable with Codex CLI 0.180.0.
WSL initially lacked both sign-ins. ChatGPT authentication, account match,
ordinary included usage and the requested model at medium effort were then
confirmed. Hugging Face initially denied the gated resource. Access and the
official kit download subsequently succeeded. The downloaded task at dataset
revision `a10b6d1b56534e2b029615b9df903e13d0a20ad7` declares checks-only
grading. There is no configured judge. The user confirmed additional spending
is disabled in the intended workspace.

**Decision.** Use the [registered development protocol](iteration-03.md)
at 9479cdf. The simulator and CLI preflight are infrastructure checks only.
The earlier 38 + 48 + 192 rows reproduced exactly and the original 29 tests
passed. Keep the serving policy, heuristic weights, original kit and historical
cases fixed. Record the independent WSL pilot separately.

## 2026-12-30 UTC • i03-wind-base and i03-wind-verify

**Observation.** Both official local development runs completed on the same
revision with confirmed included Codex access and checks-only grading. Base
scored 0.257143 and verify 0.234921. Verify used 19.4% fewer uncached input
tokens, 30.5% fewer cached tokens and 22.0% fewer output tokens. Operations
rose from 33 to 39. All 17 verifier calls passed after the last edit. Eleven
read summary JSON outside the submitted ZIP. Neither package met all hard
requirements in any scenario. Verify gained 16 family–scenario credits and
lost 30. Of its 14 net losses, 13 were classified as unregistered and one as
failed. Both saved archives matched the files passed to grading.

**Diagnosis.** A requirement available in both sessions informed both designs.
Its owner clause was absent from the verification register and the family
lost credit in all seven scenarios. The first demonstrable gap is evidence
transfer into the saved register. The trace cannot establish forgetting.
A self-audit change preceded formal checks. No verifier-driven repair was
confirmed.

**Decision.** Keep production and weights frozen. Test saved register coverage
against the applied sources within the same budget. Require improved score
and registration, no increase in wrong rows and no lost protected hard checks.
This single URL-mode pair cannot establish transfer or a causal efficiency
gain. See the [measured results](iteration-03-results.md) and
[preregistration](iteration-03.md).

## 2026-12-30 · Iteration 04

**Runtime observation.** The pinned WSL kit built the frozen serving entry.
Windows Qwen4 answered direct ordinary and streamed tool requests. The Docker
smoke test then encountered the local model server's system RAM guard. A
temporary single-slot profile with a 5 GiB resident expert budget and a
131,072-token window restored replies. The smoke and MCP checks passed.
The artifact stage warned that no export existed yet. The kit identified
the local model as development only. These checks produce no task score.

**Development decision.** Keep the memory guard enabled and run one trial at
a time. Treat the first smoke timing as contaminated by infrastructure retries.
Leave both production settings and ranking weights unchanged while testing the
register option separately. See the [protocol](iteration-04.md).

**Replay observation.** The new reader opened the actual workbook member in
both archived development ZIPs. The first register contained 145 data rows
and the second 150. A source-derived document and clause lookup found the
previously observed owner requirement in base only. Both registers lacked a
separate revision column. This replay did not rerun either official grader.

**Development decision.** Distinguish locating a clause from matching its
fields. A partial mapping can now detect absence. It cannot prove complete
coverage. Test source selection and physical adequacy independently. No
observed gain in official score is attributed to the candidate at this point.

**Visibility observation.** On a generated workbook with 15 partial rows and
one late omission, the original first page contained only partial matches.
The revised first page identifies the omission and all 16 issues are
retrievable. Replacing the missing row with a partial row resolved its absence
but left its value unverified. Removing it again registered one regression.
A second control found that an independent formula in another row prevented
reading a valid literal. Exact address selection recovered it. Cached
formulas and possible spill ranges still fail the literal check.

**Development decision.** Retain both fixes behind the opt-in flag for testing.
The private candidate snapshot `d3393835ceb477c3513d5a16db76b4f1e3985421`
passed 60 test methods, the six controls and the four prior replay digests
(23 recovery cases, six reserved, five ranking development, four ranking
reserved). The kit validated local off/on snapshots differing only in
`submission.yaml` and a separate sponsored-model preview. None of these
three previews generated a task score.
