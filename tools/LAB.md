# Iteration 7 lab

## Windows and WSL

Use a Windows checkout with Git, Python 3.11 or newer and PowerShell. The default WSL distribution needs the native Linux lab with its .venv and pinned ple checkout under ~/PLE, Docker, uv, Harbor, Git, and the cached Wind and Heat tasks. Use -LinuxLab /path/to/lab for another Linux root. The pinned revisions are in tools/plan_lab.py.

~~~powershell
.\Start-PLE-Lab.ps1 -ContextStudy -Connect
~~~

[Monitor](http://127.0.0.1:8770/) · [Account and controls](http://127.0.0.1:8770/access)

The launcher installs pinned Windows dependencies under LocalAppData on first use, prepares an isolated Linux worker, and checks the selected queue offline. Use -PrepareOnly to stop there. Each new worker has private working files in /var/tmp and a corresponding PLE-I7 folder under LocalAppData. The public subfolder there contains the offline monitor. Keep the registration directory private. A running port keeps its original code until restarted. Pass -Port 8771 to run a separate lab without interrupting it.

- Omit -ContextStudy to retain Basic, Verify, Controller, Guard and the conditional Register comparisons across both tasks.
- Add -ContextStudy to run Basic and Paged across both tasks. These are four exploratory trials. The screen does not satisfy the reversed-pair or transfer gates for adoption.
- -Connect opens sign-in. Confirm included usage and explicitly start the queue on the access page. There is no paid fallback. No automatic inference begins on startup.
- For troubleshooting, tools/rehearsals contains synthetic queue, login form, kit smoke, file reader and archive repair checks. The two Docker rehearsals take installed image tags in Wind then Heat order. They use temporary synthetic files.

## Input volume

The cumulative input count includes prior turns sent repeatedly. The peak request size measures context pressure. Keep the system instructions and tool definitions stable during a trial. Add new results at the end. The host reports successive exact client prefix matches separately from actual provider cache hits. A change in tool choice or compaction can change the prefix. See [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) and [subscription transport limits](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations).

The Paged arm previews successful shell and text file observations longer than 6,000 characters. It shows the first 3,000 and last 1,000 characters plus an explicit omission notice. The read_output tool retrieves up to 4,000 characters by offset or literal search. The 4 MiB UTF-8 buffer is per task. Existing references stay valid when full. New observations then use the original clipping path, as do failed commands. A saved observation is historical. Reopen sources after edits. Nothing here recovers text already truncated by the underlying task environment.

Prefer small, deterministic reductions in the task container when inspecting many files. Keep the source, revision, units, scope and discrepancies with the relevant rows. The serving loop uses one injected model. This approach avoids paying for duplicated prompts across model workers.

Compare total and uncached input, output, page reads, requests, score, artifact integrity and timing together. New tool definitions and extra reads also use input. A shorter preview can hide decisive evidence. Treat interrupted trials as incomplete. Compare only matched runs on the same backend.

~~~powershell
'[12000, 800, 9800]' | python -m tools.context_cost
python -m tools.estimate_budget --help
~~~

The first command models character replay from lengths alone assuming one successful observation per turn and no compaction or rereads. The second accepts user-supplied API rates and volumes for hypothetical serial budgets. Neither estimates subscription credits.

## Basalt

The Windows driver requires psutil. Its synthetic probes, placement and speed screens, sampler, prebuild and trial runner are under tools/basalt. The tools use the installation layout in kit/i7.py. The reference profile uses a 5 GiB resident budget. The 7B driver verifies that reference before using the 8 GiB profile. Keep fingerprints, weights and keys outside Git.

~~~powershell
python -m pip install psutil
python tools/basalt/session.py --context-study
.\Start-PLE-Lab.ps1 -PrepareOnly -ContextStudy
~~~

Use the printed worker path for --stage. Choose a unique private Windows directory outside the checkout for each --run. Supply the local installation path as $Basalt and the worker path as $Stage.

~~~powershell
$Private = Join-Path $env:LOCALAPPDATA 'PLE-I7'
python tools/basalt/session.py --stage $Stage --run "$Private\preview-01" --context-study --prepare
python tools/basalt/kit/i7.py prepare "$Private\reference-01" --basalt $Basalt
~~~

The second command fingerprints the engine and weights without starting the server. Review the identity before using it. For an authorized live local study, use a fresh worker and run directory. The following command starts local inference and can take hours.

~~~powershell
python tools/basalt/session.py --stage $Stage --run "$Private\local-01" --context-study --basalt $Basalt --reference "$Private\reference-01\identity.json" --execute
~~~

For the [local monitor](http://127.0.0.1:8768/) in another terminal, point it at that run directory.

~~~powershell
$env:PLE_BASALT_RUN = "$env:LOCALAPPDATA\PLE-I7\local-01"
python tools/basalt/panel.py
~~~

The supervisor owns its own Basalt loads. A STOP file in the run directory requests a stop. The local monitor reports reconciled task usage separately from qualification and warmup. The monitor subdirectory contains offline snapshots. Use tools/basalt/mechanism.py in the Linux lab for the separate synthetic source recovery experiment.

The existing lower-level tools/run.py Qwen4 workflow also accepts --policy base --output-pages off or on with a private --model-base-url. Both settings are development only. Normal runs, exports and final entries omit the paging module. The subscription host, historical reports and Basalt drivers stay outside entry snapshots.
