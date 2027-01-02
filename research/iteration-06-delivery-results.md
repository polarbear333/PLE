# Iteration 06 · A completed session can conceal a model error

**Both verification attempts ended without a submitted package.** Wind
changed from 14.4444% to 0%. Heat changed from 22.8571% to 0% in an
intentionally shortened attempt. The kit rejected both empty exports.
The wind baseline also ended with a model error after making a gradable
file. These observations establish a delivery loss. They cannot show that
adding verification caused it.

[Delivery plan](iteration-06-delivery.md) · [Context test](iteration-06-context.md) ·
[Outage test](iteration-06-outage.md) · [Reproduction](iteration-06-runbook.md)

## Compare completed public development records

The wind task checksum, task limits, harness code, kit, model and dataset
matched. The setting for verification differed. Hardware uptime and engine
availability differed. Standby interrupted the verification session, and
the engine reloaded twice before subsequent inference. Its last server log
shows an incomplete generation. Later, Windows reported the discrete GPU
unavailable. The evidence cannot locate the fault within Basalt, the relay
or the host. Elapsed seconds include standby. No efficiency estimate follows.

| Observation | Wind base | Wind verify | Heat base |
|---|---:|---:|---:|
| Kit score | 14.4444% | 0% | 22.8571% |
| Agent seconds | 18,505 | 23,472 | 21,416 |
| Protocol tool requests | 160 | 51 | 496 |
| Explicit writes confirmed outside collected locations | 18 | 3 | 9 |
| Explicit writes at collected locations | 0 | 0 | 0 |
| Calls after last explicit write | 9 | 0 | 30 |
| Literal harness inspections or saved JSON reads | 0 | 0 | 0 |
| Captured files | 1 | 0 | 1 |
| Protocol marked completed | Yes | Yes | Yes |
| Serving log error | BadRequestError | InternalServerError | None observed |

The verification task used 2,684,883 input tokens including 2,173,444 cached
tokens, and 145,061 output tokens. It made 48 shell requests. The first
nonzero exit was at step 12. All four nonzero exits occurred by step 39.
All three explicit writes were scripts. Each received a matching success
acknowledgement. The final one, step 52, had no subsequent tool operation.
The kit reports ERR_NO_SUBMISSION with zero graded items, zero files,
no skipped or deleted paths and no capture error. Paper reward and task
score agree. The export validator then refused the record. Retain the
original label and evidence. No counterfactual repair or replacement file
has been applied.

The previous two deliveries also came entirely through indirect writes.
No explicit shell command mentioned the full collected path in any of the
three records. Neither the number of writes nor a literal path search can
detect a valid package reliably. A script write is evidence of work only.
The final capture establishes the delivery difference. There is no observed
successful readback through the two dedicated readers on the verification
arm. Internal numerical comparisons and custom shell checks could still
have occurred. No saved artifact exists on which to repeat the workbook
audit or measure registration transitions. Assigning 252 failed checks
would manufacture data.

The frozen bridge may emit a completed response after an exception when it
already has provisional model text. Consequently, a completed protocol
status can coexist with a terminal exception in the serving log. The updated
audit cross-checks that log without retaining model text. A detected error
or absent log now fails the promotion check even with a positive sidecar
attestation. The kit scores and artifacts are untouched.

## What happened in the shortened heat verification run?

The model stopped on request at 01:54:38 UTC. The kit retained the
360-minute limit and reported **2,768 seconds** of agent time, including
handling the unavailable endpoint. The serving log recorded an
`InternalServerError` and the protocol reported completion. The kit captured
zero files, with no capture error or skipped paths. Both the paper reward
and the measured task score were zero. The verifier reported
`ERR_NO_SUBMISSION` with zero graded items. The export failed. This run
cannot show how a six-hour verification session would have performed.

All 214 recorded requests were shell actions. Eight returned nonzero
status, first at step 11 and last at 180. There were 33 workbook-loading
mentions. Neither dedicated saved-artifact reader was observed. No shell
request repeated exactly. Three results repeated across different requests,
accounting for 19,646 of 1,027,939 recorded bytes. No explicit file-write
call was observed, though a shell command may create files. The earliest
demonstrated delivery failure is the final empty capture. No evidence
establishes that a recoverable design was already available.

The kit counted 14,243,735 input tokens, including 12,424,609 cached,
and 166,885 output tokens. These are task counters. Session totals in
the host log also include preflight calls. Neither establishes cumulative
model execution time.

## Can a smaller request avoid throwing away evidence?

