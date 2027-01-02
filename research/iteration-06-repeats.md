# Iteration 06 · How much shell work repeats?

Registered January 1, 2027 UTC while heat verification was running. The known
call counts differ widely across the three measured sessions. Their explicit
writes were outside collection roots. The sampled trajectory schema has no
per-step clock. This follow-up uses only completed public pilot records.
Keep the live job, original attempts, controls and all task files unchanged.

**Question.** Would reducing repeated work plausibly free resources for
engineering verification? Compare each shell request to the previous request
with identical recorded arguments, within that task only. Match results by
unique call ID and chronological order. Require an explicit first-line exit
status. Count incomparable cases and changed outputs, including transitions
from error to success. An intervening call or an ambiguous result breaks
adjacency. Never skip or replay a command. No result is evidence of unchanged
external state. Even an exact repeat may have deliberate side effects.

Report the number of consecutive identical request and result pairs, maximum
run length, failures in these runs, and repeated result bytes. Separately
count repeated result bytes over all comparable shell calls even when the
request differed. Count UTF-8 bytes in the observed tool result including
the exit line. Do not infer model-visible bytes, cache hits, elapsed time,
token savings or possible grading gains. Investigate repeated feedback further
only if identical results account for at least one tenth of this byte volume
on both delivered baseline tasks. A single changed result for matching
arguments is enough to reject unconditional substitution.

As a separate check on delivery observability, look for the complete SHA-256
of the captured ZIP as a standalone hexadecimal token in a successful shell
result. Report the first matching step, if any, and whether subsequent
operations were recorded. Do not infer availability from an equal byte count
or a filename. A digest mention cannot certify a design or prove a write
to the required location. Absence leaves first availability unknown. Preserve
empty deliveries as a distinct category. Do not retain commands, filenames,
text, hashes or private task data. Exercise missing and ambiguous observations,
changed results, failure loops and digest lookalikes on artificial cases first.
