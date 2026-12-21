"""The tools the remote MCP server offers Claude: one per service function
in apps/ai/api.py, apps/search/api.py, apps/intakes/api.py,
apps/contacts/api.py, apps/tasks/api.py, apps/calendar/event_api.py,
apps/activity/api.py and the matter-side modules (apps/matters/matter_api.py,
proceedings/api.py, settlement/api.py, contacts/api.py),
which own all access control,
ranking and formatting. This module only describes the tools (name,
description, JSON schema) and turns their results into text.

Reads cover every section of a matter (including its AI conversations,
ledger and trust position), invoices, the matter's hybrid keyword and
semantic material search, and the practice-wide search. Writes are of
three kinds. Adds make one record beside what is there: timeline facts,
witnesses, tasks, time entries, expenses, events, contacts (and a
contact's place on a matter), proceedings, settlement entries, intakes
and notes. Edits overwrite the fields named and report each old value:
an intake, a contact's details, a task and its notes, an event, a
matter's descriptive fields, a proceeding, a settlement entry, a party's
role and group, and the user's own uninvoiced time. Deletes remove one
record and report it as it read: a task, an event, a proceeding, a
settlement entry, a party row, an uninvoiced time entry. Edits and
deletes are annotated destructive. Nothing sends mail to anyone outside
the firm, and invoices, payments, trust and rates stay read-only. Money
reads require the user's financial permission in Kosmos, intakes the
Intakes permission.
"""

from dataclasses import dataclass
from typing import Callable

from apps.accounts.api_auth import ApiError
from apps.activity import api as activity_api
from apps.ai import api
from apps.calendar import event_api
from apps.contacts import api as contacts_api
from apps.intakes import api as intakes_api
from apps.matters import matter_api
from apps.matters.contacts import api as parties_api
from apps.matters.proceedings import api as proceedings_api
from apps.matters.settlement import api as settlement_api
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


def _named(args, *skip):
    """The arguments as given, less the ids that say which record: null
    and a blank string stay distinct from absent, for the service to
    read as "clear this"."""
    return {k: v for k, v in args.items() if k not in skip}


def _edit(args, id_name):
    entry = _named(args, id_name)
    if not entry:
        raise InvalidArguments("Name at least one field to change.")
    return entry


def add_intake(user, args):
    return _call(intakes_api.create_intake, user, _named(args))["message"]


def update_matter(user, args):
    return _call(
        matter_api.update_matter,
        user,
        _int(args, "matter_id"),
        _edit(args, "matter_id"),
    )["message"]


def add_proceeding(user, args):
    return _call(
        proceedings_api.create_proceeding,
        user,
        _int(args, "matter_id"),
        _named(args, "matter_id"),
    )["message"]


def update_proceeding(user, args):
    return _call(
        proceedings_api.update_proceeding,
        user,
        _int(args, "proceeding_id"),
        _edit(args, "proceeding_id"),
    )["message"]


def delete_proceeding(user, args):
    return _call(proceedings_api.delete_proceeding, user, _int(args, "proceeding_id"))[
        "message"
    ]


def add_settlement_entry(user, args):
    return _call(
        settlement_api.create_entry,
        user,
        _int(args, "matter_id"),
        _named(args, "matter_id"),
    )["message"]


def update_settlement_entry(user, args):
    return _call(
        settlement_api.update_entry,
        user,
        _int(args, "settlement_id"),
        _edit(args, "settlement_id"),
    )["message"]


def delete_settlement_entry(user, args):
    return _call(settlement_api.delete_entry, user, _int(args, "settlement_id"))[
        "message"
    ]


def assign_contact(user, args):
    return _call(
        parties_api.assign_contact,
        user,
        _int(args, "matter_id"),
        _named(args, "matter_id"),
    )["message"]


def update_matter_contact(user, args):
    return _call(
        parties_api.update_party, user, _int(args, "party_id"), _edit(args, "party_id")
    )["message"]


def remove_matter_contact(user, args):
    return _call(parties_api.remove_party, user, _int(args, "party_id"))["message"]


def list_time_entries(user, args):
    return _call(
        activity_api.list_time_entries,
        user,
        _str(args, "start", False),
        _str(args, "end", False),
    )["text"]


