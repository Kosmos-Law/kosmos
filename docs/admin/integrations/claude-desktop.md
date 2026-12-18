# Claude

Claude can work with Kosmos directly: claude.ai on the web, Claude
Desktop, the mobile apps, Cowork and Claude Code all connect the same
way. For any open matter the user can access, Claude reads the full
record (contacts, rates, activity, events, tasks, proceedings,
settlement, documents, highlights, timeline, witnesses, synced emails,
earlier AI conversations, invoices) and searches across the practice.
It also reads the firm's intakes, for a user with the Intakes
permission. Writes are narrow and deliberate: on a matter Claude only
adds records (timeline facts, witnesses, tasks, time entries, events,
contacts) and edits a task, its notes and a calendar event; on an intake it can also edit
the fields and post a note, and it can edit a contact's details. Access is per user: Claude signs in as the user, through
Kosmos's own sign-in, and sees exactly what that user can see.
Deactivating the user, or disconnecting under Settings → Claude, ends the
access at once.

Kosmos is a remote MCP server (`/mcp`) with its own OAuth 2.1
authorization server. Nothing is configured on the server for it, and
nothing is installed on the user's machine. How the pieces fit together
is in the developer guide: [MCP server and JSON APIs](../../dev/subsystems/mcp.md).

## What the server needs

- **HTTPS at a public address.** Claude's connections come from
  Anthropic's servers, not from the user's computer, so the Kosmos host
  must be reachable from the internet (from Anthropic's published egress
  range, `160.79.104.0/21`, if a firewall limits who may connect). A
  server on a private network or behind a VPN cannot be connected, and
  the browser that signs the user in must reach it too.
- **The right public address.** The connector URL on the Settings page
  is built from the request, or from `PUBLIC_BASE_URL` when that is set.
  Behind a proxy that rewrites the host, set `PUBLIC_BASE_URL` to the
  address users type, or the addresses in the OAuth metadata will not
  match and the sign-in fails.
- **The well-known paths at the root.** `/.well-known/oauth-protected-resource`
  and `/.well-known/oauth-authorization-server` are served by Kosmos; a
  reverse proxy that routes `/.well-known/` elsewhere (for certificate
  renewal, say) must pass these two on. A rule that refuses hidden
  paths (`location ~ /\.` in nginx) catches them too; the shipped
  `kosmos-security.conf` puts a `location ^~ /.well-known/oauth-`
  before its own.

## User setup

1. In Kosmos, open **Settings → Claude** and copy the connector address
   (`https://<your host>/mcp`).
2. In Claude, open Settings, then Connectors, and choose **Add custom
   connector**. Name it Kosmos, paste the address as the server URL, and
   leave the OAuth settings as they are.
3. Click **Connect**. The browser opens Kosmos: sign in if asked (the
   usual email code or authenticator app), and click **Allow**.
4. Back in Claude, the Kosmos tools are available in every conversation,
   on every device signed in to that Claude account.

In Claude Code, the same connection is
`claude mcp add --transport http kosmos https://<your host>/mcp` followed
by `/mcp` in the session to sign in.

