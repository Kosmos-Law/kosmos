"""The event service functions behind the MCP server's list_events,
read_event, update_event and delete_event tools. Adding an event is create_event in
apps/ai/api.py; the JSON feed another app overlays on its own calendar
is apps/calendar/api.py.

Each function takes the acting user and raises ApiError(status, message)
for a refusal. Access is the calendar's (apps/calendar/access.py): an
event on a matter follows that matter, an event on none is the firm's,
and an event the user cannot reach is a 404 whether or not it exists.

One thing the Edit Event dialog does that update_event will not: send
mail. A change to what an event's guests were told (invitations.details)
emails them the new invitation, so such a change to an event with guests
is refused here and left to the dialog.
"""

from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db.models import F, Q
from django.utils import timezone

from apps.accounts.api_auth import ApiError, active_user_named
from utils.middleware import acting_as

from . import invitations
from .access import events_for_user, matters_for_events
from .events import EVENT_STATUSES, default_end_time
from .models import Event

EVENT_404 = "No such event, or you do not have access to it."

STATUSES = list(EVENT_STATUSES)
LIST_CAP = 100
LIST_DEFAULT_DAYS = 30
LIST_RANGE_DAYS = 366
DETAILS_LIMIT = 10_000
DESCRIPTION_MIN_LENGTH = 4

# What update_event may change, in the order the changes are reported.
EDITABLE_FIELDS = (
    "description",
    "date",
    "end_date",
    "start_time",
    "end_time",
    "status",
    "matter_id",
    "assigned_to",
    "location",
    "meeting_url",
    "details",
    "party",
)
# The fields whose change the guests are told of: invitations.details().
TOLD_TO_GUESTS = (
    "description",
    "date",
    "end_date",
    "start_time",
    "end_time",
    "location",
    "meeting_url",
    "details",
)
_TEXT_LIMITS = {
    "location": Event._meta.get_field("location").max_length,
    "party": Event._meta.get_field("party").max_length,
    "meeting_url": Event._meta.get_field("meeting_url").max_length,
    "details": DETAILS_LIMIT,
}
DESCRIPTION_MAX_LENGTH = Event._meta.get_field("description").max_length


def _as_id(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _event_or_404(user, event_id):
    event = Event.objects.select_related("matter").filter(pk=_as_id(event_id)).first()
    if event is None or (event.matter_id and not user.has_matter_access(event.matter)):
        raise ApiError(404, EVENT_404)
    return event


def _matter_label(event):
    return event.matter.name if event.matter else "Firm"


def _shown(value):
    if value is None or value == "":
        return "(blank)"
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return str(value)


def _names(users):
    return ", ".join(u.full_name for u in users) or "(nobody: the firm's)"


def when_text(event):
    """The event's day and times as one phrase: "2026-12-20 14:00-15:00",
    "2026-12-20 through 2026-12-22", "2026-12-20" for an all-day event."""
    text = str(event.date) if event.date else "(no date)"
    if event.end_date:
        text += f" through {event.end_date}"
    if event.start_time:
        text += f" {event.start_time:%H:%M}"
        if event.end_time:
            text += f"-{event.end_time:%H:%M}"
    return text


def event_line(event, matter=True):
    """One event as a list shows it, with the [event:ID] handle read_event
    and update_event take."""
    line = (
        f"- [event:{event.id}] [{when_text(event)}] {event.description or 'Untitled'}"
    )
    if event.party:
        line += f" with {event.party}"
    if event.location:
        line += f" ({event.location})"
    if event.status and event.status != "Pending":
        line += f" [{event.status}]"
    if matter:
        line += f" [{_matter_label(event)}]"
    return line


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def _day_or_400(value, name, default):
    if value in (None, ""):
        return default
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ApiError(400, f"{name} must be a date, YYYY-MM-DD.")


def list_events(user, start=None, end=None):
    """The events the user may see on the days from start to end,
    inclusive: every matter's and the firm's, earliest first. Start
    defaults to today, end to thirty days after start."""
    first = _day_or_400(start, "start", timezone.localdate())
    last = _day_or_400(end, "end", first + timedelta(days=LIST_DEFAULT_DAYS))
    if last < first:
        raise ApiError(400, "end must be on or after start.")
    if (last - first).days > LIST_RANGE_DAYS:
        raise ApiError(400, f"Ask for at most {LIST_RANGE_DAYS} days at a time.")
    # An event over several days is on each of them
    on_these_days = Q(date__lte=last) & (
        Q(end_date__gte=first) | Q(end_date__isnull=True, date__gte=first)
    )
    events = (
        events_for_user(Event.objects.filter(on_these_days), user)
        .select_related("matter")
        .order_by("date", F("start_time").asc(nulls_first=True), "id")
    )
    total = events.count()
    if not total:
        return {"count": 0, "text": f"No events from {first} to {last}."}
    lines = [event_line(event) for event in events[:LIST_CAP]]
    if total > LIST_CAP:
        lines.append(f"[{total - LIST_CAP} more not shown; ask for fewer days]")
    return {"count": total, "text": "\n".join(lines)}


def _told_guests(event):
    """Whether a change to what the guests were told would email them."""
    return invitations.can_invite() and event.guests.exists()


def read_event(user, event_id):
    """One event in full: every field update_event may change, under the
    name the tool takes for it, then its guests."""
    event = _event_or_404(user, event_id)
    lines = [
        f"# {event.description or 'Untitled'} [event:{event.id}]",
        "",
        f"date: {_shown(event.date)}",
        f"end_date: {_shown(event.end_date)}",
        f"start_time: {_shown(event.start_time)}",
        f"end_time: {_shown(event.end_time)}",
        f"status: {_shown(event.status)}",
        f"matter: {_matter_label(event)}"
        + (f" [id {event.matter_id}]" if event.matter_id else ""),
        f"assigned_to: {_names(event.ordered_assignees)}",
        f"location: {_shown(event.location)}",
        f"meeting_url: {_shown(event.meeting_url)}",
        f"party: {_shown(event.party)}",
    ]
    if event.organizer_name or event.organizer_email:
        organizer = " ".join(
            bit for bit in (event.organizer_name, event.organizer_email) if bit
        )
        lines.append(
            f"(From an invitation sent by {organizer}: a revision from them "
            "replaces what is here.)"
        )
    lines += ["", "details:", event.details or "(blank)"]
    guests = list(event.guests.all())
    if guests:
        lines += ["", f"## Guests ({len(guests)})"]
        for guest in guests:
            name = f"{guest.name} <{guest.email}>" if guest.name else guest.email
            lines.append(f"- {name}: {guest.get_status_display()}")
        if _told_guests(event):
            lines.append(
                "A change to the date, times, description, location, meeting "
                "link or details emails the guests, so update_event refuses "
                "it: that change is made in Kosmos."
            )
    return {"id": event.id, "text": "\n".join(lines)}


# ---------------------------------------------------------------------------
# The edit
# ---------------------------------------------------------------------------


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
            400, f"{name} must be {limit:,} characters or fewer (this is {len(value)})."
        )
    return value


