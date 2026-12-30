# Local serving procedure

Use a private WSL lab copy containing the reviewed kit at `ple/`. Run from
the Linux filesystem. The bridge, reports and research code stay outside
the entry. The server talks only to the injected endpoint.

## Private Qwen4 inference

Start Basalt’s server command from its Windows folder. The supplied batch
file also starts a public tunnel, which the local evaluation does not need.

```powershell
bin\basalt.exe serve --config basalt_config.json --api-key-file api-key.txt --host 127.0.0.1 --port 8080
```

The first build left less than 2 GiB of free system memory and Basalt
stopped answering during the smoke test. This laptop's pilot uses a temporary
Qwen-only copy of the configuration with the absolute model path,
`max-running=1`, `max-context=131072`, `resident-budget-gib=5`, NVFP4 KV,
the DFlash 2 drafter and direct disk reads. Keep the RAM guard enabled.
Use the same configuration on both sides. Do not count smoke time as agent time.

In WSL, verify that `python.exe` names the Windows Python interpreter.
The relay invokes it through WSL interop for the Windows loopback request.
It reads the key on Windows and gives the kit a separate temporary bearer
credential. The path argument is a Windows path. Never put the key value
in a script or command. The temporary file must live on the Linux filesystem.

```bash
export PATH="$HOME/.local/bin:$PATH"
export BRIDGE="$(ip -4 -o addr show eth0 | awk '{split($4,a,"/");print a[1];exit}')"
export BE="/run/user/$(id -u)/ple-qwen.env"
umask 077
python3 tools/basalt_bridge.py --bind "$BRIDGE" --windows-key-file "$BASALT_KEY_PATH" --env-file "$BE"
```

Set `BASALT_KEY_PATH` to the Windows location of Basalt's key file beforehand.
The temporary file is removed on normal shutdown or SIGTERM. Stop the
bridge and the server you started when trials finish. Avoid wildcard binds.

## Measure one change

In a second WSL shell set the same `PATH`, `BRIDGE` and `BE`. First run
`python3 tools/controls.py` and `.venv/bin/python -m unittest discover -s tests -v`.
The following commands are previews. Use fresh labels and add `--execute`
to run after registering the experiment. Always run both commands against
the same snapshot of the lab sources, kit, model, data and resource limits.

```bash
opts=(--model qwen4 --model-base-url "http://$BRIDGE:18080/v1" --env-file "$BE")
python3 tools/run.py demo-base --policy base "${opts[@]}"
python3 tools/run.py demo-verify --policy verify "${opts[@]}"
python3 tools/run.py demo-control --policy verify --metrics "${opts[@]}"
python3 tools/run.py demo-register --policy verify --metrics --register "${opts[@]}"
```

The first pair measures verification. The second pair isolates the workbook
tools and register review. The runner passes the private override to both
`kit check` and `eval/run.py`, one worker and one infrastructure attempt.
Read the kit's readiness text. A local model never qualifies for the final
competition model. Preview a full unedited local export with
`--tasks all --export`. Keep development counters out of the export.
Use a documented fixed judge across models. With the local endpoint alone,
the kit defaults to Qwen4 judging itself on tasks that need a judge.

## Interpret the comparison

Run `python3 tools/compare_trials.py --pair demo-control demo-register` after
both arms finish. Repeat `--pair` for each independent repeat, always control
first. The script checks the recorded provenance and refuses missing outcomes.
Verify effective limits manually if the kit or endpoint configuration changed.
The report gives signed percentage points, ties, token totals, harness errors
and sensitivity to leaving out each pair. Missing usage does not mean zero.

Use `--forecast` with five measured or explicitly estimated hours for remaining
sweeps including retries, judging, replay and checks, writing and handoff, and
the proposed next pair. Recalculate after every pair. A positive forecast
cannot establish an engineering gain. Review hard feasibility, registration
and regressions in the permitted kit reports. Keep a decision row for each
attempt in the private experiment directory.

With `--metrics`, the development serve log contains a single `PLE_COUNTS`
record per completed session. A missing record leaves adoption unknown.
The aggregate contains no file paths, prompts, values or task identifiers.
Shell, edit and MCP operations conservatively invalidate previous reads.
Missing-row counts are unknown after invalidation. Transitions count
document/clause identities across comparable reads, with an unchanged
ledger and column mapping. Reappearing in the register does not imply
that the row's revision, units, value or engineering checks passed.

## Private reporting

This lab uses Cursor pstack's [Hillclimb playbook](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/hillclimb.md)
and [benchmark checklist](https://github.com/cursor/plugins/blob/main/pstack/skills/benchmark-checklist/SKILL.md)
from source. Write the prediction, distinguishing counterexample and
rejection rule before a run. Keep the decision log under `experiments/`.
Preserve the raw kit results separately from the development decision.
Record unsuccessful comparisons too.

```bash
.venv/bin/python tools/stage1_report.py --pair demo-base demo-verify --figure > experiments/pilot.md
```

The report reads kit checkpoints without starting a trial. Use `--root`
to select a separate frozen lab. It prints per-task coverage, score, agent
time and token counts. It withholds the paired mean until both reports
are complete. The optional figure is saved beside the experiment metadata
only when at least one timed measurement is available. Keep the report
out of `artifacts/`. The kit records cache reads as part of total input.

## Reading the register

Record documents, clause identifiers, revision, scope, source locations,
literal values, units and uncertainty before export. The checker reads
only the named XLSX or exact ZIP member through the task evaluator. It
compares literal cell values. Missing fields, unsupported units, formulas,
ambiguous rows and competing sources require review. A two-column map
can locate a clause without proving its value. Keep the required template.
Only recorded clauses can be checked, and the model must still determine
authority. The offline equilibrium probe assumes one idealized simply
supported span. It is excluded from the entry.
