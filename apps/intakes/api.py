"""Intakes as service functions, for the remote MCP server's intake tools
(apps/mcp/tools.py): list and read, edit an intake's fields, post a note,
and write the Assessment.

Each function takes the acting user and refuses with an ApiError, as the
matter functions in apps/ai/api.py do. Intakes are firm-wide behind one
permission, so every function asks for it first (403) and an unknown id is
a 404. The edit applies the intake form's rules by hand rather than
through IntakeForm: the form wants every required field at once, and an
intake filed by the inbound route may lack one the caller did not mention.
An edit is all or nothing: one bad value refuses it and nothing changes.
"""

from datetime import date, time

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from apps.accounts.api_auth import ApiError
from apps.intakes.access import can_see_intakes, contact_for_intake
from apps.intakes.forms import IntakeForm, NoteForm
from apps.intakes.models import Intake, Note
from apps.matters.models import PracticeArea
from config.helpers import normalize_phone

INTAKE_403 = "Your Kosmos account does not have the Intakes permission."
INTAKE_404 = "No such intake."

LIST_CAP = 50
ASSESSMENT_LIMIT = 50_000
NOTE_LIMIT = 50_000

STATUSES = [value for value, _label in IntakeForm.Meta.STATUSES]
CHANNELS = [value for value, _label in IntakeForm.Meta.CHANNELS]
NOTE_TYPES = [value for value, _label in NoteForm.Meta.TYPES]

# What update_intake may change, in the order the changes are reported.
EDITABLE_FIELDS = (
    "name",
    "status",
    "importance",
    "date",
    "channel",
    "practice_area",
    "phone",
    "email",
    "value",
    "address",
    "disputed_property",
)


def _require_intakes(user):
    if not can_see_intakes(user):
        raise ApiError(403, INTAKE_403)


def _intake_or_404(user, intake_id):
    _require_intakes(user)
    try:
        intake = (
            Intake.objects.select_related("practice_area")
            .filter(pk=int(intake_id))
            .first()
        )
    except (TypeError, ValueError):
        intake = None
    if intake is None:
        raise ApiError(404, INTAKE_404)
    return intake


def _entry_or_400(entry):
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    return entry


def _save_as(user, obj, **kwargs):
    """Save with the acting user on the audit fields and the history row.
    There is no signed-in request behind an MCP call, so the middleware
    that normally supplies the user has none to give."""
    if obj.pk is None and not obj.created_by_id:
        obj.created_by = user
    obj.updated_by = user
    obj._history_user = user
    obj.save(**kwargs)


def _author(note):
    return note.user.username.title() if note.user else "Client"


def _intake_line(intake):
    bits = [
        str(intake.date) if intake.date else None,
        intake.status,
        f"importance {intake.importance}",
        intake.practice_area.name if intake.practice_area else None,
    ]
    return f"- [intake:{intake.id}] {intake.name} ({', '.join(b for b in bits if b)})"


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def list_intakes(user, status="Open"):
    """Intakes of one status (or ``all``), newest first, as manifest lines."""
    _require_intakes(user)
    status = status or "Open"
    intakes = Intake.objects.select_related("practice_area")
    if status != "all":
        if status not in STATUSES:
            raise ApiError(
                400, f"Unknown status. Statuses: all, {', '.join(STATUSES)}."
            )
        intakes = intakes.filter(status=status)
    total = intakes.count()
    shown = list(intakes.order_by("-date", "-id")[:LIST_CAP])
    label = "any status" if status == "all" else status
    if not shown:
        return {"count": 0, "text": f"No intakes ({label})."}
    lines = [_intake_line(intake) for intake in shown]
    if total > len(shown):
        lines.append(
            f"[showing the newest {len(shown)} of {total}; "
            "search_kosmos finds an older one by name, email or phone]"
        )
    return {"count": total, "text": "\n".join(lines)}


