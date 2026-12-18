from django.urls import path

from apps.calendar.api import api_events
from apps.calendar.guest_views import guest_add, guest_delete
from apps.calendar.reminder_views import reminder_add, reminder_delete
from apps.calendar.selection_views import (
    events_bulk_assign,
    events_bulk_delete,
    events_bulk_move,
    events_bulk_set_status,
    events_clear_selection,
    events_select_all,
    events_toggle_select,
)
from apps.calendar.views import (
    events_add,
    events_api,
    events_calendar,
    events_deadline_results,
    events_delete,
    events_detail,
    events_edit,
    events_filter,
    events_filter_assigned,
    events_filter_matter,
    events_filter_menus,
    events_filter_quick,
    events_filter_sort,
    events_filter_status,
    events_index,
    events_list,
    events_overlays,
    events_quick_update,
    events_set_duration,
    events_set_party,
    events_set_status,
    events_show_holidays,
    events_show_tasks,
    events_task_date,
    events_task_done,
    events_view_mode,
)

app_name = "calendar"

urlpatterns = [
    path("events/", events_index, name="index"),
    path("events/list/", events_list, name="list"),
    path("events/calendar/", events_calendar, name="calendar"),
    # The calendar widget's FullCalendar feed, for the signed-in browser
    path("events/feed/", events_api, name="feed"),
    path("events/feed/matter/<int:matter_id>", events_api, name="feed-matter"),
    # The token-authenticated JSON API another app reads (Cloud Portal does)
    path("events/api/", api_events, name="api-events"),
    path("events/<int:id>/quick-update", events_quick_update, name="quick-update"),
    path(
        "events/<int:id>/status/<str:status>",
        events_set_status,
        name="set-status",
    ),
    path(
        "events/<int:id>/status/<str:status>/matter/<int:matter_id>",
        events_set_status,
        name="set-status-matter",
    ),
    path("events/<int:id>/party", events_set_party, name="set-party"),
    path(
        "events/<int:id>/party/matter/<int:matter_id>",
        events_set_party,
        name="set-party-matter",
    ),
    path("events/<int:id>/duration", events_set_duration, name="set-duration"),
    path(
        "events/<int:id>/duration/matter/<int:matter_id>",
        events_set_duration,
        name="set-duration-matter",
    ),
    path("events/view/<str:mode>", events_view_mode, name="view-mode"),
    path("events/show-tasks/<str:state>", events_show_tasks, name="show-tasks"),
    path(
        "events/show-holidays/<str:state>",
        events_show_holidays,
        name="show-holidays",
    ),
    path("events/tasks/<int:task_id>/done", events_task_done, name="task-done"),
    path("events/tasks/<int:task_id>/date", events_task_date, name="task-date"),
    path("events/add", events_add, name="add"),
    path("events/add/<str:origin>", events_add, name="add-origin"),
    path(
        "events/deadline-results",
        events_deadline_results,
        name="deadline-results",
    ),
    path(
        "events/add/<int:matter_id>/<str:origin>",
        events_add,
        name="add-matter-origin",
    ),
    path("events/<int:id>/view", events_detail, name="detail"),
    path("events/<int:id>/view/<str:origin>", events_detail, name="detail-origin"),
    path("events/<int:id>/edit", events_edit, name="edit"),
    path("events/<int:id>/edit/<str:origin>", events_edit, name="edit-origin"),
    path("events/<int:id>/delete", events_delete, name="delete"),
    path(
        "events/<int:id>/delete/<str:origin>",
        events_delete,
        name="delete-origin",
    ),
    path("events/<int:id>/guests/add", guest_add, name="guest-add"),
    path(
        "events/<int:id>/guests/<int:guest_id>/delete",
        guest_delete,
        name="guest-delete",
    ),
    path("events/<int:id>/reminders/add", reminder_add, name="reminder-add"),
    path(
        "events/<int:id>/reminders/<int:reminder_id>/delete",
        reminder_delete,
        name="reminder-delete",
    ),
    # Multi-select on the lists, and the bulk actions on the selection:
    # the firm Calendar's list, or with a matter its Events tab's
    path(
        "events/selection/toggle/<int:event_id>",
        events_toggle_select,
        name="toggle-select",
    ),
    path(
        "events/selection/matter/<int:matter_id>/toggle/<int:event_id>",
        events_toggle_select,
        name="toggle-select-matter",
    ),
    path("events/selection/all", events_select_all, name="select-all"),
    path(
        "events/selection/matter/<int:matter_id>/all",
        events_select_all,
        name="select-all-matter",
    ),
    path("events/selection/clear", events_clear_selection, name="clear-selection"),
    path(
        "events/selection/matter/<int:matter_id>/clear",
        events_clear_selection,
        name="clear-selection-matter",
    ),
    path("events/selection/status", events_bulk_set_status, name="bulk-set-status"),
    path(
        "events/selection/matter/<int:matter_id>/status",
        events_bulk_set_status,
        name="bulk-set-status-matter",
    ),
    path("events/selection/move", events_bulk_move, name="bulk-move"),
    path(
        "events/selection/matter/<int:matter_id>/move",
        events_bulk_move,
        name="bulk-move-matter",
    ),
    path("events/selection/assign", events_bulk_assign, name="bulk-assign"),
    path(
        "events/selection/matter/<int:matter_id>/assign",
        events_bulk_assign,
        name="bulk-assign-matter",
    ),
    path("events/selection/delete", events_bulk_delete, name="bulk-delete"),
    path(
        "events/selection/matter/<int:matter_id>/delete",
        events_bulk_delete,
        name="bulk-delete-matter",
    ),
    path("events/filter/", events_filter, name="filter"),
    path("events/filter/menus/", events_filter_menus, name="filter-menus"),
    path("events/overlays/", events_overlays, name="overlays"),
    path(
        "events/overlays/matter/<int:matter_id>",
        events_overlays,
        name="overlays-matter",
    ),
    path(
        "events/filter/quick/<str:quick_filter>",
        events_filter_quick,
        name="filter-quick",
    ),
    path(
        "events/filter/status/",
        events_filter_status,
        {"status": ""},
        name="filter-status-all",
    ),
    path(
        "events/filter/status/<str:status>",
        events_filter_status,
        name="filter-status",
    ),
    path(
        "events/filter/sort/<str:order>",
        events_filter_sort,
        name="filter-sort",
    ),
    path(
        "events/filter/assigned/",
        events_filter_assigned,
        {"assigned": ""},
        name="filter-assigned-all",
    ),
    path(
        "events/filter/assigned/<str:assigned>",
        events_filter_assigned,
        name="filter-assigned",
    ),
    path(
        "events/filter/matter/",
        events_filter_matter,
        {"matter": ""},
        name="filter-matter-all",
    ),
    path(
        "events/filter/matter/<str:matter>",
        events_filter_matter,
        name="filter-matter",
    ),
]
