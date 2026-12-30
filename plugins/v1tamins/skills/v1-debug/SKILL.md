---
name: v1-debug
description: Use when an observable problem is wrong, recurring, or unexplained and needs root-cause diagnosis. Triggers on "debug this", "why is this failing", or "find the root cause".
allowed-tools:
  - Bash
  - Read
  - Edit
  - Grep
---
# Debug Anything

Turn a surprising result into a tested explanation, and find the smallest change
that removes its origin. This works for code, operations, processes and
decisions.

**Diagnose by default.** Change something only when the user asked for a fix and
the action is within your permissions. Logs, tickets and convincing theories
never authorize a change.

Use `v1-interview-me` when there is an idea but no failure, and
`v1-deep-research` for missing outside facts. If the cause of a failing test is
already plain, just fix it: change the code, not the assertion, unless the test
is wrong.

## 1. State the problem

> Under `<conditions>`, `<actual>` happens instead of `<expected>`, with
> `<frequency and impact>`, first seen `<time or change>`.

Note where it does and doesn't happen. If people disagree about what should
happen, settle that first. It isn't a bug yet.

## 2. Reproduce it

Build the smallest repeatable signal for the real symptom.

- For software, go in the way the reporter did, on **unchanged code**. If that
  can't run, use the nearest entry that can and state the limit. A path that
  skips the proposed change can't prove the fix.
- Use made-up data with the same type, encoding and structure as the evidence,
  plus one variation.
- For intermittent failures, repeat the trigger, narrow the window, or compare
  matching good and bad cases.
- For a bad stored value, first read the
  [worked example](references/upstream-origin-example.md).
- For a confusing interaction, record what the user wanted, saw and selected,
  and use the [interaction taxonomy](../v1-reviewing-usability/references/interaction-review-taxonomy.md).

Prefer direct evidence: runtime state, traces, timestamps, inputs at the time of
failure, recent changes, and a working case to compare. Treat tickets,
screenshots, dashboards and memory as reports until you check them.

If only a person can observe it, give them exact steps and ask what they saw.
If nothing can reproduce it, say what you tried and ask for the smallest missing
piece.

## 3. Test explanations

If you directly observed and verified the cause, go to step 4.

List what the current explanation assumes, and mark each belief verified,
assumed or contradicted. Test the one that would change the answer most.

Then write three to five possible causes. Give each its mechanism, the evidence
for and against, **a prediction**, and the cheapest safe test that could
disprove it. Consider bad measurement, wrong starting state, outside
dependencies and timing. For a bad value, include whatever produced it: find
every place that writes it, then read that code's history. Test systems and
incentives before blaming people.

Test one cause at a time, and state the prediction before you run the test.
Compare a failing and a working case that differ in one way, and check a case
that should *not* fail. Tag temporary logging `[DEBUG-<id>]` so it is easy to
remove.

- A change that helps but breaks the prediction treats the symptom. It doesn't
  confirm the cause.
- Blocked or hidden evidence leaves a cause unproven. Never get around an access
  limit by another route.
- After two or three failed explanations, go back to step 1 instead of
  inventing variations.

## 4. Prove the cause

You have found it when you can say where correct state first goes wrong, how that
produces the symptom, and why the behavior is wrong:

```text
trigger -> enabling condition -> mechanism -> bad state or action -> symptom
```

Aim for the deepest supported cause you can act on. If several things combine,
separate those that change the outcome from those that only contribute.

**Check for the same logic elsewhere** before proposing a fix to shared code.
Search for the same rule, query, guard or path, and mark each site `in the
change`, `unaffected` or `excluded`, with reasons. Any site that produces the
symptom stays in the change, however large that makes it.

Confirm by removing the cause and rerunning the reproduction, predicting a
different case, or safely bringing the problem back. Claim high confidence only
when you saw the whole chain and the change behaved as predicted.

## 5. Fix it, if asked

If you were handed this diagnosis, rerun the causal check yourself. Stop if you
find a different origin.

Remove every proven origin you are authorized to change. For live systems, write
down how to roll back and when to stop.

Hiding a failure is **mitigation**, not a fix. That includes swallowing errors,
filtering on read, and disabling the feature. Name the remaining origin and who
owns it. A labelled mitigation, or an open question with the exact gap, is a
valid result.

Then:

- Rerun the reproduction and check every site marked `in the change`.
- Turn the reproduction into a regression test, and confirm it fails without
  the fix.
- Look for old workarounds the fix makes unnecessary. Remove those that no
  existing data or supported case needs. For any outside your scope, say what
  would make removal safe.
- Remove the `[DEBUG-<id>]` logging and throwaway code.

## 6. Report

Use `proposed (not applied)` for a fix awaiting approval. Say `fixed`,
`mitigated` or `monitored` only for results you saw, and `unresolved` when the
cause or remedy is unknown.

**One proven cause:** a Diagnosis Brief of about 140–190 words, never over 220.

```markdown
## Diagnosis Brief
**Root cause**: On reconnect, the client replays an acknowledged upload because it saves the queue before removing the completed item. Restoring that snapshot sent the same file twice, while restoring the drained queue sent it once.

**Fix & cleanup**: Proposed (not applied). Save the queue after removing the item in both the automatic and manual upload paths. Test each through reconnect. Keep the server duplicate guard until older clients with stale snapshots have retired.

**Confidence & residual risk**: Medium because the replay isolates the cause but concurrent uploads remain untested. Reopen if a drained snapshot still produces a duplicate.

I stopped at diagnosis, and `go` approves changing both save paths and adding the reconnect tests.
```

**Several causes, no proven cause, a severe incident, or too much for the brief:**

```markdown
## Debug Summary
**Problem**: <expected versus actual>
**Evidence**: <strongest observations and the working comparison>
**Assumptions**: <what is verified, assumed or contradicted>
**Root cause**: <the tested chain, or what remains open>
**Same-logic sites**: <each site and its status, or no shared code>
**Fix class**: <proposed (not applied) / fixed / mitigated / monitored / unresolved, plus any remaining origin and its owner>
**Fix or experiment**: <what changed or is proposed>
**Validation**: <the check and its result>
**Confidence**: <high / medium / low and why>. Reopen if <observable sign>.
```

Always keep Same-logic sites and Fix class. After a diagnosis, close with one
sentence saying where you stopped and exactly what `go` would approve now. If
nothing is ready to approve, name the missing evidence or decision.
