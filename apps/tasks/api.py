"""The task service functions behind the MCP server's list_tasks,
read_task, update_task, delete_task, check_task_item, add_task_note and
update_task_note tools.
Adding a task and marking one complete are create_task and complete_task
in apps/ai/api.py.

Each function takes the acting user and raises ApiError(status, message)
for a refusal. Access is the tasks page's (apps/tasks/access.py): a task
on a matter follows that matter, a task on none is the firm's, and a task
the user cannot reach is a 404 whether or not it exists. The page's other
rules hold here too: an unfinished checklist blocks Complete, and the due
date of a task someone else assigned is the assignor's to move.
"""

from datetime import date

from django.db.models import F
from django.utils import timezone

from apps.accounts.api_auth import ApiError, active_user_named
from apps.checklists.models import Checklist, ChecklistItem, can_complete_task
from utils.middleware import acting_as

from .access import can_change_due_date, matters_for_task_form
from .constants import (
    ACTIVE_STATUSES,
    CHECKLIST_INCOMPLETE_MESSAGE,
    DESCRIPTION_MAX_LENGTH,
    DESCRIPTION_MIN_LENGTH,
    NOTE_MAX_LENGTH,
    STATUS_CHOICES,
    STATUS_COMPLETE,
    due_date_locked_message,
)
from .models import Task, TaskNote

TASK_404 = "No such task, or you do not have access to it."
NOTE_404 = "No such task note, or you do not have access to it."
ITEM_404 = "No such checklist item, or you do not have access to it."

STATUSES = [value for value, _label in STATUS_CHOICES]
LIST_CAP = 50
NOTES_CAP = 50
NOTE_LIMIT = NOTE_MAX_LENGTH

# What update_task may change, in the order the changes are reported.
EDITABLE_FIELDS = (
    "description",
    "status",
    "due",
    "importance",
    "matter_id",
    "assigned_to",
)


def _save_as(user, obj):
    obj._history_user = user
    # Named for the save: Task.save() reads the current user to tell who
    # handed a task over, and an MCP request has none
    with acting_as(user):
        obj.save()


def _as_id(value):
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _task_or_404(user, task_id):
    task = (
        Task.objects.select_related("matter", "user", "assigned_by")
        .filter(pk=_as_id(task_id))
        .first()
    )
    if task is None or (task.matter_id and not user.has_matter_access(task.matter)):
        raise ApiError(404, TASK_404)
    return task


def _note_or_404(user, note_id):
    note = (
        TaskNote.objects.select_related("task__matter", "user")
        .filter(pk=_as_id(note_id))
        .first()
    )
    if note is None:
        raise ApiError(404, NOTE_404)
    task = note.task
    if task.matter_id and not user.has_matter_access(task.matter):
        raise ApiError(404, NOTE_404)
    return note


def _entry_or_400(entry):
    if not isinstance(entry, dict):
        raise ApiError(400, "Request body must be a JSON object.")
    return entry


def _matter_label(task):
    return task.matter.name if task.matter else "Admin"


def _status(task):
    return task.status or (STATUS_COMPLETE if task.date_completed else STATUSES[0])


def _shown(value):
    if value is None or value == "":
        return "(blank)"
    return str(value)


def _task_line(task):
    line = (
        f"- [task:{task.id}] [{_status(task)}] P{task.importance}: {task.description}"
    )
    if task.date_due:
        line += f" (Due: {task.date_due})"
    return f"{line} [{_matter_label(task)}]"


def _checklist_lines(task):
    """The task's checklist, each item with the [item:ID] handle
    check_task_item takes; nothing for a task without one."""
    try:
        checklist = task.checklist
    except Checklist.DoesNotExist:
        return []
    items = list(checklist.items.all())
    countable = [item for item in items if item.item_type == "item"]
    done = sum(1 for item in countable if item.is_complete)
    lines = ["", f"## Checklist: {checklist.name} ({done} of {len(countable)} done)"]
    for item in items:
        indent = "  " * item.depth
        if item.item_type != "item":
            lines.append(f"{indent}{item.description}:")
        else:
            box = "x" if item.is_complete else " "
            lines.append(f"{indent}- [item:{item.id}] [{box}] {item.description}")
    return lines


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------


def list_tasks(user):
    """The acting user's own unfinished tasks, on every matter they can
    see and on none, soonest due first (undated last), then the most
    important."""
    from .access import tasks_for_user

    tasks = (
        tasks_for_user(Task.objects.filter(user=user), user)
        .filter(status__in=ACTIVE_STATUSES)
        .select_related("matter")
        .order_by(F("date_due").asc(nulls_last=True), "-importance", "id")
    )
    total = tasks.count()
    if not total:
        return {"count": 0, "text": "No unfinished tasks."}
    lines = [_task_line(task) for task in tasks[:LIST_CAP]]
    if total > LIST_CAP:
        lines.append(f"[{total - LIST_CAP} more not shown]")
    lines.append("Use read_task with a task id for its notes.")
    return {"count": total, "text": "\n".join(lines)}


