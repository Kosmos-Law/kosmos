# MCP server and JSON APIs

Claude reaches Kosmos through a remote MCP server that Kosmos itself
serves at `/mcp`, behind an OAuth 2.1 authorization server that is also
Kosmos's own (`apps/mcp`). The tools call the same service functions as
the token-authenticated JSON APIs in `apps/ai/api.py` (under `case/api/`)
and `apps/search/api.py`; the intake tools call `apps/intakes/api.py`,
the two contact tools `apps/contacts/api.py`, seven task tools
`apps/tasks/api.py`, four event tools `apps/calendar/event_api.py`, four
activity tools `apps/activity/api.py` and ten matter-record tools the
modules under `apps/matters/`, none of which has JSON views. User-facing setup is in the operator guide:
[Claude](../../admin/integrations/claude-desktop.md).

Access is per user. An MCP request carries a bearer token that a user
issued by signing in to Kosmos and clicking Allow; the tools run as that
user, so Claude sees exactly what the user can see, disconnecting under
Settings → Claude ends the tokens, and deactivating the user kills them
all. The JSON APIs keep their separate `X-Kosmos-Token` key
(`ApiToken`), shared with the LibreOffice companion; the MCP server does
not accept it.

## Where the code is

| Module | Holds |
|---|---|
| `apps/mcp/server.py` | The MCP endpoint: bearer check, the JSON-RPC dispatch (`initialize`, `ping`, `tools/list`, `tools/call`), the 401 that starts sign-in |
| `apps/mcp/tools.py` | The forty-eight tools: descriptions, JSON schemas, and the text each makes of a service function's result |
| `apps/mcp/oauth.py` | The authorization server: metadata documents, registration, the consent screen, the token and revocation endpoints, redirect-URI and PKCE checks |
| `apps/mcp/models.py` | `McpClient`, `McpAuthorizationCode`, `McpConnection`, `McpToken` |
| `apps/mcp/urls.py` | The well-known documents at the root, `/mcp`, `/mcp/oauth/*` |
| `templates/mcp/` | The consent screen and the refusal page, on the sign-in pages' shell |
| `apps/accounts/api_auth.py` | `kosmos_api_auth`, the `X-Kosmos-Token` decorator, and `ApiError`, what every service function raises |
| `apps/matters/api.py` | The matters API (matters and proceedings as fields) and `matters_api_auth`, which takes a bearer token issued for that API |
| `apps/ai/api.py` | The service functions over a matter (`list_matters`, `read_section`, `read_document`, `read_email_thread`, `search_materials`, `read_conversation`, `read_invoice`, `create_fact`, `create_witness`, `create_task`, `create_time_entry`, `create_event`, `complete_task`, `create_contact`) and the JSON views over them |
| `apps/search/api.py` | `search_practice()` and its JSON view |
| `apps/intakes/api.py` | The service functions over an intake (`list_intakes`, `read_intake`, `create_intake`, `update_intake`, `create_note`, `set_referral`); no JSON views |
| `apps/contacts/api.py` | The service functions over an address-book contact (`read_contact`, `update_contact`); no JSON views |
| `apps/tasks/api.py` | The service functions over a task (`list_tasks`, `read_task`, `update_task`, `delete_task`, `check_item`, `create_note`, `update_note`); no JSON views |
| `apps/calendar/event_api.py` | The service functions over a calendar event (`list_events`, `read_event`, `update_event`, `delete_event`); no JSON views (`apps/calendar/api.py` is the feed another app overlays) |
| `apps/activity/api.py` | The service functions over time and expenses (`list_time_entries`, `update_time_entry`, `delete_time_entry`, `create_expense`) and `time_line()`, which the activity section prints; no JSON views |
| `apps/matters/matter_api.py` | `update_matter`, and what the matter-side modules share: `matter_or_404()`, `on_open_matter()`, `save_as()`, `delete_as()` |
| `apps/matters/proceedings/api.py` | `create_proceeding`, `update_proceeding`, `delete_proceeding`, and `proceeding_line()`, which the proceedings section prints |
| `apps/matters/settlement/api.py` | `create_entry`, `update_entry`, `delete_entry`, and `entry_line()`, which the settlement section prints |
| `apps/matters/contacts/api.py` | A contact's place on a matter: `assign_contact`, `update_party`, `remove_party` |
| `apps/settings/claude/views.py` | Settings → Claude: the connector address, the connections and Disconnect, the API token |
| `apps/ai/context.py` | The section formatters the matter API reuses |

