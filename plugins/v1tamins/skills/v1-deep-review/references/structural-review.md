# Structural review rubric

Ask one question of every meaningful change: **does this leave the codebase
easier to change?** Passing tests don't settle it.

A structural finding must name four things: the problem, the future change or
reader task it makes harder, the simpler shape that should replace it, and how
to prove behavior stays the same. Without all four, leave it out. Prefer a few
strong findings to a long list.

## What to look for

1. **A simpler framing.** Look first for a change of model that makes whole
   branches, modes, helpers or layers disappear. Moving complexity around
   doesn't count.
2. **Tangled branching.** Special cases bolted onto unrelated paths, new flags or
   nullable modes, or repeated conditions that point to a missing model.
3. **Wrong home.** Feature logic in shared code, details leaking through an API,
   or a new helper where the codebase already has one.
4. **Shallow modules.** Pass-through wrappers, or interfaces as complex as what
   they hide. Prefer a few deep modules to many thin ones.
5. **Unclear boundaries.** Casts, `any`, needless optional values, or silent
   fallbacks that hide a rule the types should state.
6. **Avoidable errors.** Error branches that exist only because ownership or
   state is unclear. Redesign so the error can't happen.
7. **Fragile order.** Updates that can stop half-applied, or independent work
   run in sequence when parallel would be simpler.
8. **Growing files.** A change that pushes a file past 1,000 lines when the new
   part could stand alone.
9. **Cleverness.** Generic or "magic" handling that hides a simple assumption.

Good fixes delete a layer, move logic to the module that owns the idea, replace
condition chains with a typed model, separate coordination from business rules,
or reuse the existing helper. "Rename this" is not a fix for a structural problem.

## What blocks

Treat these as blocking unless the author gives a good reason:

- a clear simplification was missed and much avoidable complexity stays;
- a file crosses 1,000 lines because of this change;
- special-case branches tangle an existing flow;
- feature checks are scattered through shared code;
- a wrapper, abstraction or cast-heavy contract isn't earning its place;
- an existing helper is duplicated or logic sits in the wrong layer.

## Finding format

```markdown
[ID] [Severity] file:line - Short title
Bar: Structure
Disposition: Blocking | Nonblocking
Problem: which concept, branch, boundary or file got worse
Change cost: what becomes harder
Rewrite path: the simpler shape to use
Proof: the test or check that should still pass
Confidence: N/5
```

Say it directly: "This adds another special case to a busy flow. Keep the
behavior, but move it behind its own type so these three branches go away."
