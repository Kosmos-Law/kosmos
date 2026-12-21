"""The matter service function behind the MCP server's update_matter tool,
and the matter lookups the other matter-side service modules share
(proceedings, settlement, the parties).

Each function takes the acting user and raises ApiError(status, message)
for a refusal. A matter the user cannot reach is a 404 whether or not it
exists. The records on a matter are written on open matters only, as the
rest of Claude's matter tools read open matters only; update_matter alone
reaches a matter of any status, so a matter Claude closed can be reopened
by the same road.
"""

from django.db.models import Q

from apps.accounts.access import filter_matters_for_user
from apps.accounts.api_auth import ApiError
from utils.middleware import acting_as

from .models import Matter, PracticeArea
from .proceedings.models import Proceeding

MATTER_404 = "No such matter, or you do not have access to it."

# What update_matter may change, in the order the changes are reported.
# The client, the billing fields and the name stay on the Edit Matter form.
EDITABLE_FIELDS = (
    "status",
    "work_status",
    "description",
    "practice_area",
    "jurisdiction",
)
_TEXT_LIMITS = {
    name: Matter._meta.get_field(name).max_length
    for name in ("work_status", "description", "jurisdiction")
}


def as_id(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def shown(value):
    if value is None or value == "":
        return "(blank)"
    return str(value)


def entry_or_400(entry):
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    return entry


def refuse_unknown(entry, fields):
    unknown = sorted(set(entry) - set(fields))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. Fields: {', '.join(fields)}.",
        )


def save_as(user, obj):
    """Save with the acting user on the audit fields and the history row:
    an MCP call has no signed-in request for the middleware to read."""
    obj._history_user = user
    with acting_as(user):
        obj.save()


def delete_as(user, obj):
    obj._history_user = user
    with acting_as(user):
        obj.delete()


def matter_or_404(user, matter_id, any_status=False):
    """The matter, if the user may see it and (unless any_status) it is
    open."""
    matters = (
        Matter.objects.all() if any_status else Matter.objects.filter(status="Open")
    )
    matter = filter_matters_for_user(matters, user).filter(pk=as_id(matter_id)).first()
    if matter is None:
        raise ApiError(404, MATTER_404)
    return matter


def on_open_matter(user, obj):
    """Whether a record's matter is open and the user's to see."""
    matter = obj.matter
    return (
        matter is not None
        and matter.status == "Open"
        and user.has_matter_access(matter)
    )


def _text_or_400(entry, name):
    value = entry[name]
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{name} must be text.")
    value = value.strip()
    limit = _TEXT_LIMITS[name]
    if len(value) > limit:
        raise ApiError(
            400, f"{name} must be {limit} characters or fewer (this is {len(value)})."
        )
    return value


def _cleaned(matter, entry):
    new = {}
    if "status" in entry:
        if entry["status"] not in Matter.STATUSES:
            raise ApiError(
                400, f"Unknown status. Statuses: {', '.join(Matter.STATUSES)}."
            )
        new["status"] = entry["status"]
    for name in ("work_status", "description", "jurisdiction"):
        if name in entry:
            new[name] = _text_or_400(entry, name)
    if "practice_area" in entry:
        name = entry["practice_area"]
        if not isinstance(name, str) or not name.strip():
            raise ApiError(400, "practice_area must be a practice area's name.")
        # The Overview's own list: the active areas, and the matter's own
        areas = PracticeArea.objects.filter(
            Q(is_active=True) | Q(pk=matter.practice_area_id)
        )
        area = areas.filter(name__iexact=name.strip()).first()
        if area is None:
            names = ", ".join(areas.order_by("name").values_list("name", flat=True))
            raise ApiError(400, f"Unknown practice area. Practice areas: {names}.")
        new["practice_area"] = area
    return new


def update_matter(user, matter_id, entry):
    """Change the fields the entry names, and only those. Reports each
    change as old to new; a value that is already what was asked is left
    out. One bad value refuses the whole edit.

    Status is the Overview's dropdown, with what Matter.save() does on the
    way out of work: moving to Complete or Closed stamps the end date,
    concludes the proceedings still in progress and drops the Gmail label
    link. The message says so, since those do not come back on reopening.
    """
    matter = matter_or_404(user, matter_id, any_status=True)
    entry = entry_or_400(entry)
    refuse_unknown(entry, EDITABLE_FIELDS)
    new = _cleaned(matter, entry)
    changes, pending = [], []
    for field in EDITABLE_FIELDS:
        if field not in new:
            continue
        old = getattr(matter, field)
        if field == "practice_area":
            same = (old.pk if old else None) == new[field].pk
        else:
            same = (old or "") == (new[field] or "")
        if same:
            continue
        pending.append(field)
        changes.append(
            f"- {field.replace('_', ' ')}: {shown(old)} -> {shown(new[field])}"
        )
    if not pending:
        return {
            "id": matter.id,
            "changed": [],
            "message": f"Nothing to change on {matter.name}: "
            "it already reads that way.",
        }
    was_active = matter.status not in Matter.INACTIVE_STATUSES
    to_conclude = 0
    if "status" in pending and was_active and new["status"] in Matter.INACTIVE_STATUSES:
        to_conclude = (
            Proceeding.objects.filter(matter=matter)
            .exclude(status__in=("Dismissed", "Concluded"))
            .count()
        )
    for field in pending:
        setattr(matter, field, new[field])
    # As the Edit Matter form leaves it: the matter's user is who last saved it
    matter.user = user
    save_as(user, matter)
    message = f"Updated matter {matter.name} [matter:{matter.id}]:\n" + "\n".join(
        changes
    )
    if "status" in pending and was_active and matter.status in Matter.INACTIVE_STATUSES:
        message += f"\nWork on the matter has ended: end date {matter.date_end}"
        if to_conclude:
            message += (
                f", {to_conclude} proceeding{'s' if to_conclude != 1 else ''} "
                "marked Concluded"
            )
        message += (
            ". Its Gmail label link is dropped. Claude's other matter tools "
            "read open matters only."
        )
    return {"id": matter.id, "changed": pending, "message": message}
