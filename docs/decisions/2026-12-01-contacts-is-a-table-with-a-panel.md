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

- **The page is a table**, like Matters: Name (with the client list's
  badge), Company, Phone, Email, Folder. The row opens the contact (the
  row is the target); a ghost pen edits it.
- **Search first.** One box matches every word against name, company and
  email, and a number typed with any punctuation against the phones
  (stored as digits). Enter opens the first match.
- **The folders and the client lists are two menus** in the toolbar, and
  they combine (Counsel and Current clients). Both are kept in the
  session, as before; the default is every contact. Adding, renaming and
  deleting folders moved from the sidebar to a Manage folders dialog at
  the foot of the folder menu.
- **The contact opens in a panel beside the table**, at its address,
  `/contacts/<id>`, which the rest of Kosmos already links to. The table
  keeps its Name and Company beside it. A contact opened at its address
  that the table does not show moves the table to its folder. On a phone
  the panel covers the table and its × goes back.
- **The panel is one surface with no tabs**: the ways to reach them (a
  label, the value, and copy, call, map and Zillow as ghosts), notes,
  the client's trust balance and intake, the matters they are on (one
  row per role, each removable from the panel except the matter's own
  client), and the contacts they are related to. Copy all and the Google
  Contacts copy are in its menu; Delete stays in the edit dialog.

## Consequences

- The old tab addresses (`/contacts/<id>/details`, `/matters`, `/trust`,
  `/intake`, `/related`) redirect to the contact. Trust is still shown
  only to users with the Financial permission.
- The Remove from Matter dialog, the folder sidebar, the mobile folder
  drawer (`contacts-drawer.js`) and the folder select/client/unsorted
  addresses are gone.
- The page does not keep htmx's saved copies (`hx-history="false"`): Back
  loads the address afresh, so the panel matches it and contact details
  are not left in the browser's storage.
