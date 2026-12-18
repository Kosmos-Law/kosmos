# An event has no Type, and Party is optional (2026-12-18)

The event dialog's redesign on 2026-12-08 took Party and Type off the
form and left both on the model. Each still had a column on the event
lists, so the lists showed two things nobody could set. This settles
both.

## Decision

- **Type is removed.** `event_type` (Zoom, Virtual, Phone, In-person)
  began as the event's Location dropdown and was renamed when the
  free-text Location arrived. Location and Meeting link now say where
  and how an event is held, and the link's host says whether a meeting
  is on Zoom. Only 44 of about 1,060 events had a type. The column is
  dropped from the model, the lists, the event detail, the dashboard
  cards, the calendar's JSON API, and Claude's `add_event` and
  `update_event`.
- **The button reads Join Meeting**, whatever the service.
- **Party is back on the form, and optional.** It says whose event it
  is: the client's to meet, the other side's to await, or everyone's.
  It sits under More options and starts at Not set. The old select
  had no blank choice, so every event saved from the form was the
  Client's unless someone said otherwise.

## Consequences

- Migration `calendar 0013` drops the column. An event whose type was
  all it said of the where (no location and no meeting link) keeps the
  word as its Location.
- A Zoom event wears the camera on the grid only when its meeting link
  is a Zoom link (`meetings.meeting_type()`).
- Claude may write any text as a party, so the form offers a party
  from outside its list instead of dropping it on save.
- The test of migration `calendar 0011` is gone: it ran the migration
  against the live model, which no longer has the column it wrote.
