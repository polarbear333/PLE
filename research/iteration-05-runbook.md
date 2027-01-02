# Iteration 05 · Reproduction and boundaries

Use a private Linux working copy. Keep the kit, generated archives, notebooks,
logs, local endpoints and credentials out of every serving snapshot. The
[registered plan](iteration-05.md) and [observations](iteration-05-results.md)
describe the sequence. Run from the lab root with a fresh output name each time.

## Offline

```bash
python3 tools/controls.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tools/replay_previous.py i05-replay-copy
.venv/bin/python -m tools.discover experiments/i05-replay-archives
.venv/bin/python -m tools.trajectories experiments/i05-replay-actions
.venv/bin/python -m tools.trajectories experiments/i05-replay-rollback --mechanism
```

The 38-row replay requires the four historical reports and original harness
under work/offline. Discovery writes trial records, a lock, a source digest,
per-cap membership, all synthetic archives, choices, the matrix and a screen
decision. The screen never promotes anything. Replaying these same seeds is
a reproducibility check. Use fresh families to claim further transfer.

## Policy contract

`entry/controller.policy` contains the entire configurable rule set. The interpreter
accepts score and action expressions only. A rule can use numeric constants, permitted
features, +, -, *, comparisons and conditional expressions. The first true permitted
action wins. No action can mutate the reference, gates, clock or verification facts.
Rank ties keep input order. The loader rejects CR line endings, missing ranking
rules, forbidden expressions and files above the cap. Build the exact same source
into the entry. No development label, archive score or task ID belongs in a rule.

| Observable | Meaning |
|---|---|
| p, hard, lost | Current passes, mandatory passes and losses from one real reference |
| mag, peak, risk | Bounded normalized violations, highest consequence-weighted magnitude and aggregate risk |
| unknown, major, linked | Unresolved checks, nonpassing major or unresolved consequences, and outgoing links of passes |
| candidate, feasible, stale, failed | Current version, feasibility and counts of outdated or failed checks |
| left, attempts, cost | Remaining exploration budget, actions so far and independent reads |
| saved, progress, regressed | Available restore choices, freshly staged work and lower observed rank than saved work |
| branch, conflicts, missing | Partial archive size, conflicts and missing checks |

Every rule operates on a bounded observation. Arithmetic feature transformations
live in the shared verifier and must stay frozen across variants. Any custom
decision logic must be charged to the controller. Candidate-specific prompts,
helpers or lookup tables outside the cap invalidate a comparison.

## Execution boundary

Default snapshots preserve the standard serving route. The new direct tool path
is disabled in strict mode. Only stage and calculate are exposed. The publisher
uses one unnamed Linux inode, a non-replacing link and a readback. If that primitive
is unavailable the delivery stays unconfirmed. No staged candidate is ever written
through a general model-facing file operation. Revisions and failures survive
rollback. The strict loop reserves 30 seconds and limits exploration to 32 turns.

The experimental binder requires the entire task statement to be one JSON object.
It accepts a revision, a new filename in the working directory and a map of named
numeric limits. It treats unresolved consequences as potential hazards. An example
of supported input follows.

```json
{"revision":"B","output":"design.json","limits":{"load":{"unit":"kN","op":"<=","limit":100}}}
```

The corresponding artifact is an object with numeric values in the specified units.
The loop cannot establish the physical model behind a reported value. This binder
checks only the specified numbers. It withholds unbound tasks and limits publication
to 64,000 bytes. Staged code and library output are untrusted bytes.

Use E1 for restricted arithmetic. E2 and E3 require Linux, libseccomp and
a successful qualification of the installed worker. The isolated worker has no
filesystem access once it starts the program. Workbook programs need in-memory
output. A failed worker stays failed. The harness never falls back to a shell.

## Preview a development build

Follow [the private bridge procedure](local-serving.md) for the endpoint. These
commands perform no inference. The first prepares a private Git snapshot.
The second builds its image. The third previews the feedback comparison.

```bash
lab="$PWD"
opts=(--model qwen4 --model-base-url "http://$BRIDGE:18080/v1" --env-file "$BE")
python3 tools/run.py i05-e3-preview --policy base --strict --backend E3 --metrics "${opts[@]}" --prepare
(cd ple && uv run python -m kit build "$lab/work/i05-e3-preview")
python3 tools/run.py i05-review-preview --policy verify --register --feedback combined "${opts[@]}"
```

Use a fresh image tag from the build. The following is a fixture test. It mounts
the benchmark file read-only. It does not mount the workspace, kit or credentials.

```bash
docker run --rm --network none --read-only --user 1000:1000 --cap-drop ALL \
  --security-opt no-new-privileges --cpus 2 --memory 4g --pids-limit 512 \
  --tmpfs /tmp:size=1g --env PYTHONPATH=/opt/harness/src \
  --mount "type=bind,src=$PWD/tools/isolation_check.py,dst=/fixture/tools/isolation_check.py,readonly" \
  --entrypoint /opt/harness/venv/bin/python "$IMAGE" /fixture/tools/isolation_check.py E3
```

The baseline in this benchmark runs only the five literal trusted fixtures.
Never substitute model programs into that route. A separate environment with
wasmtime 51.0.0 supports `python tools/isolation_check.py --wasi`.

To exercise the final installer, run the same offline container with the fixture
mount and final command changed from `isolation_check.py` to `strict_smoke.py`.
Set `--env PLE_STRICT=1 --env PLE_BACKEND=E3 --env PLE_POLICY=base`. It creates
an isolated directory in tmpfs and replaces the model with a scripted call.
Check all four outcomes including the preserved preexisting file.

## Pilot records and stop rules

`python -m tools.next_trials --root "$FROZEN_LAB" --out "$NEW_REPORT" --pair CONTROL VERIFY`
requires a complete registered pair. It writes a private pilot summary, timing
figure and forecast. The local follow-up uses one active slot, a reserved 12
hours for one-time work and initially half an hour for each of 17 judged tasks.
If time permits, it runs the two registered register comparisons in opposite
order and rechecks capacity. With no promoted candidate, the export path uses
only the original base entry, no development counters, and separate kit checks.
A missing observation, changed signature, different model or kit, error or lack
of time stops the corresponding claim. There is no automatic submission.

For new matched studies, `python -m tools.promotion --help` accepts repeated pairs
plus separate transfer pairs. Each label requires its original metadata and
results.json, and an independently reconciled experiments/LABEL.audit.json with
the entry commit, matched conditions and task records. Each record needs
the anonymous PLE_TIMES attempts, server_count, wall seconds, isolation_passed,
normal_completion, tool_cost_reviewed, protected_regressions, ineligible_deliveries
and execution_abstentions. Require affirmative independent checks. Never derive
them from model statements. Preserve unavailable counters as unknown. Missing
or interrupted attempts without server timing prevent efficiency qualification.
The original serving controls have no such timings and cannot establish this claim.
