# Contacts is a table with a panel (2026-12-01)

The Contacts page was the last page in Kosmos that was not a table. It
was three columns: the client lists and folders, a list of bare names,
and the contact. The only way to a contact was to pick its folder and
scroll; there was no search, and no view of every contact. With 2,000
contacts, 550 of them under Counsel, finding one meant scrolling a list
of names with nothing else to tell them apart. The contact itself was a
card holding tabs (Details, Trust, Intake, All Matters, Related), each
fact in its own bordered box, so a phone number sat four borders deep
and a contact's matters were a click away. On a phone the page ran to
nearly 9,000 pixels: the contact, then every folder list below it.

## Decision

- **The page is a table**, like Matters: Name (the company muted after
  it, and the client list's badge), Phone, Email (each with a copy
  ghost). The row opens the
  contact (the row is the target); its panel edits it. It is paged as
  Matters is, 40 a page, the page and the search kept in the session.
- **Search first.** One box matches every word against name, company and
  email, and a number typed with any punctuation against the phones
  (stored as digits). Enter opens the first match.
- **The folders and the client lists are two menus** in the toolbar, one
  at a time: choosing a folder puts the client list back to every
  contact, and choosing a client list puts the folder back to all. Both are kept in the
  session, as before; the default is every contact. Adding, renaming and
  deleting folders moved from the sidebar to a Manage folders dialog at
  the foot of the folder menu.
- **The panel is always beside the table**, 39% of the width, scrolling with
  the page. A contact opens in it at its address, `/contacts/<id>`,
  which the rest of Kosmos already links to; `/contacts/` opens the
  table's first. A full-width table showed mostly empty cells, so the
  panel is not closed or collapsed. The arrow keys open the contact before
  or after, turning the page at a page's end. A contact opened at its address that the
  table does not show moves the table to its folder, on the page its row
  is on. On a phone the panel covers the table and its × goes back; the
  page does not open the first contact there.
- **The panel is one card read as a table**, no tabs: rows divided by a
  rule. The head (name; folder, client, trust balance and intake under
  it; at its right a copy-all ghost, a Google badge while it is in your
  Google Contacts, and a menu: Edit, Download vCard, the Google copy); the mailing address as one block of plain text, to select and
  paste; the phones, emails and website; notes; the matters they are on
  (one line per role, each removable from the panel except the matter's
  own client; five a page, open ones first); the contacts they are related to. Copy, call, map and
  Zillow are ghosts on a line's hover. Delete stays in the edit dialog.

## Consequences

- The old tab addresses (`/contacts/<id>/details`, `/matters`, `/trust`,
  `/intake`, `/related`) redirect to the contact. Trust is still shown
  only to users with the Financial permission.
- The Remove from Matter dialog, the folder sidebar, the mobile folder
  drawer (`contacts-drawer.js`) and the folder select/client/unsorted
  addresses are gone.
- Drawing every contact made each panel change re-lay 2,000 rows (a
  fifth of a second); paging keeps it to 40.
- The page does not keep htmx's saved copies (`hx-history="false"`): Back
  loads the address afresh, so the panel matches it and contact details
  are not left in the browser's storage.

## Revised: the folders come back as a rail (2026-12-01)

The table drew a complaint on its first day in use: the folders were
missed on the left, and opening on every contact, forty to a page of
more than fifty pages, felt overwhelming and slow for finding one. A
firm files its contacts by folder and finds them there; a table of
everyone is not how it looks.

- **Three columns again**, as before the table, on the new parts: a
  rail (Clients: Pending, Current and Former; Folders: All contacts,
  each folder and Unsorted; each with its count, the one picked marked,
  + for Manage folders), the names on the one picked, and the panel,
  about half the width. A pick re-renders the rail and the names as one.
- **The names are only names**: Phone and Email are gone from the list
  (they are in the panel), the company muted under the name, a client's
  badge beside it, and the list's head names the list.
- **A first visit opens on the current clients**, not on everyone;
  after that the rail's pick is kept in the session, as before.
- **A search looks through every contact**, whatever the rail has
  picked (the rail unmarks its pick while one is typed), and a pick in
  the rail leaves the search.
- On a phone the rail folds behind a button naming the list.
- The toolbar's folder and client-list menus and its count are gone.
