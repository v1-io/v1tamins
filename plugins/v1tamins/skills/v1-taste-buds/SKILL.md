---
name: v1-taste-buds
description: Design, build, restyle, or critique visual work on web UI, slides, diagrams, and graphics. Use for frontend changes such as adding a section, control, or state.
---

# Taste Buds

Design and refine what people see and use: pages, app screens, components,
standalone HTML, slides, diagrams, and graphics. The person supplies the taste.
This workflow supplies the process, the options to choose from, and the floor.

Three rules outrank everything below:

1. **What exists wins.** The project's design system, required brand, and
   explicit brief set the constraints for this work.
2. **The person picks the look.** When the look is open, run a tasting and let
   them choose unless they delegate the decision. A report, a document, or an
   explainer page is the exception: finish one.
3. **Judge the rendered result.** Look at what was built, at the sizes it ships
   at, before you call it done.

## Choose the workflow

- **Build or change a visual surface:** follow steps 1 to 6.
- **Critique without editing:** read [critique.md](references/critique.md) and
  follow it in place of steps 2 to 6.
- **Slides, diagrams, charts, graphics, documents, or a page to share:** read
  [other-media.md](references/other-media.md) after step 1. It adapts the
  tasting, the floor, and the viewing sizes to each medium, and says how to
  deliver a page.

Hand off when another skill owns the question:

- `v1-reviewing-usability` when the question is whether a user can complete a
  flow and recover from mistakes.
- `v1-reviewing-data-graphics` when an existing chart or dashboard may mislead.
- `v1-explainer-video` owns narrated animation. Supply its visual decisions
  from this skill; it keeps the overall result.

Native iOS and Android platform conventions are outside this skill. Apply the
floor to such screens and say that platform guidance was not applied.

## 1. Read what exists

Before any visual decision, read the project's visual truth: a `DESIGN.md` or
other design document, token and theme files, the component library, brand
assets, and two or three neighbouring screens or slides. If token values and
design prose disagree, report the conflict and use the tokens until the
person decides. Then name the case.

| Case | Evidence | What you do |
| --- | --- | --- |
| **Existing system** | Tokens, components, or a design document | Build with its components and tokens. Add a new colour, font, radius, or spacing value only as a new token, and say that you added it. |
| **Undocumented look** | Consistent styling in the code, no document | Inherit it. Match the neighbours. |
| **Open look** | Nothing to inherit, or the person asked for a new look | Run a tasting in step 3. |

When `DESIGN.md` is absent, check the code and neighbouring surfaces. Inherit
any consistent styling you find. A blank project with no design guidance or
style to inherit has an open look. A new section, component, or state inherits
its existing surface. A redesign keeps the content, function, and brand
commitments while replacing the look.

Check the brief and project for a brand guide, asset folder, or named style
reference. Carry a required or established brand through every variant unless
the brief opens the brand decision. For new work with an open look, an
available brand can be one direction to compare in step 3. If a required
source is unreadable, ask for a usable copy or permission to proceed without
it before building.

Name the surface's job. It sets how much expression the surface can carry.

- **Decide:** the viewer decides and acts. Landing pages, pricing, pitch
  slides. Expression earns attention here.
- **Do:** the viewer completes a task. App screens, dashboards, forms,
  settings. Density, consistency, and familiar patterns outrank expression.
- **Understand:** the viewer learns something. Docs, reports, diagrams,
  teaching slides. Structure and reading comfort come first.

Judge the surface, not the product. A developer tool's landing page is Decide.
A fashion brand's help page is Understand.

## 2. Settle the brief

Write four lines: the subject, the audience, the one thing the viewer should do
or understand, and the real content available (copy, data, images, product
screenshots). Take them from the request and the project first.

Ask only for a missing item that would change the result. Ask once, at most
three questions, about the product and its audience. When nobody can answer,
state your assumptions at the top of the report and continue.

Design with the real content, including its worst cases: a long name, an empty
list, a very large number. Mark any value you had to assume.

Translate requests like "make it premium" into an observable improvement
for this audience. For example, a dispatcher can compare departure times
down one column and find the late service without relying on colour.

For web UI, find a working example of each recurring role. Read
[design-rules.md](references/design-rules.md) before designing a new look
or filling a gap in grouping, type, density, layout or control states.
Borrow the principle and express it in the project's system.