## Data model

- **`McpClient`**: an OAuth client. Claude registers one dynamically
  (RFC 7591) when a connector is first set up, or identifies itself by
  a client ID metadata document, in which case `client_id` is the
  document's HTTPS URL and the row caches what it says
  (`is_metadata_document`). `redirect_uris` is what the consent screen
  will send the browser to; `secret_hash` is blank for a public client
  (Claude is one). A client has no access of its own.
- **`McpAuthorizationCode`**: the code the consent screen hands the
  browser, five minutes long, with the PKCE challenge and the redirect
  URI it was issued for. Deleted when redeemed.
- **`McpConnection`**: a user's standing authorization of a client,
  with `created_at` and `last_used_at`. This is what Settings → Claude
  lists (the `mcp` ones) and Disconnect deletes; its tokens go with it
  (`CASCADE`).
  `resource` is what the connection's tokens are for: `mcp` (the MCP
  server, the default) or `matters` (the matters API; see
  [The matters API's tokens](#the-matters-apis-tokens)).
- **`McpToken`**: one access token (an hour) and the refresh token that
  replaces it (ninety days). Refreshing marks the row's refresh token
  used and creates the next row; the old access token lives out its
  hour, so a request in flight is not failed by a refresh.

Tokens, codes and secrets are stored as SHA-256 digests. They are
long random strings, so a digest is enough: a copy of the table cannot
be replayed, and a presented token is looked up by hashing it.

## How it works

### Discovery and sign-in

1. Claude posts to `/mcp` without a token and gets `401` with
   `WWW-Authenticate: Bearer resource_metadata="…/.well-known/oauth-protected-resource/mcp"`.
   The `401` is required: Claude ignores the header on any other status.
2. The protected resource metadata (RFC 9728) names the resource
   (`https://host/mcp`, which must equal the URL the user entered) and
   the authorization server (the site's base URL).
3. The authorization server metadata (RFC 8414) at
   `/.well-known/oauth-authorization-server` lists the endpoints and
   advertises `client_id_metadata_document_supported` with `none` among
   the token endpoint auth methods. With both present Claude identifies
   itself by its published metadata document and registers nothing;
   without them it falls back to dynamic registration at
   `/mcp/oauth/register`, which is also offered.
4. The browser is sent to `/mcp/oauth/authorize`. The view is
   `login_required`, so an anonymous user goes through the ordinary
   two-step sign-in and comes back (`next`). The consent screen names
   the client and the host it will return to, and Allow issues a code.
   `DailyDashCheckMiddleware` exempts `/mcp/`, or the once-a-day Dash
   redirect would swallow the flow.
5. Claude swaps the code at `/mcp/oauth/token` (form-encoded) with its
   PKCE verifier, and the resource it named is checked against this
   server's MCP URL (RFC 8707). A `McpConnection` and its first
   `McpToken` are made. Every later request carries the access token;
   a refresh rotates it.

Base addresses come from `PUBLIC_BASE_URL` when set, else the request.
There are no scopes: what a token reaches is its resource, and within
that what its user may reach. Every redirect carries `iss` (RFC 9207).

### The matters API's tokens

The authorization server serves one resource besides the MCP server: the
matters API at `/matters/api/` (`apps/matters/api.py`), which gives
matters and their proceedings as fields, read-only.
[Kosmos Discover](../../admin/integrations/discover.md) is its client. An
admin there clicks Connect; Discover reads the authorization server
metadata, registers itself (RFC 7591, a confidential client), and sends
the browser to `/mcp/oauth/authorize` with
`resource=https://host/matters/api/`. The consent screen says what that
grants (`matters_only` in the template), and the code, the connection
(`McpConnection.resource = "matters"`) and every refresh stay on that
resource: `resource_for()` maps a `resource` parameter to `mcp`,
`matters` or nothing, the exchange and the refresh refuse to name a
different one, and `McpToken.by_access_token(token, resource)` finds a
token only at its own. So a Discover token is refused by `/mcp` and by
every other API, and a Claude token by `/matters/api/`.

A Discover has one connection: it registers afresh each time it connects,
so the installation is known by the origin of its redirect URI, and a new
matters connection from that origin deletes the earlier ones
(`_replace_earlier_connections()`), whoever allowed them.

`matters_api_auth` is the API's decorator: `Authorization: Bearer` with a
matters token, or the user's `X-Kosmos-Token` as on the other JSON APIs.
The connection is not Claude's, so Settings → Claude does not list it:
it is under Settings → Integrations, Kosmos Discover
(`apps/settings/integrations/views.py`, `discover_disconnect`), where the
user who allowed it sees it and an administrator sees every user's, and
Disconnect ends it.

### Redirect URIs

A registered redirect URI must be HTTPS, or plain HTTP to the loopback
address (Claude Code listens on one). At authorization time the URI must
match a registered one exactly, except that a loopback URI matches on
any port (RFC 8252 section 7.3): Claude Code picks a free port per
session. An unknown client or an unregistered redirect ends on a page
(`templates/mcp/error.html`), never on a redirect the request chose;
every other error goes back to the client as an `error` parameter.

### The endpoint

`POST /mcp` is streamable HTTP in its simplest form: one JSON-RPC message
in, one JSON object out (`application/json`), no event stream, no
session id. `GET` answers `405`, as the transport provides for a server
with no stream to offer. Notifications answer `202` with no body. The
protocol versions accepted are in `PROTOCOL_VERSIONS`; an
`MCP-Protocol-Version` header outside them is `400`. A browser-sent
`Origin` that is not this host is `403` (the transport's DNS-rebinding
guard).

Tool results are text. A refusal from a service function (`ApiError`)
comes back as a tool result with `isError: true` and the message
prefixed `Kosmos API error (<status>)`, so the model learns what was
wrong (a 404 it can retry with another id, a 403 it cannot). Arguments
that do not fit the schema are a JSON-RPC `-32602`.

### Tools

`find_matter`, `read_matter`, `search_matter`, `search_kosmos`,
`read_document`, `read_email_thread`, `read_conversation`,
`read_invoice`, `add_fact`, `add_witness`, `add_task`, `add_time_entry`,
`add_event`, `list_events`, `read_event`, `update_event`,
`complete_task`, `list_tasks`, `read_task`, `update_task`,
`add_task_note`, `update_task_note`, `add_contact`, `read_contact`,
`update_contact`, `list_intakes`,
`read_intake`, `update_intake`, `add_intake_note`,
`set_intake_referral`, `add_intake`, `update_matter`, `add_proceeding`,
`update_proceeding`, `delete_proceeding`, `add_settlement_entry`,
`update_settlement_entry`, `delete_settlement_entry`, `assign_contact`,
`update_matter_contact`, `remove_matter_contact`, `list_time_entries`,
`update_time_entry`, `delete_time_entry`, `add_expense`, `delete_task`,
`check_task_item`, `delete_event`. Long reads
truncate at `READ_TRUNCATE_CHARS` (40k) with an explicit marker. All
intelligence lives in the service functions; `tools.py` only describes
and formats. `initialize` also returns `instructions` telling the model
to resolve a matter once and read the overview first. The contacts and
tasks sections are manifests with `[contact:ID]` and `[task:ID]`
handles (the contacts section also names the groups and roles
`add_contact` and `assign_contact` may use on the matter, and gives
each party row but the client's own a `[party:ID]`); they are formatted
in `api.py`, not shared with `apps/ai/context.py`. The other handles a
write tool takes are printed by the module that owns the record:
`[proceeding:ID]`, `[settlement:ID]`, `[time:ID]`, and `[item:ID]` for a
checklist item in `read_task`.

## Access

Matters are the user's accessible open matters only, through
`filter_matters_for_user()`, and every denial of a matter, document,
thread or conversation is a 404 so it does not confirm existence. The
money sections (`FINANCIAL_SECTIONS`: rates, ledger, trust) and invoice
reads additionally need `has_financial_access()` (admin or
`perm_financial`), like the in-app Rates and Ledger tabs; that denial is
a 403, since the matter's existence is already known to the caller. The
activity section is open to every user who can see the matter, as the
Activity screens are. Intakes need `perm_intakes` (or an admin), as
`/intakes/` does: without it the practice-wide search leaves them out
and every intake tool is a 403; an unknown intake id is a 404. The
address book is the firm's, so `read_contact` and `update_contact` ask
for no permission, as the contacts page asks for none; an unknown
contact id is a 404. The task tools follow `apps/tasks/access.py`: a
task on a matter needs that matter, a task on none is the firm's, and
one out of reach is a 404, as is a note on it. The event tools follow
`apps/calendar/access.py` the same way: an event on a matter needs that
matter, an event on none is the firm's. The matter-record tools
(proceedings, settlement, parties) reach a row through its matter, which
must be open and the user's (`on_open_matter()`); `update_matter` alone
reaches a matter of any status. A time entry follows its matter and,
to be changed, must also be the acting user's own or the user an
administrator. An expense goes on a matter the expense form offers
(`matters_for_entry_form()`). Inactive users are refused at the token check, on both
the bearer and the `X-Kosmos-Token` paths. See the
[permissions reference](../../reference/permissions.md).

## Write access

Thirty-two writes, of three kinds, which the tool's name gives. An
`add_*` (and `assign_contact`) makes one record beside what is there.
An `update_*` (and `set_intake_referral`) overwrites the fields named
and reports each old value. A `delete_*` (and `remove_matter_contact`)
removes one record and reports it as it read. `complete_task` and
`check_task_item` are changes the page undoes with a click. The
seventeen edits and deletes are the ones annotated `destructiveHint:
true`, and a test holds the names to that rule. Invoices, payments,
trust and rates are read-only, and nothing sends mail outside the firm.
The records are [Claude's writes stay
create-shaped](../../decisions/2026-10-30-claude-writes-stay-create-shaped.md),
[Claude edits intakes](../../decisions/2026-12-09-claude-edits-intakes.md),
[Claude edits a contact's details](../../decisions/2026-12-10-claude-edits-contacts.md),
[Claude edits tasks and their notes](../../decisions/2026-12-17-claude-edits-tasks.md),
[Claude edits events, and sends no mail](../../decisions/2026-12-17-claude-edits-events.md)
and [Claude works the matter record, and deletes when told
to](../../decisions/2026-12-21-claude-works-the-matter-record.md), which
made edits ordinary and added the deletes;
the third intake write the intakes record describes,
`write_intake_assessment`,
went with the Assessment the same day
([record](../../decisions/2026-12-09-intake-assessment-and-chat-retired.md)).

- **Timeline facts and witnesses**: `create_fact` and `create_witness`
  reuse `_create_fact_from_entry()` and `_create_witness_from_entry()`
  (validation, matter scoping of cited ids, name dedup): exactly what
  the in-app chat's fenced blocks can do, no more.
- **Tasks**: `create_task` reuses `create_task_from_ai_entry()`,
  assigned to the acting user. A description outside
  `DESCRIPTION_MIN_LENGTH` to `DESCRIPTION_MAX_LENGTH`
  (`apps/tasks/constants.py`: 4 to 200, the column's width and the task
  form's limit) is a 400 that gives the length sent; it is never cut to
  fit. The tool schemas carry the same numbers. The matter is authorized
  in `create_task`, because
  the service resolves by name without an access check, and the task is
  re-pointed after creation in case a duplicate name resolved elsewhere.
  `complete_task` sets `STATUS_COMPLETE` through the model's `save()`,
  which stamps `date_completed`; the checklist guard
  (`can_complete_task()`) applies as on the tasks page, a task already
  complete is reported rather than failed, and a task on a matter the
  user cannot see is a 404.
- **Task fields**: `update_task` (`apps/tasks/api.py`) changes the
  fields the entry names (`EDITABLE_FIELDS`: description, status, due,
  importance, matter_id, assigned_to) and no others; `date_completed`
  is the model's to stamp. The task form's rules are applied by hand,
  as an intake's are, because `TaskForm` wants every field at once. The
  page's guards are asked of the task as it stands, and only for a
  field that would change: `can_complete_task()` before Complete (400),
  `can_change_due_date()` before a new date (403, with the page's
  message). `matter_id` must be in `matters_for_task_form()`, the
  form's own list (the user's active matters, and the one the task is
  on), or null for Admin. `assigned_to` is one active user by full
  name or username, case ignored; no match, or two, is a 400 listing
  the names. One refusal saves nothing; the message lists each change
  old to new. The save runs inside `acting_as(user)` (`utils/middleware.py`), which sets the
  thread's current user for its length: `AuditMixin` then names the
  user, and `Task.save()` stamps `assigned_by` on a hand-over exactly
  as a request would.
- **Task notes**: `create_note` files one `TaskNote` under the acting
  user, dated now, within the note form's 300 characters (a longer one
  is refused, not cut). `update_note` replaces a note's `details` only:
  author, date and time stay, the message returns the words replaced,
  and the history row keeps them. Any user who can reach the task may
  reword any note on it, as `tasks_edit_note` allows. There is no
  delete of a note.
- **Task delete and the checklist**: `delete_task` deletes the task as
  `tasks_delete` does, notes and checklist with it, and says what went.
  `check_item` sets one checklist item done or not (never a section
  heading), stamping `completed_by` and `completed_at` as a click on
  the item does; it takes `done` and does not toggle, so a repeated
  call changes nothing.
- **Task reads**: `list_tasks` is the acting user's own unfinished
  tasks, matter or none, capped at `LIST_CAP`; it exists because a
  task on no matter appears in no matter's tasks section and the
  practice search does not index tasks. `read_task` shows each field
  under the name `update_task` takes and the notes with `[note:ID]`
  handles.
- **Time entries**: `create_time_entry` takes a narrative, hours and an
  optional date and category (one of the matter's `ActivityCategory`
  rows, by name). The matter must be hourly, as the time form requires.
  The rate is `calculate_rate_for_matter()` for the acting user, never
  an argument; the entry is unbilled (`invoice` null, `entered` and
  `comp` false) and flagged `needs_approval`, which the Activity tab's
  Approve action clears (see [Time and billing](time-and-billing.md)).
  Abbreviation codes are not expanded: the model writes the narrative
  in full.
- **Events**: `create_event` applies the event form's rules (a start with
  no end runs an hour via `default_end_time()`, an end date on the start
  date is dropped, times must run forward within a day) and saves the
  event `Pending` so the calendar's default filter shows it. The matter
  is optional, as on the form; without one the event is the firm's. No
  assignee unless `assigned_to_me`, which matches how nearly every event
  in the firm's calendar is kept.
- **Event fields**: `update_event` (`apps/calendar/event_api.py`)
  changes the fields the entry names (`EDITABLE_FIELDS`: the event
  form's fields) and no others. The form's rules are applied by hand, and the
  date and times are settled together in `_settle_when()`: an end date
  on the date is dropped and one before it refused, a start with no
  end runs an hour (`default_end_time()`), and the times must run
  forward within a day. One thing differs from the form on purpose: a
  `start_time` named without an `end_time` carries the end with it,
  keeping the event's length; when that would cross midnight the edit
  is refused and asks for the end. An edit that names no date or time
  does not re-check them, so an old event's odd times do not block a
  change of status. `matter_id` must be in `matters_for_events()` or
  null; `assigned_to` is the whole list, each name through
  `active_user_named()` (`apps/accounts/api_auth.py`, shared with
  `update_task`). The save names the acting user on `user`, as
  `events_edit` does, on the audit fields and on the history row.
- **Events with guests**: the Edit Event dialog calls
  `invitations.after_change()`, which emails the guests when
  `invitations.details()` changes. `update_event` never calls it.
  Instead, when the firm can invite (`can_invite()`) and the event has
  guests, a change to any field in `TOLD_TO_GUESTS` is a 409 that
  names the fields and sends the user to the dialog; nothing is saved.
  Status, matter, assignees, party and type are not among what guests
  are told and still change. With no calendar address nobody would be
  emailed by the dialog either, so the edit goes through.
- **Event delete**: `delete_event` deletes as `events_delete` does,
  except that the dialog first calls `invitations.send_cancellation()`.
  When the firm can invite and the event has guests the delete is a
  409 that sends the user to the dialog, by the same test
  (`_told_guests()`) the edit uses.
- **Matter fields**: `update_matter` (`apps/matters/matter_api.py`)
  changes status, work status, description, practice area (by name,
  from the Overview's list) and jurisdiction. The save is
  `Matter.save()`, so leaving Pending or Open stamps `date_end`,
  concludes the proceedings in progress and clears `gmail_label_name`;
  the message counts the proceedings and says so. The matter's `user`
  becomes the acting user, as the Edit Matter form leaves it.
- **Proceedings**: `create_proceeding` wants a filing date, a forum
  and a case number, defaults the status to Ongoing, and makes a
  matter's first proceeding primary and nicknamed Main, as the Add
  Proceeding form starts it. A case number already on the matter is
  reported, not doubled. `update_proceeding` is the strict edit;
  `primary: true` unmarks the matter's others in `Proceeding.save()`.
  `delete_proceeding` counts what was filed under the proceeding
  through the model's reverse relations (documents, `SET_NULL`), so
  the core does not import the case builder to say it.
- **Settlement entries**: `create_entry` wants a type and an amount
  and defaults the date to today; `update_entry` is the strict edit;
  `delete_entry` gives the entry as it read. Notes are held to the
  column's 50 characters and refused when longer.
- **Parties**: `assign_contact` puts an existing contact on a matter
  with a role from `assignable_roles()` and a group from
  `Group.objects.for_matter()`, by name; `already_assigned()` stops a
  duplicate. `update_party` and `remove_party` refuse the client
  mirror row (`is_client_mirror()`, 403) as the Contacts tab does, and
  a removal runs the signal that drops the contact from the matter's
  billing contacts.
- **Time edits**: `update_time_entry` changes `actions`, `hours`,
  `date` and `category` and nothing else, and sets `needs_approval`.
  It and `delete_time_entry` are tighter than `time_edit` on purpose:
  the entry must be the acting user's own (or the user an
  administrator: 403 otherwise), and on no invoice at all (409), where
  the page stops only at a finalized one.
- **Expenses**: `create_expense` makes one `ExpenseEntry`, unbilled,
  with the form's category list and the column's limit ($9,999.99).
  The shorthand the form expands ("ff ") is not expanded.
- **New intakes**: `create_intake` reuses `_cleaned()` over a blank
  intake with the form's defaults, then calls `notify_new_intake()`,
  as the Add Intake form does, so the users who asked are emailed.
  `read_intake` shows `Intake.assessment` when there is one; nothing
  writes it from here.
- **Event reads**: `list_events` is every event the user may see on a
  span of days (default thirty from today, at most `LIST_RANGE_DAYS`),
  an event over several days counted on each; it exists because the
  firm's events are in no matter's section. `read_event` shows each
  field under the name `update_event` takes, then the guests. The
  matter's events section (`format_events()` in `apps/ai/context.py`)
  prints each line through `event_line()`, so it carries the
  `[event:ID]` handle and the times.
- **Contacts**: `create_contact` makes one address-book row, name-deduped
  (a same-named contact is reported and its details left alone), with
  the contact form's normalisation (`normalize_phone()`, lower-cased
  email). With `matter_id` it also puts the contact on the matter as a
  `Relationship`, which needs a `role` from `assignable_roles()` and a
  `group` from the matter's groups (`Group.objects.for_matter()`, the
  Client group included, as the Assign Contact dialog offers: a
  representative, an insurer or an additional client goes there; the
  system Client role, which marks the matter's own client, is not in
  `assignable_roles()`); both are
  resolved before anything is created, so a bad name leaves no orphan,
  and a refusal lists the names to choose from. `already_assigned()`
  stops a duplicate party row.
- **Contact details**: `update_contact` changes the fields the entry
  names (`EDITABLE_FIELDS` in `apps/contacts/api.py`: name, company,
  both emails, the three phones and their labels, address, website,
  notes) and no others; the folder, the referral fields and the
  contact's place on a matter are not among them. The rules are
  `ContactForm`'s own: the form is run over the whole contact, on a
  copy, and only the named fields are read back or can refuse the
  edit, so a stored value the form would no longer take does not block
  a change to another field. Beyond the form, a rename to a name
  another contact holds is a 400 (`create_contact` and
  `set_referral` find contacts by name). One bad value saves nothing;
  an empty string or null clears any field but the name; the message
  lists each change old to new. The save names the acting user on
  `user`, `updated_by` and the history row, then calls
  `google.refresh_copies()`, as the contact page's edit does, so every
  user's copy in Google Contacts is replaced. `read_contact` shows
  each field under the name `update_contact` takes for it; the lists
  elsewhere show only the first email and phone.
- **Intake fields**: `update_intake` changes the fields the entry names
  (`EDITABLE_FIELDS`: the intake form's fields and importance) and no
  others. The intake form's rules are applied by hand, not through
  `IntakeForm`, which wants every required field at once and would
  refuse an inbound-filed intake for a field the caller never
  mentioned. One bad value is a 400 and nothing is saved; an empty
  string (null for `value`) clears an optional field; the message lists
  each change old to new, and a value already as asked is not a change.
  The save goes through `Intake.save()`, so leaving Open clears the
  view records as on the page.
- **Intake notes**: `create_note` files one `Note` under the acting
  user, typed from the note form's list (default Comment), dated now
  unless given a date and time. There is no edit and no delete.
- **Referred by**: `set_referral` writes the intake's one `Referral`
  through `referrals.record()`, the function the Referred By dialog
  saves with, so the firm rule and the hand-off to the intake's matter
  are the dialog's. The source is any contact (by id, or by exact name;
  a near miss or a duplicate name is a 400 listing the candidates,
  sources first) or a new contact made from `new_source_name` and
  `new_source_type`, refused when a contact already has the name.
  `source_type` sets the kind on the contact named. "Is a source" is
  derived, not stored: `ContactQuerySet.referral_sources()` is a contact
  on a referral (as source or firm) or with a `source_type`. The
  firm defaults to the source's own, the date to the referral's and then
  the intake's, the notes to the referral's. There is no clearing a
  referral from Claude.
- **Who did it**: there is no signed-in request behind an MCP call, so
  `CurrentUserMiddleware` has no user to give. The intake functions set
  `updated_by` (and `created_by` on a note) and `_history_user`
  themselves (`_save_as()`), so the history row carries both the user
  and the values before the edit.

## Things that bite

- **A new write tool is named for what it does.** `add_`, `assign_`,
  `update_`, `delete_` or `remove_`: a test in
  `apps/mcp/tests/test_server.py` requires every `update_`, `delete_`
  and `remove_` tool to be marked destructive and no `add_` tool to be.
- **A row reached by its own id must be checked against its matter.**
  The matter-record modules do it in `on_open_matter()`. The
  Proceedings and Settlement pages did not until 2026-12-21: they
  checked the matter in the URL and loaded the row by id alone.
- **A rule added to the proceeding, settlement, time or expense form
  must be added to its service module**, as with tasks and intakes
  below: each applies its form's rules by hand.

- **A new contact form field is not editable from Claude until it is
  added** to `EDITABLE_FIELDS` in `apps/contacts/api.py` and to
  `update_contact`'s schema in `tools.py`. Its validation comes with it,
  from `ContactForm`.
- **`TOLD_TO_GUESTS` must follow `invitations.details()`.** A field
  added to what guests are told and not to that tuple in
  `apps/calendar/event_api.py` would let Claude change it on an event
  with guests without their hearing of it. A test compares the two.
- **A task rule added to the page must be added to `update_task`.**
  `apps/tasks/api.py` applies the task form's rules and the page's
  guards by hand (`_cleaned()`, then the checklist and due-date checks);
  a new guard in `apps/tasks/views.py` or `TaskForm` does not reach
  Claude on its own. Saving a task outside `acting_as()` (`utils/middleware.py`) leaves
  `assigned_by` unstamped, because `Task.save()` reads the thread's
  current user and an MCP request's is anonymous.
- **A new intake form field is not editable from Claude until it is
  added** to `EDITABLE_FIELDS` and `_cleaned()` in `apps/intakes/api.py`
  and to `update_intake`'s schema in `tools.py` (the schema refuses
  unknown properties). The status, channel and note-type enums follow
  the forms' own lists.

- **The formatters are shared on purpose.** A change to a section
  formatter in `apps/ai/context.py` changes what the in-app chat, Claude
  and the JSON API see; a new section needs a `SECTIONS` entry and, if
  it carries money, a place in `FINANCIAL_SECTIONS`, and the `enum` in
  `read_matter`'s schema follows `SECTIONS` automatically.
- **Matter scope differs by API.** The matter functions serve open
  matters only; the practice-wide search lists matters of any status,
  because it is navigational.
- **The `resource` must match the URL the user typed.** The protected
  resource metadata says `https://host/mcp`; a proxy that changes the
  host, or a user who types a different one, breaks the token exchange.
  `PUBLIC_BASE_URL` pins it.
- **Registration is open.** It has to be: Claude registers before any
  user is involved. A client has no access until a user allows it, so
  the only thing registration can do is make rows; it is rate-limited
  per IP and rows nobody connected within a day are swept on the next
  registration.
- **Refresh reuse inside sixty seconds is tolerated.** Two of Claude's
  workers can refresh the same token at once; within
  `REFRESH_REUSE_GRACE` the second gets its own pair. Later reuse is
  treated as theft and revokes the connection (OAuth 2.1 section 4.3.1).
- **Email threads list most-recent-activity first** (2026-09-25), so the
  40k truncation drops the oldest; keep that order when touching
  `_format_email_threads()`.

How this replaced the per-user stdio script is recorded in
[Claude connects over a remote MCP server with OAuth](../../decisions/2026-10-30-claude-connects-over-remote-mcp.md).

## Related

- [Claude](../../admin/integrations/claude-desktop.md) for setup;
  [The archive and the shared AI helpers](ai/context.md)
  for the matter tools and the search handler this reuses; [Drafts](drafts.md)
  for the companion that shares the API token.
