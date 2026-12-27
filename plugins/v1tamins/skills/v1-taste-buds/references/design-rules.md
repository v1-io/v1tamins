# Choosing rules for recurring UI

Take one real example through the design. Trace a working component to
the styles that give it meaning. Reuse a role before adding one. When two
systems suggest different scales or grids, keep the project's. If there
is none, choose one for the direction and use it throughout. The example
below works offline. Its values belong to this example alone.

## Example: a radio host queues music

The host scans for the next track while controlling the one on air.
Use the same track in the queue and in search to settle the rules.

| Role | Shared rule | What can change |
| --- | --- | --- |
| Track title | The track row sets 16 px, weight 600, 22 px line height. | Wrap long names. A title heading the detail page can use the page heading style. |
| Artist | The row uses the small gap (4 px) below the title. The list leaves the larger gap (16 px) between tracks. | Omit the artist and its gap together when unknown. |
| Duration | Align the end of the time column. Use tabular digits. | When columns crowd the title, put duration beside the artist and let the pair wrap. |
| Playback | Keep the playing title, state and playback control together, ahead of the queue on narrow screens. | Let the queue grow and scroll. On wide screens the player can sit alongside it. |

Swap the two gaps and an artist appears to belong to the next track,
even though every value is on the scale. Check the visible distances:
padding on both rows can add to a list gap.
See [Atlassian on proximity](https://atlassian.design/foundations/spacing/)
and [Carbon on spacing](https://www.carbondesignsystem.com/building-blocks/foundations/spacing/overview).

## What should change together?

Trace what would change if track titles grew a size. Search and queue
titles should follow. An unrelated status should stay put. Share a type
style if appropriate, but keep track selectors off the status. Likewise a
decorative divider and a field boundary can start with the same colour
and need different contrast in a second theme. Use the project's tokens
for their respective purposes.
See [Fluent on token roles](https://fluent2.microsoft.design/design-tokens)
and [Apple on hierarchy and larger text](https://developer.apple.com/design/human-interface-guidelines/layout).

## What changes when space runs out?

Subtract navigation, gutters and fixed controls from the available space.
Try a long title with its actual metadata in what remains. A separate
24 px line for each duration costs 144 px across six rows. Reflow the
short facts together where they fit. Let rows grow when text wraps or
people enlarge it. If list and detail split into separate views, keep
the selection and a way back.
See [Ant Design on grids](https://ant.design/components/grid/) and
[Material's adaptive layouts](https://developer.android.com/develop/ui/compose/layouts/adaptive/canonical-layouts).

## Does the control stay put?

Try both “Play” and “Pause” with their status text. A full-width button
can work on narrow screens. For a compact button, the two labels can
share one grid cell. Keep the inactive label in the layout with
`visibility: hidden`. A label with `display: none` contributes no width.
Compare the button's bounds before and after activation and check that
only the current action is visible and announced.
