# PLE Lab

**Iteration 06.** [Interim results](research/iteration-06-results.md) · [Wind](research/iteration-06-wind-results.md) · [Heat](research/iteration-06-heat-results.md) · [Reproduction](research/iteration-06-runbook.md). Both Qwen4 pilot baselines have kit measurements. Synthetic decision improvements did not meet the protection criteria.

**Iteration 05.** [Research design](research/iteration-05.md) · [Measured offline outcomes](research/iteration-05-results.md) · [Reproduction and scope](research/iteration-05-runbook.md). The experimental controller and isolated worker are opt-in. No learned policy has been promoted.

A Codex workspace for developing a portable engineering agent. Codex and GPT-6.3 Astra write and test code in the outer loop. The submission itself runs one model through the competition WebSocket protocol. You can keep the same code when selecting Gemini 4 Argon or Claude Opus 5.5.

**Start here.** The [Iteration 7 lab guide](tools/LAB.md) covers the Windows launcher, subscription and Basalt experiments, offline monitor, and exact output paging. These are development tools. The entry still uses the single injected model.

From PowerShell in this checkout with the pinned WSL lab installed, run the following command to open the four-trial context study.

~~~powershell
.\Start-PLE-Lab.ps1 -ContextStudy -Connect
~~~

Omit -ContextStudy for the original 7B/7C queue. Sign-in and starting inference are separate actions. The notebook and synthetic controls below work without a model key.

## 1   First session on Windows

Extract into the Linux filesystem of WSL 2, for example `~/PLE-Lab`. Keep the source away from Windows Git line-ending conversion. From WSL, if the ZIP is in your Windows Downloads folder, substitute your Windows username.

```bash
cd ~
unzip "/mnt/c/Users/YOUR_NAME/Downloads/PLE-Lab.zip"
cd ~/PLE-Lab
python3 tools/controls.py
python3 tools/run.py astra-base --model astra --policy base
codex -m gpt-6.3-astra
```

The run command only prints a plan. If you use the Codex app, select this project and GPT-6.3 Astra when offered. In the CLI use `/model` to check availability. Start Codex with this instruction.

> Read AGENTS.md and seed.md. Complete the offline iteration, including one counterexample and a matched control. Show what improved, what regressed and the first paired PLE commands. Keep live API calls off until I set a budget.

## 2   Local tools

