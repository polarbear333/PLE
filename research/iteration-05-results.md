# Iteration 05 · What a compact controller learned

**Decision as of December 30, 2026. Keep the existing serving control.** The learned
selector lowered average regret but introduced one new unsafe choice under independent
synthetic annotations. The execution search selected a rule that never rolled back
on transfer. No learned component qualifies for promotion. The following scores
are synthetic. Official scores require the separate live report.

[Registered design](iteration-05.md) · [Reproduction and boundaries](iteration-05-runbook.md)

## Choosing among partial solutions

The search produced 40 distinct source strings and 35 distinct patterns of selection
on the 600 discovery archives under G2. The 200 validation archives selected
`rank = 4*p-3*lost-major` at 24 raw bytes. It rewards current passes and charges
for lost passes and unresolved or failed major requirements. A major consequence
with unknown verification remains a liability. This formula was already in round
one. The second round did not produce a better qualifying rule.

The fixed code supplies the observation vocabulary, including counts and risk
features. Sources ranged from 16 to 92 bytes. Every rule fit every size cap.
This experiment cannot attribute an effect to code size. Search covered a bounded
expression language. It did not explore arbitrary Python programs.

### Transfer across two reserved synthetic families

Each cell is mean regret in synthetic points against the best eligible retained
version. Lower is better. Empty archives have no rankable candidate and contribute
only to the abstention column. Different protections change which cases remain.
Compare rankers within a row.

| Protection | P0 conservative | P1 coverage | P2 violation | P3 risk | P4 learned | Empty out of 200 |
|---|---:|---:|---:|---:|---:|---:|
| G0 mandatory | 2.49 | 1.32 | 2.28 | 1.57 | 1.32 | 0 |
| G1 explicit | 4.48 | 2.35 | 4.89 | 2.93 | 2.32 | 23 |
| G2 consequence | 2.51 | **1.09** | 2.51 | 1.88 | 1.14 | 67 |
| G3 propagation | 1.85 | 0.74 | 1.52 | 1.51 | 0.80 | 75 |

The 1,000 archives generated 20,000 replay positions including 4,000 on sealed
families. All five rankers encountered exactly the same empty sets within each arm.
G2 had 133 eligible transfer archives. P4 changed 21 selections relative to P0,
reduced maximum regret from 47.79 to 42.65 and selected 154 unresolved observations
versus 177. It lost 51 reference passes versus 25 for P0. Those losses include
nonprotected requirements.

**Why P4 failed.** Both P0 and P4 chose ten designs that violated an independently
annotated protection. One previously unsafe choice disappeared and one new one
appeared. In the new case, an actual C3 reference pass was unknown to the verifier.
P0's alternative also had unknown status. P4 chose a confirmed failure. G2 could
only protect established passes. Neither unknown was credited as verified. The
aggregate count hid the new regression. The sealed case is now a regression
example and cannot serve as new discovery data.

| Transfer diagnostic | G0 | G1 | G2 | G3 |
|---|---:|---:|---:|---:|
| Unsafe retained versions admitted out of 492 | 151 | 317 | 23 | 18 |
| Permissible versions excluded out of 415 | 177 | 41 | 143 | 171 |
| Unsafe choices by P4 | 71 | 54 | 10 | 8 |

G2 classified 1,548 of 2,017 consequences in agreement with reference annotations.
397 classifications remained unresolved. False protections and omissions use
independent synthetic labels. The labels and full scores never enter a policy.
Among eligible G2 archives, the mean gap from best generated to best eligible
was 3.38 points. Eviction then lost 0.29 points and P4 ranking lost 1.14.
Two of 67 empty archives had an eligible version before eviction. A forced choice
of the fallback in the 67 would have admitted 50 violations. No official score for
abstention is imputed.

## Execution and recovery

The second search held P0 fixed. It compared ten controllers across two rounds.
Each saw the same 40 seeds, two development families and two horizons. The selected
89-byte rule solved, rechecked stale work, optimized feasible designs and repaired
failures. The new nonlinear family used 100 different seeds at budgets of 12, 24
and 36 units. Each version was independently rechecked against the governing revision.