def _date_or_400(entry, name, clearable):
    value = entry[name]
    if value in (None, ""):
        if clearable:
            return None
        raise ApiError(400, f"{name} must be a date, YYYY-MM-DD.")
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ApiError(400, f"{name} must be a date, YYYY-MM-DD.")


def _time_or_400(entry, name):
    value = entry[name]
    if value in (None, ""):
        return None
    try:
        return time.fromisoformat(str(value).strip()).replace(tzinfo=None)
    except ValueError:
        raise ApiError(400, f"{name} must be a time, HH:MM, or blank.")


def _cleaned(event, user, entry):
    """The new value of every editable field the entry names, held to the
    event form's rules. Raises on the first bad one."""
    new = {}
    if "description" in entry:
        value = entry["description"]
        if not isinstance(value, str):
            raise ApiError(400, "description must be text.")
        value = value.strip()
        if not DESCRIPTION_MIN_LENGTH <= len(value) <= DESCRIPTION_MAX_LENGTH:
            raise ApiError(
                400,
                f"description must be {DESCRIPTION_MIN_LENGTH} to "
                f"{DESCRIPTION_MAX_LENGTH} characters (this is {len(value)}).",
            )
        new["description"] = value
    if "date" in entry:
        new["date"] = _date_or_400(entry, "date", clearable=False)
    if "end_date" in entry:
        new["end_date"] = _date_or_400(entry, "end_date", clearable=True)
    for name in ("start_time", "end_time"):
        if name in entry:
            new[name] = _time_or_400(entry, name)
    if "status" in entry:
        if entry["status"] not in STATUSES:
            raise ApiError(400, f"Unknown status. Statuses: {', '.join(STATUSES)}.")
        new["status"] = entry["status"]
    if "matter_id" in entry:
        value = entry["matter_id"]
        if value is None:
            new["matter_id"] = None
        else:
            # The form's own list: the user's active matters, and the
            # matter the event is already on whatever its status
            matter = (
                matters_for_events(user, include_id=event.matter_id)
                .filter(pk=_as_id(value))
                .first()
            )
            if matter is None:
                raise ApiError(
                    400, "No open matter with that id, or you do not have access to it."
                )
            new["matter_id"] = matter
    if "assigned_to" in entry:
        names = entry["assigned_to"]
        if names is None:
            names = []
        if not isinstance(names, list):
            raise ApiError(400, "assigned_to must be a list of users' names.")
        users = {}
        for name in names:
            found = active_user_named(name)
            users[found.pk] = found
        new["assigned_to"] = list(users.values())
    for name in ("location", "details", "party"):
        if name in entry:
            new[name] = _text_or_400(entry, name)
    if "meeting_url" in entry:
        url = _text_or_400(entry, "meeting_url")
        if url:
            try:
                URLValidator(schemes=["http", "https"])(url)
            except ValidationError:
                raise ApiError(400, "meeting_url must be a link, https://...")
        new["meeting_url"] = url
    return new


