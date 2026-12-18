"""The tools the remote MCP server offers Claude: one per service function
in apps/ai/api.py, apps/search/api.py, apps/intakes/api.py,
apps/contacts/api.py, apps/tasks/api.py and apps/calendar/event_api.py,
which own all access control,
ranking and formatting. This module only describes the tools (name,
description, JSON schema) and turns their results into text.

Reads cover every section of a matter (including its AI conversations,
ledger and trust position), invoices, the matter's hybrid keyword and
semantic material search, and the practice-wide search; writes are
narrow: create-only timeline facts, witnesses, tasks, time entries,
events and contacts, and marking a task complete (a reversible update).
Four records Claude edits: an intake (its fields, its notes, added and
never changed, and who referred it), a contact's details, a task (its
fields and its notes, added and reworded) and an event (never a change
its guests would be emailed about). Money
reads require the user's financial permission in Kosmos, intakes the
Intakes permission.
"""

from dataclasses import dataclass
from typing import Callable

from apps.accounts.api_auth import ApiError
from apps.ai import api
from apps.calendar import event_api
from apps.contacts import api as contacts_api
from apps.intakes import api as intakes_api
from apps.search.api import search_practice
from apps.tasks import api as tasks_api

READ_TRUNCATE_CHARS = 40_000

MATTER_SECTIONS = list(api.SECTIONS)


class ToolError(Exception):
    """What the model is told when a tool cannot do what it was asked:
    the text travels back as an error result, not a protocol error."""


class InvalidArguments(Exception):
    """Arguments that do not fit the tool's schema: a protocol error."""


def _truncate(content):
    if len(content) <= READ_TRUNCATE_CHARS:
        return content
    total = len(content)
    return (
        content[:READ_TRUNCATE_CHARS]
        + f"\n\n[truncated at {READ_TRUNCATE_CHARS:,} characters; {total:,} total]"
    )


def _int(args, name, required=True):
    value = args.get(name)
    if value is None:
        if required:
            raise InvalidArguments(f"{name} is required.")
        return None
    if isinstance(value, bool):
        raise InvalidArguments(f"{name} must be an integer.")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise InvalidArguments(f"{name} must be an integer.")


def _str(args, name, required=True):
    value = args.get(name)
    if value is None or value == "":
        if required:
            raise InvalidArguments(f"{name} is required.")
        return None
    if not isinstance(value, str):
        raise InvalidArguments(f"{name} must be a string.")
    return value


def _list(args, name):
    value = args.get(name)
    if value is None:
        return None
    if not isinstance(value, list):
        raise InvalidArguments(f"{name} must be a list.")
    return value


def _number(args, name):
    value = args.get(name)
    if value is None:
        raise InvalidArguments(f"{name} is required.")
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise InvalidArguments(f"{name} must be a number.")
    return value


def _bool(args, name):
    value = args.get(name)
    if value is None:
        return False
    if not isinstance(value, bool):
        raise InvalidArguments(f"{name} must be true or false.")
    return value


def _call(service, *args):
    """Run a service function, relaying its refusal to the model."""
    try:
        return service(*args)
    except ApiError as exc:
        raise ToolError(f"Kosmos API error ({exc.status}): {exc.message}")


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------


def find_matter(user, args):
    query = _str(args, "query")
    matters = _call(api.list_matters, user, query)
    if not matters:
        return f"No open matters match {query!r}."
    return "\n".join(f"- [id {m['id']}] {m['name']}" for m in matters)


def read_matter(user, args):
    result = _call(
        api.read_section, user, _int(args, "matter_id"), _str(args, "section")
    )
    return _truncate(result["text"])


def search_matter(user, args):
    body = {
        "query": _str(args, "query", required=False),
        "queries": _list(args, "queries"),
        "kinds": _list(args, "kinds"),
        "limit": _int(args, "limit", required=False) or 15,
    }
    result = _call(api.search_materials, user, _int(args, "matter_id"), body)
    hits = result["hits"]
    if not hits:
        return f"No materials match {result['queries']!r}."
    lines = []
    for hit in hits:
        bits = [hit["name"]]
        if hit.get("category"):
            bits.append(hit["category"])
        if hit.get("date"):
            bits.append(hit["date"])
        flags = []
        if hit.get("semantic"):
            flags.append("semantic")
        if hit.get("fuzzy"):
            flags.append("fuzzy")
        if hit.get("matched") and len(result["queries"]) > 1:
            flags.append("matched: " + "; ".join(hit["matched"]))
        line = f"- [{hit['handle']}] {' | '.join(bits)}"
        if flags:
            line += f" ({', '.join(flags)})"
        if hit.get("snippet"):
            line += f"\n  {hit['snippet']}"
        if hit.get("summary"):
            line += f"\n  Summary: {hit['summary']}"
        lines.append(line)
    if result.get("note"):
        lines.append(result["note"])
    return "\n".join(lines)


def search_kosmos(user, args):
    result = _call(
        search_practice, user, _str(args, "query"), _str(args, "scope", False) or "all"
    )
    return result["text"]


def read_document(user, args):
    doc = _call(api.read_document, user, _int(args, "document_id"))
    text = doc["text"] or f"(no extracted text; OCR status: {doc['ocr_status']})"
    return (
        f"# {doc['name']}\n"
        f"Matter: {doc['matter']}\n"
        f"Category: {doc['category']}, date: {doc['date'] or 'none'}\n\n"
        f"{_truncate(text)}"
    )


