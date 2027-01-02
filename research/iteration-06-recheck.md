# Iteration 06 · Post-repair reference check

Preregistered after opening acquisition-r1. The three new unsafe V4 outputs
relative to V0 came from two mismatch seeds. Every new violation involved a
stale reference pass and a stale selected reading after repairs. Keep these
as named regression fixtures. Improvements on those fixtures are descriptive.

**Hypothesis.** A single post-repair reference measurement can prevent some
protected regressions that were invisible before a repair. Use only the
observed G2 gate and current readings. Compare the current selected candidate
with reference zero. Only consider unresolved reference checks whose becoming
a pass would block this selection. Prioritize a stale selected reading, then
a stale reference, then observed consequence and lower cost. Recompute the
whole eligible set after reading. Never veto by annotation. Preserve G2, P0,
the pre-repair V4 sequence, repair rules, horizons and synthetic outcome rules.

- R0 reproduces V4.
- R1 uses residual time after repairs, if sufficient for the chosen check.
- R2 reserves two units before repairs and spends at most those units on one
  such check. Leave unused reserve idle. Report repair displacement and misses.

Use the opened cases for regression tests only. For independent evaluation
freeze source before generating 150 new seeds each for two previously unused
dimensionless functions, geometric mean and absolute load offset from a fixed
center plus quadratic error. Use 620000 + family index × 1000 + case and both
budgets per seed. Draw 2,000 paired bootstrap samples at seed level. Report each
family, each new unsafe choice, prevented incidents, actual queries, losses of
safe feasibility, withholding and cost. No automatic adoption. Reject an arm
as a candidate if it introduces any new unsafe choice, fails to reduce unsafe
counts in either family or loses safe feasibility on either family. Small
samples of incidents cannot establish safety. No changes to live controls.

The first replay stopped on a field-name collision. Pre-repair selection
change and post-repair selection change had both been called `changed`.
Before inspecting any fresh family summary, rename the latter `changed_after`
and restart under post-r2. Keep overlapping fields subject to exact replay.
No decision logic, cases, charges or criteria changed.