def read_task(user, task_id):
    """One task in full: every field update_task may change, under the
    name the tool takes for it, and its notes, newest first, with the
    [note:ID] handles update_task_note takes."""
    task = _task_or_404(user, task_id)
    lines = [
        f"# {task.description} [task:{task.id}]",
        "",
        f"status: {_status(task)}",
        f"due: {_shown(task.date_due)}",
        f"importance: {task.importance}",
        f"matter: {_matter_label(task)}"
        + (f" [id {task.matter_id}]" if task.matter_id else ""),
        f"assigned_to: {task.user.full_name if task.user else '(nobody)'}",
    ]
    if task.assigned_by:
        lines.append(f"assigned by: {task.assigned_by.full_name}")
        if not can_change_due_date(task, user):
            lines.append("(Only the assignor or an admin can move the due date.)")
    if task.date_completed:
        lines.append(f"completed: {task.date_completed}")
    if not can_complete_task(task):
        lines.append("checklist: unfinished (blocks Complete)")
    lines += _checklist_lines(task)

    notes = task.notes.select_related("user")
    total = notes.count()
    lines += ["", f"## Notes ({total})"]
    if not total:
        lines.append("No notes.")
    for note in notes[:NOTES_CAP]:
        when = " ".join(
            bit
            for bit in (
                str(note.date) if note.date else "",
                note.time.strftime("%H:%M") if note.time else "",
            )
            if bit
        )
        author = note.user.full_name if note.user else "Unknown"
        lines.append(f"- [note:{note.id}] {when} {author}: {note.details or ''}")
    if total > NOTES_CAP:
        lines.append(f"[{total - NOTES_CAP} older notes not shown]")
    return {"id": task.id, "text": "\n".join(lines)}


# ---------------------------------------------------------------------------
# The edit
# ---------------------------------------------------------------------------


def _cleaned(task, user, entry):
    """The new value of every editable field the entry names, held to
    the task form's rules. Raises on the first bad one."""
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
        # As Task.save() stores it, so an unchanged one compares equal
        new["description"] = value[:1].upper() + value[1:]
    if "status" in entry:
        if entry["status"] not in STATUSES:
            raise ApiError(400, f"Unknown status. Statuses: {', '.join(STATUSES)}.")
        new["status"] = entry["status"]
    if "due" in entry:
        value = entry["due"]
        if value in (None, ""):
            new["due"] = None
        else:
            try:
                new["due"] = date.fromisoformat(str(value).strip())
            except ValueError:
                raise ApiError(400, "due must be a date, YYYY-MM-DD, or blank.")
    if "importance" in entry:
        value = entry["importance"]
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 7:
            raise ApiError(400, "importance must be a whole number from 1 to 7.")
        new["importance"] = value
    if "matter_id" in entry:
        value = entry["matter_id"]
        if value is None:
            new["matter_id"] = None
        else:
            # The form's own list: the user's active matters, and the
            # matter the task is already on whatever its status
            matter = (
                matters_for_task_form(user, include_id=task.matter_id)
                .filter(pk=_as_id(value))
                .first()
            )
            if matter is None:
                raise ApiError(
                    400, "No open matter with that id, or you do not have access to it."
                )
            new["matter_id"] = matter
    if "assigned_to" in entry:
        new["assigned_to"] = active_user_named(entry["assigned_to"])
    return new


# Each tool field: how it reads now, and how to set it.
def _current(task, field):
    if field == "due":
        return task.date_due
    if field == "matter_id":
        return task.matter
    if field == "assigned_to":
        return task.user
    return getattr(task, field)


def _display(field, value):
    if field == "matter_id":
        return value.name if value else "Admin"
    if field == "assigned_to":
        return value.full_name if value else "(nobody)"
    return _shown(value)


_COLUMNS = {"due": "date_due", "matter_id": "matter", "assigned_to": "user"}


def update_task(user, task_id, entry):
    """Change the fields the entry names, and only those. Reports each
    change as old to new; a value that is already what was asked is left
    out. One bad value, or one change the tasks page would refuse (an
    unfinished checklist before Complete, a due date that is the
    assignor's to move), refuses the whole edit."""
    task = _task_or_404(user, task_id)
    entry = _entry_or_400(entry)
    unknown = sorted(set(entry) - set(EDITABLE_FIELDS))
    if unknown:
        raise ApiError(
            400,
            f"Unknown field: {', '.join(unknown)}. "
            f"Fields: {', '.join(EDITABLE_FIELDS)}.",
        )
    new = _cleaned(task, user, entry)
    pending = [
        field
        for field in EDITABLE_FIELDS
        if field in new and _current(task, field) != new[field]
    ]
    # The page's rules, asked of the task as it stands
    if "due" in pending and not can_change_due_date(task, user):
        raise ApiError(403, due_date_locked_message(task))
    if (
        "status" in pending
        and new["status"] == STATUS_COMPLETE
        and not can_complete_task(task)
    ):
        raise ApiError(400, CHECKLIST_INCOMPLETE_MESSAGE)
    if not pending:
        return {
            "id": task.id,
            "changed": [],
            "message": f"Nothing to change on task {task.description}: "
            "it already reads that way.",
        }
    changes = []
    for field in pending:
        old = _current(task, field)
        setattr(task, _COLUMNS.get(field, field), new[field])
        label = {"matter_id": "matter", "assigned_to": "assigned to"}.get(field, field)
        changes.append(
            f"- {label}: {_display(field, old)} -> {_display(field, new[field])}"
        )
    _save_as(user, task)
    return {
        "id": task.id,
        "changed": pending,
        "message": f"Updated task {task.description} [task:{task.id}]:\n"
        + "\n".join(changes),
    }


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------


