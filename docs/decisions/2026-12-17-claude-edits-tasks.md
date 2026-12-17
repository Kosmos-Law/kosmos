# Claude edits tasks and their notes (2026-12-17)

Claude could add a task and tick one, and nothing between: it could not
move a due date, reword a description, put a task on hold or hand it to
someone, and it could neither read nor write the notes on a task. The
remote MCP server now has `update_task`, `add_task_note` and
`update_task_note`, with `list_tasks` and `read_task` to find and read
what they change.

This is the third exception to
[Claude's writes stay create-shaped](2026-10-30-claude-writes-stay-create-shaped.md),
after [intakes](2026-12-09-claude-edits-intakes.md) and
[contacts](2026-12-10-claude-edits-contacts.md), and it is built the
same way.

## Decision

- **What the task form edits, less the completion date.** `update_task`
  changes the description, status, due date, importance, matter (or
  none) and who holds the task. The completion date is stamped by the
  model when the status changes, as on the page. There is no delete and
  the checklist is not touched.
- **The edit is strict**, as an intake's and a contact's are: only the
  fields named change, one refusal refuses the whole edit, and the
  result lists each change old to new.
- **The page's rules are Claude's rules.** A task is reached as the
  tasks page reaches it (its matter's access, or anyone for a task on
  no matter). Complete is refused while the checklist is unfinished.
  The due date of a task someone else assigned is the assignor's to
  move, and Claude acting for the assignee is refused with the page's
  message. The matter offered is the task form's list.
- **Claude may hand a task over, by an exact name.** `add_task` assigns
  only to the connected user; the edit can give a task to another user,
  because "give that to Dana" is as ordinary an edit as a new date. The
  name must match one active user's full name or username; anything
  else is refused with the names to choose from, so a task is never
  handed to a guess. The connected user becomes the assignor, as when
  they do it on the page.
- **The save runs as the connected user.** `Task.save()` works out the
  assignor from the request's user, and an MCP request has none. The
  service names the acting user for the length of the save, so the
  hand-over stamp and the audit fields are the page's own, not a second
  copy of that logic.
- **A note can be added, and reworded, not deleted.** `add_task_note`
  posts as the connected user, dated now, inside the page's 300
  characters; a longer note is refused, not cut. `update_task_note`
  replaces a note's words and leaves its author, date and time. Any
  user who can reach a task may reword any note on it, as on the page,
  so Claude may too; the result returns the words replaced and the
  note's history keeps them. This differs from intake notes, which
  Claude adds and never changes: an intake note is the record of a
  conversation with a prospective client, a task note is a working
  remark.
- **Two reads come with it.** `read_task` shows a task's fields and its
  notes with `[note:ID]` handles; without it a note has no id to edit.
  `list_tasks` shows the connected user's own unfinished tasks, because
  a task on no matter is in no matter's tasks section and the practice
  search does not index tasks.
- **`update_task` and `update_task_note` are annotated
  `destructiveHint: true`**; `add_task_note` is not.

## Consequences

- `complete_task` stays, though `update_task` can set Complete: it is
  the narrower tool, not marked destructive, and a user may leave it on
  "always allow" without doing the same for the edit.
- The consent screen and Settings, Claude now say Claude can "edit a
  task and its notes" when asked.
- The rules are applied by hand in `apps/tasks/api.py`, since the task
  form wants every field at once. A rule added to the page has to be
  added there.

## Alternatives

- **No reassignment.** Safer, and it leaves out half of what "edit this
  task" means in a firm where tasks are handed around. The exact-name
  rule and the old-to-new report are the guard.
- **Append-only notes**, as on intakes. Asked for otherwise, and the
  page lets any user reword any task note already.
- **Editing a note's date and time.** The page allows it; nobody asked,
  and a note that says when it was written is worth more left alone.
