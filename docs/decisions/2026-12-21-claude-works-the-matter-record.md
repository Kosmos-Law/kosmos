# Claude works the matter record, and deletes when told to (2026-12-21)

A review of what the remote MCP server offers set it beside what a user
who is not an administrator does on the pages. Claude could not add or
edit a proceeding, a settlement entry or a matter's own fields, could
not put an existing contact on a matter or change its role, could not
correct a time entry it had logged, and could delete nothing. Eighteen
tools were added, which brings the server to forty-eight.

This ends the count of exceptions to
[Claude's writes stay create-shaped](2026-10-30-claude-writes-stay-create-shaped.md).
Edits are now ordinary. Two rules of that record still stand as written:
the model sets no charge, and nothing sends mail outside the firm.

## Decision

- **The matter record is Claude's to keep.** `add_proceeding`,
  `update_proceeding`, `add_settlement_entry`, `update_settlement_entry`
  and `update_matter` (status, work status, description, practice area,
  jurisdiction). The client, the name and the billing fields stay on
  the Edit Matter form, and Claude does not open a matter: the client
  wizard decides too much.
- **A contact's place on a matter is a record of its own.** The
  contacts section gives each party row a `[party:ID]`;
  `assign_contact` puts an existing contact on a matter,
  `update_matter_contact` changes its role or group, and
  `remove_matter_contact` takes it off. The row that mirrors the
  matter's client carries no handle and is refused, as on the page.
- **The edits are strict, as the earlier ones are.** Only the fields
  named change, one bad value refuses the whole edit, and the result
  lists each change old to new. The rules are each form's, applied by
  hand.
- **Claude deletes one record, when told to delete.** `delete_task`,
  `delete_event`, `delete_proceeding`, `delete_settlement_entry` and
  `delete_time_entry`, with `remove_matter_contact`. Each is a thing
  any user deletes on the page with one click, each model keeps
  history, and each result gives the record as it read, so what went
  is on the screen. There is no bulk delete, and contacts, intakes,
  notes, documents, facts, witnesses and matters are not deletable from
  Claude. Every edit and delete is annotated `destructiveHint: true`,
  so Claude's own connector settings ask first.
- **Deleting an event sends no mail.** The Edit Event dialog emails the
  guests a cancellation before it deletes. From Claude an event whose
  guests would be told is refused and left to the dialog, as an edit
  they would be told of already is.
- **A settlement amount and an expense amount are facts, not charges.**
  An offer of $25,000 or a $402 filing fee is something that happened,
  which the user reports and Claude records. That is outside "the model
  never sets money", which is about what the firm bills: Claude still
  passes no rate, sets no comp, and reads invoices, payments, trust and
  rates without changing them. `add_expense` makes the entry unbilled
  and on no invoice. Flat-fee entries, which are the fee itself, were
  left out.
- **Time is held tighter than the page holds it.** The Activity list
  lets any user edit any entry on a matter they can see, up to a
  finalized invoice. `update_time_entry` and `delete_time_entry` take
  only the connected user's own entries (an administrator's reach is
  everyone's, as with Approve), refuse an entry on any invoice, a draft
  included, never touch the rate, comp or the matter, and flag an
  edited entry as needing approval again. `list_time_entries` finds the
  user's own entries by date.
- **Closing a matter is allowed, and said out loud.** `update_matter`
  may set the status. Leaving Pending or Open stamps the end date,
  concludes the proceedings in progress and drops the Gmail label link
  (`Matter.save()`), and the result says so. Since the other tools
  read open matters only, `update_matter` alone reaches a matter of any
  status, so the same tool reopens one.
- **Smaller things that came with it.** `add_intake` opens an intake
  with the form's defaults and emails the users who asked to hear of
  new intakes, as the page does: that is the firm telling itself, not
  mail to a guest. `read_intake` shows the Assessment again, read-only.
  `check_task_item` ticks or unticks a checklist item, and `read_task`
  shows the checklist with `[item:ID]` handles.

## A page bug found on the way

The Proceedings and Settlement tabs checked access to the matter in the
URL and then loaded the row by its id alone. A user limited to their
own matters could edit or delete another matter's proceeding or
settlement entry by naming one of their matters in the address, and an
edit moved the row onto it. Both tabs now load the row as that
matter's. The Rates tab and the activity categories have the same
shape and were not changed here.

## Consequences

- The consent screen and Settings, Claude no longer say "it cannot
  delete anything".
- The proceedings, settlement, contacts and activity sections and the
  overview changed for every reader of those formatters: handles were
  added, the proceedings line carries the nickname, and the overview
  carries the jurisdiction.
- The rules are applied by hand in six service modules. A rule added
  to a page has to be added to its module
  ([MCP server and JSON APIs](../dev/subsystems/mcp.md), Things that
  bite).

## Alternatives

- **No deletes, and a status instead.** A proceeding has Dismissed and
  a task has On hold, and the tool descriptions point there first. A
  record entered by mistake has no status that fits, and until now it
  meant opening Kosmos.
- **Time edits as the page allows them.** Any entry on a visible
  matter, draft invoices included. The entries are the bill, and a
  wrong edit to a colleague's time is found late.
- **The case builder's edits** (facts, witnesses, document details,
  labels). Set aside in the review, not decided against.
- **Linking a matter's Gmail label.** It needs the user's live mailbox
  and its list of labels, which is a setup step, not a record.
- **Administrator tools** (users, permissions, roles, practice areas,
  deleting a matter). A connector that can grant permissions is a way
  around the permissions, and the rest is rarely needed.
