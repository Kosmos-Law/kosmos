"""Natural-language quick add, interpreted by Gemini Flash.

interpret_quick_add() turns the quick-add input's one typed line into a
single create entry (description, matter, assignee, due, importance),
resolved against the firm's real matter and team names. The caller
(tasks_add_quick) validates the entry with the shared resolvers in
services.py and falls back to the legacy prefix matcher when the AI is
unavailable or the reply is unusable.
"""

import json
import logging
import re

from django.utils import timezone

from apps.accounts.access import filter_matters_for_user
from apps.matters.models import Matter

logger = logging.getLogger(__name__)

QUICK_ADD_PROMPT = """You turn one line of plain language into a task entry.
Reply with ONLY a bare JSON object, no code fences, in this form:

{"description": "<what to do, 4-200 chars>", "matter": "<exact matter name or null>", "user": "<team member full name or null>", "due": "YYYY-MM-DD or null", "importance": <1-7 or null>}

Rules:
- Null means "the user did not say"; the system fills sensible defaults.
  Only fill a field the command actually states or clearly implies.
- Matter names and team member names must come verbatim from the lists
  below; when nothing matches clearly, use null.
- Each matter is listed with its client and the people on it. A person's
  name in the command (a first name, a surname, a nickname) identifies
  the matter that person is on, so "call Kannan" belongs to the matter
  whose client is Kannan Madasamy. Prefer a matter whose client the name
  fits over one where the person is a party, counsel or witness. When a
  name fits more than one matter about equally, use null.
- A team member's name is the assignee, not a matter's person, unless
  the command plainly means otherwise.
- Resolve relative dates from today's date below. "Friday" means the next
  upcoming Friday.
- "high priority" is 6, "urgent" or "critical" is 7, "low priority" is 2.
- The description is what remains after removing matter, assignee, date,
  and priority phrasing. Keep the user's wording; fix nothing else.
"""


def _today_line():
    today = timezone.localdate()
    return f"Today is {today.strftime('%A')}, {today.isoformat()}."


# A matter's people listed beside its name: enough to place a task by a
# client's first name or a party's surname without flooding the prompt
PEOPLE_PER_MATTER = 15


def _matter_lines(user):
    """The open matters the user may see, each with its client and the
    people on it by group and role, so a line naming a person ("call
    Kannan") finds the matter that person is on.

    Only the user's own matters: the model is told to answer with a name
    from this list, and its reply is echoed back in a toast.
    """
    from apps.matters.models import Relationship

    matters = list(
        filter_matters_for_user(
            Matter.objects.filter(status__in=["Pending", "Open"]), user
        )
        .select_related("client")
        .order_by("name")
    )
    people = {}
    for rel in (
        Relationship.objects.filter(matter__in=matters)
        .select_related("contact", "role", "group")
        .order_by("group__order", "contact__name")
    ):
        people.setdefault(rel.matter_id, []).append(rel)

    lines = []
    for matter in matters:
        details = []
        if matter.client:
            details.append(f"client: {matter.client}")
        named = [
            f"{rel.contact} ({rel.role.name}, {rel.group.name})"
            for rel in people.get(matter.id, [])
            if rel.contact_id != matter.client_id
        ][:PEOPLE_PER_MATTER]
        if named:
            details.append("people: " + ", ".join(named))
        if matter.description:
            details.append(matter.description.strip()[:60])
        line = f"- {matter.name}"
        if details:
            line += " — " + "; ".join(details)
        lines.append(line)
    return "## Matters (Pending and Open)\n" + "\n".join(lines)


def interpret_quick_add(text, user, recent_matter=None, model="gemini-flash"):
    """One quick-add line to a create-entry dict; None when unusable."""
    from apps.ai.context import build_request_info

    hint = ""
    if recent_matter:
        hint = (
            f"\nThe user's previous quick-add used the matter "
            f"'{recent_matter}'. Use it only if the new command clearly "
            f"continues that context without naming a matter.\n"
        )
    system_context = "\n".join(
        [
            build_request_info(user),
            QUICK_ADD_PROMPT,
            hint,
            _today_line(),
            "",
            _matter_lines(user),
        ]
    )
    messages = [{"role": "user", "content": text}]
    from apps.llm.providers import ANTHROPIC, GEMINI, complete

    # The firm's model choice is a preference: with only the other
    # provider configured, quick-add runs there instead.
    response, _, _ = complete(
        system_context,
        messages,
        prefer=ANTHROPIC if model == "claude-sonnet" else GEMINI,
    )
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", response.strip())
    try:
        entry = json.loads(cleaned)
    except (ValueError, TypeError):
        logger.warning("Quick-add AI reply was not JSON")
        return None
    if not isinstance(entry, dict) or not entry.get("description"):
        return None
    return entry