def _settle_when(event, new):
    """The date and times as the form would leave them, written back into
    ``new``: an end date that adds no days is none, a start with no end
    runs an hour, and a moved start carries the end with it.

    Moving only the start keeps the event's length, since that is what
    "move it to two o'clock" means; the form would instead refuse an end
    now before the start. An edit that names no date or time leaves them
    as they are, whatever an old event holds."""
    if not {"date", "end_date", "start_time", "end_time"} & set(new):
        return
    day = new.get("date", event.date)
    end_date = new.get("end_date", event.end_date)
    start = new.get("start_time", event.start_time)
    end = new.get("end_time", event.end_time)

    if end_date is not None and day is not None:
        if end_date < day:
            raise ApiError(400, "end_date must be on or after date.")
        if end_date == day:
            end_date = None
    if "start_time" in new and "end_time" not in new:
        if start is None:
            # All day: an end with no start means nothing
            end = None
        elif event.start_time and event.end_time and not end_date:
            length = datetime.combine(date.min, event.end_time) - datetime.combine(
                date.min, event.start_time
            )
            moved = datetime.combine(date.min, start) + length
            if length.total_seconds() > 0 and moved.date() == date.min:
                end = moved.time()
            else:
                raise ApiError(
                    400,
                    "Moving the start would run the event past midnight: "
                    "pass end_time as well.",
                )
    if start and not end:
        end = default_end_time(start)
    if end and not start:
        raise ApiError(400, "end_time needs a start_time.")
    if start and end and start >= end and not end_date:
        raise ApiError(400, "end_time must be after start_time.")

    settled = {"end_date": end_date, "start_time": start, "end_time": end}
    for name, value in settled.items():
        if name in new or value != getattr(event, name):
            new[name] = value


def _current(event, field):
    if field == "matter_id":
        return event.matter
    if field == "assigned_to":
        return event.ordered_assignees
    return getattr(event, field)


def _same(field, old, value):
    if field == "assigned_to":
        return {u.pk for u in old} == {u.pk for u in value}
    if field == "matter_id" or isinstance(value, (date, time)) or value is None:
        return old == value
    return (old or "") == (value or "")


def _display(field, value):
    if field == "matter_id":
        return value.name if value else "Firm"
    if field == "assigned_to":
        return _names(sorted(value, key=lambda u: u.full_name))
    if field == "details" and value and len(value) > 300:
        return f"{value[:300]}... [{len(value):,} characters]"
    return _shown(value)


_LABELS = {"matter_id": "matter", "assigned_to": "assigned to"}


def update_event(user, event_id, entry):
    """Change the fields the entry names, and only those (a moved start
    carries the end with it). Reports each change as old to new; a value
    that is already what was asked is left out. One bad value refuses the
    whole edit, and so does a change the guests would be emailed about."""
    event = _event_or_404(user, event_id)
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    new = _cleaned(event, user, entry)
    _settle_when(event, new)
    pending = [
        field
        for field in EDITABLE_FIELDS
        if field in new and not _same(field, _current(event, field), new[field])
    ]
    if not pending:
        return {
            "id": event.id,
            "changed": [],
            "message": f"Nothing to change on event {event.description}: "
            "it already reads that way.",
        }
    told = [field for field in pending if field in TOLD_TO_GUESTS]
    if told and _told_guests(event):
        count = event.guests.count()
        raise ApiError(
            409,
            f"This event has {count} guest{'s' if count != 1 else ''} who "
            f"would be emailed a change to its {', '.join(told)}. Claude "
            "sends no mail: make this change in Kosmos, on the event's Edit "
            "dialog. Nothing was changed.",
        )
    changes = []
    for field in pending:
        old = _current(event, field)
        changes.append(
            f"- {_LABELS.get(field, field)}: {_display(field, old)} -> "
            f"{_display(field, new[field])}"
        )
        if field == "matter_id":
            event.matter = new[field]
        elif field != "assigned_to":
            # The nullable text columns keep None for blank, as the form does
            blank_is_none = field in ("location", "party")
            setattr(event, field, new[field] or None if blank_is_none else new[field])
    # As the Edit Event dialog leaves it: the event's user is who last saved it
    event.user = user
    event._history_user = user
    with acting_as(user):
        event.save()
    if "assigned_to" in pending:
        event.assignees.set(new["assigned_to"])
    return {
        "id": event.id,
        "changed": pending,
        "message": f"Updated event {event.description} [event:{event.id}] "
        f"[{_matter_label(event)}]:\n" + "\n".join(changes),
    }


def delete_event(user, event_id):
    """Delete one event, as the Edit Event dialog's Delete does, with one
    difference: the dialog emails the guests that it is off first, and
    Claude sends no mail, so an event whose guests would be told is
    refused and left to the dialog. The message gives the event as it
    read; the event's history keeps the row."""
    event = _event_or_404(user, event_id)
    if _told_guests(event):
        count = event.guests.count()
        raise ApiError(
            409,
            f"This event has {count} guest{'s' if count != 1 else ''} who "
            "would be emailed that it is cancelled. Claude sends no mail: "
            "delete it in Kosmos, on the event's Edit dialog. Nothing was "
            "deleted.",
        )
    was = event_line(event)
    event._history_user = user
    with acting_as(user):
        event.delete()
    return {"deleted": True, "message": f"Deleted event. It read:\n{was}"}
