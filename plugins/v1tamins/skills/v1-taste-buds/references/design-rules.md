# Choosing rules for recurring UI

Start with the relationship the viewer needs to see. Use the project's
components and scale. If the project has no scale, choose one small set of
values for the chosen direction. These examples illustrate decisions you can
make offline. The links give background.

## What belongs together?

Keep a label closer to its value than to the next label. Repeat the same
gaps for peers. For example, a track list might put 4 px between title and
artist and 16 px between tracks. Swap those gaps and the artist appears to
belong to the next track, even though every value is on the scale.
See [Atlassian on proximity](https://atlassian.design/foundations/spacing/)
and [Carbon on spacing](https://www.carbondesignsystem.com/building-blocks/foundations/spacing/overview).

## What should people recognise again?

Reuse a track's title style when it appears in a second list, such as
search results. On its own detail page the same title can be larger
because it now heads the page. At the same density, reuse control padding
and minimum row height. Let a row grow when text wraps. If an icon looks
off centre, check the space inside its artwork before changing the whole row.
See [Apple on hierarchy and larger text](https://developer.apple.com/design/human-interface-guidelines/layout)
and [Fluent on alignment](https://fluent2.microsoft.design/layout).

## How much needs to fit?

On a task screen, try the shortest useful sequence with real content.
If a frequent action follows a growing list, it can disappear as rows
accumulate. Put it beside the information it acts on. Keep a final action
that requires reading the whole list at the end.

## What changes when the space changes?

Line up the columns people compare. Pick the content width and gutters
that keep those columns legible. Try a long real entry. Where the columns
stop fitting, move secondary details beneath their label or show list and
detail separately. Preserve the selected item and a way back to the list.
See [Ant Design on grids](https://ant.design/components/grid/) and
[Material's adaptive layouts](https://developer.android.com/develop/ui/compose/layouts/adaptive/canonical-layouts).
