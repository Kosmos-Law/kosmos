# The row is the target (2026-11-30)

Kosmos's tables grew up on the late-2000s convention: one cell's text is
a link, in the link colour, and that colour is the only sign of what a
click does. The Genmaicha theme, which sets names in a table in the ink,
took the colour away and left nothing behind. On the settlement table
the one link was the **Type** cell, and there was no way to tell. The
same holds wherever a table picked an arbitrary cell (a date, a
nickname, a status) to carry the click, and on phones it went further:
the card's stretched link is whatever cell is marked `card-desc`, which
on the matters list is the work status, so tapping a matter's card
opened the status editor rather than the matter.

## Decision

Every cell in a table row has one of three roles, and its look says
which:

- **The primary: the row opens its item.** One element per row, marked
  `.row-primary`, is a real link (to a page) or button (to a dialog) in
  the name cell. A click anywhere on the row that is not on a control
  acts as a click on it. The row shows a pointer and the `--row-hover`
  wash under it. The table is marked `.row-targets`.
- **Controls: a cell that changes one thing.** Status, importance,
  assignee, the checklist and notes icons keep their own clicks, and are
  drawn as controls (a chip, or an outline under the pointer with a
  chevron), not as link-coloured text.
- **Data: everything else** is part of the row and opens the item.

Further, an element that does something rather than goes somewhere is a
`<button>`, not `<a href="#">`.

## How it works

- `static/js/row-targets.js` is one delegated click listener. It skips
  clicks on controls (links, buttons, fields, an open `.dropdown-menu`,
  anything marked `data-row-ignore`), clicks with a modifier key (shift-click
  selects tasks; cmd-click opens a link in a tab), and a click that ends
  a text selection. Otherwise it clicks the row's `.row-primary`.
- A listener, not a link stretched over the row with `::after`, so the
  row's text stays selectable on the desktop. The phone's card layout
  keeps its stretch (`tables.css`, `.card-table td.card-desc`), which
  now accepts a `.row-primary` button as well as the first link; the
  `card-desc` cell must be the one holding the primary.
- `--row-hover` is derived in `colors.css` (the link hue at 7% in
  `--background-td`) so no theme can be missing it; Genmaicha points it
  at its own hover green.
- Keyboards and screen readers use the primary itself: it is focusable
  and named, so the row-click is a pointer convenience on top of it.

## Rollout

Piloted on the settlement table. Done since: the tasks list and the
matter's Tasks tab (the hard case: nearly every cell is a control) and
the matters list (the primary moved to the name, fixing the phone
card; work status is a control), and the activity tables (time,
expenses and flat fees, and the matter's time and expenses; an
invoiced entry is locked, has no primary and takes no row click), and
the Calendar's list (the description opens the event; its status, shared
with the matter's Events tab, is a control).
Still to come, in batches: the other `card-desc` tables, the tables that hide a row menu behind the name
(Settings > Users among them), which get a menu button instead, and
over time the `<a href="#">` actions, which become buttons.