def read_intake(user, intake_id):
    """One intake in full: its fields, who referred it, the contact made
    from it, the Assessment, and every note, oldest first."""
    intake = _intake_or_404(user, intake_id)
    lines = [
        f"# {intake.name} [intake:{intake.id}]",
        f"Status: {intake.status}",
        f"Importance: {intake.importance} (1-7, 4 = normal)",
        f"Open date: {intake.date or ''}",
        f"Channel: {intake.channel or ''}",
        f"Practice area: {intake.practice_area.name if intake.practice_area else ''}",
        f"Phone: {intake.phone or ''}",
        f"Email: {intake.email or ''}",
        f"Address: {intake.address or ''}",
        f"Disputed property address: {intake.disputed_property or ''}",
        f"Disputed value: {intake.value if intake.value is not None else ''}",
    ]
    referral = getattr(intake, "referral", None)
    if referral is not None:
        lines.append(f"Referred by: {referral.label}")
    contact = contact_for_intake(intake)
    if contact is not None:
        lines.append(f"In contacts as: [contact:{contact.id}] {contact.name}")

    lines.append("")
    if intake.assessment:
        when = (
            timezone.localtime(intake.assessed_at).strftime("%Y-%m-%d %H:%M")
            if intake.assessed_at
            else "undated"
        )
        lines += [f"## Assessment (last updated {when})", "", intake.assessment]
    else:
        lines.append("## Assessment\n\n(none yet)")

    notes = list(
        Note.objects.filter(intake=intake)
        .select_related("user")
        .order_by("date", "time", "id")
    )
    lines += ["", f"## Notes ({len(notes)}, oldest first)"]
    for note in notes:
        stamp = " ".join(
            str(part)
            for part in (
                note.date,
                note.time.strftime("%H:%M") if note.time else None,
            )
            if part
        )
        lines += [
            "",
            f"[note:{note.id}] {stamp} {note.type or 'Note'} ({_author(note)}):",
            note.details or "",
        ]
    if not notes:
        lines.append("(no notes)")
    return {"id": intake.id, "name": intake.name, "text": "\n".join(lines)}


# ---------------------------------------------------------------------------
# Writes
# ---------------------------------------------------------------------------


def _string(entry, name):
    value = entry[name]
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{name} must be text.")
    return value.strip()


def _cleaned(intake, entry):
    """The new value of every editable field the entry names, validated as
    the intake form validates it. Raises on the first bad one."""
    new = {}
    if "name" in entry:
        name = _string(entry, "name")
        if not 2 <= len(name) <= 50:
            raise ApiError(400, "name must be 2 to 50 characters.")
        new["name"] = name
    if "status" in entry:
        if entry["status"] not in STATUSES:
            raise ApiError(400, f"Unknown status. Statuses: {', '.join(STATUSES)}.")
        new["status"] = entry["status"]
    if "importance" in entry:
        value = entry["importance"]
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 7:
            raise ApiError(400, "importance must be a whole number from 1 to 7.")
        new["importance"] = value
    if "date" in entry:
        try:
            new["date"] = date.fromisoformat(_string(entry, "date"))
        except ValueError:
            raise ApiError(400, "date must be a date, YYYY-MM-DD.")
    if "channel" in entry:
        if entry["channel"] not in CHANNELS:
            raise ApiError(400, f"Unknown channel. Channels: {', '.join(CHANNELS)}.")
        new["channel"] = entry["channel"]
    if "practice_area" in entry:
        name = _string(entry, "practice_area")
        if not name:
            new["practice_area"] = None
        else:
            areas = PracticeArea.objects.filter(is_active=True)
            area = areas.filter(name__iexact=name).first()
            if area is None:
                names = ", ".join(areas.order_by("name").values_list("name", flat=True))
                raise ApiError(400, f"Unknown practice area. Practice areas: {names}.")
            new["practice_area"] = area
    if "phone" in entry:
        phone = _string(entry, "phone")
        if phone:
            phone, valid = normalize_phone(phone)
            if not valid:
                raise ApiError(400, "phone must be a 10-digit US number.")
        new["phone"] = phone or None
    if "email" in entry:
        email = _string(entry, "email")
        if email:
            try:
                validate_email(email)
            except ValidationError:
                raise ApiError(400, "email is not a valid address.")
            if len(email) > 100:
                raise ApiError(400, "email must be 100 characters or fewer.")
        new["email"] = email or None
    if "value" in entry:
        value = entry["value"]
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, int):
                raise ApiError(400, "value must be a whole number of dollars.")
            try:
                Intake._meta.get_field("value").run_validators(value)
            except ValidationError:
                raise ApiError(400, "value is out of range.")
        new["value"] = value
    for field in ("address", "disputed_property"):
        if field in entry:
            text = _string(entry, field)
            if len(text) > 250:
                raise ApiError(400, f"{field} must be 250 characters or fewer.")
            new[field] = text or None
    return new


