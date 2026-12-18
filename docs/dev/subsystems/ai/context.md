# The archive and the shared AI helpers

What is left of the retired matter chat: the `Conversation` and
`Message` rows (kept, since drafts are conversations), the conversation
machinery left over from the retired intake chat, and the helpers and
matter tools the [MCP server](../mcp.md)'s service functions share. The engine
itself (the context builder and selector, the in-house tool loop, the
fenced writes and citation vetting after each answer) was retired on
2026-10-29
([record](../../../decisions/2026-10-29-the-conversation-engine-is-retired.md)),
and the chat's screens, with the Claude Code sessions that briefly
replaced them, on 2026-10-30
([record](../../../decisions/2026-10-30-ai-chat-retired.md)): questions
about a matter are asked in Claude's own apps over the MCP server. The
intake chat, the last thing to run a conversation in Kosmos, followed on
2026-12-09 with the intake Assessment
([record](../../../decisions/2026-12-09-intake-assessment-and-chat-retired.md));
the Assessment, a single call and not a conversation, came back on
2026-12-18
([record](../../../decisions/2026-12-18-intake-assessment-restored.md)).
All of it is optional: with no provider key configured, none of it is reachable
(see [AI is optional](#ai-is-optional)).

## Where the code is

| Module | Holds |
|---|---|
| `apps/ai/models.py` | `Conversation`, `Message` |
| `apps/ai/views.py` | `ai_status` / `cancel_request` (the status poll) and `delete_message`: left over from the retired intake chat, currently unused |
| `apps/ai/context.py` | The shared helpers: `build_request_info()`, `build_chat_history()`, `load_legal_prompt()`, `SOURCE_LINKING`, and the section formatters (`format_matter_overview()`, `format_contacts()`, …) the matter tools and the MCP API read |
| `apps/ai/agent_tools.py` | The read-only matter tools (search, documents, email, the matter record); `search_materials()` in `api.py` runs the MCP server's search through them |
| `apps/ai/prompts/legal.md` | The legal system prompt |
| `apps/llm/status.py` | The cross-process status store and heartbeat, left over from the retired intake chat; no chat writes to it now |
| `apps/ai/access.py` | Who may use a conversation and the Financial gate |
| `apps/llm/anthropic_client.py`, `gemini_client.py` | `send_to_claude()`, `send_to_gemini_streaming()`: one completion with streaming and prompt caching |
| `apps/llm/providers.py` | `complete()`, the one call for background AI work; the `fast` and `deep` tiers and their model ids (nothing asks for `deep` now); `provider()`, `AINotConfigured`, and `chat_llm()`, which has no caller since the intake chat was retired |
| `apps/settings/ai.py` | Whether AI is set up: `configured_providers()`, `ai_enabled()`, `gemini_key()`, `anthropic_key()`, `key_source()`, and the encryption of keys stored on `Firm` |
| `config/context.py` | The `integrations` context processor: `ai_enabled` and the firm's `case_file_enabled` and `accounting_enabled` for templates |
| `apps/ai/fact_blocks.py`, `witness_blocks.py` | The fenced write blocks' parsers, now reached by the MCP API's create routes |
| `apps/ai/purge.py` | The closed-matter chat purge |
| `apps/case/semantic.py`, `apps/llm/embeddings.py` | The pgvector index behind `search_materials` |
| `apps/llm/pricing.py` | Estimated cost per message |
| `templates/ai/` | `messages.html` and `message-single.html` (the retired intake chat's window), `status.html` (its poller) and the trail partials, all currently unused; and `draft-chip.html` and `companion-setup.html`, which the drafts views render |

## Data model

A `Conversation` belongs to exactly one of a `matter` or an `intake`
(both `CASCADE`); the code, not the database, keeps that exclusive.
`intake` is left over from the retired intake chat: nothing creates an
intake conversation now.
`user` is who started it (`SET_NULL`). `llm` and `kind` (`classic`,
`agent`, or the older `research`) say how it was run. `ai_context`
(`auto`, `always`, `never`) still decides whether the MCP server's
conversations section lists it (`apps/ai/api.py`), and `summary` is the précis the
engine wrote after each answer.

A `Message` has a `role`, `content`, the sending `user` for user
messages, token counts, and the JSON fields the renderers read:
`activity_log` and `agent_run` (the old agentic turns' trails), with
`verified_citations` and `research_trail` left from the retired research
features and read by nothing. Both models keep
`HistoricalRecords`. Nothing writes a conversation now.

## The status protocol (unused)

This is what the intake chat ran on until it was retired on 2026-12-09.
The views, templates and status store are still in the code with no
caller, left for a later clean-up. A turn ran on a thread: it seeded the
run's entry in the status cache, called `providers.complete()`, and wrote
the finished answer into the entry. The window polls
`ai_status` (`ai/status.html`, every second with an idiomorph swap);
when the entry says complete or error, the view writes the answer as a
`Message` and answers with `message-single.html` under a different
root, which ends the poll. A missing entry while a reply is outstanding
means the thread died with its process, and the view writes an
"interrupted" note instead of polling forever. `cancel_request` marks
the entry cancelled and deletes the pending question.

### AI is optional

`apps.settings.ai.ai_enabled()` is true when `configured_providers()` is
non-empty. A provider is configured when its key is in `config/.env` or
stored on the `Firm` row (`gemini_api_key`, `anthropic_api_key`). Stored
keys are Fernet tokens under a key derived from `SECRET_KEY`
(`_fernet()`), so a new `SECRET_KEY` makes `decrypt_key()` return ""
with a logged warning, and the provider counts as unconfigured. The
admin-only form is `ai_key_save` in `apps/settings/integrations/views.py`
(`templates/settings/integrations/ai.html`): `verify_ai_key()` lists the
provider's models with the candidate key before saving it, and an empty
value removes it. There is no cache: each check reads the
`Firm` row (at most once per call), so a saved key takes effect in every
process at once.

Four layers keep a server without a key free of AI:

- **Templates.** The `config.context.integrations` context processor puts
  a lazy `ai_enabled` in every template context (evaluated only when a
  template reads it). It hides the AI column and bulk menu on Documents
  and the Assessment pane on an intake.
- **Routes.** `PermissionMiddleware.__call__` matches `AI_PATTERN`
  (`/case/…/ai/`, `/case/drafts/`, `/intakes/<id>/assess`) and answers 404 for everyone, admins included,
  when `ai_enabled()` is false, before the permission checks.
- **The remembered tab.** `tab_available(user, tab)` in
  `apps/case/views.py` says whether a tab can be shown;
  `get_last_tab()` falls back to Documents for a stored tab that no
  longer is.
- **Background work.** Every summary task, its queueing helper, the
  semantic enqueue and the inbound intake pipeline check `ai_enabled()`
  (or `gemini_key()`) first and return. `FilesForm` drops `ai_context`,
  leaving the stored value alone.

Tests: the root `conftest.py` gives every test fake Gemini and Anthropic
keys (autouse `_integration_keys`), the same on a laptop
with real keys in `config/.env` as in CI, so a stray real call fails
instead of spending. Request the `ai_off` fixture
to test the unset case; `apps/case/tests/test_ai_optional.py` and
`apps/settings/tests/test_ai_keys.py` are the examples.

## Access

Routes under `/case/<matter id>/...` are checked for matter membership by
`PermissionMiddleware.process_view()` in `apps/accounts/middleware.py`.
The status and cancel routes name no matter, so `access.py`
fills the gap: `conversation_for_user()` (a matter conversation needs the
matter, an intake conversation the Intakes permission) guards the poll and
cancel views.

`has_financial_access()` (admin or `perm_financial`) decides whether the
matter tools offer invoices. The matrix is in the
[permissions reference](../../../reference/permissions.md).

## Things that bite

- **`status.py` binds `Thread` at import** so the heartbeat stays a
  real thread: the chat tests monkeypatched `threading.Thread` to run the
  worker inline, and that patch would otherwise turn its wait loop into a
  hang.
- **`templates/ai/` is not all dead.** `message-single.html`,
  `messages.html`, `status.html` and the trail partials have had no
  caller since the intake chat was retired, but the drafts views render
  `draft-chip.html` and `companion-setup.html` from the same folder.

## Related

- [MCP server and JSON APIs](../mcp.md), where questions about a matter
  are answered now.
- [AI providers](../../../admin/integrations/ai.md) covers
  keys, the prompt file and retention for operators;
  [Background worker](../../../admin/worker.md) covers qcluster.
- Neighbouring pages: [MCP server and JSON APIs](../mcp.md),
  [Email and intakes](../email-and-intakes.md).
