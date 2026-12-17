"""Single source of truth for task status values.

Status is stored on Task as a free-text CharField (no model-level choices), so
these constants are the canonical list used by the filter, the forms, the
per-row status dropdown, and any "active task" queries. Keep new values here.
"""

STATUS_PENDING = "Pending"
STATUS_IN_PROGRESS = "In progress"
STATUS_ON_HOLD = "On hold"
STATUS_COMPLETE = "Complete"

# Display order (not alphabetical) for choice widgets.
STATUS_CHOICES = (
    (STATUS_PENDING, STATUS_PENDING),
    (STATUS_IN_PROGRESS, STATUS_IN_PROGRESS),
    (STATUS_ON_HOLD, STATUS_ON_HOLD),
    (STATUS_COMPLETE, STATUS_COMPLETE),
)

# Left-to-right column order for the Kanban board. Distinct from STATUS_CHOICES
# (which orders the filter/form widgets): the board keeps the forward flow
# Pending -> In progress -> Complete contiguous and parks On hold on the right.
BOARD_STATUS_ORDER = (
    STATUS_PENDING,
    STATUS_IN_PROGRESS,
    STATUS_COMPLETE,
    STATUS_ON_HOLD,
)

# How many cards a board column renders at a time: the initial load shows this
# many, and each "Show more" reveals another page. Keeps big columns (e.g.
# Completed, which can hold hundreds of tasks) from bloating the board.
BOARD_PAGE_SIZE = 20

# Everything except Complete. This is the default task-list filter and the
# definition of an "active" (not-done) task for digests/reminders/dashboards.
# It's a list because the filter session value is a list and order is preserved.
ACTIVE_STATUSES = [STATUS_PENDING, STATUS_IN_PROGRESS, STATUS_ON_HOLD]

# Single-select choices for editing one task's status.
FORM_STATUS_CHOICES = STATUS_CHOICES

# Bulk edit adds a "no change" sentinel.
NO_CHANGE = "No change"
BULK_STATUS_CHOICES = [("", NO_CHANGE), *STATUS_CHOICES]

# Slugs used in the set-status URL so spaced labels never travel in the path.
STATUS_BY_SLUG = {
    "pending": STATUS_PENDING,
    "in-progress": STATUS_IN_PROGRESS,
    "on-hold": STATUS_ON_HOLD,
    "complete": STATUS_COMPLETE,
}


def coerce_status(value):
    """Normalize a stored status filter value to a list (or None).

    Handles legacy sessions that stored a single string ("Pending") as well as
    the new list form. Returns None when absent so callers can apply their own
    default (typically ACTIVE_STATUSES).
    """
    if value in (None, ""):
        return None
    if isinstance(value, str):
        return [value]
    return list(value)


def status_is_custom(value):
    """True when the selected status set differs from the default active set."""
    return set(coerce_status(value) or ACTIVE_STATUSES) != set(ACTIVE_STATUSES)


# A task description is at least this long and at most this long,
# wherever one is typed or sent: the task form, quick add, and Claude's
# add_task and update_task. The longest is the column's width
# (Task.description); a test holds the two together.
DESCRIPTION_MIN_LENGTH = 4
DESCRIPTION_MAX_LENGTH = 200

# A task note's words, on the note form and from Claude. The column is
# unbounded; this is the form's limit.
NOTE_MAX_LENGTH = 300

CHECKLIST_INCOMPLETE_MESSAGE = (
    "Please complete all checklist items before marking this task as done."
)


def checklist_skip_message(skipped):
    """What a bulk change to Complete says about the tasks it left alone."""
    return f"{skipped} task(s) skipped. Complete their checklists first."


def due_date_locked_message(task):
    """Why a due date change was refused: the task was assigned by someone else."""
    return f"Only {task.assigned_by.username.title()} can move this date; ask them."


def due_date_skip_message(skipped):
    """What a bulk date change says about the tasks it left alone."""
    return f"{skipped} task(s) skipped. Their dates are the assignor's to move."
