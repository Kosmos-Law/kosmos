# The intake Assessment is restored (2026-12-18)

[The intake Assessment and the intake chat are retired](2026-12-09-intake-assessment-and-chat-retired.md)
removed the Assessment on the reasoning that the firm does its AI work
on intakes in Claude Desktop. Nine days later the firm asked for the
Assessment back on the intake page.

## Decision

The Assessment is restored as it was on 2026-12-09, on the reworked
intake page. The intake chat stays retired.

## What came back

- **The pane and its pill**, third after Forms and Notes, with the
  Assess button (Update once an assessment exists). Both show only when
  an AI provider key is set.
- **`apps/intakes/assess.py` and the `/intakes/<id>/assess` route**, with
  the route back in the permission middleware's `AI_PATTERN`, so it
  answers 404 without a key.
- **The first-pass assessment on inbound email.** A new intake from
  forwarded email is assessed as it is created, so the pane is filled
  when the notification's link is opened and the importance may already
  have moved off Normal. A follow-up logged on an existing intake is not
  reassessed.
- **`Intake.assessment` and `assessed_at`** are read and written again.
  They were kept dormant, so every assessment written before the
  retirement shows in the pane as it was.

## What stayed retired

- **The intake chat** and its Chat button.
- **Claude's Assessment write** (`write_intake_assessment`), and the
  Assessment section of `read_intake`. Claude over MCP does not see or
  change the pane. Nothing asked for either; adding the read back is
  small if it is wanted.

## Consequences

- The firm's AI key is spent on intakes again: one fast-tier call for
  each new intake from forwarded email, and one for each click of Assess.
- An assessment moves the importance when it takes a position, as before,
  including on an intake someone rated by hand.
