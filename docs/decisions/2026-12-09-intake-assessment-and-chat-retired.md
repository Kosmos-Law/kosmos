# The intake Assessment and the intake chat are retired (2026-12-09)

> The Assessment came back on 2026-12-18: see [The intake Assessment is
> restored](2026-12-18-intake-assessment-restored.md). The intake chat and
> `write_intake_assessment` stayed retired. What follows is the record as
> written.

[The AI chat is retired](2026-10-30-ai-chat-retired.md) left the intake
chat to be "decided separately". The firm now does its AI work on
intakes in Claude Desktop, over the MCP server's intake tools
([Claude edits intakes](2026-12-09-claude-edits-intakes.md)); the
in-app Assessment and intake chat were a second, smaller copy of that.

## Decision

Both are retired. The intake page keeps two panes, Forms and Notes. AI
help on an intake comes from Claude, connected over the MCP server.

## What was removed

- **The Assessment**: its pane and pill, the Assess/Update button,
  `apps/intakes/assess.py` and the `/intakes/<id>/assess` route, and the
  first-pass assessment inbound email ran on a new intake.
- **The intake chat**: `apps/intakes/chat.py`, the
  `/intakes/<id>/chat/...` routes, its two templates and the Chat button.
- **Claude's Assessment write**: the `write_intake_assessment` tool and
  `write_assessment` in `apps/intakes/api.py`; `read_intake` no longer
  has an Assessment section. Four intake tools remain (`list_intakes`,
  `read_intake`, `update_intake`, `add_intake_note`), and
  `update_intake` is the only tool annotated `destructiveHint: true`.
- **The intake routes in `AI_PATTERN`**: the permission middleware's
  pattern is now `^/case/(\d+/)?(tab/)?ai/|^/case/drafts/`.

## What was kept

- **`Intake.assessment` and `assessed_at`**, dormant: nothing reads or
  writes them, and nothing already written is lost.
- **Inbound email's AI reading**: the field extraction and the summary
  that heads the first note.
- **The shared conversation machinery the chat ran on**, now with no
  caller: `ai_status`, `cancel_request` and `delete_message` in
  `apps/ai/views.py` with their `/case/ai/...` routes, the message,
  status and trail templates in `templates/ai/`, `apps/llm/status.py`,
  `chat_llm()` and `Conversation.intake`. A later clean-up's candidate.

## Consequences

- A new intake from forwarded email is no longer rated: its importance
  stays Normal until someone sets it.
- Nothing in Kosmos runs a conversation now; the AI keys run only the
  background features.
