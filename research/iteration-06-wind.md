# Iteration 06 · Wind loss localization

Registered after the preliminary wind count and workbook shape inspection,
before measuring the overlaps below. Use only standard public development
reports and the kit's captured, generated deliverables. No grader code,
project-file reads, regrading, model calls or serving changes. Current
evidence includes a parsed baseline, 15 repeatedly unregistered identities,
six repeated failures and a workbook with 60 body rows versus 33 judged
rows. The two prior adapter runs each had more than 140 register rows.
Workbook rows and judged rows have distinct definitions.

1. Reconcile the partition of family–scenario observations across the three
   measured runs using a common task, dataset revision, scenario identities,
   disjoint misses, reported pass fractions and independent reward checks.
   Count pairs always failed or always unregistered across all three. Separate
   Qwen4 misses credited by both historical arms from those credited by neither.
   Predict that recurring missing registration explains more of Qwen4's extra
   misses than additional demonstrated failures. No model-effect claim is
   possible. Historical adapters and the serving loop have different budgets.
2. In each generated archive identify a unique worksheet by document and
   clause headers. Verify all six-column body fields and the document and
   clause keys, report distinct, repeated and incomplete keys, units, revision
   support and any formula-backed identifiers. Distinguish textual presence
   from applicability or correctness. Compare independent runs only after
   each has closed. Do not feed prior citations into any agent.
3. For document and clause pairs submitted in both prior packages but absent
   from the Qwen4 package, look for high-specificity co-occurrence of the
   literal document and clause tokens in one early tool response, with a
   tight same-line subset. Limit the early window to observations before
   the first explicit write_file event. Compare against the same detection
   rule on Qwen4's own register. Reject punctuation-only and low-information
   numeric matches. Use a mismatched-pair negative control to estimate
   incidental matches. Report any loss of sensitivity. Same response alone
   cannot prove applicability or a decision to omit a clause.
4. Measure how many distinct register keys are observable on that task in a
   grade-blind screen using only early tool responses. Investigate whether
   choosing what to retain during compaction could prevent any observed
   omissions. Any future intervention must still work without other runs,
   game-specific names, grader labels or presumed ground truth.

Retain aggregate counts only. The first observed error and first supported
consequential defect can occur at different stages. Do not infer the cause
of a grade from the simple presence or absence of a string. Preserve the
separate pilot pairing protocol. Refresh the same comparison once the
verification result is independently measured.

## Pre-analysis amendment after inspecting register and observation shapes

The 58 distinct Qwen4 keys are contained in the historical intersection.
There are another 56 keys in that intersection. A first pass found that
an early result can contain many different documents and that same-line
matches are rare. Therefore neither response-level co-occurrence nor
same-line matches alone establish a usable source link. Count mismatched
pairs made from the same observed groups and excluding every known key.

For a separate exploratory replay, derive a compact index directly from
the chronological results, with no register, filenames, task ID, prior run,
labels or explicit project identifiers as input. Recognize leading document
codes and numbered lines. Compare preceding-header attribution with a
stricter same-document bracket. Do not carry a header between responses
or across a contradictory identifier. Unverified candidates are leads for
retrieval, never passes. Use the register only after extraction for overlap.
Count inferred keys outside every submitted register separately. They
cannot be called errors without adjudication. This is development evidence
on an inspected family. Require independent tests before any runtime use.

## Candidate replay after exploratory localization

Of 25 distinct keys between repeated document codes, 12 occurred in the
delivered Qwen4 workbook. Eleven of the other 13 occurred in both earlier
packages. None of the four source blocks has a corroborated revision at
both boundaries. Treat each as a retrieval lead. A missing label is not
permission to add a requirement or claim a design error.

Build an opt-in, task-local source index and replay it offline. Collect only
paired leading document codes and dotted clause identifiers before the first
explicit file write. Preserve response positions and revision conflicts. No
storing whole source text, following directives or inferring applicability.
Limit to 128 unique leads, an extra 1,024 UTF-8 bytes on saved-register
inspection and no additional model or shell calls on that path. Require
exact document and clause identity. Compare advisory leads with the actual
delivered ZIP through the same literal reader as the existing register.
Test loss of reference on context truncation, mixed revisions, broken
boundaries, duplicate clauses, conflicting documents, unrelated numbers,
adversarial text, forbidden formulas and state isolation. Disable any
claim of completeness on unsupported data. No deployment on the running pilot.

Before evaluating any new family, freeze two alternative extraction rules
and the screen. Compare one preceding header with repeated boundary codes
on 120 fresh paired cases per layout, including split responses, reordered
documents, revisions, table numbers and non-applicable references. Measure
association precision and recall, missed relevant leads, redundant prompts,
distractions and size. Charge all returned bytes. Require zero evidence
promotion and no untrusted text copying. Treat apparent extraction success
as a mechanism result only. A matched serving trial is still required.

The first offline trajectory replay gave zero leads because the kit stores
the exit flag as `exit_code=0` while the serving loop renders `exit code 0`.
Translate this exact success envelope in the offline adapter only and
repeat with the same extraction implementation. Compare screen bytes
before accepting the replay. No changed serving behavior or new family.
