# Writing a PRD or spec

Write one document that someone can build from without guessing.

## Before you write

Read the whole request, including linked designs and images. For a ticket or
issue, use the route the project documents. If there isn't one, use a tool you
have, such as `gh issue view <url>`, or ask for the text. Then read the code the
request touches.

Draft straight away unless a gap would stop someone building it. If so, ask about
that gap first, in one batch. Missing customer evidence isn't such a gap. Label
what you assumed and list what nobody has decided.

If you were given a document to improve, keep its structure and say what you
changed.

## Template

Drop any section that has nothing to say.

```markdown
# <Title>

## What and why
<The problem, who has it, and what changes for them>

## Customer evidence
<Who asked, what triggers the need, what they do today, what could stop them
switching, and what would show it worked>

## What it does
- <Something the user can see or do>

## How people will understand it
- Objects: <the things the user works with>
- States: <including empty, pending, failed and done>
- Actions: <what they can do to each object, and who is allowed to>
- Feedback: <how they know an action worked, failed or is still running>
- Constraints: <invalid, dangerous or impossible actions the product prevents>

## Acceptance criteria
- [ ] <A result someone can check>

## Technical requirements
<Data, interfaces, integrations, migration and limits that are already decided
or that the code imposes>

## Out of scope

## Risks and dependencies

## Assumptions and open decisions
- <What you assumed, or what is undecided and who can settle it>

## References
<Tickets, designs and captioned images>
```

## Check it

- Every acceptance criterion can pass or fail. Replace words like "fast" and
  "easy" with a result someone can see or measure.
- Likely slips, invalid input, errors and destructive actions each say what the
  user sees and how they recover.
- Nothing important relies on the user's memory. Modes, ownership and work in
  progress are visible.
- When there is customer evidence, the scope follows from it.

Return the draft. Put it on a ticket or issue only when the user asks, using the
route the project documents. Add it as a comment, and replace the text that is
already there only if they say so. Then read it back and give the link.
