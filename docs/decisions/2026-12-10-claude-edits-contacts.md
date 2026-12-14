# Claude edits a contact's details (2026-12-10)

Claude could add a contact and could not then correct it: `add_contact`
reports a same-named contact "details left as they were", and no tool
took a `[contact:ID]` to change anything. A lawyer who tells Claude
"that's her new number" or "add his cell" had to open Kosmos to do it.
The remote MCP server now has `update_contact`, and `read_contact`
beside it.

This is the second exception to
[Claude's writes stay create-shaped](2026-10-30-claude-writes-stay-create-shaped.md),
after [Claude edits intakes](2026-12-09-claude-edits-intakes.md), and it
is built the same way.

## Decision

- **The details, not the relationships.** `update_contact` changes name,
  company, the two emails, the three phone numbers and their labels,
  address, website and notes. It does not move the contact to a folder,
  change its role or group on a matter, set its referral kind or firm
  (those belong to the users who see intakes, and `set_intake_referral`
  already sets the kind), merge or delete it.
- **The edit is strict**, as an intake's is: only the fields named
  change, one invalid value refuses the whole edit, and the result
  lists each change old to new, so the conversation holds what was
  overwritten. The contact's history row keeps the earlier values under
  the connected user.
- **The rules are the contact form's, by running the form.** Unlike the
  intake form, the contact form requires only a name, so it can validate
  an edit of one field; what it normalises (a phone number, an email's
  case, a website's scheme) is normalised the same from Claude. A stored
  value the form would refuse today does not block an edit to another
  field.
- **A rename may not take another contact's name.** The page allows two
  contacts of one name; Claude's tools find contacts by name
  (`add_contact`'s dedup, `set_intake_referral`'s `source_name`), so a
  rename from Claude that made a second would break them.
- **No permission beyond being connected.** The address book is the
  firm's and any signed-in user may edit any contact on its page; the
  tool is that user.
- **`read_contact` comes with it.** The lists Claude already sees carry
  a contact's first email and phone only. To add a second number without
  overwriting the first, or to know what an edit will replace, it has to
  see all of them.
- **Google Contacts follows.** The page's edit replaces every user's
  copy of the contact in their own Google Contacts; an edit from Claude
  does the same, or the copies would go stale. This is the first Claude
  write that reaches a service outside Kosmos, though only the users'
  own accounts and only for contacts they chose to copy.
- **Annotated `destructiveHint: true`**, with the two intake tools.

## Consequences

- A contact is one row for the whole firm: an edit shows on every matter
  the contact is on, and a client's email is the address an invoice
  goes to when no other is given. The tool description says the
  edit is for everyone, and tells the model to change only what the user
  or the record states.
- The consent screen and Settings, Claude said Claude "can never edit or
  delete existing records", which had not been true since the intake
  tools. Both now say what it adds, what it edits when asked, and that
  it deletes nothing and changes nothing on the money side.

## Alternatives

- **Updating through `add_contact`** when the name matches. One tool
  that sometimes creates and sometimes overwrites, decided by a name
  match, is the surprise the dedup was written to avoid.
- **Appending only** (fill a blank phone or email, never replace). It
  covers "add his cell" and not "that's her new number", which is the
  commoner request.
- **Editing the contact's place on a matter.** Not asked for; a role on
  a matter is the matter's record, not the contact's.
