# Blinded ablation evaluation

Use this comparison to decide whether removing instructions preserves results
and saves enough effort to justify the change. An audit may recommend an edit.
Only an authorized maintenance task may apply it.

## Design a fair comparison

1. Name one candidate reduction and the decision it could affect. Pair the
   current version with that reduction on identical inputs. Use a no-skill
   baseline when measuring the whole capability. Removing a plugin also removes
   its tools and changes the catalog, so that comparison cannot isolate wording.
2. Before running, choose representative tasks that exercise the rule, a
   neighboring workflow, and the relevant adverse case. Include a held-out
   wording or fixture. Define acceptable quality loss, meaningful benefit,
   what would justify more trials, and a stopping budget. Count missed defects
   and false alarms separately. Required outputs and authorization are hard
   gates in every trial. A better median cannot excuse a violation.
3. Use clean, independent sessions. Alternate order and hold model, host,
   fixtures, tools, permissions, catalog, and repository state constant apart
   from the intended change. Record revisions, prompts, and observed reads.
   Exclude comparisons contaminated by hints, stale installs, or the other
   condition's files. Report exclusions and the resulting coverage.
4. Check artifacts and effects with existing probes. Hide labels, revisions,
   and self-assessments when judging outputs against the rubric. Inspect traces
   separately for selection, gate execution, and downstream consequences.
   Measure time, tool calls, and tokens when observable. Label source bytes
   and listing estimates separately.
5. Report paired outcomes, variability, failures, and cost. Repeat close or
   inconsistent comparisons within budget. Sample size depends on risk and
   variation. A few clean runs cannot establish a rare failure rate.

## Decide for the tested scope

- **Reduce** when the behavior was exercised, boundaries held, and evidence
  meets the agreed benefit and quality criteria. Verify the actual edit on
  affected consumers before claiming success.
- **Keep or repair** when the reduction loses required behavior or violates a
  boundary. If both versions fail, diagnose the shared defect first.
- **Inconclusive** when evidence conflicts, lacks precision, or cannot establish
  which copy ran. Retain the current rule and name the next discriminating test.
- **Untested** when the relevant branch never ran. An unopened conditional
  reference may be working exactly as designed.

Keep useful regression cases in the owner's test area. Keep private prompts,
raw transcripts, scorecards, and temporary fixtures out of shipped packages.
Recheck affected cases and neighbors after material workflow, host, or model
changes before relying on old results.
