from datetime import timedelta

from django.utils import timezone

from apps.calendar.events import annotate_durations, selection_context
from apps.calendar.models import Event
from apps.management.sorting import sort_keys, stored_sort_key
from apps.matters.proceedings.models import Proceeding
from config.helpers import sort_is_desc

# The columns the matter Events tab sorts by: the list's own sort buttons.
# The stored key is checked against these on the way in and on the way out,
# so a session cannot hand `order_by()` a name the model does not have.
SORT_FIELDS = ("date", "party", "description", "status")
SORT_KEYS = sort_keys(SORT_FIELDS)
DEFAULT_SORT = "date"


def sort_session_key(matter_id):
    return f"matter_events_sort_{matter_id}"


def get_event_data(request, matter):
    proceeding = Proceeding.objects.filter(matter=matter.id, primary=True).first()
    third_day = timezone.localdate() + timedelta(days=3)

    # Get filter status from session, default to "Pending"
    status_session_key = f"matter_events_filter_{matter.id}"
    filter_status = request.session.get(status_session_key, "Pending")

    order_by = stored_sort_key(
        {"order_by": request.session.get(sort_session_key(matter.id))},
        SORT_KEYS,
        DEFAULT_SORT,
    )

    # Build queryset based on filter
    events = Event.objects.filter(matter=matter)
    if filter_status:
        events = events.filter(status=filter_status)

    events = events.order_by(order_by)

    events = annotate_durations(list(events))

    # Get current order without the "-" prefix for template comparison
    current_order = order_by.lstrip("-")

    event_data = {
        "matter": matter,
        "proceeding": proceeding,
        "events": events,
        "events_filter_status": filter_status,
        "current_order": current_order,
        "sort_desc": sort_is_desc(order_by),
        "third_day": third_day,
    } | selection_context(request, events, matter.id)

    return event_data
