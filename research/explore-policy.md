# Explore a PLE policy

This project-local procedure adapts the experimental method in [the ImageNet seed](https://trinkle23897.github.io/beating-neural-nets/prompts/imagenet/6.3/seed.md) and [explore-policy](https://trinkle23897.github.io/beating-neural-nets/prompts/imagenet/6.3/original/explore-policy/SKILL.md). The ImageNet restrictions on data fitting, hardware and model size belong to that experiment. PLE has its own rules.

## Two records

Record a **runtime observation** as an input category, available evidence, action, resulting file or check state and project-independent failure label. Separately record a **development decision** as a hypothesis, predicted disagreement, experiment, observed changes, counterexample and keep, revise, combine or discard decision. Keep inputs and raw task contents out of the log.

## One iteration

1. Choose a recurring error and a nearby success. Explain what distinction the existing program loses. Mark what is reproducible, hypothesized or still unknown.
2. Write down five genuinely different decisions that could address this failure family before testing them. See ideas.md. A threshold tweak alone does not qualify. Each proposal needs a concrete case on which two policies behave differently and a result that would change the decision.
3. Prefer a cheap controlled test where predictions differ. For an invariant transformation such as an equivalent unit conversion, prove the expected result is unchanged. For an adverse mutation, choose one that changes the correct answer. Reject mutants that might still be valid. Test at least one mechanism that breaks a shared assumption.
4. Compare on identical inputs and record both corrected and newly broken cases. With continuous scores, report signed differences and ties separately. Run at least two evidence-driven rounds when feasible. After two tuning-only iterations, stop tuning and test an alternative explanation.
5. Try removing the new rule or combining complementary rules. Check whether the improvement persists on the reserved task and another model. Preserve failed experiments. Stop adding complexity when its benefit disappears under the matched comparison.
6. Freeze the exact candidate before broad testing. Write one transferable next-experiment rule with its trigger, evidence and known limitation. Never mutate the frozen trial or carry state between hidden tasks.
