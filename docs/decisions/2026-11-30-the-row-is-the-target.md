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

Piloted on the settlement table, then the tasks list and the matter's
Tasks tab (the hard case: nearly every cell is a control), the matters
list (the primary moved to the name, fixing the phone card; work status
is a control), the activity tables, and the Calendar's list. Then swept
across the app (2026-12-01): the matter's other tabs, Settings,
invoicing, intakes, contacts, trust, accounting, the case builder's
tables, checklists, the time codes, the dashboard's matter tables and
the WIP report.

Two shared pieces came out of the sweep (`tables.css`):

- **Edit (`.row-edit`)**, a ghost pen at the right of the primary's
  cell, where the primary opens something other than the editor: a
  page (a matter, a contact) or a read-only view (an event's details).
- **The row menu (`.row-menu`)**, a ghost ellipsis holding what a row
  does besides open (Delete, Apply, Move, Reverse, Copy Link). It
  replaces the menus that hid behind a row's name, whose Edit became
  the primary. It shows on a phone, which has no hover, and on a row
  with nothing to open (a payment request).

Left as they are: reports and statements whose rows open nothing, the
aging report (an invoice per row under a client cell spanning several),
forms laid out as tables, PDFs and emails, and the permissions grid.
