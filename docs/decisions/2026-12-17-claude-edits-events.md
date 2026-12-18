# Claude edits events, and sends no mail (2026-12-17)

Claude could add an event and could not then move it: a hearing reset
to another day, a deposition given a room, a meeting marked done all
meant opening Kosmos. The remote MCP server now has `update_event`,
with `list_events` and `read_event` to find and read what it changes.

This is the fourth exception to
[Claude's writes stay create-shaped](2026-10-30-claude-writes-stay-create-shaped.md),
after [intakes](2026-12-09-claude-edits-intakes.md),
[contacts](2026-12-10-claude-edits-contacts.md) and
[tasks](2026-12-17-claude-edits-tasks.md), and it is built the same
way, with one rule of its own.

## Decision

- **What the event form edits.** `update_event` changes the
  description, date, end date, times, status, matter (or none), who
  the event is assigned to, party, location, meeting link and
  details. There is no delete, and guests and reminders are not touched.
- **The edit is strict**, as the others are: only the fields named
  change, one refusal refuses the whole edit, and the result lists
  each change old to new.
- **Claude sends no mail.** On the Edit Event dialog, a change to what
  an event's guests were told (its date, times, description, location,
  meeting link or details) sends them the invitation again. Nothing
  Claude does reaches a person outside the firm, and this does not
  become the first thing that does: such a change to an event with
  guests is refused, with the fields named, and the user is sent to
  the dialog. What guests are not told (status, matter, assignees)
  still changes.
- **Not the alternative of changing it quietly.** Saving the change
  and not telling the guests would leave people outside the firm
  holding an invitation for the wrong day. Refusing is the only one of
  the three that is neither mail nor a stale invitation.
- **Moving the start keeps the length.** "Move it to two" names one
  time. The form would refuse a start now after the end; the tool
  carries the end along, and asks for an end only when that would
  cross midnight. Everything else about dates and times is the form's.
- **Assignees are the whole list, by exact names.** An event may be
  several people's, so `assigned_to` replaces the set; an empty list
  makes the event everyone's. Each name must match one active user,
  as on a task, or the edit is refused with the names to choose from.
- **Access is the calendar's.** An event on a matter follows the
  matter, the firm's events are every user's, and the matter an event
  is moved to must be in the form's own list.
- **Two reads come with it.** The matter's events section now carries
  `[event:ID]` handles and times. `list_events` finds events by date
  across matters and the firm's own, which are in no matter's section;
  `read_event` shows one in full, with its guests.
- **Annotated `destructiveHint: true`.**

## Consequences

- An event that came from a forwarded invitation can be edited, as on
  the page, and a later revision from its organizer replaces the edit,
  as it replaces one made on the page. `read_event` says so.
- The guests rule is two lists that must agree: `TOLD_TO_GUESTS` in
  `apps/calendar/event_api.py` and `invitations.details()`. A test
  compares them.
- The consent screen and Settings, Claude now name editing a calendar
  event.

## Alternatives

- **Send the update, as the dialog does.** The most useful to a lawyer
  moving a deposition, and it makes an AI tool call the thing that
  emails opposing counsel. If that is wanted later it is one call to
  `invitations.after_change()` in place of the refusal.
- **A narrow `reschedule_event`** (date and times only). Most of the
  need, but a room, a link and a status are edits as ordinary as a
  date, and three tools would follow.
