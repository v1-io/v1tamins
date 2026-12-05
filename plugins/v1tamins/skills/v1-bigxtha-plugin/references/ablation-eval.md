# Blinded ablation evaluation

Use this protocol after mechanically enforceable validation and deterministic
generation/mutation have moved into code, types, linters, self-describing CLIs,
or tests and dead restatements are deleted. Run it when you need empirical proof
that remaining instructions or skills improve real outcomes enough to justify
their context cost.

## Protocol

1. **Select tasks and an objective rubric.** Pick 1 to 2 representative real
   tasks from the target repository with an objective scoring rubric and
   automated probe or stress tests.
2. **Pre-register the prune rule before running.** Commit to the keep threshold
   upfront—for example, drop the larger text set unless its median rubric score
   beats the smaller set by a defined margin without regressing automated
   probes.
3. **Run clean isolated replicates.** Execute 3 fresh, isolated replicates per
   condition on clean commits or worktrees that differ **only** in the text
   under test:
   - **A:** full current instructions and skills
   - **B:** domain-only or trimmed instructions
   - **C:** minimal root instructions only (zero extra skills or extra docs)

   Hold the model, tooling, fixtures, permissions, and repository code constant
   across conditions.
4. **Audit transcripts for leaks, actual opens, and missing writers.** Inspect
   execution traces to verify which instructions, references, and skills were
   genuinely opened versus merely listed in system context. Flag ambient or
   cached plugin leaks, harness hints that contaminate a condition, throwaway
   inline scripts written by the agent to assemble or splice governed artifacts,
   and repeated validator rejections on mechanical formatting—treat the last two
   as missing generator/mutator defects rather than passing recoveries.
5. **Grade blinded outputs only.** Strip branch names, commit SHAs, condition
   labels, and self-reported summaries before grading. Combine automated probe
   tests with a separate judge model grading only the diffs and built artifacts.
6. **Report the scorecard and act.** Report condition scores, which docs or
   skills were never opened, and where extra text helped or hurt. Delete
   exercised text that fails the pre-registered prune rule. Convert recurring
   failure modes into deterministic generators/mutators, tests, types, or
   linters—never new prose patches.

## Scope guardrails

- **Untested is not dead.** If a skill, verification workflow, or conditional
  reference was not exercised by the 1 to 2 chosen benchmark tasks, classify it
  as `untested` rather than unused. Never delete an on-demand capability solely
  because a narrow task sample did not open it; scope pruning to surfaces the
  eval actually tested.
- **Measure the real runtime surface.** Include runtime-loaded skill bundles and
  shared references that actually consume tokens during real runs, not just
  root `AGENTS.md` or `CLAUDE.md`.
- **Keep eval artifacts out of shipped packages.** Store throwaway harnesses,
  transcripts, and raw scorecards outside distributed plugin boundaries, and
  remove temporary eval scaffolding once the pruning decision lands.
