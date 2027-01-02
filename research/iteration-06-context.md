# Iteration 06 · Can a smaller retry preserve evidence?

Registered January 1 UTC, after observing the wind completion errors and
context rejection counts. Control and candidate run on identical synthetic
turns. Use offline simulators. No model calls, project data, labels, or
changes to frozen PLE arms. Retain the default settings and reasoning effort.

**Hypothesis.** With a tool response containing a single decision-relevant
fact beyond its first 400 characters and a request that exceeds a context
window, the original recovery can erase that fact. For a narrowly specified
numeric overage, a smaller output allocation may preserve the whole response
without an extra summarization call. A persistent error is a counterexample
to the reliability benefit. A long answer can require more than the reduced
cap. No claim about actual grading follows.

Use the six, two and two recorded host error envelopes across the baseline,
heat-only baseline and wind verification sessions. Extract token counts only.
Treat these as endpoint diagnostics. Counts may include preflights, summaries
or multiple tasks. Compare the default with one bounded retry that retains
the original messages. Require exactly one unambiguous integral prompt,
output and window triple with arithmetic overflow, at least the existing
minimum answer space after the existing margin, and a decrease in requested
output. Respect the original deadline, cancellation, effort, tool choice,
maximum output and per-task state. Do not respond to generic server errors,
authentication errors, success content or unstructured numbers. Never promote
or delete evidence on the basis of a numeric error string.

Measure retained source facts, number of requests, observed output limit,
clipping risk, compaction and recovery through the original fallback. Exercise
HTTP 400, streamed refusal, truncation, repeated rejection, changed prompt
size, conflicting triples, insufficient room, deadline, unrelated errors
and next-turn restoration. Use a fixed simulated endpoint that accepts a
request only when it fits, or when the old response is clipped far enough.
Count failures and new losses on the same examples. A bounded retry is useful
only if it saves evidence for short replies. Preserve a long-answer control
where it loses. Require a matched serving comparison for any deployment.