def read_email_thread(user, args):
    result = _call(
        api.read_email_thread, user, _int(args, "matter_id"), _str(args, "thread_id")
    )
    return _truncate(result["text"])


def read_conversation(user, args):
    result = _call(
        api.read_conversation,
        user,
        _int(args, "matter_id"),
        _int(args, "conversation_id"),
    )
    return (
        f"# {result['title']}\n"
        f"Matter: {result['matter']}\n"
        f"Mode: {result['kind']}, model: {result['llm']}\n\n"
        f"{_truncate(result['text'])}"
    )


def read_invoice(user, args):
    result = _call(api.read_invoice, user, _int(args, "invoice_id"))
    return f"Matter: {result['matter']}\n\n{_truncate(result['text'])}"


def add_fact(user, args):
    entry = {
        "description": _str(args, "description"),
        "date": _str(args, "date", False),
        "time": _str(args, "time", False),
        "importance": _int(args, "importance", False) or 4,
        "color": _str(args, "color", False),
        "highlights": _list(args, "highlight_ids") or [],
        "documents": _list(args, "document_ids") or [],
    }
    return _call(api.create_fact, user, _int(args, "matter_id"), entry)["message"]


def add_witness(user, args):
    entry = {
        "name": _str(args, "name"),
        "affiliation": _str(args, "affiliation", False),
        "alignment": _str(args, "alignment", False) or "neutral",
        "knowledge": _str(args, "knowledge", False),
        "phone": _str(args, "phone", False),
        "email": _str(args, "email", False),
        "address": _str(args, "address", False),
        "importance": _int(args, "importance", False) or 4,
    }
    payload, _created = _call(api.create_witness, user, _int(args, "matter_id"), entry)
    return payload["message"]


def add_task(user, args):
    entry = {
        "description": _str(args, "description"),
        "matter_id": _int(args, "matter_id", False),
        "due": _str(args, "due", False),
        "importance": _int(args, "importance", False) or 4,
    }
    result = _call(api.create_task, user, entry)
    return f"{result['message']} [{result['matter']}]"


def add_time_entry(user, args):
    entry = {
        "actions": _str(args, "actions"),
        "hours": _number(args, "hours"),
        "date": _str(args, "date", False),
        "category": _str(args, "category", False),
    }
    return _call(api.create_time_entry, user, _int(args, "matter_id"), entry)["message"]


def add_event(user, args):
    entry = {
        "description": _str(args, "description"),
        "date": _str(args, "date"),
        "matter_id": _int(args, "matter_id", False),
        "end_date": _str(args, "end_date", False),
        "start_time": _str(args, "start_time", False),
        "end_time": _str(args, "end_time", False),
        "party": _str(args, "party", False),
        "location": _str(args, "location", False),
        "details": _str(args, "details", False),
        "assigned_to_me": _bool(args, "assigned_to_me"),
    }
    return _call(api.create_event, user, entry)["message"]


def list_events(user, args):
    return _call(
        event_api.list_events,
        user,
        _str(args, "start", False),
        _str(args, "end", False),
    )["text"]


def read_event(user, args):
    return _truncate(_call(event_api.read_event, user, _int(args, "event_id"))["text"])


def update_event(user, args):
    event_id = _int(args, "event_id")
    # Passed through as given, as update_task's are: null clears a time or
    # the end date, and takes the event off its matter. The service validates.
    entry = {k: v for k, v in args.items() if k != "event_id"}
    if not entry:
        raise InvalidArguments("Name at least one field to change.")
    return _call(event_api.update_event, user, event_id, entry)["message"]


def complete_task(user, args):
    return _call(api.complete_task, user, _int(args, "task_id"))["message"]


def list_tasks(user, args):
    return _call(tasks_api.list_tasks, user)["text"]


def read_task(user, args):
    return _truncate(_call(tasks_api.read_task, user, _int(args, "task_id"))["text"])


def update_task(user, args):
    task_id = _int(args, "task_id")
    # Passed through as given, as update_intake's are: null clears the
    # due date, and takes the task off its matter. The service validates.
    entry = {k: v for k, v in args.items() if k != "task_id"}
    if not entry:
        raise InvalidArguments("Name at least one field to change.")
    return _call(tasks_api.update_task, user, task_id, entry)["message"]


def add_task_note(user, args):
    entry = {"details": _str(args, "details")}
    return _call(tasks_api.create_note, user, _int(args, "task_id"), entry)["message"]


def update_task_note(user, args):
    entry = {"details": _str(args, "details")}
    return _call(tasks_api.update_note, user, _int(args, "note_id"), entry)["message"]


def add_contact(user, args):
    entry = {
        "name": _str(args, "name"),
        "company": _str(args, "company", False),
        "email": _str(args, "email", False),
        "phone": _str(args, "phone", False),
        "address": _str(args, "address", False),
        "notes": _str(args, "notes", False),
        "matter_id": _int(args, "matter_id", False),
        "role": _str(args, "role", False),
        "group": _str(args, "group", False),
    }
    payload, _created = _call(api.create_contact, user, entry)
    return payload["message"]