Name what belongs in the first viewport. On a Do surface, start narrow.
Which facts and action must be visible together? Try the full navigation,
repeated rows and wrapped labels at a realistic height. Keep independent
actions clear of a growing list. Leave an action that requires reviewing
the list at the end. Open reference pages on their content. Use a hero
when it helps someone understand an offer or decide what to do.

### Plan imagery

Use imagery when it shows the subject, explains an idea, or helps set the
scene. Start with suitable images from the person or project. If none fit, use
the host's available, authorized image-generation tool to make an original
photo-style illustration or artwork. Use authentic assets when the page needs
to show a real product, person, or result accurately.

Before sourcing or generating, choose the image's role, aspect ratio, and
subject placement for the intended crops. Leave clear space where text will
overlay it. Use only material authorized for the tool. Follow the project's
asset conventions. Use project-relative references or embed the image when
shipping a self-contained file. If generation is unavailable or unsuitable,
use suitable local artwork or keep the layout clear without an image. Label
any temporary stand-in.

## 3. Open look: run a tasting

Run a tasting only for an open look. Skip it for the other two cases and for a
change too small to have a look, such as one state or a spacing fix. Unless the
person asks for options, skip it for a report, a document, or an explainer page
too. People want to read those, not choose between them.

Read [tasting.md](references/tasting.md). Build three structurally different
variants (five at most) with the same real content, even when the person
delegates the pick. Written directions alone do not count. The person can
choose one or combine parts of several.

After you write the variant directions and before you build them, read
[defaults.md](references/defaults.md) and compare. Where a direction matches a
listed default on an axis the brief left free, change that axis to something
this subject justifies.

Before handoff, render each variant at a narrow shipping size and a typical
size (320 px and desktop for web). Check for clipping and sideways scroll,
test any switcher, and fix failures. If rendering is unavailable, mark
the preview visually unverified.

Show the preview and stop for the person's pick unless one of these applies:

- **Delegated choice:** compare the built options against the first-screen
  goal. Explain the deciding tradeoff and keep only the winner in the result.
- **Explicitly unattended without delegation:** continue with a provisional
  choice. Explain why and keep the comparison available, marked awaiting a pick.

## 4. Plan, then build

Before coding the result, write a short plan for the changed surface.
Use the project or chosen variant as the starting point:

- **Tokens:** list the existing tokens and components you will use. For a
  new system, choose 4 to 6 named colours with values, type families and
  roles, and a spacing and radius scale.
- **Recurring elements:** for each role, name the existing component, style
  or token that owns it and what can vary. Reuse that source wherever the
  role recurs. Two roles can share a value today and change independently
  tomorrow. For gaps in the system, specify the type size, weight and line
  height, grouping gaps or row padding and minimum height as relevant.
- **Layout:** sketch or describe the narrow and wide arrangements, including
  shared edges, gutters and width limits. Say what moves, wraps or collapses
  as space runs out and how the main action or takeaway stays available.
- **Focus:** the one memorable element (Decide), the primary task path (Do), or
  the reading order (Understand).

When applying a brand, note the source, logo and usage rules, colour roles,
typefaces, and imagery treatment. Mark any inferred choices. Use verified
assets and report gaps. Check the rendered result against the brand note
alongside the brief and layout.

Review the plan once against the brief. Make the composition, imagery and
emphasis specific to the subject. Keep familiar controls and navigation
predictable. Put the expression in one element and keep everything around
it quiet. Then build, to the floor.

## The floor

Every result meets these, whatever its look:

- **States:** design hover, focus, active and disabled states for controls
  and loading, empty and error states for data. Show status when it changes
  what the person can do. Animate it only while a process runs. For a
  reversible action, size the layout for both labels and the accompanying
  status. Reserve space for the longer combination or stack both states
  at the same width so the target stays put.
- **Sizes:** the layout holds from 320 px wide to a large desktop, with no
  sideways scroll and no clipped or overflowing text.
- **Contrast:** normal text at 4.5:1 or better, large text and meaningful
  icons and graphics at 3:1 or better. For an enabled control, identify
  the cue needed to find it or see its state (an empty field's edge, a
  check or a focus ring). Check authored non-text cues at 3:1 against the
  adjacent surface in that state. Compute ratios from the rendered colours.
  Decorative lines can be quieter.