A connection stays until the user disconnects it (Settings → Claude, or
in Claude's connector settings), an administrator deactivates the user,
or it goes ninety days unused. Each connection is listed on the Settings
page with when it was made and last used.

## Scoping a Claude Project to a matter

Matter scoping is conversational: the tools take the matter as a
parameter, and a per-matter Claude Project carries it in its
instructions, e.g.:

> This project concerns the Kosmos matter "Rivera v. Northside Logistics".
> Resolve it once with find_matter, then pass its matter_id to the
> read_matter, search_matter, and add_fact tools.

## What Claude can write

Fifteen writes, each made only when the user asks for it. Claude asks
before calling a write tool unless the user has chosen "always allow"
for it in Claude's connector settings. Seven are on the matter side and
overwrite nothing: each creates one record or, for complete_task,
changes one status. One edits a calendar event, and replaces what is
there. Three are on tasks: the edit and the rewording of a
note replace what is there, and a new note does not. Three are on
intakes, and two of those, the edit and the referrer, replace what is
there. The fifteenth edits a contact's details, and replaces what is
there too.

- **Timeline facts and witnesses**: added to a matter, with the same
  validation the in-app chat applied.
- **Tasks**: added, assigned to the user who connected; and marked
  complete, which the Tasks page can undo. A task with an unfinished
  checklist is refused, as on the Tasks page.
    - **Edit a task**: its description, status, due date, importance,
      matter (or none, for an Admin task) and who holds it. Only the
      fields the user names change, one invalid value refuses the whole
      edit, and Claude reports each change as old to new. The Tasks
      page's rules hold: Complete is refused while the checklist is
      unfinished, the due date of a task someone else assigned stays
      the assignor's to move, the matter must be one the user can see,
      and handing a task to someone else records the connected user as
      its assignor. A name that matches no one user is refused with
      the names to choose from. Claude cannot delete a task or change
      its checklist.
    - **Task notes**: a note is posted as the connected user, dated
      now, within the page's 300 characters. Claude can also reword a
      note, anyone's, as any user can on the task's page; the note
      keeps its author and date, Claude reports the words it replaced,
      and the note's history keeps them. Claude cannot delete a note.
    - Claude finds a task in a matter's tasks section, or in the
      connected user's own list of unfinished tasks, and reads one in
      full with its notes.
- **Time entries**: logged on an hourly matter as the connected user, at
  that user's rate for the matter (Claude cannot set a rate). The entry
  carries a "Needs approval" badge on the Activity tab until the user
  (or an admin) selects it and clicks Approve; the Needs Approval choice
  in the date dropdown lists every entry waiting. A draft invoice that
  holds such an entry cannot be approved or sent until the entry is.
- **Events**: added to a matter's calendar or the firm's, with the same
  rules as the event form. The event is the firm's (everyone's) unless
  the user asks for it on their own calendar.
    - **Edit an event**: its description, date and times, status,
      matter (or none, for the firm's), who it is assigned to,
      location, meeting link and details. Only the fields the user
      names change, one invalid value refuses the whole edit, and
      Claude reports each change as old to new. Moving the start alone
      keeps the event's length. A name that matches no one user is
      refused with the names to choose from.
    - **An event with guests**: Claude sends no mail. On the Edit Event
      dialog, a change to an event's date, times, description,
      location, meeting link or details emails its guests the new
      invitation; from Claude that change is refused, and Claude tells
      the user to make it in Kosmos. Its status, matter and assignees
      can still be changed. Claude cannot delete an event, invite or
      remove a guest, or set a reminder.
    - Claude finds an event in a matter's events section, or by date
      across every matter the user can see and the firm's own events,
      and reads one in full with its guests.
- **Contacts**: added to the address book, and optionally put on a matter
  with a role and a group. A contact with the same name is not duplicated.
  The group may be the Client group, for someone on the client's side
  (a representative, an insurer, an additional client); the matter's
  client itself is still set on the matter in Kosmos.
    - **Edit a contact**: name, company, the two emails, the three phone
      numbers and their labels, address, website and notes. Only the
      fields the user names change, the rules are the contact form's
      (a rename to another contact's name is refused as well), and one
      invalid value refuses the whole edit. Claude reports each change
      as old to new, the edit is in the contact's history under the
      connected user, and every user's copy in Google Contacts takes
      it, as when the contact is edited on its page. The change is to
      the firm's one address-book entry, so it shows on every matter
      the contact is on. Claude cannot delete a contact, move it to a
      folder, change its role on a matter or its referral details.
- **Intakes** (users with the Intakes permission only):
    - **Edit an intake**: name, status, importance, open date, channel,
      practice area, phone, email, value and the two addresses. Only the
      fields the user names change, the rules are the intake form's, and
      one invalid value refuses the whole edit. Claude reports each
      change as old to new.
    - **Post a note**, under the connected user's name, with a type
      (Comment, Call In, Call Out and the rest) and a date and time.
      Notes are added only; Claude cannot edit or delete one.
    - **Record who referred it**: any contact, by name or id, or a
      new one the user asks Claude to add (refused when a contact
      already has that name). This replaces the referrer already on the
      intake. Claude can set the contact's kind of source at the same
      time, and cannot remove a referral.

  Claude cannot create or delete an intake, or
  send it an email or a form. Every edit is recorded in the intake's
  history under the connected user, with the values before it.

Nothing on the money side (invoices, payments, trust) and nothing that
sends mail can be changed from Claude.

## Troubleshooting

- **"Couldn't reach the MCP server"** when adding the connector: Claude
  could not fetch `https://<host>/mcp` or the well-known documents from
  Anthropic's servers. Check that the host is public, that the
  certificate is valid, and that the proxy passes `/.well-known/` on.
  `curl -i https://<host>/mcp` from outside should answer `401` with a
  `WWW-Authenticate` header.
- **"Couldn't register with Kosmos's sign-in service"**: Claude could
  not read the well-known documents, fell back to `/register` at the
  root, and found nothing there. `curl -i
  https://<host>/.well-known/oauth-authorization-server` should answer
  `200` with JSON; a `403` from nginx means a hidden-files rule is in
  front of it (see the well-known note above).
- **The sign-in page says the connection cannot be made**: the
  application's redirect address is not one it registered, or its
  client id is unknown. Remove the connector in Claude and add it again.
- **The sign-in loops or lands on the Dash**: the address Claude used
  does not match the one Kosmos believes is its own. Set
  `PUBLIC_BASE_URL`.
- **Tools fail with "Your Kosmos account does not have financial
  access"**: as in the application, the ledger, trust and rates need the
  Financial permission.
- **Intake tools fail with "Your Kosmos account does not have the
  Intakes permission"**: as in the application, intakes need the Intakes
  permission.