def read_contact(user, args):
    return _call(contacts_api.read_contact, user, _int(args, "contact_id"))["text"]


def update_contact(user, args):
    contact_id = _int(args, "contact_id")
    # Passed through as given, as update_intake's are: a blank string or
    # null clears a field. The service validates.
    entry = {k: v for k, v in args.items() if k != "contact_id"}
    if not entry:
        raise InvalidArguments("Name at least one field to change.")
    return _call(contacts_api.update_contact, user, contact_id, entry)["message"]


def list_intakes(user, args):
    status = _str(args, "status", False) or "Open"
    return _call(intakes_api.list_intakes, user, status)["text"]


def read_intake(user, args):
    result = _call(intakes_api.read_intake, user, _int(args, "intake_id"))
    return _truncate(result["text"])


def update_intake(user, args):
    intake_id = _int(args, "intake_id")
    # Passed through as given: a blank string or null clears a field, so
    # "absent" and "empty" must stay distinct. The service validates.
    entry = {k: v for k, v in args.items() if k != "intake_id"}
    if not entry:
        raise InvalidArguments("Name at least one field to change.")
    return _call(intakes_api.update_intake, user, intake_id, entry)["message"]


def add_intake_note(user, args):
    entry = {
        "details": _str(args, "details"),
        "type": _str(args, "type", False),
        "date": _str(args, "date", False),
        "time": _str(args, "time", False),
    }
    return _call(intakes_api.create_note, user, _int(args, "intake_id"), entry)[
        "message"
    ]


def set_intake_referral(user, args):
    entry = {
        name: args[name]
        for name in (
            "source_id",
            "source_name",
            "new_source_name",
            "new_source_type",
            "source_type",
            "firm_id",
            "date",
            "notes",
        )
        if name in args
    }
    return _call(intakes_api.set_referral, user, _int(args, "intake_id"), entry)[
        "message"
    ]


# ---------------------------------------------------------------------------
# Descriptions and schemas: what Claude reads to decide what to call
# ---------------------------------------------------------------------------


def _schema(properties, required=()):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


_MATTER_ID = {
    "type": "integer",
    "description": "The matter's id, from find_matter or search_kosmos.",
}
_IMPORTANCE = {
    "type": "integer",
    "minimum": 1,
    "maximum": 7,
    "description": "1-7 (4 = normal).",
}
_ID_LIST = {"type": "array", "items": {"type": "integer"}}
_INTAKE_ID = {
    "type": "integer",
    "description": "The intake's id, from list_intakes or search_kosmos.",
}
_CLEARABLE = {"type": ["string", "null"]}
_CONTACT_ID = {
    "type": "integer",
    "description": "The contact's id, from a [contact:ID] handle: a "
    "matter's contacts section, search_kosmos, read_intake or add_contact.",
}
_EVENT_ID = {
    "type": "integer",
    "description": "The event's id, from an [event:ID] handle: list_events "
    "or a matter's events section.",
}
_TASK_ID = {
    "type": "integer",
    "description": "The task's id, from a [task:ID] handle: list_tasks or "
    "a matter's tasks section.",
}
_TASK_DESCRIPTION = {
    "type": "string",
    "minLength": tasks_api.DESCRIPTION_MIN_LENGTH,
    "maxLength": tasks_api.DESCRIPTION_MAX_LENGTH,
}
_NOTE_DETAILS = {"type": "string", "minLength": 1, "maxLength": tasks_api.NOTE_LIMIT}
_PHONE_LABEL = {
    "type": ["string", "null"],
    "enum": [*contacts_api.PHONE_LABELS, "", None],
}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict
    run: Callable
    read_only: bool = True
    # Overwrites something a person may have written (an edit, a
    # replacement), as against adding a record beside what is there.
    destructive: bool = False

    def listing(self):
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "readOnlyHint": self.read_only,
                "destructiveHint": self.destructive,
                "openWorldHint": False,
            },
        }


