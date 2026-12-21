"""The activity service functions behind the MCP server's
list_time_entries, update_time_entry, delete_time_entry and add_expense
tools. Logging a time entry is create_time_entry in apps/ai/api.py.

Each function takes the acting user and raises ApiError(status, message)
for a refusal. Access is the Activity screens' (apps/activity/access.py):
an entry follows its matter, and one out of reach is a 404 whether or not
it exists. Claude is held tighter than the page in three ways, because
these rows become the bill:

- An entry is its own user's to change (or an administrator's), as
  approving one is.
- An entry on any invoice, draft or sent, is left to Kosmos.
- A change Claude makes flags the entry as needing approval again, and
  never touches the rate, comp or the matter.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.utils import timezone

from apps.accounts.api_auth import ApiError
from utils.middleware import acting_as

from .access import entries_for_user, matters_for_entry_form
from .expenses.forms import ExpenseEntryForm
from .expenses.models import ExpenseEntry
from .models import ActivityCategory
from .time.models import TimeEntry

TIME_404 = "No such time entry, or you do not have access to it."
MATTER_404 = "No such matter, or you do not have access to it."
NOT_YOURS = (
    "That time entry is another user's: only its own user or an "
    "administrator changes it."
)

LIST_CAP = 100
LIST_DEFAULT_DAYS = 14
LIST_RANGE_DAYS = 366
ACTIONS_MIN, ACTIONS_MAX = 4, 2000
EXPENSE_DESCRIPTION_MAX = 500
EXPENSE_CATEGORIES = [
    value for value, _label in ExpenseEntryForm.Meta.CATEGORY_CHOICES if value
]
EXPENSE_LIMIT = Decimal("9999.99")

# What update_time_entry may change, in the order the changes are reported.
EDITABLE_FIELDS = ("actions", "hours", "date", "category")


def _as_id(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _entry_or_400(entry):
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    return entry


def _save_as(user, obj):
    obj._history_user = user
    with acting_as(user):
        obj.save()


def _day_or_400(value, name, default=None):
    if value in (None, ""):
        if default is None:
            raise ApiError(400, f"{name} must be a date, YYYY-MM-DD.")
        return default
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ApiError(400, f"{name} must be a date, YYYY-MM-DD.")


def _hours_or_400(value):
    if value is None or value == "" or isinstance(value, bool):
        raise ApiError(400, "hours is required (a number of hours, e.g. 0.3).")
    try:
        hours = Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ApiError(400, "hours must be a number, e.g. 0.3.")
    if hours <= 0 or hours > Decimal("99.9"):
        raise ApiError(400, "hours must be between 0.1 and 99.9.")
    return hours


def time_line(entry, matter=False, who=True):
    """One time entry as a list shows it, with the [time:ID] handle
    update_time_entry and delete_time_entry take."""
    fee = entry.hours * entry.rate if entry.rate else 0
    category = f" [{entry.category.name}]" if entry.category else ""
    line = (
        f"- [time:{entry.id}] [{entry.date}]{category} {entry.actions} — "
        f"{entry.hours}h @ ${entry.rate}/hr (${fee:,.2f})"
    )
    if who:
        line += f" by {entry.user.get_full_name() if entry.user else 'Unknown'}"
    if entry.comp:
        line += " [COMP]"
    if entry.needs_approval:
        line += " [NEEDS APPROVAL]"
    if entry.invoice:
        line += f" [Invoice #{entry.invoice.id}, {entry.invoice.status}]"
    if matter:
        line += f" [{entry.matter.name if entry.matter else 'No matter'}]"
    return line


def _time_entry_or_404(user, entry_id):
    entry = (
        TimeEntry.objects.select_related("matter", "invoice", "category", "user")
        .filter(pk=_as_id(entry_id))
        .first()
    )
    if entry is None or (entry.matter_id and not user.has_matter_access(entry.matter)):
        raise ApiError(404, TIME_404)
    return entry


def _changeable_or_refuse(user, entry):
    if not (user.is_admin or entry.user_id == user.id):
        raise ApiError(403, NOT_YOURS)
    if entry.invoice_id is not None:
        raise ApiError(
            409,
            f"That time entry is on invoice #{entry.invoice_id} "
            f"({entry.invoice.status}). Claude leaves invoiced time alone: "
            "change it in Kosmos. Nothing was changed.",
        )


# ---------------------------------------------------------------------------
# Time entries
# ---------------------------------------------------------------------------


def list_time_entries(user, start=None, end=None):
    """The acting user's own time entries on the days from start to end,
    inclusive, on every matter they can see, newest first. End defaults
    to today, start to fourteen days before end."""
    last = _day_or_400(end, "end", timezone.localdate())
    first = _day_or_400(start, "start", last - timedelta(days=LIST_DEFAULT_DAYS))
    if last < first:
        raise ApiError(400, "end must be on or after start.")
    if (last - first).days > LIST_RANGE_DAYS:
        raise ApiError(400, f"Ask for at most {LIST_RANGE_DAYS} days at a time.")
    entries = (
        entries_for_user(
            TimeEntry.objects.filter(user=user, date__gte=first, date__lte=last), user
        )
        .select_related("matter", "invoice", "category", "user")
        .order_by("-date", "-id")
    )
    total = entries.count()
    if not total:
        return {"count": 0, "text": f"No time entries of yours from {first} to {last}."}
    shown = list(entries[:LIST_CAP])
    lines = [time_line(entry, matter=True, who=False) for entry in shown]
    if total > LIST_CAP:
        lines.append(f"[{total - LIST_CAP} more not shown; ask for fewer days]")
    hours = sum(entry.hours for entry in shown)
    lines.append(f"Total shown: {hours}h")
    return {"count": total, "text": "\n".join(lines)}


def _cleaned(time_entry, entry):
    new = {}
    if "actions" in entry:
        value = entry["actions"]
        if not isinstance(value, str):
            raise ApiError(400, "actions must be text.")
        value = value.strip()
        if not ACTIONS_MIN <= len(value) <= ACTIONS_MAX:
            raise ApiError(
                400,
                f"actions must be {ACTIONS_MIN} to {ACTIONS_MAX:,} characters "
                f"(this is {len(value)}).",
            )
        new["actions"] = value
    if "hours" in entry:
        new["hours"] = _hours_or_400(entry["hours"])
    if "date" in entry:
        new["date"] = _day_or_400(entry["date"], "date")
    if "category" in entry:
        name = entry["category"]
        if name in (None, ""):
            new["category"] = None
        else:
            categories = ActivityCategory.objects.filter(matter=time_entry.matter)
            category = (
                categories.filter(name__iexact=name.strip()).first()
                if isinstance(name, str)
                else None
            )
            if category is None:
                names = ", ".join(categories.values_list("name", flat=True))
                raise ApiError(
                    400,
                    "No such category on this matter. "
                    + (
                        f"Its categories: {names}."
                        if names
                        else "It has no categories."
                    ),
                )
            new["category"] = category
    return new


def update_time_entry(user, entry_id, entry):
    """Change the fields the entry names, and only those: the narrative,
    the hours, the date, the category. Reports each change as old to new.
    The rate, comp and the matter are not Claude's to change, and the
    entry is flagged as needing approval again."""
    time_entry = _time_entry_or_404(user, entry_id)
    entry = _entry_or_400(entry)
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    _changeable_or_refuse(user, time_entry)
    new = _cleaned(time_entry, entry)
    pending = [
        field
        for field in EDITABLE_FIELDS
        if field in new and getattr(time_entry, field) != new[field]
    ]
    if not pending:
        return {
            "id": time_entry.id,
            "changed": [],
            "message": f"Nothing to change on time entry [time:{time_entry.id}]: "
            "it already reads that way.",
        }
    changes = []
    for field in pending:
        old, value = getattr(time_entry, field), new[field]
        if field == "category":
            old, shown = (
                (old.name if old else "(none)"),
                (value.name if value else "(none)"),
            )
        else:
            shown = value
        changes.append(f"- {field}: {old} -> {shown}")
        setattr(time_entry, field, value)
    time_entry.needs_approval = True
    _save_as(user, time_entry)
    matter = time_entry.matter.name if time_entry.matter else "No matter"
    return {
        "id": time_entry.id,
        "changed": pending,
        "message": f"Updated time entry [time:{time_entry.id}] [{matter}] "
        "(needs approval):\n" + "\n".join(changes),
    }


def delete_time_entry(user, entry_id):
    """Delete one time entry that is on no invoice, as the Activity list's
    Delete does. The message gives the entry as it read."""
    time_entry = _time_entry_or_404(user, entry_id)
    _changeable_or_refuse(user, time_entry)
    was = time_line(time_entry, matter=True)
    time_entry._history_user = user
    with acting_as(user):
        time_entry.delete()
    return {"deleted": True, "message": f"Deleted time entry. It read:\n{was}"}


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------


def create_expense(user, matter_id, entry):
    """Record one expense on a matter, as the acting user: what was paid,
    as the user reports it. Unbilled and not comp, on no invoice; the
    date defaults to today. The matter is one the expense form offers."""
    matter = (
        matters_for_entry_form(user).filter(pk=_as_id(matter_id)).first()
        if _as_id(matter_id) is not None
        else None
    )
    if matter is None:
        raise ApiError(404, MATTER_404)
    entry = _entry_or_400(entry)
    description = entry.get("description")
    if not isinstance(description, str) or len(description.strip()) < 4:
        raise ApiError(400, "description is required (at least 4 characters).")
    description = description.strip()
    if len(description) > EXPENSE_DESCRIPTION_MAX:
        raise ApiError(
            400,
            f"description must be {EXPENSE_DESCRIPTION_MAX} characters or fewer "
            f"(this is {len(description)}).",
        )
    value = entry.get("amount")
    if (
        value is None
        or isinstance(value, bool)
        or not isinstance(value, (int, float, str))
    ):
        raise ApiError(400, "amount is required (a number of dollars).")
    try:
        amount = Decimal(str(value).replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        raise ApiError(400, "amount must be a number of dollars.")
    if not amount.is_finite() or amount != amount.quantize(Decimal("0.01")):
        raise ApiError(400, "amount must be dollars and whole cents.")
    if not 0 < amount <= EXPENSE_LIMIT:
        raise ApiError(400, f"amount must be more than 0 and at most {EXPENSE_LIMIT}.")
    category = entry.get("category") or None
    if category is not None and category not in EXPENSE_CATEGORIES:
        raise ApiError(
            400, f"Unknown category. Categories: {', '.join(EXPENSE_CATEGORIES)}."
        )
    when = _day_or_400(entry.get("date"), "date", timezone.localdate())
    expense = ExpenseEntry(
        matter=matter,
        user=user,
        date=when,
        description=description,
        amount=amount.quantize(Decimal("0.01")),
        category=category,
    )
    _save_as(user, expense)
    label = f"{category}: " if category else ""
    return {
        "id": expense.id,
        "matter": matter.name,
        "message": f"- Recorded expense on {when}: **{label}{description}** "
        f"(${expense.amount:,.2f}) [{matter.name}]",
    }
