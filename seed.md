# First Codex session

Act as the engineer developing an executable PLE policy. Investigate one question first. When an agent validates the numbers it intended to export, how often can a bad file survive? Test whether re-reading the delivered file catches more errors for the same model.

Read AGENTS.md, research/design.md and research/explore-policy.md. Inspect entry/harness.py, the call sites in entry/serve.py and the tests. Keep a baseline intact. Use the project notebook outputs as historical context only. Never compare a new harness against the reference as a causal experiment.

## Start offline

1. Check the local environment without reading secret values. Report WSL, Docker, uv, Harbor, available disk and Git status. Run the control script, the offline tests and two dry-run profiles. If Docker is missing, continue with the offline stages.
2. Read research/ideas.md. Before editing the runtime, append one additional hypothesis that challenges the assumption shared by the supplied policies. Include a discriminating control and a rejection criterion.
3. Reproduce the stale-value failure and locate the smallest point where a working value and an exported one diverge. Add a negative and a matched valid control, including a case where re-reading the correct number still uses the wrong source revision. Preserve the original controls.
4. Implement the smallest *general* improvement and an ablation. One option is a bounded JSON read-back tool that takes a path, field locator, separately sourced unit and constraint. Read the submitted artifact via the evaluator, never from the host. Keep tool failures recoverable. Do not hardcode the probe schema or the PLE task names in the runtime. Test malformed input, unsupported units and fresh-session isolation.
5. Run paired controls. If a new rule improves the pass rate, remove it once to verify the attribution. Write the two observation and decision records to research/log.md. Use that evidence to choose the second structural change or explain the strongest counterexample. Document one transferable lesson and its boundary.

## Move to live PLE only when configured and funded

Follow the run plan in research/design.md. First collect base and verify on the two pilot tasks. Keep the model, judge, task revision and budget matched. Review neither held-out transfer output nor hidden data during early tuning. Repeat a promising comparison on a target model early. Save measured score, cost proxy, repairs, regressions and uncertainty separately for each family. Inspect the actual serialized deliverable in the permitted dev environment, avoiding assumptions about a failure's cause.

End with the modified files, validated observations, unresolved failures, next discriminating experiment and cost to date. Leave external publication and competition submission to the participant.