def _shown(value):
    if value is None or value == "":
        return "(blank)"
    return str(value)


def update_intake(user, intake_id, entry):
    """Change the fields the entry names, and only those. A blank string
    (or null) clears an optional field. Reports each change as old to new;
    a value that is already what was asked is left out."""
    intake = _intake_or_404(user, intake_id)
    entry = _entry_or_400(entry)
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    new = _cleaned(intake, entry)
    changes, changed = [], []
    for field in EDITABLE_FIELDS:
        if field not in new:
            continue
        old = getattr(intake, field)
        if old == new[field] or (not old and not new[field] and field != "value"):
            continue
        setattr(intake, field, new[field])
        changed.append(field)
        changes.append(
            f"- {field.replace('_', ' ')}: {_shown(old)} -> {_shown(new[field])}"
        )
    if not changes:
        return {
            "id": intake.id,
            "changed": [],
            "message": f"Nothing to change on {intake.name}: it already reads that way.",
        }
    _save_as(user, intake)
    return {
        "id": intake.id,
        "changed": changed,
        "message": f"Updated intake {intake.name} [intake:{intake.id}]:\n"
        + "\n".join(changes),
    }


def create_note(user, intake_id, entry):
    """Post one note on the intake, as the acting user. Type defaults to
    Comment, the date and time to now."""
    intake = _intake_or_404(user, intake_id)
    entry = _entry_or_400(entry)
    details = str(entry.get("details") or "").strip()
    if not details:
        raise ApiError(400, "details is required.")
    if len(details) > NOTE_LIMIT:
        raise ApiError(400, f"details must be {NOTE_LIMIT:,} characters or fewer.")
    note_type = entry.get("type") or "Comment"
    if note_type not in NOTE_TYPES:
        raise ApiError(400, f"Unknown type. Types: {', '.join(NOTE_TYPES)}.")
    now = timezone.localtime()
    note_date, note_time = now.date(), now.time().replace(microsecond=0)
    if entry.get("date"):
        try:
            note_date = date.fromisoformat(str(entry["date"]))
        except ValueError:
            raise ApiError(400, "date must be a date, YYYY-MM-DD.")
        # Another day's note takes the time it is given, or none
        if not entry.get("time") and note_date != now.date():
            note_time = None
    if entry.get("time"):
        try:
            note_time = time.fromisoformat(str(entry["time"]))
        except ValueError:
            raise ApiError(400, "time must be a time, HH:MM.")
    note = Note(
        intake=intake,
        user=user,
        date=note_date,
        time=note_time,
        type=note_type,
        details=details,
    )
    _save_as(user, note)
    return {
        "id": note.id,
        "message": f"- Added {note_type} note [note:{note.id}] to intake {intake.name}",
    }


def write_assessment(user, intake_id, text):
    """Replace the intake's Assessment with ``text`` (markdown) and stamp
    it now. The earlier text stays in the intake's history rows; the
    Assessment tab shows only the current one."""
    intake = _intake_or_404(user, intake_id)
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        raise ApiError(400, "assessment is required.")
    if len(text) > ASSESSMENT_LIMIT:
        raise ApiError(
            400, f"assessment must be {ASSESSMENT_LIMIT:,} characters or fewer."
        )
    replaced = bool(intake.assessment)
    intake.assessment = text
    intake.assessed_at = timezone.now()
    _save_as(user, intake)
    verb = "Replaced" if replaced else "Wrote"
    return {
        "id": intake.id,
        "replaced": replaced,
        "message": f"- {verb} the assessment on intake {intake.name}",
    }
