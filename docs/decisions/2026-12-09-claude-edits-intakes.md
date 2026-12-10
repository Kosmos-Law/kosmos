# Claude edits intakes (2026-12-09)

> Later the same day the Assessment was retired and `write_intake_assessment`
> removed with it: see [The intake Assessment and the intake chat are
> retired](2026-12-09-intake-assessment-and-chat-retired.md). What follows
> is the record as written. Added that day too: Claude may also set
> who referred an intake (`set_intake_referral`), which the list of things
> left out below still names.

Until now Claude could find an intake in the practice-wide search and do
nothing more with it: the result carried an `[intake:ID]` handle that no
tool took. Intake work is where a lawyer most wants a second reader
(sizing up a caller from a thread of notes, drafting the assessment,
logging the call just made), so the remote MCP server now reads intakes
and writes three things on them: the intake's fields, a note, and the
Assessment.

This is the first exception to
[Claude's writes stay create-shaped](2026-10-30-claude-writes-stay-create-shaped.md),
which declined a general edit because "an edit can overwrite what a
person wrote". That record stands for matters; this one says why an
intake is different and how the overwrite is bounded.

## Decision

- **Five tools**: `list_intakes` and `read_intake` (reads),
  `update_intake`, `add_intake_note` and `write_intake_assessment`. The
  service functions are in `apps/intakes/api.py`; every one asks for the
  Intakes permission first, as `/intakes/` does.
- **An intake may be edited because it is a working record.** Its fields
  are a caller's details and the firm's triage of them (status,
  importance, practice area, value), corrected many times before the
  intake is accepted or closed. The in-app intake chat has been able to
  change the same fields on the user's direction since it was built
  (`update-intake` blocks); Claude over MCP gets the same list, no more.
- **The edit is strict.** Only the fields named change. One invalid
  value refuses the whole edit and nothing is saved (the intake chat
  applies what it can and reports the rest; a tool call can simply be
  made again, so all-or-nothing is the plainer contract). The result
  lists each change as old to new, so the conversation holds what was
  overwritten.
- **Notes are added, never edited.** A note is what someone said
  happened; a wrong one is answered by another. The note is filed under
  the connected user's name, not the `kosmos` system user: the user
  directed it, as with a task or a time entry.
- **The Assessment is replaced whole.** There is one per intake and
  Kosmos's own Assess already overwrites it on every run, so replacing
  is the existing behaviour, not a new one. Writing it does not move the
  importance rating (Assess does): the rating is a field, changed through
  `update_intake` when the user asks.
- **Both overwriting tools are annotated `destructiveHint: true`**, the
  first tools that are, so a Claude client can treat them with more care
  than the create tools. The acting user is recorded on the intake
  (`updated_by`) and on its history row, which also keeps the earlier
  values, the earlier assessment included.

## Alternatives

- **Creating an intake.** Create-shaped and so in keeping with the
  earlier record, but it emails everyone who asked to hear about new
  intakes, and nothing asked for it. Not added.
- **Editing or deleting a note, deleting an intake, changing the
  referral, sending the intake an email or a client form.** None was
  asked for; the last two reach outside the firm, which no Claude tool
  does.
- **Running Kosmos's own Assess from Claude.** That would spend the
  firm's AI key to produce what Claude can write itself from the same
  notes. Not added.
- **A separate author on the Assessment** (the tab's byline reads
  "Kosmos"). The byline names the product, and the history row names the
  user; a new column for it was not worth a migration.
