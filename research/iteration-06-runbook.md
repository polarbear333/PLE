# Iteration 06 · Reproduction and operations

Use the lab environment in WSL with NumPy. All study outputs belong in private
local directories, outside the serving entry. No benchmark files enter the
synthetic generator. Executing these instructions never starts a model.

## Reproduce synthetic results

Use unchanged source with LF line endings. Point `OLD` at the private
Iteration 05 experiments directory and `OUT` at a new private path. Preserve
the original labels and locks. The first audit checks archive values, five
selector choices per archive and implementation hashes. The second checks
all original trajectory records before counterfactuals.

```bash
set -eu
umask 077
export OPENBLAS_NUM_THREADS=1
mkdir "$OUT"
.venv/bin/python -m tools.info_audit "$OLD/i05-archive-audit-r1" "$OUT/info.json"
.venv/bin/python -m tools.recovery_audit "$OLD/i05-recovery-r2" "$OUT/recovery.json"
for phase in lock development transfer
do
  .venv/bin/python -m tools.acquisition_study "$OUT/acquisition" "$phase"
done
for phase in lock run
do
  .venv/bin/python -m tools.post_recheck "$OUT/post" "$phase"
done
python3 tools/controls.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tools/replay_previous.py "$FRESH_REPLAY_PREFIX"
```

Use a unique lowercase replay prefix and retain the protected private reference
rows. The historical notebook and `research/evidence-cases.json` are needed by
the full suite. A missing file is an incomplete test environment.

The private WSL study is based on Iteration 05 snapshot `1a8d418`. The
acquisition study was frozen at `1ec0945`, manifest digest
`90f83bdf5d31bad3b2f15fc4fdb63e8ce4c8e24b21c5db970f83b336a9bd29d9`.
The reference study used `6dc6f47` after an initial measurement-name collision.
These local commits identify development scripts. They are separate from
the kit entry commit for each live task.

## Read-only real task measurement

Point `CONTROL` at the original frozen Linux lab containing experiments,
work snapshots and runs. The following command needs only the first measured
wind record. Append the retry labels in order as each kit result arrives.

```bash
.venv/bin/python -m tools.diagnose "$CONTROL" i04-q4-base-r1c
.venv/bin/python -m tools.pilot_progress "$CONTROL" 1 "$OUT/pilot.md"
```

Stages 2, 3 and 4 add `i04-q4-base-r1d`, `i04-q4-verify-r1w` and
`i04-q4-verify-r1h`. The standalone report checks the task record, snapshot,
canonical entry settings and reported task limits. It treats an incomplete
attempt as missing. Trajectory markers are counts and step positions only.
Command fingerprints for the original saved JSON and file checks do not prove
that the right quantity was tested. Direct harness-only operations may leave no
protocol event. Do not promote on the recovered records. Use the original
comparison and promotion tooling for fully matched repeat pairs.

### Updated pilot and interrupted inference

Run these diagnostics from the candidate lab. The earlier lab refuses an
empty submission even when the kit measured it. Keep that refusal for export.
The new descriptive report accepts a measured empty output only when the
independent score, zero graded items, status and capture agree. A serving
error marker precludes promotion even when a protocol session says completed.
Use a fresh output path each time. The final shortened heat attempt received
a measured zero. The following reproduces stage 4. Use stage 3 without
the last label for the earlier snapshot.

```bash
labels=(i04-q4-base-r1c i04-q4-base-r1d i04-q4-verify-r1w i04-q4-verify-r1h)
.venv/bin/python -m tools.pilot_progress "$CONTROL" 4 "$OUT/pilot.md"
.venv/bin/python -m tools.delivery_audit "$CONTROL" "${labels[@]}" --out "$OUT/delivery.json"
.venv/bin/python -m tools.repeat_audit "$CONTROL" "${labels[@]}" --out "$OUT/repeats.json"
.venv/bin/python -m tools.context_replay "$OUT/context.json"
.venv/bin/python -m tools.outage_replay "$OUT/outage.json"
```

The repetition check used private snapshot `e4a50ea` with Python 3.12.
It compares only recorded public development results. It never replays
shell commands. An absent digest leaves the delivery step unknown.
The last two commands use scripted endpoints and synthetic tool messages.
The outage fixture requires Linux with unnamed file support. Compare private
lab revisions `52f9e49` and `0ecdbfb` with the same fixture and environment.
The context replay uses the exact same code on both sides with one setting
changed. The isolated development controls are `--context-fit off` and
`--context-fit on`. The switch defaults to absent. No live comparison
or validation of the smaller retry against an actual endpoint has occurred.

For an in-image check, build the current strict E3 snapshot as in the
[Iteration 05 runbook](iteration-05-runbook.md). Reuse its offline smoke
container settings. Mount only readable copies of `tools/strict_smoke.py`
and `tools/outage_replay.py` under `/fixture/tools`, read-only. Set
`PYTHONPATH=/opt/harness/src:/fixture`. Run the image Python interpreter
with `-m tools.outage_replay /tmp/summary.json` and check its aggregate
counts. Run the separate `strict_smoke.py` fixture with E3 selected. The
outage fixture uses direct value staging and makes no scientific worker call.

## Host operation

The active Windows host uses a one-shot guard outside the serving environment.
`tools/limit_watch.py` reads the account-wide Codex primary 300-minute usage
window over the locally installed app server. It does not open a chat, run
inference or request credits. With no arming directory it only probes the meter.
The armed copy records a heartbeat in the private temporary study directory,
under `guard06/usage.json`. Current status, last percentage, process ID and
reset time are available there.

At the first valid reading of at least 100% the guard writes a stop marker,
stops Basalt, requests shutdown of all WSL distributions and checks the
process list and running distro list. This interrupts unfinished work,
including unrelated WSL jobs. The follow-up runner checks the guard before
each launch. The monitor polls every 60 seconds below 80%, every 20 seconds
from 80% and every five seconds from 95%. Weekly usage, wall-clock duration,
a stale reading and ordinary resets do not trigger shutdown.

The monitor depends on a running Windows session and access to current usage.
There is no startup task. Reboot, process loss, a missed threshold between
polls or an unavailable meter can prevent detection. The monitor retries
unavailable reads and expires at the January 5 research cutoff. Do not start
a new trial on stale status. Confirm the guard and the original runner have
stopped before any intentional restart after a shutdown. No submission,
account reset or paid inference is authorized.