def update_time_entry(user, args):
    return _call(
        activity_api.update_time_entry,
        user,
        _int(args, "time_id"),
        _edit(args, "time_id"),
    )["message"]


def delete_time_entry(user, args):
    return _call(activity_api.delete_time_entry, user, _int(args, "time_id"))["message"]


def add_expense(user, args):
    return _call(
        activity_api.create_expense,
        user,
        _int(args, "matter_id"),
        _named(args, "matter_id"),
    )["message"]


def delete_task(user, args):
    return _call(tasks_api.delete_task, user, _int(args, "task_id"))["message"]


def check_task_item(user, args):
    done = args.get("done", True)
    if not isinstance(done, bool):
        raise InvalidArguments("done must be true or false.")
    return _call(tasks_api.check_item, user, _int(args, "item_id"), done)["message"]


def delete_event(user, args):
    return _call(event_api.delete_event, user, _int(args, "event_id"))["message"]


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
_DATE = {"type": "string", "description": "YYYY-MM-DD"}
_PROCEEDING_ID = {
    "type": "integer",
    "description": "The proceeding's id, from a [proceeding:ID] handle: a "
    "matter's proceedings section or search_kosmos.",
}
_PROCEEDING_FIELDS = {
    "date_filed": _DATE,
    "forum": {"type": "string", "maxLength": 150},
    "case_number": {"type": "string", "maxLength": 50},
    "nickname": {"type": ["string", "null"], "maxLength": 50},
    "status": {"type": "string", "enum": proceedings_api.STATUSES},
    "primary": {"type": "boolean"},
}
_SETTLEMENT_ID = {
    "type": "integer",
    "description": "The entry's id, from a [settlement:ID] handle in a "
    "matter's settlement section.",
}
_SETTLEMENT_FIELDS = {
    "type": {"type": "string", "enum": settlement_api.TYPES},
    "amount": {"type": "number", "minimum": 0},
    "date": _DATE,
    "time": {"type": ["string", "null"], "description": "HH:MM"},
    "medium": {"type": ["string", "null"], "enum": [*settlement_api.MEDIA, "", None]},
    "notes": {"type": ["string", "null"], "maxLength": settlement_api.NOTES_LIMIT},
}
_PARTY_ID = {
    "type": "integer",
    "description": "The party row's id, from a [party:ID] handle in a "
    "matter's contacts section.",
}
_TIME_ID = {
    "type": "integer",
    "description": "The time entry's id, from a [time:ID] handle: "
    "list_time_entries or a matter's activity section.",
}
_INTAKE_FIELDS = {
    "name": {"type": "string"},
    "status": {"type": "string", "enum": intakes_api.STATUSES},
    "importance": _IMPORTANCE,
    "date": _DATE,
    "channel": {"type": "string", "enum": intakes_api.CHANNELS},
    "practice_area": {"type": "string"},
    "phone": {"type": "string"},
    "email": {"type": "string"},
    "value": {"type": "integer"},
    "address": {"type": "string"},
    "disputed_property": {"type": "string"},
}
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
    # Overwrites or removes something a person may have written (an
    # edit, a replacement, a delete), as against adding a record beside
    # what is there.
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
        "handles, a [party:ID] for each one's place on the matter, and "
        "the groups and roles add_contact and assign_contact may use), "
        "rates (billing setup and hourly "
        "rates), activity (time entries with [time:ID] handles, expenses, "
        "and flat fees with category coding), events (the next 15 and the last 5, with "
        "[event:ID] handles for read_event and update_event), tasks "
        "(capped at 20, with [task:ID] "
        "handles for read_task, update_task and complete_task), "
        "proceedings (with [proceeding:ID] handles), "
        "settlement (offers, demands and authorizations with "
        "[settlement:ID] handles), documents (metadata manifest; use read_document for a "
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
    Tool(
        "add_intake",
        "Open one new intake (a prospective client). Creates immediately, "
        "and the firm's users who asked to hear of new intakes are emailed "
        "about it, as when one is added in Kosmos; only call on the user's "
        "explicit direction, and search_kosmos for the person first so an "
        "intake is not opened twice.\n\n"
        "name is required (2-50 characters). status defaults to Open, date "
        "(the open date) to today, channel to Unknown, importance to 4. "
        "practice_area is by name; phone is a 10-digit US number; value is "
        "the disputed value in whole dollars. Use add_intake_note for what "
        "the person said, and set_intake_referral for who referred them.",
        _schema(_INTAKE_FIELDS, ["name"]),
        add_intake,
        read_only=False,
    ),
    Tool(
        "update_matter",
        "Edit a matter's descriptive fields. Applies immediately and "
        "OVERWRITES what is there; only call on the user's explicit "
        "direction, and read the overview section first.\n\n"
        "Pass only the fields to change. work_status is the one-line note "
        "on where the work stands; description says what the matter is; "
        "practice_area is by name (a refusal lists them); jurisdiction is "
        "free text; an empty string or null clears any of those three "
        "texts. status is Pending, Open, Complete or Closed: moving a "
        "matter to Complete or Closed ends work on it (Kosmos stamps the "
        "end date, marks its ongoing proceedings Concluded and drops its "
        "Gmail label link), and the other matter tools read open matters "
        "only, so change status only when the user says to in so many "
        "words. This tool alone reaches a matter of any status (ids from "
        "search_kosmos), so it can reopen one. The client, the name and "
        "the billing fields are not editable here. The result lists each "
        "change as old -> new.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "status": {"type": "string", "enum": list(matter_api.Matter.STATUSES)},
                "work_status": {"type": ["string", "null"], "maxLength": 255},
                "description": {"type": ["string", "null"], "maxLength": 255},
                "practice_area": {"type": "string"},
                "jurisdiction": {"type": ["string", "null"], "maxLength": 100},
            },
            ["matter_id"],
        ),
        update_matter,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_proceeding",
        "Add one court proceeding (a case in a court or other forum) to a "
        "matter. Creates immediately; only call on the user's explicit "
        "direction, and read the proceedings section first: a proceeding "
        "with the same case number already on the matter is reported, not "
        "added again.\n\n"
        "date_filed (YYYY-MM-DD), forum (the court, e.g. Fulton Superior) "
        "and case_number are required; never guess a filing date or a "
        "case number. status is Ongoing (the default), Concluded, Stayed "
        "or Dismissed. nickname is a short label (Main, Appeal, "
        "Garnishment). primary marks the matter's main proceeding and "
        "unmarks its others; a matter's first proceeding is primary and "
        "nicknamed Main unless told otherwise.",
        _schema(
            {"matter_id": _MATTER_ID, **_PROCEEDING_FIELDS},
            ["matter_id", "date_filed", "forum", "case_number"],
        ),
        add_proceeding,
        read_only=False,
    ),
    Tool(
        "update_proceeding",
        "Edit a proceeding's fields, by its [proceeding:ID]. Applies "
        "immediately and OVERWRITES what is there; only call on the "
        "user's explicit direction, and read the proceedings section "
        "first.\n\n"
        "Pass only the fields to change: date_filed, forum, case_number, "
        "nickname (an empty string or null clears it), status (Ongoing, "
        "Concluded, Stayed, Dismissed), primary (true makes it the "
        "matter's primary proceeding and unmarks the others). The result "
        "lists each change as old -> new.",
        _schema(
            {"proceeding_id": _PROCEEDING_ID, **_PROCEEDING_FIELDS},
            ["proceeding_id"],
        ),
        update_proceeding,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "delete_proceeding",
        "DELETE one proceeding from a matter, by its [proceeding:ID]. "
        "Applies immediately and is not undone from Claude; only call "
        "when the user says to delete it, and prefer update_proceeding "
        "(a status of Concluded or Dismissed) for a case that has ended. "
        "Documents filed under the proceeding stay and lose the link. The "
        "result gives the proceeding as it read.",
        _schema({"proceeding_id": _PROCEEDING_ID}, ["proceeding_id"]),
        delete_proceeding,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_settlement_entry",
        "Record one step of a matter's settlement negotiation: an Offer, a "
        "Demand or an Authorization, with its amount. Creates immediately; "
        "only call on the user's explicit direction, with the amount the "
        "user gave (never work one out), and read the settlement section "
        "first to avoid recording one twice.\n\n"
        "type and amount (dollars) are required. date defaults to today; "
        "time (HH:MM) orders the entries of one day; medium is Email, In "
        f"Person, Letter or Phone; notes is {settlement_api.NOTES_LIMIT} "
        "characters at most and is refused when longer, not cut.",
        _schema(
            {"matter_id": _MATTER_ID, **_SETTLEMENT_FIELDS},
            ["matter_id", "type", "amount"],
        ),
        add_settlement_entry,
        read_only=False,
    ),
    Tool(
        "update_settlement_entry",
        "Edit a settlement entry, by its [settlement:ID]. Applies "
        "immediately and OVERWRITES what is there; only call on the "
        "user's explicit direction, and read the settlement section "
        "first.\n\n"
        "Pass only the fields to change: type, amount, date, time, "
        "medium, notes (null or an empty string clears time, medium or "
        "notes). The result lists each change as old -> new.",
        _schema(
            {"settlement_id": _SETTLEMENT_ID, **_SETTLEMENT_FIELDS},
            ["settlement_id"],
        ),
        update_settlement_entry,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "delete_settlement_entry",
        "DELETE one settlement entry, by its [settlement:ID]. Applies "
        "immediately and is not undone from Claude; only call when the "
        "user says to delete it. The result gives the entry as it read.",
        _schema({"settlement_id": _SETTLEMENT_ID}, ["settlement_id"]),
        delete_settlement_entry,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "assign_contact",
        "Put a contact who is already in the address book on a matter, in "
        "one role and one group. Creates the party row immediately; only "
        "call on the user's explicit direction. Use add_contact instead "
        "for a person who is not in the address book yet.\n\n"
        "contact_id is a [contact:ID] (search_kosmos finds one). role and "
        "group are by name, from the lists at the foot of the matter's "
        "contacts section; a refusal lists them. A contact may hold "
        "several roles on a matter; the same role in the same group twice "
        "is reported, not doubled. The matter's own client is set on the "
        "matter in Kosmos, not here.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "contact_id": _CONTACT_ID,
                "role": {"type": "string"},
                "group": {"type": "string"},
            },
            ["matter_id", "contact_id", "role", "group"],
        ),
        assign_contact,
        read_only=False,
    ),
    Tool(
        "update_matter_contact",
        "Change the role, the group, or both, of a contact on a matter, "
        "by the [party:ID] in the matter's contacts section. Applies "
        "immediately and REPLACES the role or group named; only call on "
        "the user's explicit direction. role and group are by name, from "
        "the lists at the foot of the contacts section. The row for the "
        "matter's own client has no [party:ID] and is refused. To change "
        "the contact's details use update_contact.",
        _schema(
            {
                "party_id": _PARTY_ID,
                "role": {"type": "string"},
                "group": {"type": "string"},
            },
            ["party_id"],
        ),
        update_matter_contact,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "remove_matter_contact",
        "Take a contact off a matter in one role, by the [party:ID] in "
        "the matter's contacts section. Applies immediately; only call "
        "when the user says to remove them. The contact stays in the "
        "address book and in any other role it holds on the matter; a "
        "contact removed from the matter's Client group is also dropped "
        "from its billing contacts. The matter's own client cannot be "
        "removed here.",
        _schema({"party_id": _PARTY_ID}, ["party_id"]),
        remove_matter_contact,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "list_time_entries",
        "List the user's own time entries on a span of days, on every "
        "matter the user can see, newest first: the last fourteen days "
        "when no dates are given. start and end are ISO dates "
        f"(YYYY-MM-DD), inclusive, at most {activity_api.LIST_RANGE_DAYS} "
        "days apart. Each line carries the [time:ID] handle "
        "update_time_entry and delete_time_entry take, the hours, rate "
        "and fee, and whether the entry needs approval or is on an "
        "invoice. A matter's activity section shows everyone's entries on "
        "that matter.",
        _schema({"start": _DATE, "end": _DATE}),
        list_time_entries,
    ),
    Tool(
        "update_time_entry",
        "Edit one of the user's own time entries, by its [time:ID]. "
        "Applies immediately and OVERWRITES what is there; only call on "
        "the user's explicit direction.\n\n"
        "Pass only the fields to change: actions (the billing narrative, "
        "written in full), hours (0.1 to 99.9, rounded to a tenth), date "
        "(YYYY-MM-DD), category (one of the matter's activity categories "
        "by name; null clears it). The rate, comp and the matter are not "
        "changed here. An entry on an invoice, draft or sent, is refused, "
        "and so is another user's entry unless the user is an "
        "administrator. The entry is marked as needing approval again. "
        "The result lists each change as old -> new.",
        _schema(
            {
                "time_id": _TIME_ID,
                "actions": {"type": "string"},
                "hours": {"type": "number", "minimum": 0.1, "maximum": 99.9},
                "date": _DATE,
                "category": {"type": ["string", "null"]},
            },
            ["time_id"],
        ),
        update_time_entry,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "delete_time_entry",
        "DELETE one of the user's own time entries, by its [time:ID]. "
        "Applies immediately and is not undone from Claude; only call "
        "when the user says to delete it. An entry on an invoice, draft "
        "or sent, is refused, and so is another user's entry unless the "
        "user is an administrator. The result gives the entry as it read.",
        _schema({"time_id": _TIME_ID}, ["time_id"]),
        delete_time_entry,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "add_expense",
        "Record one expense the firm paid on a matter (a filing fee, a "
        "process server, postage), as the user. Creates immediately, "
        "unbilled and on no invoice; only call on the user's explicit "
        "direction, with the amount the user gave (never estimate one), "
        "and read the activity section first to avoid recording it "
        "twice.\n\n"
        "description (written in full) and amount (dollars, at most "
        f"{activity_api.EXPENSE_LIMIT}) are required. date is ISO "
        "(YYYY-MM-DD), today if omitted. category is the kind shown on "
        "the invoice; leave it out when none fits.",
        _schema(
            {
                "matter_id": _MATTER_ID,
                "description": {"type": "string"},
                "amount": {"type": "number", "exclusiveMinimum": 0},
                "date": _DATE,
                "category": {
                    "type": "string",
                    "enum": activity_api.EXPENSE_CATEGORIES,
                },
            },
            ["matter_id", "description", "amount"],
        ),
        add_expense,
        read_only=False,
    ),
    Tool(
        "delete_task",
        "DELETE one task, by its [task:ID], with its notes and its "
        "checklist. Applies immediately and is not undone from Claude; "
        "only call when the user says to delete it. For a task that is "
        "finished use complete_task, and for one that is set aside "
        "prefer update_task with a status of On hold. The result gives "
        "the task as it read.",
        _schema({"task_id": _TASK_ID}, ["task_id"]),
        delete_task,
        read_only=False,
        destructive=True,
    ),
    Tool(
        "check_task_item",
        "Tick one item on a task's checklist, or untick it, by the "
        "[item:ID] read_task shows. Applies immediately and can be "
        "reversed with done=false; only call on the user's explicit "
        "direction. done defaults to true. A task cannot be marked "
        "Complete while its checklist has unticked items.",
        _schema(
            {
                "item_id": {
                    "type": "integer",
                    "description": "The item's id, from an [item:ID] handle "
                    "in read_task.",
                },
                "done": {"type": "boolean"},
            },
            ["item_id"],
        ),
        check_task_item,
        read_only=False,
    ),
    Tool(
        "delete_event",
        "DELETE one calendar event, by its [event:ID]. Applies "
        "immediately and is not undone from Claude; only call when the "
        "user says to delete it; an event that happened or was missed "
        "keeps its place on the record with update_event's status "
        "instead. An event whose guests would be emailed a "
        "cancellation is refused: Claude sends no mail, so that one is "
        "deleted in Kosmos. The result gives the event as it read.",
        _schema({"event_id": _EVENT_ID}, ["event_id"]),
        delete_event,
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
    "finds one, read_intake reads it. The add_* tools and assign_contact "
    "create records immediately, complete_task and check_task_item make a "
    "change the user can reverse, the update_* tools and "
    "set_intake_referral overwrite what is on a record (the read tools "
    "and a matter's sections show the record first, with the handle each "
    "tool takes), and the delete_* tools and remove_matter_contact remove "
    "one record for good: call any of them only when the user asks for "
    "that change, and a delete only when the user says to delete."
)