Ten numeric context rejection messages were observed across three Basalt
sessions, including the multi-task baseline. There is no one-to-one link
between these diagnostics and the terminal errors. In particular the
internal server failure cannot be treated as proof of context overflow.

Using those ten numeric envelopes and artificial evidence, compare a
one-request output reduction against ordinary compaction. Both pass through
the real completion loop with simulated server refusals. Each short reply
required one rejection and one retry in both arms. The 1,024-token reply fit
in every case. The reduced retry preserved a synthetic revision marker
in 10 cases versus zero after ordinary clipping. The next call returned to
the original output limit.

When the reply needed the entire original effective output allowance, all
ten reduced retries clipped the response and none of the ordinary retries
did. These are boundary tests on the same envelopes. They say nothing about
the frequency of long replies or whether the model would use the preserved
fact. Keep this mechanism **off**. An internal server failure, unavailable
GPU or lost process cannot be fixed by reducing the output request.

## Can an existing verified candidate survive a model interruption?

The strict experimental route already has a trusted numerical verifier and
publisher. Previously, exhausting model retries during optimization or
compaction could bypass final selection. The changed path ends exploration
and enters the same independent selection, revalidation and publication
routine. No model text, new rule or recovery policy can authorize delivery.
Failures of verification, the publisher or the task protocol are outside the
model error handler. The audit retains an interruption marker.

| Scripted fixture, 12 cases total | Previous | Changed |
|---|---:|---:|
| Model-call attempts | 22 | 22 |
| Terminal exceptions leaving the scripted runner | 10 | 0 |
| Confirmed delivery of expected bytes | 2 | 7 |
| Correct final file state, including required absence | 7 | 12 |
| Invalid publications or unsupported claims | 0 | 0 |
| Explicit interruption markers emitted | 0 | 11 |
| Installation attempts including one refused collision | 2 | 8 |

Five additional deliveries survived a bad request, an internal server
error, exhaustion of retry time, an interruption after a regressive edit
and an interruption during compaction. The normal and output-timeout
cases already passed. The installer preserved an existing destination.
No file appeared on cancellation, expiry, missing candidate or invalid
candidate. The real Linux installer and readback ran against temporary files.
Only the model and task session were scripted.

The pinned kit built the 164 MiB private development snapshot `f916837`.
The 12 outcomes repeated in the restricted image with networking disabled,
a read-only root and an unprivileged user. The first fixture mount failed
because the container user lacked permission. Readable copies of the two
synthetic fixture scripts resolved it, with no change to the entry. Those
cases use staged values. A separate E3 check exercised actual isolated
NumPy generation, correct delivery, refusal of an over-limit design,
preservation of an existing file and cancellation without a draft.

This is a mechanism result in the structured JSON binder. It requires
a still-running task, approved bytes and time for final checks. The model
fault alone cannot justify using an earlier artifact. Neither pilot used
this binder. The observed wind loss has **no demonstrated recoverable
candidate**. Preserve the controls and prioritize a clean, powered run
before attributing effects to verification. The smallest next general
measurement is a timestamped first independently checked candidate, with
a separate record for the final published version and terminal status.

## Can repeated feedback account for a large share of shell work?

**No on both delivered baselines.** The [registered test](iteration-06-repeats.md)
counted repeated observations, including results of different commands.
The threshold was 10% of comparable shell-result bytes on each baseline.
The wind baseline reached 0.007% and the heat baseline 8.29%. The kit
records need not match the model context. This measures neither the cost
of running a command nor the speedup from shortening a response.

| Record | Comparable shell calls / total | Nonzero exits | Matching requests, same / changed result | Repeated bytes / all comparable bytes |
|---|---:|---:|---:|---:|
| Wind base | 125 / 125 | 8 | 0 / 2 | 21 / 317,289 |
| Wind verify | 48 / 48 | 4 | 0 / 0 | 0 / 216,000 |
| Heat base | 480 / 484 | 28 | 13 / 0 | 173,978 / 2,098,555 |

All 13 repeats with the same request and response on heat occurred after
intervening calls. They account for 111,725 of the repeated bytes. Four
shell observations were not comparable. Neither baseline showed an
immediately repeated request with an identical response. On wind, one
repeated command returned success after failing. Reusing the first result
would have hidden that change. Keep execution and evidence checks intact.

Neither baseline showed the full final ZIP digest in a successful shell
result. The empty wind delivery has no digest to compare. There is no
supported step or timestamp for the first recoverable package. Measuring
that event requires recording independent validation when it happens.