def _details_or_400(entry):
    details = entry.get("details")
    if not isinstance(details, str) or not details.strip():
        raise ApiError(400, "details is required.")
    details = details.strip()
    if len(details) > NOTE_LIMIT:
        raise ApiError(
            400,
            f"details must be {NOTE_LIMIT} characters or fewer "
            f"(this is {len(details)}).",
        )
    return details


def create_note(user, task_id, entry):
    """Post one note on the task, as the acting user, dated now."""
    task = _task_or_404(user, task_id)
    details = _details_or_400(_entry_or_400(entry))
    now = timezone.localtime()
    note = TaskNote(
        task=task,
        user=user,
        date=now.date(),
        time=now.time().replace(second=0, microsecond=0),
        details=details,
    )
    _save_as(user, note)
    return {
        "id": note.id,
        "message": f"- Added note [note:{note.id}] to task {task.description} "
        f"[{_matter_label(task)}]",
    }


def update_note(user, note_id, entry):
    """Replace the words of one note. Its author, date and time stay as
    they are; the earlier words are reported back and kept in the note's
    history. Anyone who can reach the task may edit any of its notes, as
    on the tasks page."""
    note = _note_or_404(user, note_id)
    details = _details_or_400(_entry_or_400(entry))
    task = note.task
    old = note.details or ""
    if old == details:
        return {
            "id": note.id,
            "changed": False,
            "message": f"Nothing to change on note [note:{note.id}]: "
            "it already reads that way.",
        }
    note.details = details
    _save_as(user, note)
    return {
        "id": note.id,
        "changed": True,
        "message": f"Updated note [note:{note.id}] on task {task.description} "
        f"[{_matter_label(task)}].\nIt read: {_shown(old)}",
    }


# ---------------------------------------------------------------------------
# The checklist
# ---------------------------------------------------------------------------


def check_item(user, item_id, done=True):
    """Tick one item of a task's checklist, or untick it, as a click on
    the item does. The item is reached through its task. Ticking stamps
    the acting user and the time; unticking clears both."""
    item = (
        ChecklistItem.objects.select_related("checklist__task__matter")
        .filter(pk=_as_id(item_id), item_type="item")
        .first()
    )
    if item is None:
        raise ApiError(404, ITEM_404)
    task = item.checklist.task
    if task.matter_id and not user.has_matter_access(task.matter):
        raise ApiError(404, ITEM_404)
    if not isinstance(done, bool):
        raise ApiError(400, "done must be true or false.")
    where = f"on task {task.description} [task:{task.id}]"
    if item.is_complete == done:
        return {
            "id": item.id,
            "changed": False,
            "message": f"Nothing to change: {item.description} is already "
            f"{'done' if done else 'not done'} {where}.",
        }
    item.is_complete = done
    item.completed_by = user if done else None
    item.completed_at = timezone.now() if done else None
    item.save()
    left = item.checklist.items.filter(item_type="item", is_complete=False).count()
    return {
        "id": item.id,
        "changed": True,
        "message": f"- {'Ticked' if done else 'Unticked'} {item.description} "
        f"[item:{item.id}] {where}. "
        + (f"{left} left on the checklist." if left else "The checklist is finished."),
    }


# ---------------------------------------------------------------------------
# The delete
# ---------------------------------------------------------------------------


def delete_task(user, task_id):
    """Delete one task, with its notes and its checklist, as the tasks
    page's Delete does. The message gives the task as it read and what
    went with it; the task's history keeps the row."""
    task = _task_or_404(user, task_id)
    was = _task_line(task)
    notes = task.notes.count()
    has_checklist = Checklist.objects.filter(task=task).exists()
    task._history_user = user
    with acting_as(user):
        task.delete()
    message = f"Deleted task. It read:\n{was}"
    went = []
    if notes:
        went.append(f"{notes} note{'s' if notes != 1 else ''}")
    if has_checklist:
        went.append("its checklist")
    if went:
        message += f"\nDeleted with it: {' and '.join(went)}."
    return {"deleted": True, "message": message}
