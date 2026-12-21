"""Intakes as service functions, for the remote MCP server's intake tools
(apps/mcp/tools.py): list and read, open a new intake, edit an intake's
fields, post a note, and record who referred it.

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
from django.db import transaction
from django.utils import timezone

from apps.accounts.api_auth import ApiError
from apps.contacts.models import SOURCE_TYPES, Contact
from apps.intakes.access import can_see_intakes, contact_for_intake
from apps.intakes.forms import IntakeForm, NoteForm
from apps.intakes.models import Intake, Note, Referral
from apps.matters.models import PracticeArea
from config.helpers import normalize_phone

INTAKE_403 = "Your Kosmos account does not have the Intakes permission."
INTAKE_404 = "No such intake."

LIST_CAP = 50
NOTE_LIMIT = 50_000

STATUSES = [value for value, _label in IntakeForm.Meta.STATUSES]
CHANNELS = [value for value, _label in IntakeForm.Meta.CHANNELS]
NOTE_TYPES = [value for value, _label in NoteForm.Meta.TYPES]
SOURCE_KINDS = [value for value, _label in SOURCE_TYPES]
REFERRAL_NOTES_LIMIT = 5_000
SOURCE_MATCHES = 8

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
    from it, and every note, oldest first."""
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

    if intake.assessment:
        when = (
            f" (written {timezone.localtime(intake.assessed_at):%Y-%m-%d})"
            if intake.assessed_at
            else ""
        )
        # The Assessment pane's AI read: shown, never written from here
        lines += ["", f"## Assessment{when}", intake.assessment.strip()]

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


def create_intake(user, entry):
    """Open one new intake, as the Add Intake form does: a name is
    required, the status defaults to Open, the open date to today, the
    channel to Unknown and the importance to 4. The firm's users who
    asked to hear of new intakes are emailed, as they are when one is
    added on the page."""
    from apps.intakes.notify import notify_new_intake

    _require_intakes(user)
    entry = _entry_or_400(entry)
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    if not str(entry.get("name") or "").strip():
        raise ApiError(400, "name is required.")
    intake = Intake(status="Open", date=timezone.localdate(), channel="Unknown")
    new = _cleaned(intake, {k: v for k, v in entry.items() if v is not None})
    for field, value in new.items():
        setattr(intake, field, value)
    _save_as(user, intake)
    notify_new_intake(intake, creator=user)
    return {
        "id": intake.id,
        "message": "Opened intake:\n" + _intake_line(intake),
    }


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


def _source_line(contact):
    firm = f", {contact.source_firm.name}" if contact.source_firm_id else ""
    known = " (a referral source)" if getattr(contact, "is_source", False) else ""
    return f"[contact:{contact.id}] {contact.name}{firm}{known}"


def _source_or_400(user, entry):
    """The contact the entry names as the referrer: any contact, by id or
    by exact name, or a new one made from new_source_name and
    new_source_type. Returns (source, created)."""
    contacts = (
        Contact.objects.with_source_flag()
        .select_related("source_firm")
        .order_by("-is_source", "name")
    )
    given = [k for k in ("source_id", "source_name", "new_source_name") if k in entry]
    if len(given) != 1:
        raise ApiError(
            400,
            "Name the source one way: source_id, source_name, or "
            "new_source_name with new_source_type.",
        )
    if "source_id" in entry:
        value = entry["source_id"]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ApiError(400, "source_id must be a contact id.")
        source = contacts.filter(pk=value).first()
        if source is None:
            raise ApiError(404, "No such contact.")
        return source, False
    if "source_name" in entry:
        name = _string(entry, "source_name")
        if not name:
            raise ApiError(400, "source_name is blank.")
        exact = list(contacts.filter(name__iexact=name)[:SOURCE_MATCHES])
        if len(exact) == 1:
            return exact[0], False
        if exact:
            raise ApiError(
                400,
                f"More than one contact is named {name}; pass "
                "source_id: " + "; ".join(_source_line(c) for c in exact) + ".",
            )
        near = list(contacts.filter(name__icontains=name)[:SOURCE_MATCHES])
        hint = (
            " Close: " + "; ".join(_source_line(c) for c in near) + "." if near else ""
        )
        raise ApiError(
            400,
            f"No contact is named {name}.{hint} To add a new contact as "
            "the source, pass new_source_name and new_source_type, on the "
            "user's direction.",
        )
    name = _string(entry, "new_source_name")
    if not 2 <= len(name) <= 100:
        raise ApiError(400, "new_source_name must be 2 to 100 characters.")
    kind = entry.get("new_source_type")
    if kind not in SOURCE_KINDS:
        raise ApiError(
            400, f"new_source_type must be one of: {', '.join(SOURCE_KINDS)}."
        )
    existing = contacts.filter(name__iexact=name).first()
    if existing is not None:
        raise ApiError(
            400,
            f"A contact is already named {name}: "
            f"{_source_line(existing)}. Pass its source_id.",
        )
    source = Contact(user=user, name=name, source_type=kind)
    _save_as(user, source)
    return source, True


