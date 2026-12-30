# Study design

**Question.** Does a policy that checks the saved artifact and surfaces unresolved limits improve task scores enough to justify extra tool calls? Does that effect persist after a model switch?

## Runtime interventions

| Profile | Added capability | Matched contrast |
|---|---|---|
| base | Adapted Google custom-openai agent with ordinary file, shell and MCP tools | Within-model reference |
| memory | Sourced facts, conflict flags, bounded recall after compaction | memory − base |
| verify | Basic file inspection, numerical limits and at most two review prompts | verify − base |
| joint | Memory and checks together | joint − verify |
| adaptive | Joint plus probe ranking and prompts for recorded conflicts | adaptive − joint |

Memory preserves up to 64 records and surfaces 16, prioritizing unresolved facts. It adds a summary to the original compaction algorithm. Measure whether input tokens fall or increase. The checker supports only listed units, basic archive and file-integrity tests, and explicit arithmetic comparisons. It cannot certify engineering correctness or automatically find all missing files. An edit or shell call conservatively marks previous file checks stale.

The adaptive tool accepts probability, loss and cost estimates for binary ambiguities. Its ranking is expected loss avoided per cost under perfect observation and symmetric error penalties. It returns binary entropy separately. The formula does not estimate actual mutual information from a learned distribution. Choosing to use the tool is still up to the runtime model. Verify that calls occurred before interpreting changes. The profile bundles ranking and conflict review, so use another ablation to isolate either.

## Experiment order

1. Reproduce offline controls. The model-free controls are useful only for testing mechanisms.
2. Run the two **checks-only** pilot tasks, wind diaphragm shear and cooling-system life-cycle cost. Use labels `astra-base` and `astra-verify` for Astra or the corresponding Argon or Opus labels. Investigate one repair and one regression before increasing scope. The starter's recorded scores for these tasks are 31.59% and 69.25%.
3. Repeat the same intervention early on Argon or Opus. If this changes the sign of the effect, inspect differences in tool calling, output truncation and constraint extraction. Avoid assuming the best Astra policy transfers.
4. Reserve seismic diaphragm shear as the first transfer test and keep the offset routing task out of routing development. These are development tasks whose historical scores are public. Call them reserved for new changes only. Include a rubric task and a mixed-grading task before the full run. For tasks that use a judge, pin the same actual judge across comparisons.
5. Freeze the chosen policy. Compare at least two model families across the 29 development tasks for the writeup, subject to resources. Make a score versus compute figure, failure breakdown and architecture diagram. Analyze a real engineering trajectory. Report any partial coverage, judge differences or approximate local measurements. Average repeats within each task before aggregating. Never count an unmeasured run as a measured zero.
6. Choose one eligible model for the final commit. Regenerate the full artifact directory from the frozen configuration when resources allow. Kaggle permits documented local-model development artifacts under its stated conditions. This helper implements the conservative same-model path for final runs. Do not substitute the template's results or edit artifacts by hand.

## Costs and timing

The runner uses one concurrent task at a time. A six-hour task cap does not bound dollars. Smoke tests, retries, the judge and final runs may all incur charges. Check API billing controls and pilot runtimes before scaling. The default schedule maximizes compatibility with a laptop. Use measured runtime and machine resources to plan parallelism. If time is short, prioritize the full dev run over additional variants.

## What to save

Store policy decisions and generalized failure categories in the private research log. Retain only permitted dev materials locally. Each run's results.json and experiments metadata are inputs to the second notebook. For the Kaggle entry, review the final Git snapshot, including kit-generated files and the 40-character SHA. Use the Kaggle Writeups interface. Confirm latest requirements on the live page.
