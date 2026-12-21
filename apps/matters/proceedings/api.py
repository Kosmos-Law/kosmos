"""The proceeding service functions behind the MCP server's
add_proceeding, update_proceeding and delete_proceeding tools.

Each function takes the acting user and raises ApiError(status, message)
for a refusal. A proceeding is reached through its matter, which must be
open and the user's to see; one out of reach is a 404 whether or not it
exists. The rules are the proceeding form's, applied by hand so that an
edit may name one field: a filing date, a forum, a case number and a
status are required, and marking one proceeding primary unmarks the
matter's others (Proceeding.save()).
"""

from datetime import date

from apps.accounts.api_auth import ApiError
from apps.matters.matter_api import (
    as_id,
    delete_as,
    entry_or_400,
    matter_or_404,
    on_open_matter,
    refuse_unknown,
    save_as,
    shown,
)

from .models import Proceeding

PROCEEDING_404 = "No such proceeding, or you do not have access to it."

STATUSES = list(Proceeding.STATUSES)
# What update_proceeding may change, in the order the changes are reported.
EDITABLE_FIELDS = (
    "date_filed",
    "nickname",
    "forum",
    "case_number",
    "status",
    "primary",
)
_TEXT_LIMITS = {
    name: Proceeding._meta.get_field(name).max_length
    for name in ("nickname", "forum", "case_number")
}
_REQUIRED_TEXT = ("forum", "case_number")


def proceeding_line(proceeding):
    """One proceeding as the matter's proceedings section shows it, with
    the [proceeding:ID] handle update_proceeding takes."""
    name = f"{proceeding.nickname}: " if proceeding.nickname else ""
    primary = " [PRIMARY]" if proceeding.primary else ""
    return (
        f"- [proceeding:{proceeding.id}] {name}{proceeding.forum}: "
        f"Case #{proceeding.case_number}{primary}\n"
        f"  Filed: {proceeding.date_filed}, Status: {proceeding.status}"
    )


def _proceeding_or_404(user, proceeding_id):
    proceeding = (
        Proceeding.objects.select_related("matter")
        .filter(pk=as_id(proceeding_id))
        .first()
    )
    if proceeding is None or not on_open_matter(user, proceeding):
        raise ApiError(404, PROCEEDING_404)
    return proceeding


def _cleaned(entry):
    """The new value of every field the entry names, held to the
    proceeding form's rules. Raises on the first bad one."""
    new = {}
    if "date_filed" in entry:
        try:
            new["date_filed"] = date.fromisoformat(str(entry["date_filed"]).strip())
        except ValueError:
            raise ApiError(400, "date_filed must be a date, YYYY-MM-DD.")
    for name, limit in _TEXT_LIMITS.items():
        if name not in entry:
            continue
        value = entry[name]
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise ApiError(400, f"{name} must be text.")
        value = value.strip()
        if not value and name in _REQUIRED_TEXT:
            raise ApiError(400, f"{name} is required.")
        if len(value) > limit:
            raise ApiError(
                400,
                f"{name} must be {limit} characters or fewer (this is {len(value)}).",
            )
        new[name] = value
    if "status" in entry:
        if entry["status"] not in STATUSES:
            raise ApiError(400, f"Unknown status. Statuses: {', '.join(STATUSES)}.")
        new["status"] = entry["status"]
    if "primary" in entry:
        if not isinstance(entry["primary"], bool):
            raise ApiError(400, "primary must be true or false.")
        new["primary"] = entry["primary"]
    return new


def create_proceeding(user, matter_id, entry):
    """Add one proceeding to an open matter. The status defaults to
    Ongoing; a matter's first proceeding is its primary one and is
    nicknamed Main unless the entry says otherwise, as the Add Proceeding
    form starts it. A proceeding with the same case number already on the
    matter is reported, not doubled."""
    matter = matter_or_404(user, matter_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, EDITABLE_FIELDS)
    for name in ("date_filed", *_REQUIRED_TEXT):
        if entry.get(name) in (None, ""):
            raise ApiError(400, f"{name} is required.")
    new = _cleaned(entry)
    existing = Proceeding.objects.filter(matter=matter)
    same = existing.filter(case_number__iexact=new["case_number"]).first()
    if same is not None:
        return {
            "id": same.id,
            "created": False,
            "message": f"- Already on {matter.name}: [proceeding:{same.id}] "
            f"{same.forum}, Case #{same.case_number} (left as it was)",
        }
    first = not existing.exists()
    proceeding = Proceeding(
        user=user,
        matter=matter,
        date_filed=new["date_filed"],
        forum=new["forum"],
        case_number=new["case_number"],
        nickname=new.get("nickname") or ("Main" if first else None),
        status=new.get("status", "Ongoing"),
        primary=new.get("primary", first),
    )
    save_as(user, proceeding)
    return {
        "id": proceeding.id,
        "created": True,
        "message": f"Added proceeding to {matter.name}:\n"
        + proceeding_line(proceeding),
    }


def update_proceeding(user, proceeding_id, entry):
    """Change the fields the entry names, and only those. Reports each
    change as old to new; a value that is already what was asked is left
    out. One bad value refuses the whole edit."""
    proceeding = _proceeding_or_404(user, proceeding_id)
    entry = entry_or_400(entry)
    refuse_unknown(entry, EDITABLE_FIELDS)
    new = _cleaned(entry)
    pending = [
        field
        for field in EDITABLE_FIELDS
        if field in new and (getattr(proceeding, field) or "") != (new[field] or "")
    ]
    if not pending:
        return {
            "id": proceeding.id,
            "changed": [],
            "message": f"Nothing to change on proceeding {proceeding.case_number}: "
            "it already reads that way.",
        }
    changes = []
    for field in pending:
        old = getattr(proceeding, field)
        value = new[field]
        changes.append(f"- {field.replace('_', ' ')}: {shown(old)} -> {shown(value)}")
        setattr(proceeding, field, None if field == "nickname" and not value else value)
    # As the Edit Proceeding form leaves it: the user is who last saved it
    proceeding.user = user
    save_as(user, proceeding)
    return {
        "id": proceeding.id,
        "changed": pending,
        "message": f"Updated proceeding {proceeding.case_number} "
        f"[proceeding:{proceeding.id}] [{proceeding.matter.name}]:\n"
        + "\n".join(changes),
    }


def delete_proceeding(user, proceeding_id):
    """Delete one proceeding, as the Proceedings tab's Delete does. What
    was filed under it (a document in the case file) stays and loses the
    link; the message counts those and gives the proceeding as it read."""
    proceeding = _proceeding_or_404(user, proceeding_id)
    matter = proceeding.matter
    filed = sum(
        getattr(proceeding, relation.get_accessor_name()).count()
        for relation in proceeding._meta.related_objects
        if relation.one_to_many
    )
    was = proceeding_line(proceeding)
    delete_as(user, proceeding)
    message = f"Deleted proceeding from {matter.name}. It read:\n{was}"
    if filed:
        message += (
            f"\n{filed} record{'s' if filed != 1 else ''} filed under it "
            "(documents) no longer name a proceeding."
        )
    return {"deleted": True, "message": message}