def set_referral(user, intake_id, entry):
    """Record who referred the intake, as the Referred By dialog does: one
    referral an intake, so this replaces the one there. The source is any
    contact, or a new one; source_type sets the kind on a contact that has
    none or another; the firm defaults to the
    source's own, the date to the referral's or the intake's, the notes to
    the referral's."""
    from apps.intakes import referrals

    intake = _intake_or_404(user, intake_id)
    entry = _entry_or_400(entry)
    known = {
        "source_id",
        "source_name",
        "new_source_name",
        "new_source_type",
        "source_type",
        "firm_id",
        "date",
        "notes",
    }
    unknown = sorted(set(entry) - known)
    if unknown:
        raise ApiError(400, f"Unknown field: {', '.join(unknown)}.")
    if "new_source_type" in entry and "new_source_name" not in entry:
        raise ApiError(400, "new_source_type goes with new_source_name.")
    kind = entry.get("source_type")
    if "source_type" in entry:
        if "new_source_name" in entry:
            raise ApiError(400, "A new source's kind is new_source_type.")
        if kind not in SOURCE_KINDS:
            raise ApiError(
                400, f"source_type must be one of: {', '.join(SOURCE_KINDS)}."
            )
    target = referrals.intake_target(intake)
    current = target.referral

    referred = current.date if current else None
    if "date" in entry:
        try:
            referred = date.fromisoformat(_string(entry, "date"))
        except ValueError:
            raise ApiError(400, "date must be YYYY-MM-DD.")
    referred = referred or intake.date or timezone.localdate()

    notes = current.notes if current else ""
    if "notes" in entry:
        notes = _string(entry, "notes")
        if len(notes) > REFERRAL_NOTES_LIMIT:
            raise ApiError(
                400, f"notes must be {REFERRAL_NOTES_LIMIT:,} characters or fewer."
            )

    with transaction.atomic():
        source, created = _source_or_400(user, entry)
        kinds = dict(SOURCE_TYPES)
        kind_note = ""
        if kind and kind != source.source_type:
            was = kinds.get(source.source_type, "none")
            source.source_type = kind
            _save_as(user, source)
            kind_note = f" ({source.name}'s kind: {was} -> {kinds[kind]})"
        if "firm_id" in entry and entry["firm_id"] is not None:
            value = entry["firm_id"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ApiError(400, "firm_id must be a contact id.")
            firm = referrals.firms().filter(pk=value).first()
            if firm is None:
                raise ApiError(
                    400,
                    "firm_id must be a firm already on a referral or marked "
                    "as a source, with no firm of its own.",
                )
        elif "firm_id" in entry:
            firm = None
        else:
            firm = source.source_firm
        before = current.label if current else None
        referral = referrals.record(
            target,
            source,
            firm,
            referred,
            notes,
            save=lambda obj: _save_as(user, obj),
        )
    label = Referral.objects.select_related("source", "firm").get(pk=referral.pk).label
    made = (
        f" (added {_source_line(source)} as a new referral source)" if created else ""
    ) + kind_note
    if before and before != label:
        message = f"- Referred by on intake {intake.name}: {before} -> {label}{made}"
    else:
        message = f"- Intake {intake.name} referred by {label}, {referred}{made}"
    return {
        "id": referral.id,
        "source_id": source.id,
        "created_source": created,
        "message": message,
    }