- **Keyboard:** every control is reachable in a sensible order and shows a
  visible focus ring.
- **Motion:** motion answers the viewer's action or marks one moment, and it
  turns off under the reduced-motion setting. Scrolling moves the page at the
  viewer's speed: no scroll hijacking, and no parallax unless the motion is
  the content.
- **Type:** aim for 45 to 80 characters per line of body prose where space
  allows. In narrow columns, let lines wrap shorter at a readable body size.
  Never shrink text to hit the range. Use clear size steps between levels
  and two type families at most.
- **Copy:** a button names its action ("Save changes"). An action keeps one
  name through the whole flow. An error says what happened and how to fix it.
  An empty state says what to do next. Copy serves the viewer's task: it
  never repeats the brief, describes how the thing was built, restates what
  the screen already shows, or turns a data field name into a label. Keep a
  fact about how the product works only when the viewer needs it to trust or
  act ("Files stay on your device"). A hint does not repeat its button, and a
  disabled button keeps its action name.
- **Semantics:** real headings, labels, buttons, and image descriptions.
- **Tokens:** components take colour, spacing, and radius from tokens, and
  icons from one icon set.

## 5. Look at it

Render the result and view it with the host's browser or screenshot tool at
about 375 px and 1440 px wide, plus 320 px for overflow. Capture only the
surface you are working on. Ask before you capture a page that shows another
person's data.

For whole pages, check the first screen against step 2 at normal viewport
height on narrow and wide screens. A full-page image hides where the screen
ends. Check the whole target and its context against the visible edges,
including fixed UI. If they miss, change the order or reflow secondary
facts before shrinking repeated gaps. Preserve readable text and usable
targets. Scroll and tab through later sections to check focus and hierarchy.
Check that each image keeps its subject visible and overlaid text legible at
the intended crops.

At each changed layout transition, try long content just below and above
the point where the arrangement switches. Check for lost actions and
clipping as well as overflow. At the narrowest width, operate reversible
controls both ways and check that the target and focus stay in place.

For repeated UI, compare peers within the screen and on a neighbouring
screen when one exists. Match content, available width and state. Check
type, grouping, alignment and control sizes against the plan using computed
styles and bounds where available. Then vary one relevant condition,
such as growing the list or clearing the field. Keep differences explained
by the task, state or space. Fix unexplained drift at its source and
recheck the changed and original uses.

When the change adds a screen or a flow and a browser is available, hand the
walk-through to a fresh subagent running `v1-reviewing-usability` in its
fresh-eyes mode. Send only the handoff that mode lists, never the brief or the
code, and fix what it finds in the rounds below. When the host has no
subagents, walk the paths yourself and report that the walk-through was not
done with fresh eyes. For a smaller change on a Do surface, complete the
primary task in the rendered UI yourself: click through it, enter data, and
reach the empty and error states.

Check in this order: the brief (required content present, main action or
takeaway findable in seconds), the plan (tokens and layout as committed), each
floor line, then every element and visible string. For each one, say what it
tells the viewer or lets them do. Delete what has no answer unless the brief or
the project's look explains it, then compare what remains with
[defaults.md](references/defaults.md). Run this last check on every change,
including a single section, control, or state. Report a problem only when you
can point to the element and say what you observe.

Fix one kind of problem per round, render again, and look again, because a fix
in one place moves things elsewhere. Stop after three rounds and report what
remains.

Run the checks the project already has: lint, accessibility tests, token lint.
When a check or a render is unavailable, skip it and say so. A result nobody
rendered is reported as visually unverified, with a list of what the person
should look at.

## 6. Record what was decided

Read [design-memory.md](references/design-memory.md) after a final pick
(including a delegated one), a visual correction, or a change to
something a design document describes. Propose the record. Write only what the
person approves.

## Done when

- The case and the job are named, and the existing system was respected or the
  report names the pick or says it is pending.
- The rendered result was viewed at its shipping sizes, or the report says it
  is visually unverified.
- Every floor line was checked, with each failure fixed or listed, and every
  element and visible string has a stated purpose.
- After a pick, the other variants and any switcher are gone. Before a pick,
  they are clearly marked as awaiting one.
- The report says what was built, what was checked and how, what remains, and
  which assumptions were made. For a new screen or flow, it ends with two or
  three concrete tasks for the person to try themselves.