TOOLS = [
    Tool(
        "find_matter",
        "Find open Kosmos matters by name (case-insensitive contains match). "
        "Use this once to resolve a matter name (e.g. from the project "
        "instructions) to its matter_id, then pass that id to the other "
        "matter tools. Returns each match as its id and full name.",
        _schema({"query": {"type": "string"}}, ["query"]),
        find_matter,
    ),
    Tool(
        "read_matter",
        "Read one section of a matter's record (resolve the id with "
        "find_matter first).\n\n"
        "Sections: overview, contacts (the parties with [contact:ID] "
        "handles, and the groups and roles add_contact may use), rates "
        "(billing setup and hourly "
        "rates), activity (time entries, expenses, and flat fees with "
        "category coding), events (the next 15 and the last 5, with "
        "[event:ID] handles for read_event and update_event), tasks "
        "(capped at 20, with [task:ID] "
        "handles for read_task, update_task and complete_task), "
        "proceedings, "
        "settlement, documents (metadata manifest; use read_document for a "
        "document's full text), highlights (excerpts with [hl:ID] handles "
        "usable as add_fact sources), timeline (the facts chronology), "
        "witnesses, emails (thread manifest, most recent activity first; "
        "use read_email_thread for a full thread, and search_matter with "
        'kinds=["email"] for older threads past the truncation point), '
        "conversations (manifest of earlier AI chats on the matter with "
        "[conv:ID] handles; use read_conversation for a transcript), ledger "
        "(sent invoices, payments, credits, running balance, unbilled work, "
        "unsent invoices, open payment requests; [inv:ID] handles feed "
        "read_invoice), trust (the client's trust balance, trust available, "
        "and transaction history).\n\n"
        "ledger and trust require the user's financial permission in Kosmos. "
        "Start with overview; then read only the sections the question needs.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "section": {"type": "string", "enum": MATTER_SECTIONS},
            },
            ["matter_id", "section"],
        ),
        read_matter,
    ),
    Tool(
        "search_matter",
        "Hybrid search across one matter's materials: documents (OCR text), "
        "synced emails, highlights, and timeline facts. Matches by meaning as "
        "well as by words (semantic neighbors are merged with the keyword "
        "hits).\n\n"
        'Keyword side: words are stemmed and ANDed; use "quoted phrases" '
        "for exact wording, OR between alternatives, and -word to exclude. "
        "Prefer queries with 2 to 4 differently phrased variants (synonyms, "
        "terms of art, statute numbers): one call runs them all and merges "
        "the ranked hits. When nothing matches, near-miss titles come back as "
        "fuzzy hits. kinds restricts to any of: document, email, highlight, "
        "fact. limit is at most 40.\n\n"
        "Each hit carries a snippet and the handle to read the full item "
        "(doc: read_document, thread: read_email_thread; hl: and fact: are "
        "already in the highlights and timeline sections). Hits marked "
        "semantic were found by meaning alone, so the words themselves may "
        "not appear in the text.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "query": {"type": "string"},
                "queries": {"type": "array", "items": {"type": "string"}},
                "kinds": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["document", "email", "highlight", "fact"],
                    },
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 40},
            },
            ["matter_id"],
        ),
        search_matter,
    ),
    Tool(
        "search_kosmos",
        "Search the whole practice the way the Kosmos search page does: "
        "matters (name, status note, description), proceedings (fuzzy case "
        'number: "2024cv12345" finds "2024-CV-12345"), contacts (name, '
        "company, email, phone, notes), and intakes (name, email, phone). An "
        "all-digit query matches client reference ids and phone numbers "
        "exactly.\n\n"
        "scope is one of: all, matters, proceedings, contacts, intakes. "
        "Results carry [matter:ID], [proceeding:ID], [contact:ID], and "
        "[intake:ID] handles; matter ids feed the read_matter tools (open "
        "matters only) and intake ids feed read_intake. Use find_matter "
        "instead when you only need a matter's id by name.",
        _schema(
            {
                "query": {"type": "string"},
                "scope": {
                    "type": "string",
                    "enum": ["all", "matters", "proceedings", "contacts", "intakes"],
                },
            },
            ["query"],
        ),
        search_kosmos,
    ),
    Tool(
        "read_document",
        "Read one document's extracted text, by the [doc:ID] id shown in the "
        "documents section. Returns the OCR/extracted text (scans with no "
        "text yet report their status instead). Very large documents are "
        "truncated, with an explicit marker saying so.",
        _schema({"document_id": {"type": "integer"}}, ["document_id"]),
        read_document,
    ),
    Tool(
        "read_email_thread",
        "Read one synced email thread in full, by the thread id shown in the "
        "emails section. Messages are oldest-first and include any extracted "
        "attachment text. Very large threads are truncated, with an explicit "
        "marker saying so.",
        _schema(
            {"matter_id": _MATTER_ID, "thread_id": {"type": "string"}},
            ["matter_id", "thread_id"],
        ),
        read_email_thread,
    ),
    Tool(
        "read_conversation",
        "Read the full transcript of one earlier AI conversation on a matter, "
        "by the [conv:ID] id shown in the conversations section. Useful when "
        "the section's summary suggests the conversation already analyzed "
        "the question. Messages are oldest-first, each labelled with the "
        "speaker. Very large transcripts are truncated, with an explicit "
        "marker saying so.",
        _schema(
            {"matter_id": _MATTER_ID, "conversation_id": {"type": "integer"}},
            ["matter_id", "conversation_id"],
        ),
        read_conversation,
    ),
    Tool(
        "read_invoice",
        "Read one invoice, by the [inv:ID] id shown in the ledger section: "
        "totals, discount, balance remaining, and every time, expense, and "
        "flat-fee line item. Requires the user's financial permission in "
        "Kosmos. Only for billing questions.",
        _schema({"invoice_id": {"type": "integer"}}, ["invoice_id"]),
        read_invoice,
    ),
    Tool(
        "add_fact",
        "Add one fact to a matter's timeline. Creates immediately; only call "
        "on the user's explicit direction, and read the timeline section "
        "first to avoid duplicating an existing fact.\n\n"
        "description is a terse noun-phrase headline (aim for 20-60 "
        "characters; hard cap 150). date/time are ISO (YYYY-MM-DD, HH:MM); "
        "importance is 1-7 (4 = normal). Source the fact with highlight_ids "
        "([hl:ID] from the highlights section, preferred) or document_ids "
        "([doc:ID]); never cite both for the same source. Ids outside the "
        "matter are silently dropped.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "description": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time": {"type": "string", "description": "HH:MM"},
                "importance": _IMPORTANCE,
                "color": {"type": "string"},
                "highlight_ids": _ID_LIST,
                "document_ids": _ID_LIST,
            },
            ["matter_id", "description"],
        ),
        add_fact,
        read_only=False,
    ),
    Tool(
        "add_witness",
        "Add one witness to a matter. Creates immediately; only call on the "
        "user's explicit direction. A same-named witness already in the "
        "matter is reported instead of duplicated.\n\n"
        "affiliation is the party or faction they belong to; alignment is "
        "friendly, neutral, or hostile as seen from our client's side; "
        "knowledge summarizes what they can testify to. Never guess contact "
        "details (phone, email, address); leave them out unless the record "
        "states them. importance is 1-7 (4 = normal).",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "name": {"type": "string"},
                "affiliation": {"type": "string"},
                "alignment": {
                    "type": "string",
                    "enum": ["friendly", "neutral", "hostile"],
                },
                "knowledge": {"type": "string"},
                "phone": {"type": "string"},
                "email": {"type": "string"},
                "address": {"type": "string"},
                "importance": _IMPORTANCE,
            },
            ["matter_id", "name"],
        ),
        add_witness,
        read_only=False,
    ),
    Tool(
        "add_task",
        "Add one task, assigned to the user's own account. Creates "
        "immediately; only call on the user's explicit direction. "
        f"description is {tasks_api.DESCRIPTION_MIN_LENGTH}-"
        f"{tasks_api.DESCRIPTION_MAX_LENGTH} characters and is refused when "
        "longer, not cut: write it as one short line naming the thing to "
        "do, as a lawyer would jot it, and put any detail in a note with "
        "add_task_note. due is an "
        "ISO date (YYYY-MM-DD); importance is 1-7 (4 = normal). Pass "
        "matter_id to file the task under a matter, or omit it for a general "
        "Admin task.",
        _schema(
            {
                "description": _TASK_DESCRIPTION,
                "matter_id": _MATTER_ID,
                "due": {"type": "string", "description": "YYYY-MM-DD"},
                "importance": _IMPORTANCE,
            },
            ["description"],
        ),
        add_task,
        read_only=False,
    ),
    Tool(
        "add_time_entry",
        "Log one time entry on an hourly matter, as the user, at the user's "
        "rate for that matter (Kosmos sets the rate; never pass one). "
        "Creates immediately, unbilled and marked as needing approval, "
        "which the user or an admin gives on the Activity tab; only call on "
        "the user's explicit direction.\n\n"
        "actions is the billing narrative as it should appear on the "
        "invoice (write it in full; abbreviation codes are not expanded). "
        "hours is decimal, 0.1 to 99.9, rounded to a tenth. date is ISO "
        "(YYYY-MM-DD), today if omitted. category is one of the matter's "
        "activity categories by name (the activity section shows them in "
        "brackets); leave it out when unsure.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "actions": {"type": "string"},
                "hours": {"type": "number", "minimum": 0.1, "maximum": 99.9},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "category": {"type": "string"},
            },
            ["matter_id", "actions", "hours"],
        ),
        add_time_entry,
        read_only=False,
    ),
    Tool(
        "add_event",
        "Add one calendar event. Creates immediately; only call on the "
        "user's explicit direction, and read the events section first to "
        "avoid duplicating one.\n\n"
        "Pass matter_id to put the event on a matter, or omit it for a "
        "firm-wide event. description is 4-255 characters. date is ISO "
        "(YYYY-MM-DD); end_date only for an event over several days. "
        "start_time/end_time are HH:MM (24h); a start with no end runs an "
        "hour; omit both for an all-day event. party is who it is with "
        "(50 characters); location is the place; details is free text "
        "(dial-in, agenda). The event goes on the firm's calendar (everyone's) "
        "unless assigned_to_me is true, which puts it on the user's own.",
        _schema(
            {
                "description": {"type": "string"},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "matter_id": _MATTER_ID,
                "end_date": {"type": "string", "description": "YYYY-MM-DD"},
                "start_time": {"type": "string", "description": "HH:MM"},
                "end_time": {"type": "string", "description": "HH:MM"},
                "party": {"type": "string"},
                "location": {"type": "string"},
                "details": {"type": "string"},
                "assigned_to_me": {"type": "boolean"},
            },
            ["description", "date"],
        ),
        add_event,
        read_only=False,
    ),
    Tool(
        "list_events",
        "List the calendar events the user may see between two days, "
        "inclusive: every matter's and the firm's, earliest first, each "
        "with its [event:ID] handle, day, times, description and matter "
        "(Firm for an event on none). start defaults to today and end to "
        f"{event_api.LIST_DEFAULT_DAYS} days after start; both are ISO "
        f"dates (YYYY-MM-DD). Capped at {event_api.LIST_CAP} events. One "
        "matter's events are in read_matter's events section.",
        _schema(
            {
                "start": {"type": "string", "description": "YYYY-MM-DD"},
                "end": {"type": "string", "description": "YYYY-MM-DD"},
            },
            [],
        ),
        list_events,
    ),
    Tool(
        "read_event",
        "Read one calendar event in full, by its [event:ID] id: date, "
        "times, status, matter, who it is assigned to, location, meeting "
        "link and details, each under the name update_event takes for it, "
        "then its guests and how each answered.",
        _schema({"event_id": _EVENT_ID}, ["event_id"]),
        read_event,
    ),
    Tool(
        "update_event",
        "Edit a calendar event. Applies immediately and overwrites what "
        "is there, on everyone's calendar; only call on the user's "
        "explicit direction, and read_event first. Pass only the fields "
        "to change: every field left out stays as it is. One invalid "
        "value refuses the whole edit and changes nothing. The result "
        "lists each change, old to new.\n\n"
        "description is 4-255 characters. date is ISO (YYYY-MM-DD); "
        "end_date only for an event over several days, null for one day. "
        "start_time and end_time are HH:MM (24h): moving start_time alone "
        "moves the end with it, keeping the event's length; null for "
        "start_time makes the event all day. status is Pending, Complete "
        "or Missed. matter_id moves the event to another open matter, or "
        "null makes it the firm's. assigned_to is the whole list of users "
        "the event is for, each by full name or username exactly (a name "
        "that matches no one is refused with the names to choose from); "
        "an empty list makes it everyone's. location is the place; "
        "meeting_url is the link that joins a virtual meeting; details is "
        "free text and replaces all of what is there, so to add to it "
        "pass the old words with the new. party is who it is with (50 "
        "characters). An empty string or null clears location, "
        "meeting_url, details or party.\n\n"
        "An event with guests is different: a change to its date, times, "
        "description, location, meeting link or details would email the "
        "guests a new invitation, and this tool sends no mail, so that "
        "change is refused and the user makes it in Kosmos. This does not "
        "delete an event, invite or remove a guest, or set a reminder.",
        _schema(
            {
                "event_id": _EVENT_ID,
                "description": {"type": "string", "minLength": 4, "maxLength": 255},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "end_date": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "start_time": {"type": ["string", "null"], "description": "HH:MM"},
                "end_time": {"type": ["string", "null"], "description": "HH:MM"},
                "status": {"type": "string", "enum": event_api.STATUSES},
                "matter_id": {"type": ["integer", "null"]},
                "assigned_to": {"type": "array", "items": {"type": "string"}},
                "location": _CLEARABLE,
                "meeting_url": _CLEARABLE,
                "details": _CLEARABLE,
                "party": _CLEARABLE,
            },
            ["event_id"],
        ),
        update_event,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "complete_task",
        "Mark one task complete, by the [task:ID] id shown in the tasks "
        "section. Applies immediately; only call on the user's explicit "
        "direction. A task already complete is reported, not changed; a "
        "task with an unfinished checklist is refused. Reversible in "
        "Kosmos.",
        _schema({"task_id": {"type": "integer"}}, ["task_id"]),
        complete_task,
        read_only=False,
    ),
    Tool(
        "list_tasks",
        "List the user's own unfinished tasks, on every matter and on none "
        "(Admin), soonest due first, each with its [task:ID] handle, "
        "status, importance (P1-P7), due date and matter. Capped at "
        f"{tasks_api.LIST_CAP}. A matter's tasks, whoever holds them, are "
        "in read_matter's tasks section.",
        _schema({}, []),
        list_tasks,
    ),
    Tool(
        "read_task",
        "Read one task in full, by its [task:ID] id: description, status, "
        "due date, importance, matter, who holds it and who assigned it, "
        "each under the name update_task takes for it, then its notes, "
        "newest first, with the [note:ID] handles update_task_note takes.",
        _schema({"task_id": _TASK_ID}, ["task_id"]),
        read_task,
    ),
    Tool(
        "update_task",
        "Edit a task. Applies immediately and overwrites what is there; "
        "only call on the user's explicit direction. Pass only the fields "
        "to change: every field left out stays as it is. One invalid "
        "value refuses the whole edit and changes nothing. The result "
        "lists each change, old to new.\n\n"
        f"description is {tasks_api.DESCRIPTION_MIN_LENGTH}-"
        f"{tasks_api.DESCRIPTION_MAX_LENGTH} characters, one short line; "
        "detail belongs in a note. status is Pending, In progress, "
        "On hold or Complete; Complete is refused while the task's "
        "checklist is unfinished, and any other status reopens a completed "
        "task. due is an ISO date (YYYY-MM-DD), or null to clear it; the "
        "due date of a task someone else assigned to the user is refused, "
        "because it is the assignor's to move. importance is 1-7 (4 = "
        "normal). matter_id moves the task to another open matter, or "
        "null makes it a general Admin task. assigned_to hands the task "
        "to another user, by full name or username exactly; a name that "
        "matches no one is refused with the names to choose from. Never "
        "guess who a task should go to. This does not delete a task or "
        "change its checklist.",
        _schema(
            {
                "task_id": _TASK_ID,
                "description": _TASK_DESCRIPTION,
                "status": {"type": "string", "enum": tasks_api.STATUSES},
                "due": {"type": ["string", "null"], "description": "YYYY-MM-DD"},
                "importance": _IMPORTANCE,
                "matter_id": {"type": ["integer", "null"]},
                "assigned_to": {"type": "string"},
            },
            ["task_id"],
        ),
        update_task,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_task_note",
        "Post one note on a task, as the user, dated now. Creates "
        "immediately; only call on the user's explicit direction. details "
        f"is the note's words, at most {tasks_api.NOTE_LIMIT} characters "
        "(a longer one is refused, not cut). Markdown is rendered.",
        _schema(
            {"task_id": _TASK_ID, "details": _NOTE_DETAILS},
            ["task_id", "details"],
        ),
        add_task_note,
        read_only=False,
    ),
    Tool(
        "update_task_note",
        "Replace the words of one task note, by the [note:ID] id read_task "
        "shows. Applies immediately and overwrites what is there, whoever "
        "wrote it; only call on the user's explicit direction, and "
        "read_task first. details is the whole new text, at most "
        f"{tasks_api.NOTE_LIMIT} characters: to add to a note, pass the old "
        "words with the new. The note keeps its author, date and time; the "
        "result gives the words it replaced. To record something new, "
        "prefer add_task_note.",
        _schema(
            {
                "note_id": {
                    "type": "integer",
                    "description": "The note's id, from a [note:ID] handle "
                    "in read_task.",
                },
                "details": _NOTE_DETAILS,
            },
            ["note_id", "details"],
        ),
        update_task_note,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_contact",
        "Add one contact to the firm's address book, and optionally put it "
        "on a matter. Creates immediately; only call on the user's explicit "
        "direction. A same-named contact already in the address book is "
        "reported instead of duplicated (and still put on the matter when "
        "asked).\n\n"
        "name is 2-50 characters. Never guess contact details (company, "
        "email, phone, address); leave them out unless the record states "
        "them. phone is a 10-digit US number. notes is a short remark. To "
        "put the contact on a matter pass matter_id with role and group, "
        "both by name from the matter's contacts section (roles such as "
        "Counsel, Adversary, Judge, Expert - Testifying; groups are the "
        "matter's sides, such as Client, Adversary, Court, Other). Someone "
        "on the client's side (a representative, an insurer, the client's "
        "own counsel, an additional client) goes in the Client group under "
        "the role that fits. The matter's client itself is set on the "
        "matter in Kosmos, so there is no plain Client role to give. A "
        "wrong role or "
        "group is refused with the list to choose from.",
        _schema(
            {
                "name": {"type": "string"},
                "company": {"type": "string"},
                "email": {"type": "string"},
                "phone": {"type": "string"},
                "address": {"type": "string"},
                "notes": {"type": "string"},
                "matter_id": _MATTER_ID,
                "role": {"type": "string"},
                "group": {"type": "string"},
            },
            ["name"],
        ),
        add_contact,
        read_only=False,
    ),
    Tool(
        "read_contact",
        "Read one contact from the firm's address book in full, by its "
        "[contact:ID] id: company, both emails, the three phone numbers "
        "with their labels, address, website and notes, each under the "
        "name update_contact takes for it. The lists elsewhere (a "
        "matter's contacts section, search_kosmos) show only the first "
        "email and phone.",
        _schema({"contact_id": _CONTACT_ID}, ["contact_id"]),
        read_contact,
    ),
    Tool(
        "update_contact",
        "Edit a contact's details in the firm's address book. Applies "
        "immediately and overwrites what is there, for everyone and on "
        "every matter the contact is on; only call on the user's explicit "
        "direction, and read_contact first. Pass only the fields to "
        "change: every field left out stays as it is. One invalid value "
        "refuses the whole edit and changes nothing. The result lists "
        "each change, old to new.\n\n"
        "name is 2-50 characters and may not be another contact's name. "
        "company and notes are under 50 and 250 characters. phone, phone2 "
        "and phone3 are 10-digit US numbers, each with a label "
        "(phone_label, phone2_label, phone3_label: Mobile, Home, Work, "
        "Fax or Other). An empty string or null clears any field but the "
        "name. Never guess contact details: change only what the user "
        "or the record states. To add a number or an email beside the "
        "ones there, use a slot read_contact shows blank; do not "
        "overwrite one unless asked. This does not change the contact's "
        "role on a matter, its folder or its referral details.",
        _schema(
            {
                "contact_id": _CONTACT_ID,
                "name": {"type": "string"},
                "company": _CLEARABLE,
                "email": _CLEARABLE,
                "email2": _CLEARABLE,
                "phone": _CLEARABLE,
                "phone_label": _PHONE_LABEL,
                "phone2": _CLEARABLE,
                "phone2_label": _PHONE_LABEL,
                "phone3": _CLEARABLE,
                "phone3_label": _PHONE_LABEL,
                "address": _CLEARABLE,
                "website": _CLEARABLE,
                "notes": _CLEARABLE,
            },
            ["contact_id"],
        ),
        update_contact,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "list_intakes",
        "List the firm's intakes (prospective clients not yet accepted) of "
        "one status, newest first, each with its [intake:ID] handle, open "
        "date, status, importance and practice area. status defaults to "
        "Open; pass all for every status. Capped at 50; use search_kosmos "
        "with scope intakes to find one by name, email or phone. Requires "
        "the user's Intakes permission in Kosmos.",
        _schema({"status": {"type": "string", "enum": ["all", *intakes_api.STATUSES]}}),
        list_intakes,
    ),
    Tool(
        "read_intake",
        "Read one intake in full, by its [intake:ID] id: its fields "
        "(status, importance, contact details, disputed property and "
        "value, channel, practice area), who referred it, the contact made "
        "from it, and every note oldest first with "
        "[note:ID] handles, type and author. Requires the user's Intakes "
        "permission in Kosmos.",
        _schema({"intake_id": _INTAKE_ID}, ["intake_id"]),
        read_intake,
    ),
    Tool(
        "update_intake",
        "Edit an intake's fields. Applies immediately and overwrites what "
        "is there; only call on the user's explicit direction, and "
        "read_intake first. Pass only the fields to change: every field "
        "left out stays as it is. One invalid value refuses the whole "
        "edit and changes nothing. The result lists each change, old to "
        "new.\n\n"
        "name is 2-50 characters. importance is 1-7 (4 = normal). date is "
        "the open date (YYYY-MM-DD). practice_area is one of the firm's "
        "practice areas by name (a wrong name is refused with the list). "
        "phone is a 10-digit US number. value is the disputed property's "
        "value in whole dollars. An empty string (null for value) clears "
        "practice_area, phone, email, value, address or disputed_property. "
        "Never guess contact details. This does not touch notes.",
        _schema(
            {
                "intake_id": _INTAKE_ID,
                "name": {"type": "string"},
                "status": {"type": "string", "enum": intakes_api.STATUSES},
                "importance": _IMPORTANCE,
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "channel": {"type": "string", "enum": intakes_api.CHANNELS},
                "practice_area": _CLEARABLE,
                "phone": _CLEARABLE,
                "email": _CLEARABLE,
                "value": {"type": ["integer", "null"]},
                "address": _CLEARABLE,
                "disputed_property": {
                    "type": ["string", "null"],
                    "description": "The disputed property's address, when "
                    "it is not the caller's own.",
                },
            },
            ["intake_id"],
        ),
        update_intake,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_intake_note",
        "Post one note on an intake, under the user's name. Creates "
        "immediately; only call on the user's explicit direction. Notes "
        "are added, never edited: to correct one, post another.\n\n"
        "details is the note's text (markdown). type is Comment (the "
        "default: an observation, a summary, a next step) or, for a "
        "contact that happened, Call In, Call Out, Email In, Email Out, "
        "VM In or VM Out. date (YYYY-MM-DD) and time (HH:MM, 24h) say "
        "when it happened and default to now.",
        _schema(
            {
                "intake_id": _INTAKE_ID,
                "details": {"type": "string"},
                "type": {"type": "string", "enum": intakes_api.NOTE_TYPES},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "time": {"type": "string", "description": "HH:MM"},
            },
            ["intake_id", "details"],
        ),
        add_intake_note,
        read_only=False,
    ),
    Tool(
        "set_intake_referral",
        "Record who referred an intake (its Referred by field): any "
        "contact. Being named on a referral is what makes a contact a "
        "referral source. Applies immediately "
        "and REPLACES the referrer already on the intake (there is one "
        "per intake); only call on the user's explicit direction, and "
        "read_intake first.\n\n"
        "Name the source exactly one way. source_id: a [contact:ID]. "
        "source_name: a contact's exact name; no match is refused "
        "with the close ones listed, more than one with their ids (those "
        "who are sources already are marked and listed first). "
        "new_source_name with new_source_type: adds a NEW contact, "
        "refused when a contact already has that name, so use it only "
        "when the user says the source is new, never to get past a "
        "refused name.\n\n"
        "source_type (attorney, agent = real estate agent, client = "
        "former client, professional, other) is optional: it sets the "
        "kind on the contact named by source_id or source_name, for the "
        "referrals report. Pass it only when the user has said the kind.\n\n"
        "firm_id is the firm the source was at, a contact that is a "
        "referral source with no firm of its own; left out, the source's own firm is used; null "
        "records none. date (YYYY-MM-DD) defaults to the date already on "
        "the referral, then the intake's open date. notes are the "
        "referral's own notes; left out, they stay as they are.",
        _schema(
            {
                "intake_id": _INTAKE_ID,
                "source_id": {"type": "integer"},
                "source_name": {"type": "string"},
                "new_source_name": {"type": "string"},
                "new_source_type": {"type": "string", "enum": intakes_api.SOURCE_KINDS},
                "source_type": {"type": "string", "enum": intakes_api.SOURCE_KINDS},
                "firm_id": {"type": ["integer", "null"]},
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "notes": {"type": "string"},
            },
            ["intake_id"],
        ),
        set_intake_referral,
        read_only=False,
        destructive=True,
    ),
]

TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}

INSTRUCTIONS = (
    "Kosmos is this law firm's practice management system; these tools act "
    "as the signed-in user and see what that user may see. Resolve a matter "
    "by name once with find_matter (or search_kosmos for anything else in "
    "the practice), then pass its matter_id to read_matter, starting with "
    "the overview section, and to search_matter. Intakes (prospective "
    "clients) are separate from matters: list_intakes or search_kosmos "
    "finds one, read_intake reads it. The add_* tools create records "
    "immediately, complete_task changes one, update_intake and "
    "set_intake_referral overwrite what is on an intake, "
    "update_contact overwrites a contact's details (read_contact shows "
    "them in full), update_task and update_task_note overwrite a "
    "task's fields and a note on it (list_tasks finds the user's tasks, "
    "read_task shows one with its notes), and update_event overwrites a "
    "calendar event (list_events finds events by date, read_event shows "
    "one in full): call them only when the user asks for the change."
)
