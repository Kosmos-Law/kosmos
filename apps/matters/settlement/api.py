"""The settlement service functions behind the MCP server's
add_settlement_entry, update_settlement_entry and delete_settlement_entry
tools.

Each function takes the acting user and raises ApiError(status, message)
for a refusal. An entry is reached through its matter, which must be open
and the user's to see; one out of reach is a 404 whether or not it
exists. The rules are the settlement form's, applied by hand so that an
edit may name one field. The amount is what a party offered, demanded or
authorized, as the user reports it: a record of the negotiation, not a
charge, so it is outside the rule that Claude sets no money.
"""

from datetime import date, time
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from apps.accounts.api_auth import ApiError
from apps.matters.matter_api import (
    as_id,
    delete_as,
    entry_or_400,
    matter_or_404,
    on_open_matter,
    refuse_unknown,
    save_as,
)

from .forms import SettlementEntryForm
from .models import SettlementEntry

ENTRY_404 = "No such settlement entry, or you do not have access to it."

TYPES = [value for value, _label in SettlementEntryForm.Meta.ENTRY_TYPES]
MEDIA = [value for value, _label in SettlementEntryForm.Meta.MEDIA]
NOTES_LIMIT = SettlementEntry._meta.get_field("notes").max_length
AMOUNT_LIMIT = Decimal("9999999999.99")
# What update_settlement_entry may change, in the order the changes are
# reported.
EDITABLE_FIELDS = ("date", "time", "type", "amount", "medium", "notes")


def _shown(value):
    if value is None or value == "":
        return "(blank)"
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, Decimal):
        return f"${value:,.2f}"
    return str(value)


def entry_line(entry):
    """One entry as the matter's settlement section shows it, with the
    [settlement:ID] handle update_settlement_entry takes."""
    when = f"{entry.date} {entry.time:%H:%M}" if entry.time else f"{entry.date}"
    amount = f"${entry.amount:,.2f}" if entry.amount is not None else "(no amount)"
    line = f"- [settlement:{entry.id}] [{when}] {entry.type}: {amount}"
    if entry.medium:
        line += f" ({entry.medium})"
    if entry.notes:
        line += f" - {entry.notes}"
    return line


def _entry_or_404(user, entry_id):
    found = (
        SettlementEntry.objects.select_related("matter")
        .filter(pk=as_id(entry_id))
        .first()
    )
    if found is None or not on_open_matter(user, found):
        raise ApiError(404, ENTRY_404)
    return found


def _cleaned(entry):
    """The new value of every field the entry names, held to the
    settlement form's rules. Raises on the first bad one."""
    new = {}
    if "date" in entry:
        try:
            new["date"] = date.fromisoformat(str(entry["date"]).strip())
        except ValueError:
            raise ApiError(400, "date must be a date, YYYY-MM-DD.")
    if "time" in entry:
        value = entry["time"]
        if value in (None, ""):
            new["time"] = None
        else:
            try:
                new["time"] = time.fromisoformat(str(value).strip()).replace(
                    tzinfo=None
                )
            except ValueError:
                raise ApiError(400, "time must be a time, HH:MM, or blank.")
    if "type" in entry:
        if entry["type"] not in TYPES:
            raise ApiError(400, f"Unknown type. Types: {', '.join(TYPES)}.")
        new["type"] = entry["type"]
    if "amount" in entry:
        value = entry["amount"]
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ApiError(400, "amount must be a number of dollars.")
        try:
            amount = Decimal(str(value).replace(",", "").replace("$", "").strip())
        except InvalidOperation:
            raise ApiError(400, "amount must be a number of dollars.")
        if not amount.is_finite() or amount != amount.quantize(Decimal("0.01")):
            raise ApiError(400, "amount must be dollars and whole cents.")
        if not 0 <= amount <= AMOUNT_LIMIT:
            raise ApiError(400, "amount is out of range.")
        new["amount"] = amount.quantize(Decimal("0.01"))
    if "medium" in entry:
        value = entry["medium"]
        if value in (None, ""):
            new["medium"] = None
        elif value not in MEDIA:
            raise ApiError(400, f"Unknown medium. Media: {', '.join(MEDIA)}.")
        else:
            new["medium"] = value
    if "notes" in entry:
        value = entry["notes"]
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ApiError(400, "notes must be text.")
        value = value.strip()
        if len(value) > NOTES_LIMIT:
            raise ApiError(
                400,
                f"notes must be {NOTES_LIMIT} characters or fewer "
                f"(this is {len(value)}).",
            )
        new["notes"] = value or None
    return new


def create_entry(user, matter_id, entry):
    """Record one offer, demand or authorization on an open matter. The
    date defaults to today, as the form's does."""
    matter = matter_or_404(user, matter_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, EDITABLE_FIELDS)
    for name in ("type", "amount"):
        if entry.get(name) in (None, ""):
            raise ApiError(400, f"{name} is required.")
    new = _cleaned({k: v for k, v in entry.items() if v is not None})
    row = SettlementEntry(
        user=user,
        matter=matter,
        date=new.get("date") or timezone.localdate(),
        time=new.get("time"),
        type=new["type"],
        amount=new["amount"],
        medium=new.get("medium"),
        notes=new.get("notes"),
    )
    save_as(user, row)
    return {
        "id": row.id,
        "message": f"Added settlement entry to {matter.name}:\n{entry_line(row)}",
    }


def update_entry(user, entry_id, entry):
    """Change the fields the entry names, and only those. Reports each
    change as old to new; a value that is already what was asked is left
    out. One bad value refuses the whole edit."""
    row = _entry_or_404(user, entry_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, EDITABLE_FIELDS)
    new = _cleaned(entry)

    def same(field):
        old, value = getattr(row, field), new[field]
        # Zero dollars is an amount, not a blank
        if field == "amount":
            return old == value
        return (old or None) == (value or None)

    pending = [f for f in EDITABLE_FIELDS if f in new and not same(f)]
    if not pending:
        return {
            "id": row.id,
            "changed": [],
            "message": f"Nothing to change on settlement entry [settlement:{row.id}]: "
            "it already reads that way.",
        }
    changes = []
    for field in pending:
        changes.append(
            f"- {field}: {_shown(getattr(row, field))} -> {_shown(new[field])}"
        )
        setattr(row, field, new[field])
    # As the Edit form leaves it: the entry's user is who last saved it
    row.user = user
    save_as(user, row)
    return {
        "id": row.id,
        "changed": pending,
        "message": f"Updated settlement entry [settlement:{row.id}] "
        f"[{row.matter.name}]:\n" + "\n".join(changes),
    }


def delete_entry(user, entry_id):
    """Delete one settlement entry, as the Settlement tab's Delete does.
    The message gives the entry as it read."""
    row = _entry_or_404(user, entry_id)
    matter = row.matter
    was = entry_line(row)
    delete_as(user, row)
    return {
        "deleted": True,
        "message": f"Deleted settlement entry from {matter.name}. It read:\n{was}",
    }