Install Linux Git, uv and Python in WSL. Enable Docker Desktop integration for the distribution. Configure your Git author identity. The [kit notes](https://github.com/google-research/ple/blob/main/eval/README.md) recommend at least 6 CPUs and 16.25 GB **system memory** allocated to Docker for the largest task, plus space for large images. GPU VRAM is separate.

```bash
bash tools/bootstrap.sh
.venv/bin/jupyter lab notebooks
```

Bootstrap clones the official kit at the reviewed commit, installs Harbor 0.20.0 if absent, sets up the lab environment and runs offline tests. The first install requires internet. If Harbor is outside your PATH, add the directory printed by `uv tool dir --bin`. If an existing Harbor has a different version, use a separate tool environment for this project.

For notebooks and offline tests without Docker, use the following commands instead.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r lab-requirements.txt -r entry/requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/jupyter lab notebooks
```

## 3   Experiment access

Join [Kaggle](https://www.kaggle.com/competitions/physical-engineerings-last-exam) and request [Hugging Face development access](https://huggingface.co/datasets/google/physical-engineerings-last-exam). Follow both sets of terms. Create a read token after gaining access. Copy `local.env.example` to `local.env` only if the latter does not exist. Edit privately and uncomment only the needed keys. Keep it outside any submission.

| Model argument | Kit model ID | Local requirement |
|---|---|---|
| astra | openai/gpt-6.3-astra | OPENAI_API_KEY, separate API access and billing |
| qwen4 | openai-compatible/qwen4 | Private Basalt endpoint and the [WSL setup](research/local-serving.md) |
| argon | google-cloud/gemini-4-argon | MODEL_PROXY_URL and MODEL_PROXY_KEY connected to a working route |
| opus | google-cloud/claude-opus-5-5 | Same proxy settings, with access to this model |

A Codex subscription does not automatically fund the evaluation API. Use Astra solely for development if you prefer to spend your local evaluation budget on a target model. For the local sponsored-name proxy, follow the [model guide](https://github.com/google-research/ple/blob/main/docs/models.md). Google Cloud's local Vertex route bills your project. For a judge, use a compatible endpoint and the same JUDGE_MODEL for every paired trial. See the [judge precedence and local network requirements](https://github.com/google-research/ple/blob/main/eval/README.md). The default pilot has only programmatic graders. Official hidden evaluation injects an approved endpoint and key.

## 4   Matched pilots

These commands are **previews**. Append `--prepare` to make a local entry snapshot without running a model. Append `--execute` instead to create the snapshot, run kit check and evaluate the two tasks. Live calls can cost money. Each created snapshot requires a unique label. Keep the label pairs below for automatic notebook comparisons.

```bash
python3 tools/run.py astra-base   --model astra --policy base
python3 tools/run.py astra-verify --model astra --policy verify
python3 tools/run.py argon-base   --model argon --policy base
python3 tools/run.py argon-verify --model argon --policy verify
python3 tools/run.py opus-base    --model opus  --policy base
python3 tools/run.py opus-verify  --model opus  --policy verify
```

Use `--tasks seismic-diaphragm-shear` for a transfer check or `--tasks all` for the full development set. Budget for the kit's smoke and MCP checks too. The runner has no monetary ceiling. Before using the paid path, set usage limits with your provider as available. If a run fails, inspect the logs and use the kit's regrade or retry instructions. Keep incomplete runs distinguishable.

## 5   What lives where

- `entry/` holds the portable Python harness. The Google server handles protocol, provider routing, MCP tools and context compaction. Edit the policy in `harness.py`. The runner copies an explicit file allowlist into a separate Git repository per experiment.
- `research/` holds the experiment design, candidate policies, log and a reference CSV. The first notebook embeds that CSV and runs independently.
- `runs/<label>/results.json` and `experiments/<label>.json` supply actual metrics and version metadata to the second notebook. Launch Jupyter from the lab folder or its notebooks directory. Notebook plots use raw score changes and compute proxies.
- `work/<label>/` is the only directory that could become the submission repository. Never publish the entire workspace or raw benchmark inputs.

## 6   Final readiness

The following is a preview of a possible final run. Pick the model and policy based on measured transfer.

```bash
python3 tools/run.py release-01 --model opus --policy joint --tasks all --final
```

With `--execute`, the final path runs the kit, generates and commits artifacts, validates them, and repeats kit check. Review the resulting readiness messages, actual commit, source, license, costs and reproducibility. No helper pushes to GitHub or submits to Kaggle. A local-only Astra profile is rejected by the final path. Recheck [current Kaggle requirements](https://www.kaggle.com/competitions/physical-engineerings-last-exam) before release. The writeup must identify the exact repository commit and actual local model and judge choices.

## Provenance and limitations

The serving code derives from Google's [custom-openai sample](https://github.com/google-research/ple/tree/40357c967e22240509792623c54ffd4a61e044d3/sample_submissions/custom-openai). See entry/NOTICE and LICENSE. The baseline is the organizers' [Pi and Claude template](https://github.com/physical-engineerings-last-exam/submission-template/blob/22c26a93a9e4974b16e4351faab0e860ff9fb24f/artifacts/manifest.json). Sources for the development workflow are linked in research/explore-policy.md. The [official agent guide](https://ple-bench.com/competition/agents) explains the build and evaluation lifecycle.

For the real local Qwen4 serving loop, see the [private pilot procedure](research/local-serving.md) and [Iteration 04 plan](research/iteration-04.md). The register experiment is opt-in. No score automatically promotes a policy.
