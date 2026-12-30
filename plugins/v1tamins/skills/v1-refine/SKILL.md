---
name: v1-refine
description: Use when refining working code through a quality pass, deslop, or hindsight rewrite. Triggers on "make this diff simpler", "reduce complexity", or "deslop".
allowed-tools:
  - Bash
  - Read
  - Edit
  - Grep
---
# Refine

Make working code simpler without changing what it does. For review comments
instead of edits use `v1-deep-review`. To cut scope or features use
`v1-bare-bones`.

## Pick the mode and target

| Mode | Use it for |
| --- | --- |
| `quality` (default) | General cleanup of a change or named files |
| `deslop` | Leftovers an agent added that do no work |
| `hindsight` | A fix that works but came out clumsy |

The target is what the user names: files, a function (`file:function`), or a
branch. Otherwise use the uncommitted diff, then the branch's changes against
its base, then the files edited most recently. Stay inside the target, except
to update callers of something you changed.

## Protect the behavior

Before editing, find the smallest test or before-and-after command that would
catch a break, and run it. Keep public interfaces, side effects, error
behavior, logging that people rely on, and comments that explain why.

If nothing can prove an edit safe, suggest it instead of making it. If a fix
does change behavior, make it only when the user asked for that, and say so.

## `quality`

Read the whole target and its callers first, then fix what has a concrete cost:

- **Reuse.** New code that repeats an existing helper, type or pattern.
- **Control flow.** Deep nesting, tangled conditions, or a function making
  several unrelated decisions.
- **Indirection.** Wrappers, options, parameters or abstractions with one use
  and no reason.
- **State.** Values stored that could be derived, updates that can leave state
  half-applied, or strings where a type exists.
- **Waste.** Repeated reads or queries, work inside loops that belongs outside,
  independent steps run one by one, or missing cleanup.
- **Dead weight.** Unused code, and tests that prove nothing or repeat another.

Prefer deleting to rearranging. Add an abstraction only when it removes real
duplication. Follow the project's idioms over general rules. Skip changes that
are only a matter of taste.

## `deslop`

Unless the user named a target, look at every line the branch added since its
base, committed or not, and nothing else. Remove a line when it:

- repeats what the code or a neighbouring helper already does
- guards against a state that types, validation or callers rule out
- narrates the next line instead of explaining a constraint
- hides a type problem behind a cast or a catch-all
- adds logging, retries, settings or layers that no caller or failure needs

Keep anything that guards a trust boundary, records a non-obvious rule, or
preserves compatibility.

## `hindsight`

Treat the first version as research.

1. Write down the root cause, the rules that must hold, and the edge cases it
   uncovered.
2. Make sure a test or repeatable check proves the fix.
3. Rebuild it from those notes in the simplest shape that fits the codebase,
   without carrying over the old structure.
4. Run the same check on both versions. Keep the first one unless the rewrite
   is clearly simpler.

## Finish

Run the check again, plus the project's formatter, types or lint for the files
you touched. Report what got simpler, any behavior change, the check and its
result, and anything worth fixing that you left alone. Don't commit or push.