| Recovery | Synthetic utility | Final feasible | Withheld | Restores |
|---|---:|---:|---:|---:|
| Forward | 46.16 | 113/300 | 19 | 0 |
| Verified only | 46.16 | 113/300 | 19 | 0 |
| Provisional | 46.64 | 113/300 | 19 | 0 |

The small provisional gain came from retention during source revision, without a
restore action. Every arm protected a verified incumbent for final selection.
Across budgets, 27, 40 and 46 of 100 designs were feasible for every mode. These
are correlated observations on the same seeds. The utility is a synthetic
coverage plus feasible-objective calculation. The experiment used no model calls.

### Separate mechanism check

The recorded checkpoint-and-restore policy was replayed on fresh seeds of the
already viewed nonlinear family. Two hundred forty trajectories had ordinary
budgets and 60 had deliberately impossible constraints. Every arm saw the same
starting problems and charged action costs, with a fixed final revalidation reserve.

| Measure over 300 cases | Forward | Verified only | Provisional |
|---|---:|---:|---:|
| Mean synthetic utility | 44.05 | 44.05 | 45.84 |
| Final feasibility | 110 | 110 | 96 |
| Never observed feasibility | 169 | 169 | 178 |
| Mean units to first feasibility when reached | 8.89 | 8.89 | 8.85 |
| Mean final passes out of 3, withheld counted as 0 | 1.92 | 1.92 | 2.22 |
| Withheld designs | 35 | 35 | 4 |
| Failed checks repaired by edits | 365 | 365 | 238 |
| Mean units spent on checkpoints and restores | 0 | 0 | 5.19 |

Provisional recovery used 1,132 checkpoints and 213 restores. Five restore events
preserved a pass lost in a forward continuation from the same state. No restore
met the narrow unnecessary criterion of identical bytes or domination by the
current design. The remaining events cannot all be called useful. In the 60
impossible cases, provisional recovery reduced abstentions from 16 to 2. The
feasibility loss in the broader sample argues against adopting the policy.

## Scientific computation and delivery

The local kit built a 164 MiB scientific entry with NumPy, SciPy and XlsxWriter.
In the unprivileged serving image, all five arithmetic, vector, optimization,
workbook and source fixtures succeeded. All six tested unauthorized operations
were denied. A looping program was stopped. The measured child peak was 93,284
KiB on the first build and 94,068 KiB on the second. Two alternating passes
took 0.39% and 2.79% longer than fresh trusted fixture processes. An earlier
mounted-library pass took 7.52% longer. These are small, concurrent
development measurements. They cannot establish stable overhead or prove isolation.

The execution worker preloads libraries and applies a Linux system-call allowlist
before compiling the program. Only approved input bytes enter. Results have no
verification authority. A separate Wasmtime arithmetic test exhausted its fuel
as expected. Scientific Python on WASI remains unverified.

In a separate test of the final image, a scripted model call produced an artifact
from NumPy, which the independent numerical binder verified before publication.
An over-limit design was withheld, an existing file was preserved and cancellation
left no draft. When installation failed, the final message made no delivery claim.
The model was simulated. The worker, verifier and unnamed-inode installer were real.

**Scope limit.** The live experimental binder currently handles complete structured
numeric tasks with one flat JSON output. General prose, project workbooks, source
delivery and application state still lack a qualifying end-to-end binder. Staging
a workbook or Python file proves computational capability only. Unsupported tasks
are withheld in strict mode. Do not use this profile as a general competition entry.

## Next discriminating experiment

On new families, allocate a bounded independent recheck to unresolved high-consequence
reference values before ranking. Hold the gate and rankers fixed. Compare safety,
abstention, remaining repair budget and feasibility. Reject the change if it only
improves the apparent selection score by removing difficult cases. No transfer
claim extends to an unfamiliar discipline or to another model.
